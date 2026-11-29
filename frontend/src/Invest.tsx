import { useEffect, useRef, useState } from "react";
import { api, ApiError, date, go, message, money } from "./api";
import { Notice } from "./App";
import { Empty } from "./Empty";
import { getLocale } from "./formato";
import { Icon } from "./iconos";
import { MoneySkeleton } from "./Skeleton";
import { pct } from "./Credit";
import { Line } from "./Transfer";

// §14: fondos de inversión simulados. El precio se conoce al cierre: aquí todo lo previo es estimado.
// El asistente no recomienda fondos fuera del perfil y nunca suscribe ni rescata.
export type Fund = {
  codigo: string;
  nombre: string;
  tipo: string;
  riesgo: number;
  perfil_minimo: string;
  descripcion: string;
  honorarios_anual: number;
  comision_suscripcion: number;
  comision_rescate: number;
  dias_rescate_penalizado: number;
  dias_liquidacion: number;
  hora_corte: string;
  minimo: number;
  valor_cuota: number | null;
  fecha: string | null;
  fuente: string | null;
  rendimiento_30d: number | null;
  rendimiento_1a: number | null;
  compatible_con_perfil: boolean | null;
};
type Order = {
  orden_id: string;
  fondo: string;
  tipo: string;
  estado: string;
  monto: number | null;
  cuotapartes: number | null;
  valor_cuota: number | null;
  comision: number;
  fecha_concertacion: string;
  fecha_liquidacion: string;
};
export type Holdings = {
  posiciones: {
    fondo: string;
    nombre: string;
    cuotapartes: number;
    valor_cuota: number;
    fecha_valor: string | null;
    valorizacion: number;
    costo: number;
    ganancia: number;
    ganancia_pct: number | null;
    disponible: number;
  }[];
  ordenes_pendientes: Order[];
  total_usd: number;
  por_liquidar_usd: number;
  aviso: string;
};
type Simulation = {
  monto_estimado: number | null;
  comision: number;
  fecha_concertacion: string;
  fecha_liquidacion: string;
  cuotapartes_estimadas: number | null;
  valor_cuota_referencia: number | null;
  fecha_valor_referencia: string | null;
  aviso: string;
};

const day = (d: string) => date(d + "T12:00:00Z");
// Cuotapartes con sus 6 decimales (no son dinero: no se redondean a centavos).
const units = (n: number) => new Intl.NumberFormat(getLocale(), { maximumFractionDigits: 6 }).format(n);
const profiles: Record<string, string> = { conservador: "conservador", moderado: "moderado", agresivo: "agresivo" };
const orderStates: Record<string, string> = {
  pendiente: "Esperando el precio del día",
  concertada: "Precio asignado · por liquidar",
  liquidada: "Liquidada",
};
const settle = (n: number) => (n === 0 ? "el mismo día" : `${n} día${n === 1 ? "" : "s"} hábil${n === 1 ? "" : "es"} después`);

