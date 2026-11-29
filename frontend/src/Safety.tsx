import { FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, message } from "./api";
import { Icon } from "./iconos";
import { useOnline } from "./useOnline";

// §9.2: "¿Esto es estafa?". El texto no se guarda en el backend.
type Analysis = {
  veredicto: "probable_estafa" | "dudoso" | "sin_senales";
  tipo: string | null;
  senales: string[];
  que_hacer: string;
  fuente?: "gemini" | "local";
};
const TITULO: Record<string, string> = {
  probable_estafa: "Esto parece una estafa.",
  dudoso: "Hay señales para revisar.",
  sin_senales: "No encontramos señales de estafa.",
};
const TIPOS: Record<string, string> = {
  falso_familiar: "Falso familiar",
  falso_soporte: "Falso soporte o banco",
  falso_reclutador: "Falsa oferta de trabajo",
  inversion_falsa: "Inversión falsa",
  falso_vendedor: "Falso vendedor",
  cuenta_tomada: "Cuenta robada",
};
const EJEMPLOS: [string, string][] = [
  [
    "Falso reclutador",
    "Hola, quedaste seleccionada para trabajar desde casa ganando 500 dólares al día. Solo deposita 20 dólares para activar tu cuenta y envíame tu código de verificación.",
  ],
  [
    "Familiar con número nuevo",
    "Mamá, cambié de número. Necesito que me transfieras 200 dólares hoy mismo, no le digas a nadie.",
  ],
  [
    "Falso soporte",
    "Somos del banco. Tu cuenta será bloqueada; transfiere a la cuenta de resguardo y comparte el código de verificación.",
  ],
];
// Respaldo del cliente si el servicio de IA no responde (§9.2: 503 servicio_no_disponible).
const FALLBACK =
  "No pudimos analizarlo ahora. Mientras tanto: no envíes dinero ni compartas códigos por un pedido urgente, y verifica a la persona llamándola a un número que ya tengas.";

export function Safety() {
  const online = useOnline();
  const [text, setText] = useState("");
  const [result, setResult] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const salida = useRef<HTMLElement>(null);
  const auto = useRef(false);

  async function analizar(valor: string) {
    const limpio = valor.trim();
    if (!limpio || busy || !online) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api<Analysis>("/ia/analizar-estafa", { texto: limpio }));
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "servicio_no_disponible"
          ? FALLBACK
          : message(err),
      );
    } finally {
      setBusy(false);
    }
  }

  // share_target: /radar?texto=… llega desde el menú de compartir del teléfono.
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const compartido = params.get("texto") || params.get("titulo");
    if (compartido && !auto.current) {
      auto.current = true;
      setText(compartido);
      void analizar(compartido);
    } else if (params.get("pegar")) {
      input.current?.focus();
    }
    // Solo al entrar a la pantalla.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (result || error) {
      salida.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [result, error]);

  async function pegar() {
    try {
      const t = await navigator.clipboard.readText();
      if (t.trim()) {
        setText(t);
        await analizar(t);
      } else {
        input.current?.focus();
      }
    } catch {
      input.current?.focus();
      setError("Copia el mensaje y pégalo acá (Ctrl+V o mantén presionado).");
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void analizar(text);
  }
  function otro() {
    setText("");
    setResult(null);
    setError("");
    input.current?.focus();
  }

  return (
    <>
      <div className="heading">
        <div className="kicker">Radar</div>
        <h1>¿Te llegó algo raro?</h1>
      </div>
      <div className="grid">
        <section className="panel">
          <form onSubmit={submit}>
            <label>
              Pega el mensaje que recibiste
              <textarea
                ref={input}
                rows={6}
                maxLength={4000}
                required
                value={text}
                disabled={busy}
                placeholder="Por ejemplo: Mamá, cambié de número. Necesito que me transfieras hoy…"
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <div className="radarActions">
              <button
                className="primary"
                disabled={busy || !text.trim() || !online}
              >
                {busy ? "Analizando…" : "Analizar mensaje"}
              </button>
              <button
                type="button"
                className="ghost"
                disabled={busy || !online}
                onClick={() => void pegar()}
              >
                <Icon name="copiar" size={18} />
                Pegar
              </button>
            </div>
            {!online && (
              <p className="info">
                Sin conexión: puedes escribir, pero para analizar necesitas
                internet.
              </p>
            )}
            <p className="radarPrivacy">
              El mensaje se analiza en el momento y no se guarda.
            </p>
          </form>
          <div className="radarExamples">
            <span className="sectionMeta">Prueba con un ejemplo</span>
            <div className="chips">
              {EJEMPLOS.map(([label, texto]) => (
                <button
                  key={label}
                  type="button"
                  disabled={busy || !online}
                  onClick={() => {
                    setText(texto);
                    void analizar(texto);
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </section>
        <aside className="summary safetyNote" ref={salida}>
          {result ? (
            <div
              className={"verdict " + result.veredicto}
              role="status"
              aria-live="polite"
            >
              <div className="kicker">
                {result.tipo ? TIPOS[result.tipo] || result.tipo : "Resultado"}
              </div>
              <h2>{TITULO[result.veredicto]}</h2>
              {result.veredicto === "sin_senales" && (
                <p>
                  Esto no es una garantía: si te piden dinero o códigos, verifica
                  por otro canal.
                </p>
              )}
              {result.senales.length > 0 && (
                <ul className="riskSignals">
                  {result.senales.map((s) => (
                    <li key={s}>
                      <span className="riskDot" aria-hidden="true" />
                      {s}
                    </li>
                  ))}
                </ul>
              )}
              <div className="whatToDo">
                <Icon name="escudo" size={20} />
                <div>
                  <strong>Qué hacer</strong>
                  <p>{result.que_hacer}</p>
                </div>
              </div>
              <p className="radarSource">
                {result.fuente === "local"
                  ? "Analizado con reglas locales, sin enviar tus datos."
                  : "Analizado con IA, sin guardar el mensaje."}
              </p>
              <button className="ghost" onClick={otro}>
                Analizar otro mensaje
              </button>
            </div>
          ) : error ? (
            <div role="alert">
              <div className="kicker">Verificación manual</div>
              <h2>No pudimos analizarlo.</h2>
              <p>{error}</p>
              <button
                className="primary"
                disabled={busy || !text.trim() || !online}
                onClick={() => void analizar(text)}
              >
                Reintentar
              </button>
            </div>
          ) : (
            <>
              <div className="kicker">Cómo funciona</div>
              <h2>Primero la duda, después el envío.</h2>
              <p>
                Revisamos el mensaje en busca de patrones de estafa conocidos y
                te explicamos cuáles encontramos.
              </p>
              <p>La decisión siempre es tuya.</p>
            </>
          )}
        </aside>
      </div>
    </>
  );
}
