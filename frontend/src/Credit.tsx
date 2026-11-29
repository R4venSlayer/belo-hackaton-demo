import { useEffect, useRef, useState } from "react";
import { api, ApiError, date, go, message, money } from "./api";
import { Notice } from "./App";
import { Empty } from "./Empty";
import { getLocale } from "./formato";
import { Icon } from "./iconos";
import { MoneySkeleton } from "./Skeleton";
import { Line } from "./Transfer";

// §13: crédito. Todas las cifras (cuota, tasas, CFT, límite) vienen del backend; aquí solo se muestran.
// Cada operación la confirma la persona; el asistente nunca solicita, acepta ni paga.
type Factor = { factor: string; puntos: number; explicacion: string };
export type Profile = {
  categoria: string;
  puntaje: number;
  moneda: string;
  limite: number;
  producto: string | null;
  factores: Factor[];
  como_mejorar: string[];
  motivo: { codigo: string; mensaje: string } | null;
  cuota_maxima: number;
  tarifa: null | {
    tna: number;
    comision_otorgamiento: number;
    seguro_mensual: number;
    monto_min: number;
    plazo_min_meses: number;
    plazo_max_meses: number;
    garantia: number | null;
  };
  garantia_disponible: number | null;
};
type Row = { numero: number; vencimiento: string; capital: number; interes: number; iva: number; seguro: number; total: number };
type Terms = {
  producto: string;
  moneda: string;
  monto: number;
  plazo_meses: number;
  tna: number;
  tea: number;
  cft: number;
  cuota: number;
  total_a_pagar: number;
  otorgamiento: number;
  impuestos: number;
  monto_neto: number;
  cronograma: Row[];
};
type Offer = Terms & { id: string; estado: string; vence_en: string };
type Installment = Row & { punitorio: number; pagado: number; estado: string; dias_atraso: number; pagada_en: string | null };
export type Loan = {
  id: string;
  producto: string;
  moneda: string;
  monto: number;
  plazo_meses: number;
  tna: number;
  tea: number;
  cft: number;
  cuota: number;
  saldo_capital: number;
  estado: string;
  debito_automatico: boolean;
  otorgado_en: string;
  cancelado_en: string | null;
  monto_garantia: number | null;
  arrepentimiento_hasta: string | null;
  deuda_vencida: number;
  punitorio_a_hoy: number;
  dias_atraso: number;
  tramo_mora: string | null;
  total_para_cancelar: number;
  proxima_cuota: Installment | null;
  cuotas: Installment[];
};
type Payment = { operacion_id: string; monto: number; imputacion: Record<string, number | number[] | string>; estado: string };

