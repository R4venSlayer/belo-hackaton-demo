import { ClipboardAction, type MessageDraft } from "./ClipboardAction";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  date,
  Dest,
  go,
  login,
  logout,
  message,
  money,
  Op,
  records,
  renew,
  states,
  User,
} from "./api";
import { Chat } from "./Chat";
import { Credit, type Loan, type Profile } from "./Credit";
import { Invest, type Holdings } from "./Invest";
import { Money } from "./Money";
import { Safety } from "./Safety";
import { Settings } from "./Settings";
import { Send, Tracking } from "./Transfer";
import "./style.css";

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
      <span className="spark a">✦</span>
      <span className="spark b">✧</span>
    </div>
  );
}
export function Status({ state }: { state: string }) {
  return (
    <span className={"status " + state}>
      {state === "completada"
        ? "✓"
        : state === "pendiente" || state === "pausada"
          ? "◷"
          : "•"}{" "}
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
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await login(String(data.get("email")), String(data.get("password")));
      await done();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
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
          <i>········· ✈ ·········</i>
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
        <Notice text={error} />
        <button className="primary" disabled={busy}>
          {busy ? "Ingresando…" : "Iniciar sesión"}
        </button>
      </form>
    </section>
  );
}
type Row = { id: string; fecha: string; nombre: string; op: Op };
function Home({
  user,
  all,
  onDraft,
}: {
  user: User;
  all: boolean;
  onDraft: (draft: MessageDraft) => void;
}) {
  const [rows, setRows] = useState<Row[]>([]),
    [balance, setBalance] = useState<number>(),
    [cursor, setCursor] = useState<string | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [retry, setRetry] = useState(0);
  const nextLock = useRef(false);
  // §7.10 (D3): los envíos en pausa no son movimientos; se avisan aparte en el inicio.
  const [paused, setPaused] = useState<
    { id: string; destinatario: { alias: string } | null; monto_origen: number; moneda_origen: string }[]
  >([]);
  useEffect(() => {
    api<{ resultados: typeof paused }>("/envios?estado=pausada")
      .then((r) => setPaused(r.resultados))
      .catch(() => setPaused([]));
  }, [user.id, retry]);
  async function page(c: string | null) {
    const r = await api<{
      movimientos: { id: string; fecha: string; contraparte: string }[];
      siguiente_cursor: string | null;
    }>(
      "/me/movimientos?tipo=envio&limite=" +
        (all ? 12 : 4) +
        (c ? "&cursor=" + encodeURIComponent(c) : ""),
    );
    const list = await Promise.all(
      r.movimientos.map(async (m) => ({
        ...m,
        nombre: m.contraparte,
        op: await api<Op>("/envios/" + m.id),
      })),
    );
    return { list, cursor: r.siguiente_cursor };
  }
  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    (async () => {
      const [s, p, d] = await Promise.all([
        api<{ cuentas: { moneda: string; saldo: number }[] }>("/me/saldo"),
        page(null),
        api<{ destinatarios: Dest[] }>("/destinatarios"),
      ]);
      const more = await Promise.all(
        records(user.id)
          .filter((x) => !p.list.some((y) => y.id === x.id))
          .map(async (x) => {
            try {
              const op = await api<Op>("/envios/" + x.id);
              return {
                id: x.id,
                fecha: x.date,
                nombre:
                  d.destinatarios.find(
                    (y) => y.id === op.resumen.destinatario_id,
                  )?.nombre || "Destinatario",
                op,
              };
            } catch (e) {
              if (e instanceof ApiError && e.status === 404) return null;
              throw e;
            }
          }),
      );
      if (live) {
        setBalance(s.cuentas.find((x) => x.moneda === "USD")?.saldo);
        setRows(
          [...more.filter((x): x is Row => !!x), ...p.list].sort(
            (a, b) => Date.parse(b.fecha) - Date.parse(a.fecha),
          ),
        );
        setCursor(p.cursor);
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
  }, [user.id, all, retry]);
  async function next() {
    if (nextLock.current || !cursor) return;
    nextLock.current = true;
    setLoading(true);
    try {
      const p = await page(cursor);
      setRows((old) => [
        ...old,
        ...p.list.filter((x) => !old.some((y) => y.id === x.id)),
      ]);
      setCursor(p.cursor);
      setError("");
    } catch (e) {
      setError(message(e));
    } finally {
      setLoading(false);
      nextLock.current = false;
    }
  }
  // Tarjetas de crédito e inversiones (§13, §14): solo lectura, las cifras vienen del backend
  const [credit, setCredit] = useState<{ profile?: Profile; loan?: Loan; invest?: Holdings }>({});
  useEffect(() => {
    if (all) return;
    Promise.allSettled([
      api<Profile>("/credito/perfil"),
      api<{ creditos: Loan[] }>("/creditos"),
      api<Holdings>("/me/inversiones"),
    ]).then(([p, c, i]) =>
      setCredit({
        profile: p.status === "fulfilled" ? p.value : undefined,
        loan:
          c.status === "fulfilled"
            ? c.value.creditos.find((x) => x.estado === "vigente" || x.estado === "en_mora")
            : undefined,
        invest: i.status === "fulfilled" ? i.value : undefined,
      }),
    );
  }, [user.id, all, retry]);
  const pending = paused.length
    ? null
    : rows.find((x) => x.op.estado === "pendiente");
  return (
    <>
      <div className="heading">
        <div className="kicker">Mi billetera</div>
        <h1>
          {all
            ? "Historial de envíos"
            : "Hola, " + user.nombre.split(" ")[0] + "."}
        </h1>
      </div>
      {!all && (
        <section className="balance">
          <div>
            <span>Saldo disponible</span>
            <h2>{balance === undefined ? "—" : money(balance, "USD")}</h2>
            <div className="send-actions">
              <button className="primary" onClick={() => go("/enviar")}>
                Enviar dinero
              </button>
              <ClipboardAction onDraft={onDraft} />
            </div>
          </div>
          <Art />
        </section>
      )}
      {paused.length > 0 && (
        <button className="resume" onClick={() => go("/envios/" + paused[0].id)}>
          ◷　Tienes {paused.length === 1 ? "un envío" : paused.length + " envíos"} en
          pausa
          {paused[0].destinatario
            ? ": " + money(paused[0].monto_origen, paused[0].moneda_origen) + " a " + paused[0].destinatario.alias
            : ""}
        </button>
      )}
      {!all && (credit.profile || credit.loan || credit.invest) && (
        <div className="cards products">
          {credit.loan ? (
            <button className={"panel product " + credit.loan.estado} onClick={() => go("/credito")}>
              <span className="kicker">Tu crédito</span>
              {credit.loan.estado === "en_mora" ? (
                <strong className="down">
                  Cuota vencida: {money(credit.loan.deuda_vencida, credit.loan.moneda)}
                </strong>
              ) : (
                <strong>
                  Próxima cuota:{" "}
                  {credit.loan.proxima_cuota
                    ? money(credit.loan.proxima_cuota.total, credit.loan.moneda) +
                      " · " +
                      date(credit.loan.proxima_cuota.vencimiento + "T12:00:00Z")
                    : "—"}
                </strong>
              )}
              <small>Saldo {money(credit.loan.saldo_capital, credit.loan.moneda)} ›</small>
            </button>
          ) : (
            credit.profile && (
              <button className="panel product" onClick={() => go("/credito")}>
                <span className="kicker">Crédito</span>
                <strong>
                  {credit.profile.limite > 0
                    ? "Te prestamos hasta " + money(credit.profile.limite, credit.profile.moneda)
                    : "Mira cómo construir tu historial"}
                </strong>
                <small>Sin historial bancario: usamos tu actividad en Mándale ›</small>
              </button>
            )
          )}
          {credit.invest && (
            <button className="panel product" onClick={() => go("/inversiones")}>
              <span className="kicker">Inversiones</span>
              <strong>
                {credit.invest.total_usd > 0 || credit.invest.ordenes_pendientes.length
                  ? money(credit.invest.total_usd, "USD") + " invertidos"
                  : "Invierte desde 1 USD"}
              </strong>
              <small>Fondos en dólares, con liquidez desde el mismo día ›</small>
            </button>
          )}
        </div>
      )}
      {pending && (
        <button className="resume" onClick={() => go("/envios/" + pending.id)}>
          ◷　Retomar envío a {pending.nombre}
        </button>
      )}
      <section className="history">
        <div className="sectionTitle">
          <h2>{all ? "Tus transferencias" : "Últimos envíos"}</h2>
          {!all && (
            <button className="link" onClick={() => go("/historial")}>
              Ver historial
            </button>
          )}
        </div>
        <Notice text={error} />
        {error && (
          <button onClick={() => setRetry(retry + 1)}>Reintentar</button>
        )}
        {(all ? rows : rows.slice(0, 4)).map((x) => (
          <button
            className="row"
            key={x.id}
            onClick={() => go("/envios/" + x.id)}
          >
            <span className="avatar">{x.nombre.slice(0, 1)}</span>
            <span className="recipient">
              <strong>{x.nombre}</strong>
              <small>{date(x.fecha)}</small>
            </span>
            <span className="value">
              <strong>
                {money(x.op.resumen.monto_destino, x.op.resumen.moneda_destino)}
              </strong>
              <Status state={x.op.estado} />
            </span>
            <span aria-hidden="true">›</span>
          </button>
        ))}
        {loading && <p role="status">Consultando tus envíos…</p>}
        {!loading && !error && !rows.length && (
          <p>
            Aún no tienes envíos.{" "}
            <button className="link" onClick={() => go("/enviar")}>
              Hacer mi primer envío
            </button>
          </p>
        )}
        {all && cursor && (
          <button disabled={loading} onClick={next}>
            Ver más envíos
          </button>
        )}
      </section>
    </>
  );
}
export default function App() {
  const [draft, setDraft] = useState<MessageDraft | null>(null);
  const [path, setPath] = useState(location.pathname),
    [search, setSearch] = useState(location.search),
    [user, setUser] = useState<User | null>(null),
    [ready, setReady] = useState(false),
    [error, setError] = useState("");
  async function identify() {
    setUser(await api<User>("/me"));
  }
  async function start() {
    setError("");
    setReady(false);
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
        if (location.pathname !== "/enviar/mensaje") setDraft(null);
        setPath(location.pathname);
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
  return (
    <>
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
          {user && (
            <nav aria-label="Principal">
              {[
                ["/", "Inicio"],
                ["/enviar", "Enviar"],
                ["/historial", "Historial"],
                ["/dinero", "Mi dinero"],
                ["/credito", "Crédito"],
                ["/inversiones", "Inversiones"],
                ["/seguridad", "¿Es estafa?"],
                ["/ajustes", "Ajustes"],
              ].map(([href, label]) => (
                <a
                  className={path === href ? "active" : ""}
                  key={href}
                  href={href}
                  onClick={(e) => {
                    e.preventDefault();
                    go(href);
                  }}
                >
                  {label}
                </a>
              ))}
            </nav>
          )}
          <div className="userNav">
            <span className="demo">Demo</span>
            {user && (
              <button className="link" onClick={exit}>
                Salir
              </button>
            )}
          </div>
        </div>
      </header>
      <main>
        <Notice text={error} />
        {error && <button onClick={start}>Reintentar conexión</button>}
        {!ready ? (
          <p role="status">Abriendo tu billetera…</p>
        ) : !user ? (
          <Entry done={identify} />
        ) : path === "/enviar" || (path === "/enviar/mensaje" && draft) ? (
          <Send key={path + location.search} user={user} draft={draft} />
        ) : path === "/dinero" ? (
          <Money />
        ) : path === "/credito" ? (
          <Credit key={search} />
        ) : path === "/inversiones" ? (
          <Invest key={search} />
        ) : path === "/seguridad" ? (
          <Safety />
        ) : path === "/ajustes" ? (
          <Settings />
        ) : path.startsWith("/envios/") ? (
          <Tracking key={path} id={path.slice(8)} user={user} />
        ) : (
          <Home
            user={user}
            all={path === "/historial"}
            onDraft={(value) => {
              setDraft(value);
              go("/enviar/mensaje");
            }}
          />
        )}
      </main>
      {user && (
        <Chat
          key={user.id}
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
