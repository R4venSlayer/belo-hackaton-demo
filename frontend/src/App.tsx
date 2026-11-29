import { Activity } from "./Activity";
import { ClipboardAction, type MessageDraft } from "./ClipboardAction";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  api,
  date,
  go,
  login,
  logout,
  message,
  money,
  renew,
  states,
  User,
} from "./api";
import { Chat } from "./Chat";
import { Contacts } from "./Contacts";
import { Credit, type Loan, type Profile } from "./Credit";
import { Invest, type Holdings } from "./Invest";
import { dateTime, month as mesLabel, percent, rate, setPais, time } from "./formato";
import { Icon, type IconName } from "./iconos";
import { Money } from "./Money";
import { Safety } from "./Safety";
import { Settings } from "./Settings";
import { Sk, SkeletonRows } from "./Skeleton";
import { aplicarTema, temaGuardado, type Tema } from "./tema";
import { useOnline } from "./useOnline";
import { guardarUltimo, leerUltimo } from "./ultimo";
import { Send, Tracking } from "./Transfer";
import "./tokens.css";
import "./style.css";

// Rutas viejas → rutas nuevas sin romper enlaces (03-MAPA-DE-PANTALLAS.md §1.3).
const ALIAS: Record<string, string> = {
  "/historial": "/actividad",
  "/seguridad": "/radar",
  "/ajustes": "/perfil",
  "/dinero": "/analisis",
};
function canon(ruta: string): string {
  const limpia = ruta.length > 1 ? ruta.replace(/\/+$/, "") : ruta;
  return ALIAS[limpia] || limpia;
}

const TABS: { href: string; label: string; icon: IconName }[] = [
  { href: "/", label: "Inicio", icon: "inicio" },
  { href: "/enviar", label: "Enviar", icon: "enviar" },
  { href: "/actividad", label: "Actividad", icon: "actividad" },
  { href: "/radar", label: "Radar", icon: "radar" },
];
function tabActiva(path: string): string {
  if (path === "/") return "/";
  if (path.startsWith("/enviar") || path.startsWith("/envio")) return "/enviar";
  if (path.startsWith("/actividad") || path.startsWith("/analisis")) return "/actividad";
  if (path.startsWith("/radar")) return "/radar";
  if (path.startsWith("/destinatarios")) return "/";
  // Crédito e inversiones son pantallas push desde Inicio (no son tabs nuevas).
  if (path.startsWith("/credito") || path.startsWith("/inversiones")) return "/";
  return "";
}
function TabBar({ path }: { path: string }) {
  const activa = tabActiva(path);
  return (
    <nav className="tabbar" aria-label="Principal">
      {TABS.map((tab) => {
        const on = activa === tab.href;
        return (
          <a
            key={tab.href}
            href={tab.href}
            className={on ? "on" : ""}
            aria-current={on ? "page" : undefined}
            onClick={(e) => {
              e.preventDefault();
              // Re-tocar la tab activa vuelve a su raíz (patrón nativo).
              go(tab.href);
            }}
          >
            <Icon name={tab.icon} size={24} filled={on} />
            <span>{tab.label}</span>
            {on && <i className="hilo" aria-hidden="true" />}
          </a>
        );
      })}
    </nav>
  );
}

