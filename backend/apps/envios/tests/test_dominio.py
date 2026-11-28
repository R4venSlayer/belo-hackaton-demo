"""Pruebas de la lógica pura: validadores, parser, cotización y reglas de riesgo."""
from decimal import Decimal

from django.test import SimpleTestCase

from apps.envios.dominio import validadores as v
from apps.envios.dominio.cotizacion import Tasa, cotizar
from apps.envios.dominio.destinatario import Titular, comparar_nombres, verificar
from apps.ia.parser_local import interpretar, parsear_numero
from apps.riesgo.reglas import evaluar

REGISTRO = {
    ("BR", "74382019613"): Titular("Ana Paula Souza", "Banco Sandbox do Brasil"),
    ("MX", "012180015593621844"): Titular("Carlos Alberto Pérez", "Banco Sandbox de México", "carlosp"),
    ("AR", "2850731800004815162348"): Titular("Jorge Luis Benítez", "Banco Sandbox Argentino"),
}


def buscar(pais, clave):
    return REGISTRO.get((pais, clave))


def ninguno(_):
    return None


TASA_BRL = Tasa("BRL", Decimal("5.60"), Decimal("5.56"), "prueba")
TASA_COP = Tasa("COP", Decimal("3530"), Decimal("3490"), "prueba")
TASA_MXN = Tasa("MXN", Decimal("19.60"), Decimal("19.43"), "prueba")


class ValidadoresTest(SimpleTestCase):
    def test_ejemplos_publicos(self):
        self.assertTrue(v.cbu_ok("2850590940090418135201"))
        self.assertFalse(v.cbu_ok("2850590940090418135202"))
        self.assertTrue(v.cpf_ok("52998224725"))
        self.assertFalse(v.cpf_ok("11111111111"))
        self.assertTrue(v.cnpj_ok("11222333000181"))
        self.assertTrue(v.clabe_ok("032180000118359719"))
        self.assertFalse(v.clabe_ok("032180000118359718"))
        self.assertTrue(v.validar_rut("12.345.678-5").valida)
        self.assertFalse(v.validar_rut("12345678-4").valida)

    def test_tipos_por_pais(self):
        self.assertEqual(v.validar_clave("AR", "0000003100047213569128").tipo, "CVU")
        self.assertEqual(v.validar_clave("AR", "lucia.fer.sol").tipo, "ALIAS")
        self.assertEqual(v.validar_clave("BR", "+55 11 91234-5678").tipo, "PIX_CELULAR")
        self.assertEqual(v.validar_clave("CO", "3104567890").tipo, "BREB_CELULAR")
        self.assertEqual(v.validar_clave("CO", "@rosa123").tipo, "BREB_ALFANUMERICA")
        self.assertTrue(v.validar_clave("PE", "00219300123456789012").solo_estructura)
        self.assertEqual(v.validar_clave("MX", "$carlosp").tipo, "USUARIO")
        self.assertFalse(v.validar_clave("XX", "1").valida)

    def test_typo_sugiere_solo_cuentas_existentes(self):
        r = verificar("BR", "74382091613", "Ana Souza", buscar, ninguno)
        self.assertFalse(r.validacion.valida)
        self.assertEqual(r.sugerencia["clave"], "74382019613")
        self.assertEqual(r.sugerencia["titular"], "Ana Paula Souza")

    def test_nombres(self):
        self.assertEqual(comparar_nombres("Ana Souza", "Ana Paula Souza"), "coincide")
        self.assertEqual(comparar_nombres("Ana", "Ana Paula Souza"), "parcial")
        self.assertEqual(comparar_nombres("Pedro Gómez", "Ana Paula Souza"), "no_coincide")


