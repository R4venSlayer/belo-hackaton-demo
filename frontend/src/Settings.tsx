import { FormEvent, useEffect, useState } from "react";
import { api, date, message, User } from "./api";
import { Notice } from "./App";
import { countryName, time } from "./formato";

// §5.8 preferencias y §8.1, 8.2, 8.4 vinculación de Telegram.
type Prefs = { ocultar_montos_telegram: boolean; umbral_alerta_usd: number | null; idioma: string };
type Link = { vinculado: boolean; desde: string | null };

export function Settings({ user, onExit }: { user: User; onExit: () => void }) {
  const [prefs, setPrefs] = useState<Prefs>(),
    [limit, setLimit] = useState(""),
    [tg, setTg] = useState<Link>(),
    [invite, setInvite] = useState<{ enlace: string; expira_en: string } | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [saved, setSaved] = useState("");
  async function load() {
    const [p, t] = await Promise.all([api<Prefs>("/me/preferencias"), api<Link>("/telegram/estado")]);
    setPrefs(p);
    setLimit(p.umbral_alerta_usd === null ? "" : String(p.umbral_alerta_usd));
    setTg(t);
    if (t.vinculado) setInvite(null);
  }
  useEffect(() => {
    load().catch((e) => setError(message(e)));
  }, []);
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
              {invite ? (
                <>
                  <a className="primary button" href={invite.enlace} target="_blank" rel="noopener noreferrer">
                    Abrir Telegram
                  </a>
                  <small>
                    El enlace sirve una sola vez y vence a las {time(invite.expira_en)}.
                  </small>
                  <button disabled={busy} onClick={() => run(load)}>
                    Ya lo vinculé
                  </button>
                </>
              ) : (
                <button className="primary" disabled={busy} onClick={() => run(async () => {
                  setInvite(await api("/telegram/vincular", {}));
                })}>
                  Generar enlace
                </button>
              )}
            </>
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