// Tasas como fracción (0.3714 → "37,14 %"), con el formato del país de la persona.
export const pct = (x: number) =>
  new Intl.NumberFormat(getLocale(), { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(x);
const products: Record<string, string> = { personal: "Crédito personal", constructor: "Crédito constructor" };
const loanStates: Record<string, string> = {
  vigente: "Al día",
  en_mora: "En mora",
  cancelado: "Cancelado",
  arrepentido: "Arrepentido",
};
const installmentStates: Record<string, string> = { pendiente: "Pendiente", pagada: "Pagada", vencida: "Vencida" };
const key = () => crypto.randomUUID();

function Schedule({ rows, currency }: { rows: (Row | Installment)[]; currency: string }) {
  return (
    <details className="schedule">
      <summary>Ver cronograma ({rows.length} cuotas)</summary>
      <div className="tableWrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Vence</th>
              <th>Capital</th>
              <th>Interés</th>
              <th>IVA</th>
              <th>Seguro</th>
              <th>Total</th>
              {"estado" in rows[0] && <th>Estado</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.numero} className={"estado" in r ? r.estado : ""}>
                <td>{r.numero}</td>
                <td>{date(r.vencimiento + "T12:00:00Z")}</td>
                <td>{money(r.capital, "")}</td>
                <td>{money(r.interes, "")}</td>
                <td>{money(r.iva, "")}</td>
                <td>{money(r.seguro, "")}</td>
                <td>
                  <b>{money(r.total, currency)}</b>
                </td>
                {"estado" in r && <td>{installmentStates[r.estado] || r.estado}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function TermsView({ t }: { t: Terms }) {
  return (
    <>
      <div className="stats terms">
        <div>
          <span>Cuota mensual</span>
          <strong>{money(t.cuota, t.moneda)}</strong>
          <small>la primera; incluye seguro e impuestos</small>
        </div>
        <div>
          <span>Costo financiero total (CFT)</span>
          <strong>{pct(t.cft)}</strong>
          <small>
            TNA {pct(t.tna)} · TEA {pct(t.tea)}
          </small>
        </div>
        <div>
          <span>Total a pagar</span>
          <strong>{money(t.total_a_pagar, t.moneda)}</strong>
          <small>en {t.plazo_meses} cuotas</small>
        </div>
      </div>
      <Line name="Monto pedido" value={money(t.monto, t.moneda)} />
      <Line name="Comisión de otorgamiento" value={"− " + money(t.otorgamiento, t.moneda)} />
      <Line name="Impuestos al desembolso" value={"− " + money(t.impuestos, t.moneda)} />
      <Line name="Recibes en tu cuenta" value={money(t.monto_neto, t.moneda)} />
      <Schedule rows={t.cronograma} currency={t.moneda} />
    </>
  );
}

function Simulator({ profile, done }: { profile: Profile; done: () => void }) {
  const t = profile.tarifa!;
  const step = profile.limite >= 100000 ? 10000 : profile.limite >= 1000 ? 50 : 1;
  // El asistente puede abrir la pantalla con ?monto=&plazo= (§9.4): se acota a la tarifa y al límite.
  const pedido = new URLSearchParams(location.search);
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const [amount, setAmount] = useState(
    clamp(Number(pedido.get("monto")) || profile.limite / 2, t.monto_min, profile.limite),
  );
  const [term, setTerm] = useState(clamp(Number(pedido.get("plazo")) || 6, t.plazo_min_meses, t.plazo_max_meses));
  const [sim, setSim] = useState<Terms>(),
    [error, setError] = useState(""),
    [offer, setOffer] = useState<Offer>(),
    [agree, setAgree] = useState(false),
    [busy, setBusy] = useState(false),
    [ok, setOk] = useState("");
  const offerKey = useRef(key()),
    acceptKey = useRef(key());
  useEffect(() => {
    let live = true;
    setError("");
    const h = setTimeout(() => {
      api<Terms>("/credito/simular", { monto: amount, plazo_meses: term })
        .then((r) => live && setSim(r))
        .catch((e) => {
          if (!live) return;
          setSim(undefined);
          setError(message(e));
        });
    }, 300);
    return () => {
      live = false;
      clearTimeout(h);
    };
  }, [amount, term]);
  async function request() {
    setBusy(true);
    setError("");
    try {
      setOffer(
        await api<Offer>("/credito/ofertas", { monto: amount, plazo_meses: term, clave_idempotencia: offerKey.current }),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function accept() {
    if (!offer) return;
    setBusy(true);
    setError("");
    try {
      const r = await api<{ monto_neto: number; monto_garantia: number | null }>(
        `/credito/ofertas/${offer.id}/aceptar`,
        { acepta_terminos: agree, clave_idempotencia: acceptKey.current },
      );
      setOk(
        `Listo: acreditamos ${money(r.monto_neto, offer.moneda)} en tu cuenta.` +
          (r.monto_garantia ? ` Tu garantía de ${money(r.monto_garantia, "USD")} quedó en tu cuenta de ahorro.` : ""),
      );
      setTimeout(done, 1200);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  if (offer)
    return (
      <section className="panel">
        <h2>Tu oferta firme</h2>
        <p>
          {products[offer.producto]} · válida hasta el {new Date(offer.vence_en).toLocaleString("es-CO")}. Revisa los
          términos antes de aceptar.
        </p>
        <TermsView t={offer} />
        <label className="consent">
          <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
          <span>
            Leí el cronograma, el CFT de {pct(offer.cft)} y el total a pagar de{" "}
            {money(offer.total_a_pagar, offer.moneda)}. Sé que puedo arrepentirme dentro del plazo legal y cancelar antes
            sin penalidad.
          </span>
        </label>
        <Notice text={error} />
        {ok ? (
          <p className="savings">{ok}</p>
        ) : (
          <div className="send-actions">
            <button className="primary" disabled={!agree || busy} onClick={accept}>
              {busy ? "Acreditando…" : "Aceptar y recibir " + money(offer.monto_neto, offer.moneda)}
            </button>
            <button onClick={() => setOffer(undefined)} disabled={busy}>
              Volver al simulador
            </button>
          </div>
        )}
      </section>
    );
  return (
    <section className="panel">
      <h2>Simula tu crédito</h2>
      <label>
        Monto: <b>{money(amount, profile.moneda)}</b>
        <input
          type="range"
          min={t.monto_min}
          max={profile.limite}
          step={step}
          value={amount}
          onChange={(e) => setAmount(Number(e.target.value))}
        />
      </label>
      <small>
        Entre {money(t.monto_min, profile.moneda)} y {money(profile.limite, profile.moneda)}
      </small>
      <label>
        Plazo
        <select value={term} onChange={(e) => setTerm(Number(e.target.value))}>
          {Array.from({ length: t.plazo_max_meses - t.plazo_min_meses + 1 }, (_, i) => t.plazo_min_meses + i).map((m) => (
            <option key={m} value={m}>
              {m} meses
            </option>
          ))}
        </select>
      </label>
      <Notice text={error} />
      {sim && <TermsView t={sim} />}
      <button className="primary" disabled={!sim || busy} onClick={request}>
        {busy ? "Preparando…" : "Pedir esta oferta"}
      </button>
      <small>Pedir la oferta no te compromete: la aceptas en el paso siguiente.</small>
    </section>
  );
}

function LoanCard({ loan, reload }: { loan: Loan; reload: () => void }) {
  const [confirm, setConfirm] = useState<null | { tipo: string; monto?: number; texto: string }>(null),
    [advance, setAdvance] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [ok, setOk] = useState("");
  const payKey = useRef(key());
  const active = loan.estado === "vigente" || loan.estado === "en_mora";
  const next = loan.proxima_cuota;
  const canRegret =
    active &&
    !!loan.arrepentimiento_hasta &&
    Date.now() < Date.parse(loan.arrepentimiento_hasta) &&
    !loan.cuotas.some((c) => c.estado === "pagada");
  function ask(tipo: string, texto: string, monto?: number) {
    payKey.current = key();
    setError("");
    setOk("");
    setConfirm({ tipo, texto, monto });
  }
  async function run() {
    if (!confirm) return;
    setBusy(true);
    setError("");
    try {
      const r =
        confirm.tipo === "arrepentimiento"
          ? await api<Payment>(`/creditos/${loan.id}/arrepentimiento`, { clave_idempotencia: payKey.current })
          : await api<Payment>(`/creditos/${loan.id}/pagar`, {
              tipo: confirm.tipo,
              monto: confirm.monto,
              clave_idempotencia: payKey.current,
            });
      const i = r.imputacion;
      setOk(
        `Pagaste ${money(r.monto, loan.moneda)}: ` +
          ["punitorio", "interes", "iva", "seguro", "capital"]
            .filter((k) => Number(i[k]) > 0)
            .map((k) => `${k === "interes" ? "interés" : k === "iva" ? "IVA" : k} ${money(Number(i[k]), loan.moneda)}`)
            .join(" · "),
      );
      setConfirm(null);
      setTimeout(reload, 1500);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function toggle() {
    try {
      await api(`/creditos/${loan.id}`, { debito_automatico: !loan.debito_automatico }, "PATCH");
      reload();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <section className={"panel loan " + loan.estado}>
      <div className="sectionTitle">
        <h2>
          {products[loan.producto]} · {money(loan.monto, loan.moneda)}
        </h2>
        <span className={"pill " + loan.estado}>{loanStates[loan.estado] || loan.estado}</span>
      </div>
      {loan.estado === "en_mora" && (
        <p className="banner alert">
          <Icon name="reloj" size={18} />
          Tienes {money(loan.deuda_vencida, loan.moneda)} vencidos hace {loan.dias_atraso} días (incluye{" "}
          {money(loan.punitorio_a_hoy, loan.moneda)} de interés punitorio). Mientras tanto no puedes pedir otro crédito.
        </p>
      )}
      <Line name="Saldo de capital" value={money(loan.saldo_capital, loan.moneda)} />
      <Line name="CFT" value={pct(loan.cft) + " · TNA " + pct(loan.tna)} />
      {next && (
        <Line
          name={`Cuota ${next.numero} de ${loan.plazo_meses} · vence ${date(next.vencimiento + "T12:00:00Z")}`}
          value={money(next.total, loan.moneda)}
        />
      )}
      {loan.monto_garantia && <Line name="Garantía en tu cuenta de ahorro" value={money(loan.monto_garantia, "USD")} />}
      {active && (
        <>
          <label className="consent">
            <input type="checkbox" checked={loan.debito_automatico} onChange={toggle} />
            <span>Débito automático en la fecha de vencimiento (lo puedes apagar cuando quieras)</span>
          </label>
          {!confirm && (
            <div className="loanActions">
              {next && (
                <button className="primary" onClick={() => ask("cuota", `Pagar la cuota ${next.numero}: ${money(next.total, loan.moneda)}.`)}>
                  Pagar cuota
                </button>
              )}
              <span className="amount">
                <input
                  inputMode="decimal"
                  placeholder="Adelantar capital"
                  aria-label="Monto a adelantar"
                  value={advance}
                  onChange={(e) => setAdvance(e.target.value.replace(",", "."))}
                />
                <button
                  disabled={!(Number(advance) > 0)}
                  onClick={() =>
                    ask(
                      "adelanto",
                      `Adelantar ${money(Number(advance), loan.moneda)}: primero cubre lo vencido y el resto baja tu capital; las cuotas que quedan se recalculan.`,
                      Number(advance),
                    )
                  }
                >
                  Adelantar
                </button>
              </span>
              <button
                onClick={() =>
                  ask("total", `Cancelar todo hoy: ${money(loan.total_para_cancelar, loan.moneda)}, sin penalidad.`)
                }
              >
                Cancelar el crédito ({money(loan.total_para_cancelar, loan.moneda)})
              </button>
              {canRegret && (
                <button
                  className="link"
                  onClick={() =>
                    ask(
                      "arrepentimiento",
                      `Arrepentirte: devuelves lo que recibiste y el crédito se cierra sin intereses ni comisión de otorgamiento. Puedes hacerlo hasta el ${new Date(loan.arrepentimiento_hasta!).toLocaleDateString("es-CO")}.`,
                    )
                  }
                >
                  Me arrepiento
                </button>
              )}
            </div>
          )}
          {confirm && (
            <div className="partial">
              <p>{confirm.texto}</p>
              <div className="send-actions">
                <button className="primary" disabled={busy} onClick={run}>
                  {busy ? "Procesando…" : "Confirmar"}
                </button>
                <button disabled={busy} onClick={() => setConfirm(null)}>
                  No, volver
                </button>
              </div>
            </div>
          )}
        </>
      )}
      <Notice text={error} />
      {ok && <p className="savings">{ok}</p>}
      <Schedule rows={loan.cuotas} currency={loan.moneda} />
    </section>
  );
}

export function Credit() {
  const [profile, setProfile] = useState<Profile>(),
    [loans, setLoans] = useState<Loan[]>([]),
    [error, setError] = useState(""),
    [missing, setMissing] = useState(false),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    let live = true;
    setError("");
    Promise.all([api<Profile>("/credito/perfil"), api<{ creditos: Loan[] }>("/creditos")])
      .then(([p, c]) => {
        if (!live) return;
        setProfile(p);
        setLoans(c.creditos);
      })
      .catch((e) => {
        if (!live) return;
        if (e instanceof ApiError && e.status === 404) setMissing(true);
        else setError(message(e));
      });
    return () => {
      live = false;
    };
  }, [retry]);
  const reload = () => setRetry((r) => r + 1);
  const active = loans.filter((l) => l.estado === "vigente" || l.estado === "en_mora");
  const closed = loans.filter((l) => !active.includes(l));
  const titulo = (
    <>
      <button className="back" onClick={() => go("/")}>
        ‹ Volver
      </button>
      <div className="heading">
        <div className="kicker">Crédito</div>
        <h1>¿Cuánto te prestamos?</h1>
      </div>
    </>
  );
  if (!profile && !error && !missing)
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
      {missing && (
        <Empty
          icon="billete"
          title="Primero, tu perfil"
          text="Para ofrecerte un crédito, un asesor tiene que verificar tus ingresos. Todavía no tienes un perfil verificado."
        />
      )}
      {profile && (
        <div className="cards">
          <section className="panel">
            <h2>Tu perfil</h2>
            <p className="big">
              {profile.limite > 0 ? money(profile.limite, profile.moneda) : "Sin oferta por ahora"}
            </p>
            <small>
              Categoría {profile.categoria} · puntaje {profile.puntaje} de 1000
              {profile.producto ? " · " + products[profile.producto] : ""}
            </small>
            {profile.motivo && (
              <p className="banner alert">
                <Icon name="alerta" size={18} />
                <span>{profile.motivo.mensaje}</span>
              </p>
            )}
            {profile.producto === "constructor" && profile.tarifa?.garantia && (
              <p className="info">
                Usa tu ahorro como garantía: puedes pedir hasta el {pct(profile.tarifa.garantia)} de tus{" "}
                {money(profile.garantia_disponible || 0, "USD")}. Pagándolo a tiempo construyes historial.
              </p>
            )}
            {profile.limite > 0 && (
              <small>Cuota máxima según tus ingresos: {money(profile.cuota_maxima, profile.moneda)}</small>
            )}
          </section>
          <section className="panel">
            <h2>Por qué</h2>
            {profile.factores.map((f) => (
              <Line key={f.factor} name={f.explicacion} value={(f.puntos > 0 ? "+" : "") + f.puntos} />
            ))}
            {profile.como_mejorar.length > 0 && (
              <>
                <h3>Cómo subir tu límite</h3>
                <ul className="tips">
                  {profile.como_mejorar.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </>
            )}
            <small>No usamos tu nacionalidad, país de origen, género ni edad.</small>
          </section>
        </div>
      )}
      {active.map((l) => (
        <LoanCard key={l.id} loan={l} reload={reload} />
      ))}
      {profile && profile.limite > 0 && profile.tarifa && <Simulator key={retry} profile={profile} done={reload} />}
      {closed.length > 0 && (
        <section className="history">
          <div className="sectionTitle">
            <h2>Créditos cerrados</h2>
          </div>
          {closed.map((l) => (
            <div className="row static" key={l.id}>
              <span className="avatar">
                <Icon name="check" size={18} />
              </span>
              <span className="recipient">
                <strong>
                  {products[l.producto]} · {money(l.monto, l.moneda)}
                </strong>
                <small>
                  {date(l.otorgado_en)} – {l.cancelado_en ? date(l.cancelado_en) : ""}
                </small>
              </span>
              <span className="value">{loanStates[l.estado]}</span>
            </div>
          ))}
        </section>
      )}
    </>
  );
}
