import { FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, Dest, message, money } from "./api";
import type { MessageDraft } from "./ClipboardAction";

/*
 * Asistente flotante. Responde consultas (§9.1 → /api/me/*), ayuda a completar los datos de un envío (§9.3) y revisa
 * mensajes sospechosos (§9.2). Nunca evalúa ni confirma envíos: con los datos completos y aceptados por la persona,
 * abre el formulario de envío, donde ella cotiza y confirma como siempre (§7).
 */
type Draft = MessageDraft & { destinatario_id?: string };
type Action = { label: string; run: () => void };
type Msg = { from: "bot" | "me"; text: string; lines?: string[]; actions?: Action[]; tone?: "warn" };
type Tool = { herramienta: string | null; parametros?: Record<string, string | number> };

const COUNTRIES: Record<string, string> = {
  AR: "Argentina",
  BO: "Bolivia",
  BR: "Brasil",
  CL: "Chile",
  CO: "Colombia",
  PE: "Perú",
};
const LOCAL_CURRENCY: Record<string, string> = { AR: "ARS", BO: "BOB", BR: "BRL", CL: "CLP", CO: "COP", PE: "PEN" };
const SEND_WORDS = /(mand|envi|enví|transf|gir[aá]|pas[aá]le|pag[aá]le|deposit)/i;
// Preguntas y verbos en pasado ("¿cuánto le mandé…?") son consultas, no pedidos de envío.
const QUESTION =
  /[?¿]|^\s*(y\s+)?(cu[aá]nto|cu[aá]l|qu[eé]|c[oó]mo|d[oó]nde|mis?|me sirvi)(?![a-záéíóúñ])|(mand[eé]|envi[eé]|gast[eé]|recib[ií]|ahorr[eé])(?![a-záéíóúñ])/i;
const HELP =
  "Puedo consultar tu saldo, tu resumen del mes, tus últimos movimientos, cuánto le enviaste a alguien o si te sirvió ahorrar en dólares. También te ayudo a preparar un envío o a revisar un mensaje sospechoso. Yo no envío dinero: tú confirmas cada envío.";
const plain = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/^(mi|a mi|para mi)\s+/, "")
    .trim();
const fmtMonth = (m: string) =>
  new Intl.DateTimeFormat("es-CO", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(m + "-01T12:00:00Z"));

const empty = (): Draft["datos"] => ({ monto: null, moneda: null, pais: null, nombre: null, clave: null, proposito: null });

