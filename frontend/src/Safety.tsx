import { FormEvent, useState } from "react";
import { api, ApiError, message } from "./api";
import { Notice } from "./App";

// §9.2: "¿Esto es estafa?". El texto no se guarda en el backend.
type Analysis = {
  veredicto: "probable_estafa" | "dudoso" | "sin_senales";
  tipo: string | null;
  senales: string[];
  que_hacer: string;
};
const verdicts: Record<string, string> = {
  probable_estafa: "Probable estafa",
  dudoso: "Dudoso: verifica antes de actuar",
  sin_senales: "Sin señales de estafa",
};
const kinds: Record<string, string> = {
  falso_familiar: "Falso familiar",
  falso_soporte: "Falso soporte",
  falso_reclutador: "Falsa oferta de trabajo",
  inversion_falsa: "Inversión falsa",
  falso_vendedor: "Falso vendedor",
  cuenta_tomada: "Cuenta robada",
};
// Respaldo del cliente si el servicio de IA no responde (§9.2: 503 servicio_no_disponible).
const fallback =
  "No pudimos analizar el mensaje ahora. Mientras tanto: no envíes dinero ni compartas códigos por un pedido urgente, y verifica a la persona llamándola a un número que ya tengas.";

export function Safety() {
  const [text, setText] = useState(""),
    [result, setResult] = useState<Analysis | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function check(e: FormEvent) {
    e.preventDefault();
    if (busy || !text.trim()) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api<Analysis>("/ia/analizar-estafa", { texto: text.trim() }));
    } catch (err) {
      setError(err instanceof ApiError && err.code === "servicio_no_disponible" ? fallback : message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="heading">
        <div className="kicker">Radar</div>
        <h1>¿Esto es estafa?</h1>
      </div>
      <div className="grid">
        <section className="panel">
          <form onSubmit={check}>
            <label>
              Pega el mensaje que recibiste
              <textarea
                rows={6}
                maxLength={4000}
                required
                value={text}
                disabled={busy}
                placeholder="Por ejemplo: Mamá, cambié de número. Necesito que me transfieras hoy…"
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <Notice text={error} />
            <button className="primary" disabled={busy || !text.trim()}>
              {busy ? "Analizando…" : "Analizar mensaje"}
            </button>
          </form>
        </section>
        <aside className="summary safetyNote">
          {result ? (
            <div className={"verdict " + result.veredicto} role="status">
              <div className="kicker">{result.tipo ? kinds[result.tipo] || result.tipo : "Resultado"}</div>
              <h2>{verdicts[result.veredicto]}</h2>
              {result.senales.length > 0 && (
                <ul>
                  {result.senales.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              )}
              <p>
                <strong>Qué hacer:</strong> {result.que_hacer}
              </p>
            </div>
          ) : (
            <>
              <div className="kicker">Cómo funciona</div>
              <p>
                El agente revisa el mensaje en busca de patrones de estafa conocidos y te explica por qué. El texto no
                se guarda.
              </p>
              <p>La decisión siempre es tuya.</p>
            </>
          )}
        </aside>
      </div>
    </>
  );
}