function Mark() {
  return (
    <span className="mark" aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}
export function Art() {
  return (
    <div className="art" aria-hidden="true">
      <div className="globe">
        <i />
        <i />
        <i />
        <b />
        <b />
      </div>
      <div className="orbit" />
      <div className="plane">
        <i />
        <b />
      </div>
      <span className="spark a" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor">
          <path d="M12 2c.5 4.5 3.5 7.5 8 8-4.5.5-7.5 3.5-8 8-.5-4.5-3.5-7.5-8-8 4.5-.5 7.5-3.5 8-8Z" />
        </svg>
      </span>
      <span className="spark b" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="1.4">
          <path d="M12 3c.4 4 2.6 6.2 6.6 6.6-4 .4-6.2 2.6-6.6 6.6-.4-4-2.6-6.2-6.6-6.6 4-.4 6.2-2.6 6.6-6.6Z" />
        </svg>
      </span>
    </div>
  );
}
export function Status({ state }: { state: string }) {
  const icon =
    state === "completada"
      ? "check"
      : state === "pendiente" || state === "pausada"
        ? "reloj"
        : "alerta";
  return (
    <span className={"status " + state}>
      <Icon name={icon} size={16} />
      {states[state] || state}
    </span>
  );
}
export function Notice({ text }: { text: string }) {
  return text ? (
    <p role="alert" className="notice">
      {text}
    </p>
  ) : null;
}
function Entry({ done }: { done: () => Promise<void> }) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [visible, setVisible] = useState(false);
  // Solo se define cuando la demo se compila para el jurado (infra/desplegar.sh).
  const demo = import.meta.env.VITE_DEMO_PASSWORD as string | undefined;
  async function entrar(email: string, clave: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await login(email, clave);
      await done();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    await entrar(String(data.get("email")), String(data.get("password")));
  }
  return (
    <section className="entry">
      <div className="entryHero">
        <div className="kicker light">Billetera internacional</div>
        <h1>
          Tu dinero,
          <br />
          <em>más cerca.</em>
        </h1>
        <p>Envía dinero y consulta cuándo llega a su destino.</p>
        <Art />
        <div className="ticket">
          <span>
            Origen <b>USD</b>
          </span>
          <i>
            ········· <Icon name="enviar" size={14} /> ·········
          </i>
          <span>
            Destino <b>COP</b>
          </span>
        </div>
      </div>
      <form className="entryForm" onSubmit={submit}>
        <div className="kicker">Acceso a la demo</div>
        <h2>Hola de nuevo.</h2>
        <p>Ingresa para consultar tu saldo y hacer un envío simulado.</p>
        <label>
          Correo electrónico
          <input
            name="email"
            type="email"
            autoComplete="username"
            required
            defaultValue="valeria@demo.mandale.test"
          />
        </label>
        <label>
          Contraseña
          <span className="password">
            <input
              autoComplete="current-password"
              type={visible ? "text" : "password"}
              name="password"
              required
            />
            <button type="button" onClick={() => setVisible(!visible)}>
              {visible ? "Ocultar" : "Ver"}
            </button>
          </span>
        </label>
        {demo ? (
          <p className="demoHint">
            Acceso de la demo: la contraseña es <code>{demo}</code>
          </p>
        ) : null}
        <Notice text={error} />
        <button className="primary" disabled={busy}>
          {busy ? "Ingresando…" : "Iniciar sesión"}
        </button>
        {demo ? (
          <button
            type="button"
            className="ghost demoEnter"
            disabled={busy}
            onClick={() => void entrar("valeria@demo.mandale.test", demo)}
          >
            Entrar a la demo
          </button>
        ) : null}
      </form>
    </section>
  );
}
function OfflineStart({ onRetry }: { onRetry: () => void }) {
  const [snap] = useState(() => leerUltimo());
  return (
    <section className="offlineStart">
      <div className="offlinePanel">
        <div className="kicker">Sin conexión</div>
        <h1>Tu dinero sigue acá.</h1>
        {snap?.saldo !== undefined ? (
          <div className="offlineSnapshot">
            <span>Último saldo conocido</span>
            <strong>{money(snap.saldo, "USD")}</strong>
            <small>Datos de {dateTime(snap.fecha)}</small>
            {snap.ahorro !== undefined && (
              <small className="up">
                Ahorro vs banco este mes: {money(snap.ahorro, "USD")}
              </small>
            )}
          </div>
        ) : (
          <p>
            No pudimos cargar tu billetera. Vuelve a intentar cuando tengas
            internet.
          </p>
        )}
        <p>
          Sin red no se puede enviar ni confirmar. Cuando vuelvas, tus datos se
          actualizan solos.
        </p>
        <button className="primary" onClick={onRetry}>
          Volver a intentar
        </button>
        <small className="offlineFoot">
          Entorno de simulación · Sin dinero real
        </small>
      </div>
    </section>
  );
}
type Row = {
  id: string;
  fecha: string;
  tipo: string;
  estado: string;
  contraparte: string | null;
  monto_usd: number;
  moneda: string;
  monto_destino: number | null;
  moneda_destino: string | null;
  ruta: string | null;
};
type EnvioCurso = {
  id: string;
  destinatario: { alias: string } | null;
  monto_origen: number;
  moneda_origen: string;
};
type Mes = {
  mes: string;
  recibido: number;
  n_recibidos: number;
  enviado: number;
  n_envios: number;
  gastado: number;
  n_gastos: number;
  comisiones: number;
  ahorro_banco_usd?: number;
};
type Destino = {
  destinatario_id: string;
  nombre: string;
  total_usd: number;
  n_envios: number;
};
type Rendimiento = {
  guardado_usd: number;
  pesos_usados: number;
  moneda_local: string;
  valor_hoy_local: number;
  diferencia_pct: number;
};
type Alerta = {
  tipo: string;
  mes: string;
  comercio: string;
  monto: number;
  veces: number;
};
function Home({
  user,
  onDraft,
}: {
  user: User;
  onDraft: (draft: MessageDraft) => void;
}) {
  const [rows, setRows] = useState<Row[]>([]),
    [balance, setBalance] = useState<number>(),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [retry, setRetry] = useState(0);
  const [paused, setPaused] = useState<EnvioCurso[]>([]);
  const [cuentas, setCuentas] = useState<
    { moneda: string; saldo: number }[]
  >([]);
  const [tasa, setTasa] = useState<[string, number] | null>(null);
  const [resumen, setResumen] = useState<Mes | null>(null);
  const [destinos, setDestinos] = useState<Destino[]>([]);
  const [rendimiento, setRendimiento] = useState<Rendimiento | null>(null);
  const [alertas, setAlertas] = useState<Alerta[]>([]);
  // Crédito e inversiones (§13, §14): solo lectura; cada tarjeta carga aparte y si falla no se muestra.
  const [credito, setCredito] = useState<{ perfil?: Profile; activo?: Loan; inversiones?: Holdings }>({});
  useEffect(() => {
    let live = true;
    Promise.all([
      api<Profile>("/credito/perfil").catch(() => undefined),
      api<{ creditos: Loan[] }>("/creditos").catch(() => undefined),
      api<Holdings>("/me/inversiones").catch(() => undefined),
    ]).then(([perfil, c, inversiones]) => {
      if (!live) return;
      setCredito({
        perfil,
        activo: c?.creditos.find((x) => x.estado === "vigente" || x.estado === "en_mora"),
        inversiones,
      });
    });
    return () => {
      live = false;
    };
  }, [user.id, retry]);

  useEffect(() => {
    api<{ resultados: EnvioCurso[] }>("/envios?estado=pausada")
      .then((r) => setPaused(r.resultados))
      .catch(() => setPaused([]));
  }, [user.id, retry]);

  // Las secciones del inicio cargan por separado: si falla una, las demás viven.
  useEffect(() => {
    let live = true;
    Promise.all([
      api<Mes>("/me/resumen").catch(() => null),
      api<{ destinatarios: Destino[] }>(
        "/me/por-destinatario?anio=" + new Date().getFullYear(),
      ).catch(() => null),
      api<Rendimiento>("/me/rendimiento").catch(() => null),
      api<{ alertas: Alerta[] }>("/me/alertas").catch(() => null),
    ]).then(([m, d, r, a]) => {
      if (!live) return;
      if (m) {
        setResumen(m);
        guardarUltimo({ ahorro: m.ahorro_banco_usd, mes: m.mes });
      }
      if (d) setDestinos(d.destinatarios);
      if (r) setRendimiento(r);
      if (a) setAlertas(a.alertas);
    });
    return () => {
      live = false;
    };
  }, [user.id, retry]);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    (async () => {
      const [s, lista] = await Promise.all([
        api<{
          cuentas: { moneda: string; saldo: number }[];
          tasa_usada: Record<string, number>;
        }>("/me/saldo"),
        api<{ movimientos: Row[] }>("/me/movimientos?tipo=envio&limite=4"),
      ]);
      if (live) {
        const saldoUsd = s.cuentas.find((x) => x.moneda === "USD")?.saldo;
        setBalance(saldoUsd);
        if (saldoUsd !== undefined) guardarUltimo({ saldo: saldoUsd });
        setCuentas(s.cuentas);
        const primeraTasa = Object.entries(s.tasa_usada || {})[0];
        if (primeraTasa) setTasa(primeraTasa as [string, number]);
        setRows(lista.movimientos);
      }
    })()
      .catch((e) => {
        if (live) setError(message(e));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [user.id, retry]);


  return (
    <>
      <div className="heading">
        <div className="kicker">Mi billetera</div>
        <h1>Hola, {user.nombre.split(" ")[0]}.</h1>
      </div>
      <section className="balance">
        <div>
          <span>Saldo disponible</span>
          <h2 aria-live="polite" aria-atomic="true">
            {balance === undefined ? (
              <Sk className="skBalance" />
            ) : (
              money(balance, "USD")
            )}
          </h2>
          <div className="balanceMeta">
            {cuentas
              .filter((c) => c.moneda !== "USD")
              .map((c) => (
                <span key={c.moneda}>{money(c.saldo, c.moneda)}</span>
              ))}
            {tasa && (
              <span>
                1 USD = {rate(tasa[1])} {tasa[0]}
              </span>
            )}
          </div>
          <div className="send-actions">
            <button className="primary" onClick={() => go("/enviar")}>
              Enviar dinero
            </button>
          </div>
        </div>
        <Art />
      </section>
      {paused.length > 0 && (
        <button className="resume" onClick={() => go("/envios/" + paused[0].id)}>
          <Icon name="reloj" size={18} /> Tienes{" "}
          {paused.length === 1 ? "un envío" : paused.length + " envíos"} en pausa
          {paused[0].destinatario
            ? ": " +
              money(paused[0].monto_origen, paused[0].moneda_origen) +
              " a " +
              paused[0].destinatario.alias
            : ""}
        </button>
      )}
      <div className="homeActions">
        <ClipboardAction onDraft={onDraft} />
        <button onClick={() => go("/destinatarios")}>Destinatarios</button>
      </div>

      {resumen && (
        <section className="panel homeSection">
          <div className="sectionTitle">
            <h2>
              Este mes <span className="sectionMeta">· USD</span>
            </h2>
            <button className="link" onClick={() => go("/analisis")}>
              Ver análisis
            </button>
          </div>
          <div className="monthStats">
            <div>
              <span>Recibiste</span>
              <strong>{money(resumen.recibido, "")}</strong>
              <small>
                {resumen.n_recibidos}{" "}
                {resumen.n_recibidos === 1 ? "ingreso" : "ingresos"}
              </small>
            </div>
            <div>
              <span>Enviaste</span>
              <strong>{money(resumen.enviado, "")}</strong>
              <small>{resumen.n_envios} envíos</small>
            </div>
            <div>
              <span>Gastaste</span>
              <strong>{money(resumen.gastado, "")}</strong>
              <small>{resumen.n_gastos} gastos</small>
            </div>
          </div>
          {(resumen.ahorro_banco_usd || 0) > 0 && (
            <p className="savingLine">
              <Icon name="escudo" size={16} />
              <span>
                Ahorraste{" "}
                <strong>{money(resumen.ahorro_banco_usd || 0, "USD")}</strong>{" "}
                frente a un banco este mes
              </span>
            </p>
          )}
        </section>
      )}
      {(credito.perfil || credito.activo || credito.inversiones) && (
        <section className="panel homeSection">
          <div className="sectionTitle">
            <h2>Crédito e inversiones</h2>
          </div>
          {credito.activo ? (
            <button className="miniRow productRow" onClick={() => go("/credito")}>
              <span className="avatar">
                <Icon name={credito.activo.estado === "en_mora" ? "reloj" : "billete"} size={20} />
              </span>
              <span className="recipient">
                <strong>
                  {credito.activo.estado === "en_mora" ? "Tienes una cuota vencida" : "Próxima cuota"}
                </strong>
                <small>
                  {credito.activo.estado === "en_mora"
                    ? "Págala para no sumar interés punitorio"
                    : credito.activo.proxima_cuota
                      ? "Vence el " + date(credito.activo.proxima_cuota.vencimiento)
                      : "Crédito al día"}
                </small>
              </span>
              <strong className={credito.activo.estado === "en_mora" ? "aviso" : ""}>
                {credito.activo.estado === "en_mora"
                  ? money(credito.activo.deuda_vencida, credito.activo.moneda)
                  : money(credito.activo.proxima_cuota?.total, credito.activo.moneda)}
              </strong>
              <Icon name="chevron" size={18} />
            </button>
          ) : (
            credito.perfil && (
              <button className="miniRow productRow" onClick={() => go("/credito")}>
                <span className="avatar">
                  <Icon name="billete" size={20} />
                </span>
                <span className="recipient">
                  <strong>{credito.perfil.limite > 0 ? "Te prestamos hasta" : "Crédito"}</strong>
                  <small>Sin historial bancario: usamos tu actividad en Mándale</small>
                </span>
                <strong>
                  {credito.perfil.limite > 0 ? money(credito.perfil.limite, credito.perfil.moneda) : "Ver cómo"}
                </strong>
                <Icon name="chevron" size={18} />
              </button>
            )
          )}
          {credito.inversiones && (
            <button className="miniRow productRow" onClick={() => go("/inversiones")}>
              <span className="avatar">
                <Icon name="tendencia" size={20} />
              </span>
              <span className="recipient">
                <strong>Inversiones</strong>
                <small>
                  {credito.inversiones.total_usd > 0 || credito.inversiones.ordenes_pendientes.length
                    ? "Fondos en dólares"
                    : "Fondos en dólares desde 1 USD"}
                </small>
              </span>
              <strong>
                {credito.inversiones.total_usd > 0 ? money(credito.inversiones.total_usd, "USD") : "Ver fondos"}
              </strong>
              <Icon name="chevron" size={18} />
            </button>
          )}
        </section>
      )}
      {destinos.length > 0 && (
        <section className="panel homeSection">
          <div className="sectionTitle">
            <h2>A quién le mandaste</h2>
            <span className="sectionMeta">{new Date().getFullYear()}</span>
          </div>
          {destinos.slice(0, 3).map((d) => (
            <div className="miniRow" key={d.destinatario_id}>
              <span className="avatar">{d.nombre.slice(0, 1)}</span>
              <span className="recipient">
                <strong>{d.nombre}</strong>
                <small>
                  {d.n_envios} {d.n_envios === 1 ? "envío" : "envíos"}
                </small>
              </span>
              <strong>{money(d.total_usd, "USD")}</strong>
            </div>
          ))}
        </section>
      )}
      {rendimiento && rendimiento.guardado_usd > 0 && (
        <section className="panel homeSection">
          <div className="kicker">Ahorro</div>
          <h2 className="yieldTitle">
            Tu plata rindió{" "}
            <span className="up">+{percent(rendimiento.diferencia_pct)}</span>
          </h2>
          <p>
            Guardaste {money(rendimiento.guardado_usd, "USD")} usando{" "}
            {money(rendimiento.pesos_usados, rendimiento.moneda_local)}. Hoy
            valen {money(rendimiento.valor_hoy_local, rendimiento.moneda_local)}.
          </p>
          <button className="link" onClick={() => go("/analisis")}>
            Ver rendimiento
          </button>
        </section>
      )}
      {alertas.map((a) => (
        <div className="banner alert" key={a.comercio + a.mes} role="status">
          <Icon name="alerta" size={18} />
          <div>
            <strong>Cobro duplicado</strong>
            <p>
              {a.comercio} te cobró {a.veces} veces {money(a.monto, "USD")} en{" "}
              {mesLabel(a.mes, "short")}.
            </p>
          </div>
          <button className="link" onClick={() => go("/analisis")}>
            Ver movimientos
          </button>
        </div>
      ))}
      <section className="securityCard">
        <span className="securityIcon">
          <Icon name="escudo" size={22} />
        </span>
        <div>
          <strong>¿Te llegó algo raro?</strong>
          <p>
            Pega el mensaje y Mándale te dice si tiene señales de estafa. No lo
            guardamos.
          </p>
        </div>
        <button className="link" onClick={() => go("/radar")}>
          Analizar mensaje
        </button>
      </section>
      <section className="history" aria-busy={loading}>
        <div className="sectionTitle">
          <h2>Últimos envíos</h2>
          <button className="link" onClick={() => go("/actividad")}>
            Ver actividad
          </button>
        </div>
        <Notice text={error} />
        {error && (
          <button onClick={() => setRetry(retry + 1)}>Reintentar</button>
        )}
        {loading && !rows.length ? (
          <>
            <span className="srOnly" role="status">
              Cargando tus envíos…
            </span>
            <SkeletonRows n={3} />
          </>
        ) : (
          rows.slice(0, 3).map((x) => (
            <button
              className="row"
              key={x.id}
              onClick={() => go("/envios/" + x.id)}
            >
              <span className="avatar">
                {(x.contraparte || "D").slice(0, 1)}
              </span>
              <span className="recipient">
                <strong>{x.contraparte || "Destinatario"}</strong>
                <small>{date(x.fecha)}</small>
              </span>
              <span className="value">
                <strong>
                  {x.monto_destino != null
                    ? money(x.monto_destino, x.moneda_destino || "")
                    : money(Math.abs(x.monto_usd), x.moneda)}
                </strong>
                <Status state={x.estado} />
              </span>
              <span aria-hidden="true">›</span>
            </button>
          ))
        )}
        {loading && rows.length > 0 && <SkeletonRows n={1} />}
        {!loading && !error && !rows.length && (
          <div className="empty">
            <Icon name="enviar" size={28} />
            <strong>Tu primer envío</strong>
            <p>Cuando mandes dinero, el envío aparece acá.</p>
            <button className="primary" onClick={() => go("/enviar")}>
              Enviar dinero
            </button>
          </div>
        )}
      </section>
    </>
  );
}

export default function App() {
  const [draft, setDraft] = useState<MessageDraft | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const online = useOnline();
  const [lastSeen, setLastSeen] = useState(() => new Date());
  const [tema, setTema] = useState<Tema>(() => temaGuardado());
  const wasOffline = useRef(typeof navigator !== "undefined" && !navigator.onLine);
  const chatButton = useRef<HTMLButtonElement>(null);
  const wasChatOpen = useRef(false);
  const [path, setPath] = useState(() => {
    const inicial = canon(location.pathname);
    if (inicial !== location.pathname)
      history.replaceState({}, "", inicial + location.search);
    return inicial;
  }),
    [search, setSearch] = useState(location.search),
    [user, setUser] = useState<User | null>(null),
    [ready, setReady] = useState(false),
    [error, setError] = useState("");
  async function identify() {
    const found = await api<User>("/me");
    // El formato de dinero y fecha sigue al país de la persona, no a es-CO.
    setPais(found.pais);
    guardarUltimo({ nombre: found.nombre });
    setUser(found);
  }
  async function start() {
    setError("");
    setReady(false);
    if (!navigator.onLine) {
      setReady(true);
      return;
    }
    try {
      if (await renew()) await identify();
    } catch (e) {
      setError(message(e));
    } finally {
      setReady(true);
    }
  }
  useEffect(() => {
    void start();
    const nav = () => {
        const siguiente = canon(location.pathname);
        if (siguiente !== location.pathname)
          history.replaceState({}, "", siguiente + location.search);
        if (siguiente !== "/enviar/mensaje") setDraft(null);
        setPath(siguiente);
        setSearch(location.search);
      },
      expired = () => {
        setDraft(null);
        setUser(null);
      };
    window.addEventListener("popstate", nav);
    window.addEventListener("sesion-vencida", expired);
    return () => {
      window.removeEventListener("popstate", nav);
      window.removeEventListener("sesion-vencida", expired);
    };
  }, []);
  async function exit() {
    try {
      await logout();
      setUser(null);
      go("/");
    } catch (e) {
      setError(message(e));
    }
  }
  // Foco al título de la pantalla nueva (lector de pantalla y teclado); no en el primer render.
  const lastPath = useRef(path);
  useEffect(() => {
    if (lastPath.current === path) return;
    lastPath.current = path;
    if (!user) return;
    const frame = requestAnimationFrame(() => {
      const h1 = document.querySelector<HTMLElement>("main h1");
      if (!h1) return;
      h1.tabIndex = -1;
      h1.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [path, user]);
  useEffect(() => {
    if (online) setLastSeen(new Date());
  }, [online]);
  useEffect(() => {
    if (!online) {
      wasOffline.current = true;
      return;
    }
    if (wasOffline.current) {
      wasOffline.current = false;
      void start();
    }
  }, [online]);
  useEffect(() => {
    aplicarTema(tema);
    try {
      localStorage.setItem("mandale-tema", tema);
    } catch {
      // Sin persistencia: el tema igual se aplica en esta sesión.
    }
    if (tema !== "auto") return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const cambio = () => aplicarTema("auto");
    media.addEventListener("change", cambio);
    return () => media.removeEventListener("change", cambio);
  }, [tema]);
  // El envío es un flujo de atención completa: sin tab bar ni asistente.
  const sendFlow = path.startsWith("/enviar") || path.startsWith("/envio");
  // El asistente es un panel del shell, no un FAB que tape contenido: se cierra al cambiar de pantalla.
  useEffect(() => {
    setChatOpen(false);
  }, [path]);
  // Cerrar con Esc o con el botón devuelve el foco al disparador.
  useEffect(() => {
    if (wasChatOpen.current && !chatOpen && !sendFlow) chatButton.current?.focus();
    wasChatOpen.current = chatOpen;
  }, [chatOpen, sendFlow]);
  return (
    <>
      <a className="skip" href="#contenido">
        Saltar al contenido
      </a>
      <header>
        <div className="bar">
          <a
            className="brand"
            href="/"
            onClick={(e) => {
              e.preventDefault();
              go("/");
            }}
          >
            <Mark />
            Mándale<span>.</span>
          </a>
          <div className="userNav">
            <span className="demo">Demo</span>
            {user && !sendFlow && (
              <button
                ref={chatButton}
                className="iconButton"
                aria-label={chatOpen ? "Cerrar asistente" : "Abrir asistente"}
                aria-expanded={chatOpen}
                aria-controls="asistente"
                onClick={() => setChatOpen(!chatOpen)}
              >
                <Icon name={chatOpen ? "equis" : "asistente"} size={22} />
              </button>
            )}
            {user && (
              <a
                className={
                  "profileButton" + (path.startsWith("/perfil") ? " on" : "")
                }
                href="/perfil"
                aria-label="Tu perfil"
                aria-current={path.startsWith("/perfil") ? "page" : undefined}
                onClick={(e) => {
                  e.preventDefault();
                  go("/perfil");
                }}
              >
                {user.nombre.trim().charAt(0).toUpperCase() || "V"}
              </a>
            )}
          </div>
        </div>
      </header>
      {user && !online && (
        <div className="offlineBanner" role="status">
          <Icon name="alerta" size={18} />
          <div>
            <strong>Sin conexión</strong>
            <span>
              Puedes mirar. Para mover dinero necesitas internet · datos de
              las {time(lastSeen.toISOString())}
            </span>
          </div>
        </div>
      )}
      <main id="contenido">
        <Notice text={error} />
        {error && <button onClick={start}>Reintentar conexión</button>}
        {!ready ? (
          <p role="status">Abriendo tu billetera…</p>
        ) : !user ? (
          !online ? (
            <OfflineStart onRetry={() => void start()} />
          ) : (
            <Entry done={identify} />
          )
        ) : path === "/enviar" || (path === "/enviar/mensaje" && draft) ? (
          <Send key={path + location.search} user={user} draft={draft} />
        ) : path === "/destinatarios" ? (
          <Contacts />
        ) : path === "/actividad" ? (
          <Activity />
        ) : path === "/analisis" ? (
          <Money />
        ) : path === "/credito" ? (
          <Credit key={search} />
        ) : path === "/inversiones" ? (
          <Invest key={search} />
        ) : path === "/radar" ? (
          <Safety />
        ) : path === "/perfil" ? (
          <Settings
            user={user}
            onExit={() => void exit()}
            tema={tema}
            onTema={setTema}
          />
        ) : path.startsWith("/envios/") || path.startsWith("/envio/") ? (
          <Tracking key={path} id={path.slice(8)} user={user} />
        ) : (
          <Home
            key="inicio"
            user={user}
            onDraft={(value) => {
              setDraft(value);
              go("/enviar/mensaje");
            }}
          />
        )}
      </main>
      {user && !sendFlow && <TabBar path={path} />}
      {user && !sendFlow && (
        <Chat
          key={user.id}
          open={chatOpen}
          onOpenChange={setChatOpen}
          onDraft={(value) => {
            setDraft(value);
            go("/enviar/mensaje");
          }}
        />
      )}
      <footer>
        <span>Mándale</span> Entorno de simulación · Sin dinero real
      </footer>
    </>
  );
}
