import { FormEvent, useEffect, useRef, useState } from "react";
import { api, go, message, money, type Country, type Dest } from "./api";
import { countryName } from "./formato";
import { Icon } from "./iconos";
import { SkeletonRows } from "./Skeleton";

const METODOS: Record<string, string> = {
  billetera: "Billetera digital",
  cuenta_bancaria: "Cuenta bancaria",
  qr: "Código QR",
};
const CORTOS: Record<string, string> = {
  billetera: "Billetera",
  cuenta_bancaria: "Cuenta",
  qr: "QR",
};
const RELACIONES: Record<string, string> = {
  familia: "Familia",
  amigo: "Amistad",
  trabajo: "Trabajo",
  otro: "Otro",
};
const DISPONIBLES: Record<string, string[]> = {
  CO: ["billetera"],
  PE: ["cuenta_bancaria"],
  AR: ["cuenta_bancaria", "billetera"],
  CL: ["cuenta_bancaria"],
  BO: ["billetera", "cuenta_bancaria", "qr"],
  BR: ["cuenta_bancaria"],
};
const PISTAS: Record<string, string> = {
  CO: "Llave Bre-B (celular, correo, cédula o @llave)",
  PE: "CCI de 20 dígitos",
  CL: "RUT con dígito verificador",
  BR: "Clave Pix",
  AR: "CBU, CVU o alias",
  BO: "Celular de billetera o número de cuenta",
};

type Historial = {
  destinatario?: string;
  anio: number;
  total_usd?: number;
  n_envios?: number;
  comisiones_usd?: number;
};

