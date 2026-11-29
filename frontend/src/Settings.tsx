import { FormEvent, useEffect, useState } from "react";
import { api, date, message, User } from "./api";
import { Notice } from "./App";
import { countryName, time } from "./formato";
import type { Tema } from "./tema";
import { useInstall } from "./useInstall";

// §5.8 preferencias y §8.1, 8.2, 8.4 vinculación de Telegram.
type Prefs = { ocultar_montos_telegram: boolean; umbral_alerta_usd: number | null; idioma: string };
type Link = { vinculado: boolean; desde: string | null };
type Dispositivo = {
  id: string;
  etiqueta: string;
  confiable: boolean;
  actual: boolean;
  primer_uso: string;
  ultimo_uso: string;
};

export function Settings({
  user,
  onExit,
  tema,
  onTema,
}: {
  user: User;
  onExit: () => void;
  tema: Tema;
  onTema: (t: Tema) => void;
}) {
  const [prefs, setPrefs] = useState<Prefs>(),
    [limit, setLimit] = useState(""),
    [tg, setTg] = useState<Link>(),
    [invite, setInvite] = useState<{ enlace: string; expira_en: string } | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [saved, setSaved] = useState(""),
    [now, setNow] = useState(Date.now()),
    [dispositivos, setDispositivos] = useState<Dispositivo[]>([]),
    [revocar, setRevocar] = useState<string | null>(null),
    [deviceMsg, setDeviceMsg] = useState("");
  const instalar = useInstall();
  async function load() {
    const [p, t] = await Promise.all([api<Prefs>("/me/preferencias"), api<Link>("/telegram/estado")]);
    setPrefs(p);
    setLimit(p.umbral_alerta_usd === null ? "" : String(p.umbral_alerta_usd));
    setTg(t);
    if (t.vinculado) setInvite(null);
  }
  useEffect(() => {
    load().catch((e) => setError(message(e)));
    api<{ dispositivos: Dispositivo[] }>("/me/dispositivos")
      .then((r) => setDispositivos(r.dispositivos))
      .catch(() => setDispositivos([]));
  }, []);

  async function quitarConfianza(id: string) {
    setRevocar(null);
    setDeviceMsg("");
    try {
      await api("/me/dispositivos/" + id + "/revocar", {});
      setDispositivos((old) =>
        old.map((d) => (d.id === id ? { ...d, confiable: false } : d)),
      );
      setDeviceMsg("Listo. Ese dispositivo ya no es confiable.");
    } catch (err) {
      setDeviceMsg(message(err));
    }
  }
  // Mientras hay un enlace abierto: cuenta atrás y polling del vínculo (§8.2).
  useEffect(() => {
    if (!invite) return;
    setNow(Date.now());
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    let intentos = 0;
    const poll = window.setInterval(() => {
      intentos += 1;
      if (intentos > 30) {
        window.clearInterval(poll);
        return;
      }
      api<Link>("/telegram/estado")
        .then((estado) => {
          if (estado.vinculado) {
            setTg(estado);
            setInvite(null);
            setSaved("Telegram vinculado. Te avisamos por ahí.");
          }
        })
        .catch(() => undefined);
    }, 3000);
    return () => {
      window.clearInterval(tick);
      window.clearInterval(poll);
    };
  }, [invite]);
  const restante = invite
    ? Math.max(0, Date.parse(invite.expira_en) - now)
    : 0;
  const vencido = Boolean(invite) && restante === 0;
  const cuenta = `${String(Math.floor(restante / 60000)).padStart(2, "0")}:${String(
    Math.floor((restante % 60000) / 1000),
  ).padStart(2, "0")}`;
  async function run(task: () => Promise<void>, done = "") {
    if (busy) return;
    setBusy(true);
    setError("");
    setSaved("");
    try {
      await task();
      setSaved(done);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  function save(e: FormEvent) {
    e.preventDefault();
    const value = limit.trim() === "" ? null : Number(limit.replace(",", "."));
    if (value !== null && !(value > 0)) {
      setError("El umbral debe ser un monto mayor que cero, o déjalo vacío.");
      return;
    }
    void run(async () => {
      setPrefs(
        await api<Prefs>(
          "/me/preferencias",
          { ocultar_montos_telegram: prefs?.ocultar_montos_telegram, umbral_alerta_usd: value },
          "PATCH",
        ),
      );
    }, "Preferencias guardadas.");
  }
  return (
    <>
      <div className="heading">
        <div className="kicker">Perfil</div>
        <h1>Tu cuenta.</h1>
      </div>
      <Notice text={error} />
      {saved && (
        <p className="info" role="status">
          {saved}
        </p>
      )}
      <div className="cards">
        <section className="panel">
          <h2>Tus datos</h2>
          <p>
            {user.nombre}
            {user.email ? " · " + user.email : ""}
          </p>
          <small>
            {user.pais ? "País: " + countryName(user.pais) : "Cuenta de la demo"}
            {user.segmento
              ? " · " + user.segmento.charAt(0).toUpperCase() + user.segmento.slice(1)
              : ""}
          </small>
          <button className="dangerLink" onClick={onExit}>
            Cerrar sesión
          </button>
        </section>
        <section className="panel">
          <h2>Telegram</h2>
          {!tg ? (
            <p role="status">Consultando…</p>
          ) : tg.vinculado ? (
            <>
              <p>Tu cuenta está vinculada{tg.desde ? " desde el " + date(tg.desde) : ""}. El bot te avisa cuando un envío se acredita y responde consultas de saldo.</p>
              <button disabled={busy} onClick={() => run(async () => {
                await api("/telegram/desvincular", {});
                await load();
              }, "Telegram desvinculado.")}>
                Desvincular Telegram
              </button>
            </>
          ) : (
            <>
              <p>Vincula Telegram para consultar tu saldo y recibir avisos. El bot no puede enviar dinero.</p>
              {invite && !vencido ? (
                <>
                  <a className="primary button" href={invite.enlace} target="_blank" rel="noopener noreferrer">
                    Abrir Telegram
                  </a>
                  <small>
                    El enlace sirve una sola vez. Vence en{" "}
                    <strong className="tgCount">{cuenta}</strong> ({time(invite.expira_en)}).
                    Avisamos acá cuando vincules la cuenta.
                  </small>
                  <button disabled={busy} onClick={() => run(load)}>
                    Ya lo vinculé
                  </button>
                </>
              ) : (
                <>
                  {vencido && (
                    <p className="notice">
                      El enlace venció. Genera otro para vincular Telegram.
                    </p>
                  )}
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        setInvite(await api("/telegram/vincular", {}));
                      })
                    }
                  >
                    {vencido ? "Generar otro enlace" : "Generar enlace"}
                  </button>
                </>
              )}
            </>
          )}
        </section>
        <section className="panel">
          <h2>Tema</h2>
          <div
            className="segmented tres"
            role="group"
            aria-label="Tema de la app"
          >
            {(
              [
                ["auto", "Auto"],
                ["claro", "Claro"],
                ["oscuro", "Oscuro"],
              ] as [Tema, string][]
            ).map(([valor, label]) => (
              <button
                key={valor}
                type="button"
                className={tema === valor ? "on" : ""}
                aria-pressed={tema === valor}
                onClick={() => onTema(valor)}
              >
                {label}
              </button>
            ))}
          </div>
          <small>Auto sigue el tema del teléfono.</small>
        </section>
        <section className="panel">
          <h2>Aplicación</h2>
          {instalar.instalada ? (
            <p>Mándale ya está instalada en este teléfono.</p>
          ) : instalar.puede ? (
            <button className="primary" onClick={() => void instalar.instalar()}>
              Instalar Mándale
            </button>
          ) : (
            <p>
              Para instalarla, abre el menú del navegador y elige “Añadir a
              pantalla de inicio”.
            </p>
          )}
          <small>
            La app abre sin conexión y te muestra tu último saldo conocido.
          </small>
        </section>
        <section className="panel">
          <h2>Dispositivos</h2>
          <p>
            Los envíos desde un dispositivo nuevo piden una confirmación
            extra. Si revocas la confianza, el próximo envío desde ese equipo
            vuelve a pedirla.
          </p>
          {dispositivos.length ? (
            dispositivos.map((d) => (
              <div className="deviceRow" key={d.id}>
                <div>
                  <strong>
                    {d.etiqueta}
                    {d.actual && <span className="deviceActual">Este</span>}
                  </strong>
                  <small>
                    {d.confiable ? "Confiable" : "Sin confianza"} · Último uso{" "}
                    {date(d.ultimo_uso)}
                  </small>
                </div>
                {revocar === d.id ? (
                  <span className="deviceConfirm">
                    <span>¿Revocar?</span>
                    <button
                      type="button"
                      className="link"
                      onClick={() => void quitarConfianza(d.id)}
                    >
                      Sí
                    </button>
                    <button
                      type="button"
                      className="link"
                      onClick={() => setRevocar(null)}
                    >
                      No
                    </button>
                  </span>
                ) : d.confiable ? (
                  <button
                    type="button"
                    className="link"
                    onClick={() => setRevocar(d.id)}
                  >
                    Revocar
                  </button>
                ) : (
                  <span className="deviceOff">Sin confianza</span>
                )}
              </div>
            ))
          ) : (
            <p className="info">Todavía no hay dispositivos registrados.</p>
          )}
          {deviceMsg && (
            <p className="notice" role="status">
              {deviceMsg}
            </p>
          )}
        </section>
        <section className="panel">
          <h2>Preferencias</h2>
          {prefs && (
            <form onSubmit={save}>
              <label className="choice">
                <input
                  type="checkbox"
                  checked={prefs.ocultar_montos_telegram}
                  onChange={(e) => setPrefs({ ...prefs, ocultar_montos_telegram: e.target.checked })}
                />
                <span>Ocultar los montos en los avisos de Telegram</span>
              </label>
              <label>
                Avisarme con envíos mayores a (USD)
                <input
                  inputMode="decimal"
                  value={limit}
                  placeholder="Sin umbral propio"
                  onChange={(e) => setLimit(e.target.value)}
                />
              </label>
              <small>Si lo dejas vacío, usamos tu historial de envíos para detectar montos inusuales.</small>
              <button className="primary" disabled={busy}>
                Guardar preferencias
              </button>
            </form>
          )}
        </section>
      </div>
    </>
  );
}