export function Chat({ onDraft, onClose }: { onDraft: (d: Draft) => void; onClose?: () => void }) {
  const [open, setOpen] = useState(false),
    [msgs, setMsgs] = useState<Msg[]>([
      { from: "bot", text: "Hola, soy tu asistente de Mándale. ¿En qué te ayudo?" },
    ]),
    [text, setText] = useState(""),
    [busy, setBusy] = useState(false),
    [mode, setMode] = useState<"" | "estafa">("");
  const draft = useRef<Draft | null>(null),
    book = useRef<Dest[] | null>(null),
    list = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
  }, [msgs, busy]);
  useEffect(() => {
    if (!open) return;
    input.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open]);

  const say = (m: Omit<Msg, "from">) => setMsgs((old) => [...old, { from: "bot", ...m }]);

  async function recipients() {
    if (!book.current) book.current = (await api<{ destinatarios: Dest[] }>("/destinatarios")).destinatarios;
    return book.current;
  }

  // ---------- Consultas (§9.1): el LLM elige la herramienta; las cifras salen del backend ----------
  async function answer(t: Tool): Promise<boolean> {
    const p = t.parametros || {};
    switch (t.herramienta) {
      case "saldo": {
        const s = await api<{ total_usd: number; cuentas: { moneda: string; saldo: number; saldo_usd: number }[] }>(
          "/me/saldo",
        );
        say({
          text: `Tienes ${money(s.total_usd, "USD")} en total.`,
          lines: s.cuentas.map(
            (c) => money(c.saldo, c.moneda) + (c.moneda === "USD" ? "" : ` (≈ ${money(c.saldo_usd, "USD")})`),
          ),
        });
        return true;
      }
      case "resumen_mes": {
        const r = await api<{
          mes: string;
          recibido: number;
          n_recibidos: number;
          enviado: number;
          n_envios: number;
          gastado: number;
          n_gastos: number;
          comisiones: number;
        }>("/me/resumen" + (p.mes ? "?mes=" + p.mes : ""));
        say({
          text: `En ${fmtMonth(r.mes)}:`,
          lines: [
            `Recibiste ${money(r.recibido, "USD")} (${r.n_recibidos})`,
            `Enviaste ${money(r.enviado, "USD")} en ${r.n_envios} envíos, con ${money(r.comisiones, "USD")} de comisiones`,
            `Gastaste ${money(r.gastado, "USD")} (${r.n_gastos})`,
          ],
        });
        return true;
      }
      case "movimientos": {
        const q = new URLSearchParams({ limite: String(p.limite || 5) });
        if (p.categoria) q.set("categoria", String(p.categoria));
        const r = await api<{ movimientos: { descripcion: string; fecha: string; monto: number; moneda: string }[] }>(
          "/me/movimientos?" + q,
        );
        say(
          r.movimientos.length
            ? {
                text: "Tus últimos movimientos:",
                lines: r.movimientos.map(
                  (m) =>
                    `${new Date(m.fecha).toLocaleDateString("es-CO", { day: "numeric", month: "short" })} · ${m.descripcion}: ${m.monto > 0 ? "+" : ""}${money(m.monto, m.moneda)}`,
                ),
              }
            : { text: "No encontré movimientos con ese filtro." },
        );
        return true;
      }
      case "rendimiento": {
        const r = await api<{
          guardado_usd: number;
          pesos_usados: number;
          moneda_local: string;
          valor_hoy_local: number;
          diferencia_pct: number;
          supuesto: string;
        }>("/me/rendimiento");
        say(
          r.guardado_usd > 0
            ? {
                text: `Guardaste ${money(r.guardado_usd, "USD")} usando ${money(r.pesos_usados, r.moneda_local)}. Hoy valen ${money(r.valor_hoy_local, r.moneda_local)}: ${r.diferencia_pct >= 0 ? "+" : ""}${r.diferencia_pct}%.`,
                lines: [`Supuesto: ${r.supuesto}.`],
              }
            : { text: "Todavía no tienes ahorros en dólares para comparar." },
        );
        return true;
      }
      case "por_destinatario": {
        const q = new URLSearchParams();
        if (p.anio) q.set("anio", String(p.anio));
        if (p.destinatario) q.set("destinatario", String(p.destinatario));
        const r = await api<{
          ambiguo?: boolean;
          opciones?: string[];
          destinatario?: string;
          anio: number;
          total_usd?: number;
          n_envios?: number;
          comisiones_usd?: number;
          destinatarios?: { nombre: string; total_usd: number; n_envios: number }[];
        }>("/me/por-destinatario?" + q);
        if (r.ambiguo)
          say({
            text: "Tienes varios contactos con ese nombre. ¿A cuál te refieres?",
            actions: (r.opciones || []).map((o) => ({
              label: o,
              run: () => void send(`¿Cuánto le envié a ${o} en ${p.anio || new Date().getFullYear()}?`),
            })),
          });
        else if (r.destinatarios)
          say({
            text: `Tus envíos de ${r.anio}:`,
            lines: r.destinatarios.map((d) => `${d.nombre}: ${money(d.total_usd, "USD")} en ${d.n_envios} envíos`),
          });
        else
          say({
            text: r.n_envios
              ? `En ${r.anio} le enviaste ${money(r.total_usd || 0, "USD")} a ${r.destinatario} en ${r.n_envios} envíos (más ${money(r.comisiones_usd || 0, "USD")} de comisiones).`
              : `No encontré envíos a ${r.destinatario} en ${r.anio}.`,
          });
        return true;
      }
    }
    return false;
  }

  // ---------- Envíos (§9.3): completar datos; la persona confirma y la app hace el resto ----------
  function merge(base: Draft["datos"], extra: Draft["datos"]) {
    const out = { ...base };
    (Object.keys(out) as (keyof Draft["datos"])[]).forEach((k) => {
      if (out[k] === null && extra[k] !== null && extra[k] !== undefined) (out as Record<string, unknown>)[k] = extra[k];
    });
    return out;
  }
  async function match(d: Draft) {
    if (d.destinatario_id || !d.datos.nombre) return;
    const name = plain(d.datos.nombre);
    const found = (await recipients()).filter(
      (r) => plain(r.nombre) === name && (!d.datos.pais || r.pais === d.datos.pais),
    );
    if (found.length === 1) {
      d.destinatario_id = found[0].id;
      d.datos.nombre = found[0].nombre;
      d.datos.pais = found[0].pais;
    }
  }
  function missing(d: Draft) {
    const x = d.datos;
    if (x.monto === null) return "¿Cuánto quieres enviar?";
    if (!x.pais) return "¿A qué país va el dinero?";
    if (!d.destinatario_id && !x.nombre) return "¿A quién se lo envías? Puede ser un contacto que ya tengas.";
    if (!d.destinatario_id && !x.clave)
      return `No tienes a ${x.nombre} entre tus contactos de ${COUNTRIES[x.pais] || x.pais}. ¿Cuál es su cuenta o llave?`;
    if (!x.moneda) return `¿El monto es en dólares (USD) o en ${LOCAL_CURRENCY[x.pais] || "moneda local"}?`;
    return "";
  }
  function review(d: Draft) {
    const x = d.datos;
    say({
      text: "Revisa estos datos. Yo no envío nada: si están bien, abro el formulario para que cotices y confirmes tú.",
      lines: [
        `Monto: ${money(Number(x.monto), x.moneda || "")}`,
        `País: ${COUNTRIES[x.pais || ""] || x.pais}`,
        `Para: ${x.nombre}${d.destinatario_id ? " (contacto guardado)" : ""}`,
        ...(d.destinatario_id ? [] : [`Cuenta: ${x.clave}`]),
        ...(x.proposito ? [`Mensaje: ${x.proposito}`] : []),
      ],
      actions: [
        {
          label: "Sí, preparar el envío",
          run: () => {
            const ready = draft.current;
            draft.current = null;
            if (!ready) return;
            say({ text: "Listo. Revisa la cotización y confirma el envío en el formulario." });
            onDraft({ ...ready, origen: "chat" });
            setOpen(false);
            onClose?.();
          },
        },
        {
          label: "Corregir algo",
          run: () => say({ text: "Dime qué cambio: por ejemplo, «son 300 dólares» o «la cuenta es …»." }),
        },
        { label: "Cancelar", run: () => ((draft.current = null), say({ text: "Listo, descarté el borrador." })) },
      ],
    });
  }
  async function fill(t: string, fresh: boolean) {
    const r = await api<MessageDraft>("/ia/interpretar-envio", { texto: t });
    const x = r.datos;
    if (fresh && x.monto === null && !x.nombre && !x.clave) {
      // No es un pedido de envío: avisa si el texto tiene señales de estafa o explica qué sabe hacer.
      if (r.senal && r.senal.nivel !== "bajo")
        say({
          tone: "warn",
          text: r.senal.explicacion || "Este mensaje tiene señales de riesgo.",
          lines: r.senal.pregunta ? [r.senal.pregunta] : undefined,
        });
      else say({ text: HELP });
      return;
    }
    const base: Draft = fresh || !draft.current ? { ...r, datos: empty() } : draft.current;
    // Una corrección reemplaza lo que la persona dice explícitamente; lo que no menciona se conserva.
    const datos = fresh ? merge(empty(), r.datos) : { ...base.datos };
    if (!fresh)
      (Object.keys(r.datos) as (keyof Draft["datos"])[]).forEach((k) => {
        if (r.datos[k] !== null && r.datos[k] !== undefined) (datos as Record<string, unknown>)[k] = r.datos[k];
      });
    const d: Draft = { ...base, datos, senal: r.senal ?? base.senal, fuente: r.fuente };
    if (!fresh && (r.datos.nombre || r.datos.clave)) delete d.destinatario_id;
    await match(d);
    draft.current = d;
    if (d.senal && d.senal.nivel !== "bajo")
      say({
        tone: "warn",
        text: "Antes de seguir: " + (d.senal.explicacion || "este pedido tiene señales de riesgo."),
        lines: d.senal.pregunta ? [d.senal.pregunta] : undefined,
      });
    const ask = missing(d);
    if (ask) say({ text: (r.respuesta && fresh ? r.respuesta + " " : "") + ask });
    else review(d);
  }

  // ---------- Mensajes sospechosos (§9.2) ----------
  async function scam(t: string) {
    try {
      const r = await api<{ veredicto: string; senales: string[]; que_hacer: string }>("/ia/analizar-estafa", {
        texto: t,
      });
      const title = {
        probable_estafa: "Esto parece una estafa.",
        dudoso: "Hay señales dudosas.",
        sin_senales: "No veo señales de estafa.",
      }[r.veredicto];
      say({ tone: r.veredicto === "sin_senales" ? undefined : "warn", text: title || r.veredicto, lines: [...r.senales, "Qué hacer: " + r.que_hacer] });
    } catch (e) {
      if (e instanceof ApiError && e.code === "servicio_no_disponible")
        say({
          text: "No pude analizarlo ahora. Por si acaso: no envíes dinero ni compartas códigos por un pedido urgente, y verifica llamando a un número que ya tengas.",
        });
      else throw e;
    }
  }

  async function send(raw: string) {
    const t = raw.trim();
    if (!t || busy) return;
    setMsgs((old) => [...old, { from: "me", text: t }]);
    setText("");
    setBusy(true);
    try {
      if (mode === "estafa") {
        setMode("");
        await scam(t);
        return;
      }
      // Primero se intenta como consulta, salvo un pedido de envío claro ("mandale 200 a…").
      if (QUESTION.test(t) || !SEND_WORDS.test(t)) {
        let tool: Tool = { herramienta: null };
        try {
          tool = await api<Tool>("/ia/interpretar", { texto: t });
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "servicio_no_disponible")) throw e;
        }
        if (await answer(tool)) {
          if (draft.current)
            say({ text: "Sigo con tu envío cuando quieras. " + (missing(draft.current) || "¿Confirmas los datos de arriba?") });
          return;
        }
      }
      // Con un borrador abierto, el mensaje completa o corrige ese envío.
      await fill(t, !draft.current);
    } catch (e) {
      say({ tone: "warn", text: message(e) });
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    void send(text);
  }
  const chips: Action[] = [
    { label: "Mi saldo", run: () => void send("¿Cuál es mi saldo?") },
    { label: "Resumen del mes", run: () => void send("¿Cuánto gasté este mes?") },
    { label: "Enviar dinero", run: () => say({ text: "¿A quién, cuánto y a qué país? Por ejemplo: «200 dólares a Mamá en Bolivia»." }) },
    {
      label: "¿Es estafa?",
      run: () => {
        setMode("estafa");
        say({ text: "Pega el mensaje que recibiste y lo reviso. No lo guardo." });
      },
    },
  ];

  return (
    <>
      <button
        className={"chatFab" + (open ? " open" : "")}
        aria-label={open ? "Cerrar asistente" : "Abrir asistente"}
        aria-expanded={open}
        aria-controls="asistente"
        onClick={() => setOpen(!open)}
      >
        {open ? "✕" : "💬"}
      </button>
      {open && (
        <section id="asistente" className="chatPanel" role="dialog" aria-label="Asistente de Mándale">
          <header>
            <strong>Asistente</strong>
            <small>Consultas y ayuda con envíos · no mueve dinero</small>
          </header>
          <div className="chatLog" ref={list} aria-live="polite">
            {msgs.map((m, i) => (
              <div key={i} className={"bubble " + m.from + (m.tone ? " " + m.tone : "")}>
                <p>{m.text}</p>
                {m.lines && (
                  <ul>
                    {m.lines.map((l, j) => (
                      <li key={j}>{l}</li>
                    ))}
                  </ul>
                )}
                {m.actions && i === msgs.length - 1 && (
                  <div className="chips">
                    {m.actions.map((a) => (
                      <button key={a.label} disabled={busy} onClick={a.run}>
                        {a.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {busy && (
              <div className="bubble bot typing" role="status">
                <p>Pensando…</p>
              </div>
            )}
          </div>
          {msgs.length === 1 && (
            <div className="chips start">
              {chips.map((a) => (
                <button key={a.label} disabled={busy} onClick={a.run}>
                  {a.label}
                </button>
              ))}
            </div>
          )}
          <form onSubmit={submit}>
            <textarea
              ref={input}
              rows={1}
              maxLength={4000}
              value={text}
              disabled={busy}
              aria-label="Mensaje para el asistente"
              placeholder={mode === "estafa" ? "Pega aquí el mensaje sospechoso" : "Escribe tu consulta o tu envío"}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(text);
                }
              }}
            />
            <button className="primary" disabled={busy || !text.trim()} aria-label="Enviar mensaje">
              ➤
            </button>
          </form>
        </section>
      )}
    </>
  );
}
