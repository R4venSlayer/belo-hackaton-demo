import { useEffect, useState } from "react";
import { api, date, go, message, money } from "./api";
import { month as monthLabel, percent, rate } from "./formato";
import { Notice } from "./App";
import { Empty } from "./Empty";
import { MoneySkeleton } from "./Skeleton";
import { Line } from "./Transfer";
import type { Loan } from "./Credit";
import type { Holdings } from "./Invest";

// §5: gestión del dinero. Solo lectura; todas las cifras vienen calculadas del backend.
type Balance = {
  total_usd: number;
  tasa_usada: Record<string, number>;
  cuentas: { moneda: string; tipo: string; saldo: number; saldo_usd: number }[];
};
type Summary = {
  mes: string;
  recibido: number;
  n_recibidos: number;
  enviado: number;
  n_envios: number;
  gastado: number;
  n_gastos: number;
  comisiones: number;
};
type Categories = { mes: string; total: number; categorias: { categoria: string; total: number }[] };
type ByRecipient = {
  anio: number;
  destinatarios: { destinatario_id: string; nombre: string; total_usd: number; n_envios: number; comisiones_usd: number }[];
};
type Yield = {
  guardado_usd: number;
  desde: string;
  pesos_usados: number;
  moneda_local: string;
  valor_hoy_local: number;
  diferencia_local: number;
  diferencia_pct: number;
  supuesto: string;
  serie_tasa: { mes: string; tasa: number }[];
};
type Alerts = { alertas: { tipo: string; mes: string; comercio: string; monto: number; veces: number }[] };
type Movement = {
  id: string;
  fecha: string;
  tipo: string;
  categoria: string;
  descripcion: string;
  monto: number;
  moneda: string;
  alerta: string | null;
};

const categories: Record<string, string> = {
  envios: "Envíos",
  arriendo: "Arriendo",
  servicios: "Servicios",
  compras: "Compras",
  suscripciones: "Suscripciones",
  ingresos: "Ingresos",
  conversion: "Conversión",
  conversiones: "Conversiones",
  credito: "Crédito",
  inversiones: "Inversiones",
};
const label = (c: string) => categories[c] || c.charAt(0).toUpperCase() + c.slice(1);
const thisMonth = () => new Date().toISOString().slice(0, 7);