export function Contacts() {
  const [book, setBook] = useState<Dest[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [countries, setCountries] = useState<Country[]>([]);
  const [q, setQ] = useState("");
  const [modo, setModo] = useState<"lista" | "nuevo" | "detalle">("lista");
  const [detalle, setDetalle] = useState<Dest | null>(null);
  const [historial, setHistorial] = useState<Historial | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  const [nombre, setNombre] = useState("");
  const [pais, setPais] = useState("");
  const [metodo, setMetodo] = useState("cuenta_bancaria");
  const [identificador, setIdentificador] = useState("");
  const [relacion, setRelacion] = useState("");
  const [pego, setPego] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const campo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    const anio = new Date().getFullYear();
    Promise.all([
      api<{ destinatarios: Dest[] }>("/destinatarios"),
      api<{ paises: Country[] }>("/catalogos"),
      api<{ destinatarios: { destinatario_id: string; n_envios: number }[] }>(
        "/me/por-destinatario?anio=" + anio,
      ).catch(() => ({ destinatarios: [] })),
    ])
      .then(([d, c, h]) => {
        if (!live) return;
        setBook(d.destinatarios);
        setCountries(c.paises);
        setCounts(
          Object.fromEntries(
            h.destinatarios.map((x) => [x.destinatario_id, x.n_envios]),
          ),
        );
      })
      .catch((e) => live && setError(message(e)))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [retry]);

  async function abrir(c: Dest) {
    setDetalle(c);
    setModo("detalle");
    setHistorial(null);
    try {
      const h = await api<Historial>(
        "/me/por-destinatario?anio=" +
          new Date().getFullYear() +
          "&destinatario=" +
          encodeURIComponent(c.nombre),
      );
      setHistorial(h);
    } catch {
      setHistorial(null);
    }
  }

  function nuevo() {
    setNombre("");
    setPais("");
    setMetodo("cuenta_bancaria");
    setIdentificador("");
    setRelacion("");
    setPego(false);
    setError("");
    setModo("nuevo");
  }

  async function crear(e: FormEvent) {
    e.preventDefault();
    if (guardando || !nombre.trim() || !pais || !relacion || !identificador.trim())
      return;
    setGuardando(true);
    setError("");
    try {
      const c = await api<Dest>("/destinatarios", {
        nombre: nombre.trim(),
        pais,
        metodo,
        identificador: identificador.trim(),
        relacion,
        pego_identificador: pego,
      });
      setBook((old) => [c, ...old]);
      // La persona vino a mandar plata: sigue en el envío con el contacto elegido.
      go("/enviar?destinatario=" + c.id);
    } catch (err) {
      setError(message(err));
      campo.current?.focus();
    } finally {
      setGuardando(false);
    }
  }

  const filtro = q.trim().toLowerCase();
  const lista = book.filter((c) => c.nombre.toLowerCase().includes(filtro));

  return (
    <>
      <button
        className="back"
        onClick={() =>
          modo === "lista" ? go("/") : (setModo("lista"), setError(""))
        }
      >
        ‹ Volver
      </button>
      {modo === "nuevo" ? (
        <>
          <div className="heading">
            <div className="kicker">Nuevo destinatario</div>
            <h1>¿A quién le mandas?</h1>
          </div>
          <section className="panel">
            <form onSubmit={crear}>
              <label>
                Nombre
                <input
                  required
                  maxLength={120}
                  value={nombre}
                  onChange={(e) => setNombre(e.target.value)}
                />
              </label>
              <label>
                País
                <select
                  required
                  value={pais}
                  onChange={(e) => {
                    setPais(e.target.value);
                    setMetodo((DISPONIBLES[e.target.value] || ["cuenta_bancaria"])[0]);
                  }}
                >
                  <option value="">Elige un país</option>
                  {countries.map((c) => (
                    <option key={c.codigo} value={c.codigo}>
                      {c.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Relación
                <select
                  required
                  value={relacion}
                  onChange={(e) => setRelacion(e.target.value)}
                >
                  <option value="">Elige</option>
                  {Object.entries(RELACIONES).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Cómo recibe
                <select
                  value={metodo}
                  onChange={(e) => setMetodo(e.target.value)}
                >
                  {(DISPONIBLES[pais] || ["cuenta_bancaria"]).map((m) => (
                    <option key={m} value={m}>
                      {METODOS[m]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {metodo === "qr"
                  ? "Identificador QR"
                  : PISTAS[pais] || "Cuenta o llave"}
                <input
                  required
                  ref={campo}
                  value={identificador}
                  onPaste={() => setPego(true)}
                  onChange={(e) => setIdentificador(e.target.value)}
                />
              </label>
              {error && (
                <p className="notice" role="alert">
                  {error}
                </p>
              )}
              <button className="primary" disabled={guardando}>
                {guardando ? "Guardando…" : "Guardar y enviar dinero"}
              </button>
            </form>
          </section>
        </>
      ) : modo === "detalle" && detalle ? (
        <>
          <div className="heading">
            <div className="kicker">Destinatario</div>
            <h1>{detalle.nombre}</h1>
          </div>
          <section className="panel">
            <div className="contactIdentity">
              <span className="avatar">
                {detalle.nombre.charAt(0).toUpperCase()}
              </span>
              <div>
                <strong>
                  {countryName(detalle.pais)} ·{" "}
                  {CORTOS[detalle.metodo] || METODOS[detalle.metodo]}
                </strong>
                <small>{detalle.identificador}</small>
              </div>
            </div>
            {historial && historial.n_envios ? (
              <>
                <div className="monthStats contactStats">
                  <div>
                    <span>Este año</span>
                    <strong>{historial.n_envios}</strong>
                    <small>envíos</small>
                  </div>
                  <div>
                    <span>Total</span>
                    <strong>{money(historial.total_usd || 0, "USD")}</strong>
                    <small>enviado</small>
                  </div>
                  <div>
                    <span>Comisiones</span>
                    <strong>
                      {money(historial.comisiones_usd || 0, "USD")}
                    </strong>
                    <small>pagadas</small>
                  </div>
                </div>
              </>
            ) : (
              <p className="info">
                Todavía no le enviaste dinero este año. La primera vez suma una
                señal de riesgo y Mándale te la muestra antes de confirmar.
              </p>
            )}
            <button
              className="primary"
              onClick={() => go("/enviar?destinatario=" + detalle.id)}
            >
              Enviar dinero
            </button>
          </section>
        </>
      ) : (
        <>
          <div className="heading">
            <div className="kicker">Destinatarios</div>
            <h1>Tu gente, en un solo lugar.</h1>
          </div>
          <section className="panel" aria-busy={loading}>
            <label>
              Buscar destinatario
              <input
                type="search"
                value={q}
                placeholder="Nombre"
                onChange={(e) => setQ(e.target.value)}
              />
            </label>
            {loading && <SkeletonRows n={4} />}
            {!loading && error && <p className="notice">{error}</p>}
            {!loading && !error && !lista.length && (
              <div className="empty">
                <Icon name="usuario" size={28} />
                <strong>
                  {book.length ? "No tienes contactos con ese nombre" : "Tu gente, en un solo lugar"}
                </strong>
                <p>
                  {book.length
                    ? "Prueba con otro nombre o agrega uno nuevo."
                    : "Agrega a la primera persona a la que le mandas plata."}
                </p>
              </div>
            )}
            <div className="contactList">
              {lista.map((c) => {
                const n = counts[c.id] || 0;
                return (
                  <button
                    type="button"
                    className="contactRow"
                    key={c.id}
                    onClick={() => void abrir(c)}
                  >
                    <span className="avatar">
                      {c.nombre.charAt(0).toUpperCase()}
                    </span>
                    <span className="recipient">
                      <strong>{c.nombre}</strong>
                      <small>
                        {countryName(c.pais)} ·{" "}
                        {CORTOS[c.metodo] || METODOS[c.metodo]}
                        {n > 0
                          ? ` · ${n} envío${n === 1 ? "" : "s"}`
                          : c.conocido
                            ? " · ya le enviaste"
                            : " · primera vez"}
                      </small>
                    </span>
                    <Icon name="chevron" size={18} />
                  </button>
                );
              })}
            </div>
            <button className="primary" onClick={nuevo}>
              Nuevo destinatario
            </button>
            {error && (
              <button onClick={() => setRetry(retry + 1)}>Reintentar</button>
            )}
          </section>
        </>
      )}
    </>
  );
}