class ParserTest(SimpleTestCase):
    def test_numeros(self):
        self.assertEqual(parsear_numero("200.000"), 200000)
        self.assertEqual(parsear_numero("1.234,56"), 1234.56)
        self.assertEqual(parsear_numero("1,5"), 1.5)
        self.assertEqual(parsear_numero("50.5"), 50.5)

    def test_pedido_completo(self):
        d = interpretar("Mándale 200 mil pesos a mi mamá en Bogotá al 3104567890 para los remedios")
        self.assertEqual(d, {"monto": 200000, "moneda": "COP", "pais": "CO", "nombre": "mi mamá", "clave": "3104567890", "proposito": "remedios"})

    def test_pesos_sin_pais_no_se_adivina(self):
        self.assertIsNone(interpretar("Manda 5000 pesos al 3104567890")["moneda"])

    def test_signo_pesos_no_es_usuario(self):
        d = interpretar("Manda $50 a Carlos Pérez en México CLABE 012180015593621844")
        self.assertEqual(d["clave"], "012180015593621844")
        self.assertEqual(d["monto"], 50)


class CotizacionTest(SimpleTestCase):
    def _ver(self, pais, clave, nombre=""):
        return verificar(pais, clave, nombre, buscar, ninguno)

    def test_monto_local_llega_completo(self):
        rutas, rec = cotizar(monto=Decimal("200000"), moneda="COP", pais="CO", verificacion=self._ver("CO", "3104567890"), tasa=TASA_COP)
        local = next(r for r in rutas if r.id == "local")
        self.assertEqual(rec, "local")
        self.assertGreaterEqual(local.recibe_monto, Decimal("200000"))
        self.assertLess(local.costo_usd, next(r for r in rutas if r.id == "banco").costo_usd)

    def test_ruta_interna_si_es_usuario(self):
        rutas, rec = cotizar(monto=Decimal("150"), moneda="USD", pais="MX", verificacion=self._ver("MX", "012180015593621844", "Carlos Pérez"), tasa=TASA_MXN)
        self.assertEqual(rec, "interno")
        self.assertEqual(next(r for r in rutas if r.id == "interno").costo_usd, 0)

    def test_pix_nocturno(self):
        ver = self._ver("BR", "74382019613", "Ana Souza")
        rutas, rec = cotizar(monto=Decimal("2500"), moneda="BRL", pais="BR", verificacion=ver, tasa=TASA_BRL, hora_brasil=22)
        self.assertIsNone(rec)
        b = next(r for r in rutas if r.id == "local").bloqueos[0]
        self.assertEqual(b["codigo"], "LIMITE_PIX_NOCTURNO")
        self.assertIn("3 envíos", b["opciones"][1])
        _, rec_dia = cotizar(monto=Decimal("2500"), moneda="BRL", pais="BR", verificacion=ver, tasa=TASA_BRL, hora_brasil=14)
        self.assertEqual(rec_dia, "local")

    def test_red_caida(self):
        _, rec = cotizar(monto=Decimal("10"), moneda="USD", pais="CO", verificacion=self._ver("CO", "3104567890"), tasa=TASA_COP, estado_red="caido")
        self.assertIsNone(rec)


class RiesgoTest(SimpleTestCase):
    def test_estafa_familiar(self):
        ver = verificar("AR", "2850731800004815162348", "mi hijo", buscar, ninguno)
        e = evaluar(
            texto_pedido="Pasale 400 dólares a mi hijo",
            mensaje_contexto="Hola ma, soy Mateo, cambié de número. Necesito urgente 400 dólares. No le digas a papá",
            verificacion=ver, envia_usd=Decimal("400"), promedio_usd=Decimal("100"), destinatario_conocido=False,
        )
        self.assertEqual(e.nivel, "alto")
        self.assertEqual(e.friccion, "segundo_canal")
        codigos = {s.codigo for s in e.senales}
        self.assertTrue({"R1", "R2", "R7", "R10", "R11"} <= codigos)

    def test_ia_no_puede_bajar_el_riesgo(self):
        ver = verificar("BR", "74382019613", "Pedro Gómez", buscar, ninguno)
        base = evaluar(texto_pedido="", mensaje_contexto="", verificacion=ver, envia_usd=Decimal("10"), promedio_usd=None, destinatario_conocido=False)
        con_ia = evaluar(texto_pedido="", mensaje_contexto="", verificacion=ver, envia_usd=Decimal("10"), promedio_usd=None,
                         destinatario_conocido=False, senal_ia={"nivel": "bajo"})
        self.assertEqual(base.puntaje, con_ia.puntaje)
        self.assertGreaterEqual(base.puntaje, 25)