function Rate({ serie, currency }: { serie: Yield["serie_tasa"]; currency: string }) {
  if (serie.length < 2) return null;
  const w = 300,
    h = 80,
    values = serie.map((x) => x.tasa),
    lo = Math.min(...values),
    hi = Math.max(...values),
    x = (i: number) => (i / (serie.length - 1)) * w,
    y = (v: number) => h - 6 - ((v - lo) / (hi - lo || 1)) * (h - 12);
  const points = serie.map((p, i) => `${x(i)},${y(p.tasa)}`).join(" ");
  return (
    <figure className="rate">
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Tasa USD/${currency} por mes`}>
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2.5" />
        <circle cx={x(serie.length - 1)} cy={y(values[values.length - 1])} r="4" fill="currentColor" />
      </svg>
      <figcaption>
        <span>
          {monthLabel(serie[0].mes, "short")}: {rate(serie[0].tasa)} {currency}
        </span>
        <span>
          {monthLabel(serie[serie.length - 1].mes, "short")}: {rate(values[values.length - 1])} {currency}
        </span>
      </figcaption>
    </figure>
  );
}

export function Money() {
  const [month, setMonth] = useState(thisMonth()),
    [balance, setBalance] = useState<Balance>(),
    [summary, setSummary] = useState<Summary>(),
    [spend, setSpend] = useState<Categories>(),
    [people, setPeople] = useState<ByRecipient>(),
    [gain, setGain] = useState<Yield>(),
    [alerts, setAlerts] = useState<Alerts["alertas"]>([]),
    [moves, setMoves] = useState<Movement[]>([]),
    [cursor, setCursor] = useState<string | null>(null),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0),
    [loans, setLoans] = useState<Loan[]>([]),
    [invest, setInvest] = useState<Holdings>();
  useEffect(() => {
    // Deuda e inversiones (§13, §14): no son cuentas; se muestran aparte del saldo y si fallan no se muestran.
    Promise.all([
      api<{ creditos: Loan[] }>("/creditos").catch(() => undefined),
      api<Holdings>("/me/inversiones").catch(() => undefined),
    ]).then(([c, i]) => {
      setLoans(c ? c.creditos.filter((l) => l.estado === "vigente" || l.estado === "en_mora") : []);
      setInvest(i);
    });
  }, [retry]);
  useEffect(() => {
    let live = true;
    setError("");
    Promise.all([
      api<Balance>("/me/saldo"),
      api<Summary>("/me/resumen?mes=" + month),
      api<Categories>("/me/gasto-por-categoria?mes=" + month),
      api<ByRecipient>("/me/por-destinatario?anio=" + month.slice(0, 4)),
      api<Yield>("/me/rendimiento"),
      api<Alerts>("/me/alertas"),
      api<{ movimientos: Movement[]; siguiente_cursor: string | null }>(
        "/me/movimientos?limite=10&desde=" + month + "-01",
      ),
    ])
      .then(([b, s, c, p, g, a, m]) => {
        if (!live) return;
        setBalance(b);
        setSummary(s);
        setSpend(c);
        setPeople(p);
        setGain(g);
        setAlerts(a.alertas);
        setMoves(m.movimientos);
        setCursor(m.siguiente_cursor);
      })
      .catch((e) => live && setError(message(e)));
    return () => {
      live = false;
    };
  }, [month, retry]);
  async function more() {
    if (!cursor) return;
    try {
      const m = await api<{ movimientos: Movement[]; siguiente_cursor: string | null }>(
        "/me/movimientos?limite=10&cursor=" + encodeURIComponent(cursor),
      );
      setMoves((old) => [...old, ...m.movimientos.filter((x) => !old.some((y) => y.id === x.id))]);
      setCursor(m.siguiente_cursor);
    } catch (e) {
      setError(message(e));
    }
  }
  const top = Math.max(...(spend?.categorias.map((c) => c.total) || [1]));
  // Esqueleto con la forma final mientras llega la primera carga.
  if (!balance && !error) {
    return (
      <>
        <div className="heading">
          <div className="kicker">Gestión del dinero</div>
          <h1>Tu dinero, en claro.</h1>
        </div>
        <MoneySkeleton />
      </>
    );
  }
  return (
    <>
      <div className="heading">
        <div className="kicker">Gestión del dinero</div>
        <h1>Tu dinero, en claro.</h1>
      </div>
      <Notice text={error} />
      {error && <button onClick={() => setRetry(retry + 1)}>Reintentar</button>}
      <div className="cards">
        <section className="panel">
          <h2>Saldo</h2>
          <p className="big">{balance ? money(balance.total_usd, "USD") : "—"}</p>
          {balance?.cuentas.map((c) => (
            <Line
              key={c.moneda + c.tipo}
              name={c.moneda + (c.tipo === "principal" ? "" : " · " + c.tipo)}
              value={
                money(c.saldo, c.moneda) +
                (c.moneda === "USD" ? "" : " ≈ " + money(c.saldo_usd, "USD"))
              }
            />
          ))}
          <button className="link" onClick={() => go("/cambiar")}>
            Cambiar entre mis cuentas
          </button>
          {balance &&
            Object.entries(balance.tasa_usada).map(([m, t]) => (
              <small key={m}>
                Tasa usada: 1 USD = {rate(t)} {m}
              </small>
            ))}
        </section>
        {(loans.length > 0 || (invest && (invest.total_usd > 0 || invest.por_liquidar_usd > 0))) && (
          <section className="panel">
            <h2>Deuda e inversiones</h2>
            {loans.map((l) => (
              <Line
                key={l.id}
                name={"Deuda · crédito " + l.producto + (l.estado === "en_mora" ? " (en mora)" : "")}
                value={"−" + money(l.saldo_capital, l.moneda)}
              />
            ))}
            {invest && invest.total_usd > 0 && <Line name="Inversiones (valorización)" value={money(invest.total_usd, "USD")} />}
            {invest && invest.por_liquidar_usd > 0 && (
              <Line name="Rescates por liquidar" value={money(invest.por_liquidar_usd, "USD")} />
            )}
            <small>La deuda y las inversiones no están en tu saldo disponible.</small>
            <div className="send-actions">
              {loans.length > 0 && (
                <button className="link" onClick={() => go("/credito")}>
                  Ver crédito
                </button>
              )}
              {invest && invest.total_usd > 0 && (
                <button className="link" onClick={() => go("/inversiones")}>
                  Ver inversiones
                </button>
              )}
            </div>
          </section>
        )}
        {alerts.length > 0 && (
          <section className="panel alert-card">
            <h2>Alertas</h2>
            {alerts.map((a) => (
              <p key={a.comercio + a.mes} className="notice">
                {a.tipo === "cobro_duplicado"
                  ? `${a.comercio} te cobró ${a.veces} veces ${money(a.monto, "USD")} en ${monthLabel(a.mes)}. Revisa si es un cobro duplicado.`
                  : a.comercio}
              </p>
            ))}
          </section>
        )}
      </div>
      <div className="sectionTitle month">
        <h2>Resumen del mes</h2>
        <input
          type="month"
          aria-label="Mes"
          value={month}
          max={thisMonth()}
          onChange={(e) => e.target.value && setMonth(e.target.value)}
        />
      </div>
      {summary && (
        <div className="stats">
          <div>
            <span>Recibido</span>
            <strong>{money(summary.recibido, "USD")}</strong>
            <small>{summary.n_recibidos} ingresos</small>
          </div>
          <div>
            <span>Enviado</span>
            <strong>{money(summary.enviado, "USD")}</strong>
            <small>{summary.n_envios} envíos · {money(summary.comisiones, "USD")} en comisiones</small>
          </div>
          <div>
            <span>Gastado</span>
            <strong>{money(summary.gastado, "USD")}</strong>
            <small>{summary.n_gastos} gastos</small>
          </div>
        </div>
      )}
      <div className="cards">
        <section className="panel">
          <h2>En qué se fue</h2>
          {spend && !spend.categorias.length && (
            <Empty
              icon="actividad"
              title="Todavía no hay datos"
              text="Necesitas al menos un envío o un gasto este mes."
              action={() => go("/actividad")}
              actionLabel="Ver movimientos"
            />
          )}
          {spend?.categorias.map((c) => (
            <div className="barRow" key={c.categoria}>
              <span>{label(c.categoria)}</span>
              <i style={{ width: (c.total / top) * 100 + "%" }} />
              <b>{money(c.total, "USD")}</b>
            </div>
          ))}
          {spend && spend.categorias.length > 0 && <Line name="Total" value={money(spend.total, "USD")} />}
        </section>
        <section className="panel">
          <h2>A quién enviaste en {people?.anio ?? month.slice(0, 4)}</h2>
          {people && !people.destinatarios.length && (
            <Empty
              icon="enviar"
              title="Todavía no hay envíos este año"
              text="Cuando envíes a alguien, lo ves acá."
              action={() => go("/enviar")}
              actionLabel="Enviar dinero"
            />
          )}
          {people?.destinatarios.map((d) => (
            <Line
              key={d.destinatario_id}
              name={`${d.nombre} · ${d.n_envios} envío${d.n_envios === 1 ? "" : "s"}`}
              value={money(d.total_usd, "USD") + " + " + money(d.comisiones_usd, "USD") + " comisión"}
            />
          ))}
        </section>
      </div>
      {gain && gain.guardado_usd > 0 && (
        <section className="panel">
          <h2>Ahorrar en dólares</h2>
          <p>
            Desde {date(gain.desde + "T12:00:00Z")} guardaste {money(gain.guardado_usd, "USD")} usando{" "}
            {money(gain.pesos_usados, gain.moneda_local)}. Hoy valen{" "}
            {money(gain.valor_hoy_local, gain.moneda_local)}:{" "}
            <strong className={gain.diferencia_pct >= 0 ? "up" : "down"}>
              {gain.diferencia_pct >= 0 ? "+" : ""}
              {percent(gain.diferencia_pct)} ({money(gain.diferencia_local, gain.moneda_local)})
            </strong>
            .
          </p>
          <Rate serie={gain.serie_tasa} currency={gain.moneda_local} />
          <small>Supuesto: {gain.supuesto}.</small>
        </section>
      )}
      <section className="history">
        <div className="sectionTitle">
          <h2>Movimientos desde {monthLabel(month)}</h2>
        </div>
        {moves.map((m) => (
          <div className="row static" key={m.id}>
            <span className="avatar">{label(m.categoria).slice(0, 1)}</span>
            <span className="recipient">
              <strong>{m.descripcion}</strong>
              <small>
                {date(m.fecha)} · {label(m.categoria)}
                {m.alerta === "cobro_duplicado" && " · posible cobro duplicado"}
              </small>
            </span>
            <span className={"value " + (m.monto >= 0 ? "up" : "")}>
              <strong>
                {m.monto > 0 ? "+" : ""}
                {money(m.monto, m.moneda)}
              </strong>
            </span>
          </div>
        ))}
        {!moves.length && !error && (
          <Empty
            icon="actividad"
            title="Nada en este período"
            text="Prueba con otro mes o mira todo lo que se movió."
            action={() => go("/actividad")}
            actionLabel="Ver todo"
          />
        )}
        {cursor && <button onClick={more}>Ver más movimientos</button>}
      </section>
    </>
  );
}