function Risk({ level }: { level: number }) {
  return (
    <span className="risk" aria-label={`Riesgo ${level} de 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <i key={i} className={i <= level ? "on" : ""} />
      ))}
    </span>
  );
}

function Chart({ code }: { code: string }) {
  const [serie, setSerie] = useState<{ fecha: string; valor: number }[]>([]);
  useEffect(() => {
    api<{ serie: { fecha: string; valor: number }[] }>(`/fondos/${code}/serie`)
      .then((r) => setSerie(r.serie))
      .catch(() => setSerie([]));
  }, [code]);
  if (serie.length < 2) return null;
  const w = 320,
    h = 90,
    values = serie.map((p) => p.valor),
    lo = Math.min(...values),
    hi = Math.max(...values),
    x = (i: number) => (i / (serie.length - 1)) * w,
    y = (v: number) => h - 6 - ((v - lo) / (hi - lo || 1)) * (h - 12);
  const first = values[0],
    last = values[values.length - 1];
  return (
    <figure className={"rate " + (last >= first ? "up" : "")}>
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Valor cuota del último año">
        <polyline points={serie.map((p, i) => `${x(i)},${y(p.valor)}`).join(" ")} fill="none" stroke="currentColor" strokeWidth="2" />
      </svg>
      <figcaption>
        <span>
          {day(serie[0].fecha)}: {first.toFixed(4)}
        </span>
        <span>
          {day(serie[serie.length - 1].fecha)}: {last.toFixed(4)}
        </span>
      </figcaption>
    </figure>
  );
}

function OrderForm({ fund, holding, profile, done }: {
  fund: Fund;
  holding?: Holdings["posiciones"][number];
  profile: string | null;
  done: () => void;
}) {
  // Borrador del asistente (§9.4): ?fondo=&tipo=&monto=. Solo precarga; la persona confirma.
  const pedido = new URLSearchParams(location.search);
  const propio = pedido.get("fondo") === fund.codigo;
  const [type, setType] = useState<"suscripcion" | "rescate">(
    propio && pedido.get("tipo") === "rescate" && holding ? "rescate" : "suscripcion",
  ),
    [amount, setAmount] = useState(propio ? pedido.get("monto") || "" : ""),
    [all, setAll] = useState(false),
    [sim, setSim] = useState<Simulation>(),
    [risk, setRisk] = useState(false),
    [error, setError] = useState(""),
    [ok, setOk] = useState(""),
    [busy, setBusy] = useState(false);
  const orderKey = useRef(crypto.randomUUID());
  const value = Number(amount);
  const body = () =>
    type === "rescate" && all
      ? { fondo: fund.codigo, tipo: type, total: true }
      : { fondo: fund.codigo, tipo: type, monto: value };
  const ready = type === "rescate" && all ? true : value > 0;
  useEffect(() => {
    setSim(undefined);
    setError("");
    if (!ready) return;
    let live = true;
    const h = setTimeout(() => {
      api<Simulation>("/inversiones/simular", body())
        .then((r) => live && setSim(r))
        .catch((e) => live && setError(message(e)));
    }, 300);
    return () => {
      live = false;
      clearTimeout(h);
    };
  }, [type, amount, all]);
  async function send() {
    setBusy(true);
    setError("");
    try {
      const r = await api<Order>("/inversiones/ordenes", {
        ...body(),
        acepta_riesgo: risk,
        clave_idempotencia: orderKey.current,
      });
      setOk(
        (r.tipo === "suscripcion" ? "Suscripción pedida" : "Rescate pedido") +
          `: el precio se fija al cierre del ${day(r.fecha_concertacion)} y se liquida el ${day(r.fecha_liquidacion)}.`,
      );
      orderKey.current = crypto.randomUUID();
      setAmount("");
      setTimeout(done, 1500);
    } catch (e) {
      if (e instanceof ApiError && e.code === "perfil_no_compatible") setRisk(false);
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const outside = type === "suscripcion" && fund.compatible_con_perfil === false;
  return (
    <div className="orderForm">
      <div className="toggle" role="tablist">
        <button className={type === "suscripcion" ? "active" : ""} onClick={() => setType("suscripcion")}>
          Invertir
        </button>
        <button
          className={type === "rescate" ? "active" : ""}
          disabled={!holding}
          onClick={() => setType("rescate")}
        >
          Rescatar
        </button>
      </div>
      <label>
        {type === "suscripcion" ? `Monto en USD (mínimo ${money(fund.minimo, "USD")})` : "Monto a rescatar en USD"}
        <span className="amount">
          <input
            inputMode="decimal"
            disabled={type === "rescate" && all}
            value={amount}
            onChange={(e) => setAmount(e.target.value.replace(",", "."))}
          />
          <b>USD</b>
        </span>
      </label>
      {type === "rescate" && holding && (
        <label className="consent">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
          <span>Rescatar todo ({money(holding.valorizacion, "USD")} hoy)</span>
        </label>
      )}
      {sim && (
        <div className="partial">
          <Line name="Se concierta el" value={day(sim.fecha_concertacion)} />
          <Line name="Se liquida el" value={day(sim.fecha_liquidacion)} />
          {sim.cuotapartes_estimadas !== null && (
            <Line name="Cuotapartes estimadas" value={units(sim.cuotapartes_estimadas)} />
          )}
          {type === "rescate" && sim.monto_estimado !== null && (
            <Line name="Valor estimado" value={money(sim.monto_estimado, "USD")} />
          )}
          <Line name="Comisión" value={money(sim.comision, "USD")} />
          <small>{sim.aviso}</small>
        </div>
      )}
      {outside && (
        <label className="consent warn">
          <input type="checkbox" checked={risk} onChange={(e) => setRisk(e.target.checked)} />
          <span>
            Este fondo es para un perfil {profiles[fund.perfil_minimo]} y el tuyo es {profile || "sin definir"}. Entiendo
            que su valor puede bajar mucho y quiero invertir igual.
          </span>
        </label>
      )}
      <Notice text={error} />
      {ok && <p className="savings">{ok}</p>}
      <button className="primary" disabled={!ready || busy || (outside && !risk)} onClick={send}>
        {busy ? "Enviando…" : type === "suscripcion" ? "Confirmar inversión" : "Confirmar rescate"}
      </button>
    </div>
  );
}

export function Invest() {
  const [funds, setFunds] = useState<Fund[]>([]),
    [profile, setProfile] = useState<string | null>(null),
    [mine, setMine] = useState<Holdings>(),
    [open, setOpen] = useState<string | null>(new URLSearchParams(location.search).get("fondo")),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    let live = true;
    Promise.all([api<{ perfil_inversor: string | null; fondos: Fund[] }>("/fondos"), api<Holdings>("/me/inversiones")])
      .then(([f, m]) => {
        if (!live) return;
        setFunds(f.fondos);
        const pedido = new URLSearchParams(location.search).get("fondo");
        if (pedido) setTimeout(() => document.getElementById("fondo-" + pedido)?.scrollIntoView({ block: "start" }), 50);
        setProfile(f.perfil_inversor);
        setMine(m);
        setError("");
      })
      .catch((e) => live && setError(message(e)));
    return () => {
      live = false;
    };
  }, [retry]);
  const reload = () => setRetry((r) => r + 1);
  const name = (code: string) => funds.find((f) => f.codigo === code)?.nombre || code;
  const titulo = (
    <>
      <button className="back" onClick={() => go("/")}>
        ‹ Volver
      </button>
      <div className="heading">
        <div className="kicker">Inversiones</div>
        <h1>Haz crecer tus dólares.</h1>
      </div>
    </>
  );
  if (!funds.length && !error)
    return (
      <>
        {titulo}
        <MoneySkeleton />
      </>
    );
  return (
    <>
      {titulo}
      <Notice text={error} />
      {error && <button onClick={reload}>Reintentar</button>}
      {mine && (
        <div className="cards">
          <section className="panel">
            <h2>Mis inversiones</h2>
            <p className="big">{money(mine.total_usd, "USD")}</p>
            {mine.por_liquidar_usd > 0 && <small>+ {money(mine.por_liquidar_usd, "USD")} por liquidar de rescates</small>}
            {mine.posiciones.map((p) => (
              <Line
                key={p.fondo}
                name={`${p.nombre} · costo ${money(p.costo, "USD")}`}
                value={`${money(p.valorizacion, "USD")} (${p.ganancia >= 0 ? "+" : ""}${money(p.ganancia, "USD")})`}
              />
            ))}
            {!mine.posiciones.length && !mine.ordenes_pendientes.length && (
              <Empty
                icon="tendencia"
                title="Tu primera inversión"
                text="Elige un fondo abajo: puedes empezar desde 1 USD y ver cada costo antes de confirmar."
              />
            )}
            <small>{mine.aviso}</small>
          </section>
          {mine.ordenes_pendientes.length > 0 && (
            <section className="panel">
              <h2>Órdenes en curso</h2>
              {mine.ordenes_pendientes.map((o) => (
                <Line
                  key={o.orden_id}
                  name={`${o.tipo === "suscripcion" ? "Inversión" : "Rescate"} · ${name(o.fondo)} · ${orderStates[o.estado] || o.estado}`}
                  value={
                    o.monto !== null
                      ? money(o.monto - (o.tipo === "rescate" ? o.comision : 0), "USD") + " · " + day(o.fecha_liquidacion)
                      : units(o.cuotapartes || 0) + " cuotapartes"
                  }
                />
              ))}
            </section>
          )}
        </div>
      )}
      {profile && (
        <p className="info">
          Tu perfil de inversor es <b>{profile}</b>. Te mostramos qué fondos encajan con él.
        </p>
      )}
      <div className="funds">
        {funds.map((f) => {
          const holding = mine?.posiciones.find((p) => p.fondo === f.codigo);
          return (
            <section id={"fondo-" + f.codigo} className={"panel fund" + (open === f.codigo ? " open" : "")} key={f.codigo}>
              <div className="sectionTitle">
                <h2>{f.nombre}</h2>
                <Risk level={f.riesgo} />
              </div>
              <p>{f.descripcion}</p>
              {f.compatible_con_perfil === false && (
                <p className="banner alert">
                  <Icon name="alerta" size={18} />
                  <span>Más riesgoso que tu perfil: es para un perfil {f.perfil_minimo}.</span>
                </p>
              )}
              {f.compatible_con_perfil && <span className="pill vigente">Encaja con tu perfil</span>}
              <div className="stats">
                <div>
                  <span>Último mes</span>
                  <strong className={(f.rendimiento_30d ?? 0) >= 0 ? "up" : ""}>
                    {f.rendimiento_30d === null ? "—" : pct(f.rendimiento_30d)}
                  </strong>
                </div>
                <div>
                  <span>Último año</span>
                  <strong className={(f.rendimiento_1a ?? 0) >= 0 ? "up" : ""}>
                    {f.rendimiento_1a === null ? "—" : pct(f.rendimiento_1a)}
                  </strong>
                </div>
              </div>
              <small>Rendimiento pasado: no garantiza el futuro. Ya descuenta los honorarios.</small>
              <button className="link" onClick={() => setOpen(open === f.codigo ? null : f.codigo)}>
                {open === f.codigo ? "Cerrar" : holding ? "Ver, invertir o rescatar" : "Ver e invertir"}
              </button>
              {open === f.codigo && (
                <>
                  <Chart code={f.codigo} />
                  <Line name="Valor cuota" value={f.valor_cuota === null ? "—" : `${f.valor_cuota} (${day(f.fecha!)})`} />
                  <Line name="Honorarios anuales" value={pct(f.honorarios_anual)} />
                  <Line
                    name="Comisión de rescate"
                    value={f.comision_rescate ? `${pct(f.comision_rescate)} antes de ${f.dias_rescate_penalizado} días` : "Sin comisión"}
                  />
                  <Line name="Recibes la plata" value={settle(f.dias_liquidacion)} />
                  <Line name="Horario de corte" value={`${f.hora_corte} (Buenos Aires), días hábiles`} />
                  {holding && (
                    <Line
                      name={`Tienes ${units(holding.cuotapartes)} cuotapartes`}
                      value={`${money(holding.valorizacion, "USD")} · ${holding.ganancia_pct === null ? "" : pct(holding.ganancia_pct)}`}
                    />
                  )}
                  <OrderForm fund={f} holding={holding} profile={profile} done={reload} />
                </>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
