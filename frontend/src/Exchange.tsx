import { FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, go, message, money } from "./api";
import {
  mensajeError,
  monedasDestino,
  normalizarMonto,
  origenesCambio,
  type CuentaSaldo,
  type MonedaCatalogo,
} from "./cambio";
import { alcanza } from "./envio";
import { rate, setDecimales } from "./formato";
import { Notice } from "./App";
import { Line } from "./Transfer";

/*
 * "Cambiar": convertir entre mis cuentas (contrato §7.11; M7b de docs/PLAN_MULTIMONEDA.md).
 * Todas las cifras vienen de la API: la PWA no calcula montos ni guarda nada en el navegador.
 */
type Cotizacion = {
  desde: string;
  hacia: string;
  monto_origen: number;
  monto_destino: number;
  tasa_aplicada: number;
  monto_usd: number;
  cambio_usd: number;
  saldo_origen: number;
  minimo_origen: number;
};
type Resultado = Omit<Cotizacion, "saldo_origen" | "minimo_origen"> & {
  operacion_id: string;
  saldos: Record<string, number>;
};

export function Exchange() {
  const [catalogo, setCatalogo] = useState<MonedaCatalogo[]>([]),
    [cuentas, setCuentas] = useState<CuentaSaldo[]>([]),
    [desde, setDesde] = useState(""),
    [hacia, setHacia] = useState(""),
    [monto, setMonto] = useState(""),
    [cot, setCot] = useState<Cotizacion | null>(null),
    [hecho, setHecho] = useState<Resultado | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [retry, setRetry] = useState(0);
  const lock = useRef(false),
    // Una clave_idempotencia nueva por intento: cambia con cada cotización nueva y después de confirmar.
    clave = useRef(crypto.randomUUID());

  useEffect(() => {
    let live = true;
    Promise.all([
      api<{ monedas?: MonedaCatalogo[] }>("/catalogos"),
      api<{ cuentas: CuentaSaldo[] }>("/me/saldo"),
    ])
      .then(([c, s]) => {
        if (!live) return;
        const monedas = c.monedas || [];
        setDecimales(monedas);
        setCatalogo(monedas);
        setCuentas(s.cuentas);
        const origen = origenesCambio(s.cuentas)[0]?.moneda || "";
        setDesde(origen);
        setHacia(monedasDestino(monedas, origen)[0] || "");
        setError("");
      })
      .catch((e) => live && setError(message(e)));
    return () => {
      live = false;
    };
  }, [retry]);

  const origenes = origenesCambio(cuentas),
    destinos = monedasDestino(catalogo, desde),
    saldoDesde = cuentas.find((c) => c.moneda === desde)?.saldo;

  function cambiarDatos() {
    setCot(null);
    setHecho(null);
    setError("");
  }

  async function cotizar(e: FormEvent) {
    e.preventDefault();
    if (lock.current) return;
    const normalizado = normalizarMonto(monto);
    if (!normalizado) {
      setError("Ingresa un monto mayor que cero. Usa coma para los decimales.");
      return;
    }
    lock.current = true;
    setBusy(true);
    setError("");
    setHecho(null);
    try {
      setCot(await api<Cotizacion>("/conversiones/cotizar", { desde, hacia, monto: normalizado }));
      clave.current = crypto.randomUUID();
    } catch (err) {
      setCot(null);
      setError(err instanceof ApiError ? mensajeError(err, money) : message(err));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function confirmar() {
    if (lock.current || !cot) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const r = await api<Resultado>("/conversiones", {
        desde: cot.desde,
        hacia: cot.hacia,
        monto: cot.monto_origen,
        clave_idempotencia: clave.current,
      });
      setHecho(r);
      setCot(null);
      setMonto("");
      // Los saldos que se muestran son los de la respuesta (todas las cuentas).
      setCuentas(Object.entries(r.saldos).map(([moneda, saldo]) => ({ moneda, saldo })));
      clave.current = crypto.randomUUID();
    } catch (err) {
      setError(err instanceof ApiError ? mensajeError(err, money) : message(err));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return (
    <section className="exchange panel">
      <div className="kicker">Cambiar</div>
      <h1>Convierte entre tus cuentas.</h1>
      <p className="info">Sin comisión: el costo es solo el margen de cambio.</p>

      <div className="exchangeBalances" aria-label="Tus saldos">
        {cuentas.map((c) => (
          <Line key={c.moneda} name={"Cuenta " + c.moneda} value={money(c.saldo, c.moneda)} />
        ))}
      </div>

      {hecho && (
        <div className="notice success" role="status">
          Listo: cambiaste {money(hecho.monto_origen, hecho.desde)} por{" "}
          <strong>{money(hecho.monto_destino, hecho.hacia)}</strong>.{" "}
          <button className="link" onClick={() => go("/actividad")}>
            Ver en la actividad
          </button>
        </div>
      )}

      <form onSubmit={cotizar}>
        <label>
          De
          <select
            value={desde}
            onChange={(e) => {
              const nuevo = e.target.value;
              setDesde(nuevo);
              if (nuevo === hacia) setHacia(monedasDestino(catalogo, nuevo)[0] || "");
              cambiarDatos();
            }}
          >
            {origenes.map((c) => (
              <option key={c.moneda} value={c.moneda}>
                {c.moneda} · saldo {money(c.saldo, c.moneda)}
              </option>
            ))}
          </select>
        </label>
        <label>
          A
          <select
            value={hacia}
            onChange={(e) => {
              setHacia(e.target.value);
              cambiarDatos();
            }}
          >
            {destinos.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <label>
          Monto que cambias
          <span className="amount">
            <input
              required
              inputMode="decimal"
              value={monto}
              placeholder="0"
              onChange={(e) => {
                setMonto(e.target.value);
                cambiarDatos();
              }}
            />
            <b>{desde}</b>
          </span>
        </label>
        {saldoDesde !== undefined && (
          <small className="fieldHelp">Saldo disponible: {money(saldoDesde, desde)}</small>
        )}
        <Notice text={error} />
        {!catalogo.length && error && (
          <button type="button" onClick={() => setRetry(retry + 1)}>
            Reintentar
          </button>
        )}
        {!cot && (
          <button className="primary" disabled={busy || !desde || !hacia}>
            {busy ? "Consultando…" : "Ver cuánto recibo"}
          </button>
        )}
      </form>

      {cot && (
        <div className="exchangeQuote">
          <p className="quoteLine">
            Recibes <strong>{money(cot.monto_destino, cot.hacia)}</strong> · costo{" "}
            <strong>{money(cot.cambio_usd, "USD")}</strong>
          </p>
          <Line name="Pagas" value={money(cot.monto_origen, cot.desde)} />
          <Line name="Tipo de cambio" value={"1 " + cot.desde + " = " + rate(cot.tasa_aplicada) + " " + cot.hacia} />
          {!alcanza(cot.saldo_origen, cot.monto_origen) && (
            <p className="notice" role="status">
              No te alcanza: tienes {money(cot.saldo_origen, cot.desde)} en tu cuenta {cot.desde}.
            </p>
          )}
          <button className="primary" disabled={busy} onClick={() => void confirmar()}>
            {busy ? "Cambiando…" : "Confirmar cambio"}
          </button>
          <button className="link" disabled={busy} onClick={cambiarDatos}>
            Editar datos
          </button>
        </div>
      )}
    </section>
  );
}
