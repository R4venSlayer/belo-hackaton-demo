import { useEffect, useRef, useState } from "react";
import { api, date, go, message, money, paths, states } from "./api";
import { dateTime } from "./formato";
import { Icon } from "./iconos";
import { SkeletonRows } from "./Skeleton";

type Movimiento = {
  id: string;
  fecha: string;
  tipo: string;
  estado?: string;
  categoria: string;
  descripcion: string;
  contraparte: string | null;
  monto_usd: number;
  moneda: string;
  monto: number;
  alerta: string | null;
  contraparte_id?: string | null;
  monto_destino?: number | null;
  moneda_destino?: string | null;
  ruta?: string | null;
  operacion_padre_id?: string | null;
};

const FILTROS: [string, string][] = [
  ["", "Todos"],
  ["envio", "Envíos"],
  ["gasto", "Gastos"],
  ["ingreso", "Ingresos"],
  ["conversion", "Conversiones"],
];
const TIPO: Record<string, string> = {
  envio: "Envío",
  gasto: "Gasto",
  ingreso: "Ingreso",
  conversion: "Conversión",
  recarga: "Recarga",
};
const inicial = (m: Movimiento) =>
  (m.contraparte || m.descripcion || "?").trim().charAt(0).toUpperCase();
const estadoTexto = (m: Movimiento) => {
  if (m.estado === "completada")
    return m.tipo === "envio"
      ? "Acreditado"
      : m.tipo === "gasto"
        ? "Pagado"
        : m.tipo === "ingreso"
          ? "Recibido"
          : "Completado";
  return m.estado ? states[m.estado] || m.estado : "";
};

function Fila({ m, abrir }: { m: Movimiento; abrir: (m: Movimiento) => void }) {
  const positivo = m.monto > 0;
  return (
    <button
      className="row activityRow"
      onClick={() => (m.tipo === "envio" ? go("/envios/" + m.id) : abrir(m))}
    >
      <span className="avatar" aria-hidden="true">
        {inicial(m)}
      </span>
      <span className="recipient">
        <strong>{m.descripcion}</strong>
        <small>
          {m.contraparte ? m.contraparte + " · " : ""}
          {TIPO[m.tipo] || m.tipo}
          {m.estado && m.estado !== "completada"
            ? " · " + estadoTexto(m)
            : ""}
        </small>
      </span>
      <span className={"value" + (positivo ? " up" : "")}>
        <strong>
          {positivo ? "+" : "−"}
          {money(Math.abs(m.monto), m.moneda)}
        </strong>
        {m.alerta === "cobro_duplicado" && (
          <small className="alertBadge">Cobro duplicado</small>
        )}
      </span>
      <Icon name="chevron" size={18} />
    </button>
  );
}

/**
 * Actividad: todos los movimientos, agrupados por día y filtrables.
 * Se pinta desde /me/movimientos; no pide /envios/{id} por fila.
 */
export function Activity() {
  const [tipo, setTipo] = useState("");
  const [movs, setMovs] = useState<Movimiento[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [mas, setMas] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [detalle, setDetalle] = useState<Movimiento | null>(null);
  const sheet = useRef<HTMLDialogElement>(null);
  const lock = useRef(false);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    const query = "/me/movimientos?limite=20" + (tipo ? "&tipo=" + tipo : "");
    api<{ movimientos: Movimiento[]; siguiente_cursor: string | null }>(query)
      .then((r) => {
        if (!live) return;
        setMovs(r.movimientos);
        setCursor(r.siguiente_cursor);
      })
      .catch((e) => live && setError(message(e)))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [tipo, retry]);

  async function verMas() {
    if (!cursor || lock.current) return;
    lock.current = true;
    setMas(true);
    try {
      const r = await api<{
        movimientos: Movimiento[];
        siguiente_cursor: string | null;
      }>("/me/movimientos?limite=20&cursor=" + encodeURIComponent(cursor));
      setMovs((old) => [
        ...old,
        ...r.movimientos.filter((x) => !old.some((y) => y.id === x.id)),
      ]);
      setCursor(r.siguiente_cursor);
      setError("");
    } catch (e) {
      setError(message(e));
    } finally {
      setMas(false);
      lock.current = false;
    }
  }

  useEffect(() => {
    const d = sheet.current;
    if (!d) return;
    if (detalle && !d.open) d.showModal();
    if (!detalle && d.open) d.close();
  }, [detalle]);

  const grupos: { dia: string; items: Movimiento[] }[] = [];
  for (const m of movs) {
    const dia = date(m.fecha);
    const ultimo = grupos[grupos.length - 1];
    if (ultimo && ultimo.dia === dia) ultimo.items.push(m);
    else grupos.push({ dia, items: [m] });
  }

  return (
    <>
      <div className="heading">
        <div className="kicker">Movimientos</div>
        <h1>Actividad</h1>
      </div>
      <div className="filters" role="group" aria-label="Filtrar movimientos">
        {FILTROS.map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={"filterChip" + (tipo === k ? " on" : "")}
            aria-pressed={tipo === k}
            onClick={() => setTipo(k)}
          >
            {label}
          </button>
        ))}
      </div>
      <section className="panel" aria-busy={loading}>
        <div className="sectionTitle">
          <h2>
            {tipo
              ? FILTROS.find(([k]) => k === tipo)?.[1] || TIPO[tipo]
              : "Todo lo que se movió"}
          </h2>
          <button className="link" onClick={() => go("/analisis")}>
            Ver análisis
          </button>
        </div>
        {loading && !movs.length && (
          <>
            <span className="srOnly" role="status">
              Cargando tus movimientos…
            </span>
            <SkeletonRows n={6} />
          </>
        )}
        {!loading && !error && !movs.length && (
          <div className="empty">
            <Icon name="actividad" size={28} />
            <strong>
              {tipo ? "Nada en este filtro" : "Todavía no hay movimientos"}
            </strong>
            <p>
              {tipo
                ? "Prueba con otro tipo o vuelve a todos."
                : "Cuando mandes o recibas dinero, lo ves acá."}
            </p>
            {tipo ? (
              <button className="primary" onClick={() => setTipo("")}>
                Ver todo
              </button>
            ) : (
              <button className="primary" onClick={() => go("/enviar")}>
                Enviar dinero
              </button>
            )}
          </div>
        )}
        {grupos.map((g) => (
          <div key={g.dia}>
            <div className="dayTitle">{g.dia}</div>
            {g.items.map((m) => (
              <Fila key={m.id} m={m} abrir={setDetalle} />
            ))}
          </div>
        ))}
        {loading && movs.length > 0 && <SkeletonRows n={1} />}
        {error && (
          <>
            <p role="alert" className="notice">
              {error}
            </p>
            <button onClick={() => setRetry(retry + 1)}>Reintentar</button>
          </>
        )}
        {cursor && (
          <button disabled={mas} onClick={() => void verMas()}>
            {mas ? "Cargando…" : "Ver más movimientos"}
          </button>
        )}
      </section>

      <dialog
        ref={sheet}
        className="sheet"
        onClose={() => setDetalle(null)}
        onClick={(e) => e.target === sheet.current && setDetalle(null)}
        onCancel={() => setDetalle(null)}
        onKeyDown={(e) => e.key === "Escape" && setDetalle(null)}
        aria-labelledby="detalle-titulo"
      >
        {detalle && (
          <>
            <header>
              <div>
                <div className="kicker">{TIPO[detalle.tipo] || detalle.tipo}</div>
                <h2 id="detalle-titulo">{detalle.descripcion}</h2>
              </div>
              <button
                type="button"
                className="copyMini"
                aria-label="Cerrar detalle"
                onClick={() => setDetalle(null)}
              >
                <Icon name="equis" size={20} />
              </button>
            </header>
            <div className="sheetBody">
              <div className="line">
                <span>Monto</span>
                <strong>
                  {detalle.monto > 0 ? "+" : "−"}
                  {money(Math.abs(detalle.monto), detalle.moneda)}
                </strong>
              </div>
              <div className="line">
                <span>Fecha</span>
                <strong>{dateTime(detalle.fecha)}</strong>
              </div>
              <div className="line">
                <span>Estado</span>
                <strong>{estadoTexto(detalle)}</strong>
              </div>
              {detalle.monto_destino != null && (
                <div className="line">
                  <span>Monto destino</span>
                  <strong>
                    {money(detalle.monto_destino, detalle.moneda_destino || "")}
                  </strong>
                </div>
              )}
              {detalle.ruta && (
                <div className="line">
                  <span>Ruta</span>
                  <strong>{paths[detalle.ruta] || detalle.ruta}</strong>
                </div>
              )}
              <div className="line">
                <span>Categoría</span>
                <strong>{detalle.categoria}</strong>
              </div>
              {detalle.contraparte && (
                <div className="line">
                  <span>Contraparte</span>
                  <strong>{detalle.contraparte}</strong>
                </div>
              )}
              {detalle.alerta === "cobro_duplicado" && (
                <p className="notice">
                  Este movimiento tiene una alerta de cobro duplicado.
                </p>
              )}
              {detalle.tipo === "envio" && (
                <button
                  className="primary"
                  onClick={() => go("/envios/" + detalle.id)}
                >
                  Ver el envío
                </button>
              )}
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
