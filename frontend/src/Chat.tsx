import { FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, date, go, message, money } from "./api";
import { month, percent } from "./formato";
import { Icon } from "./iconos";
import { useOnline } from "./useOnline";
import type { MessageDraft } from "./ClipboardAction";
import { pct, type Loan, type Profile } from "./Credit";
import type { Fund, Holdings } from "./Invest";

/*
 * Asistente flotante (§9.4). El backend conoce la conversación, el borrador y el contexto de la cuenta; decide la
 * respuesta y UNA acción. Aquí se muestran las cifras de /api/me/* (§9.1), se revisan mensajes (§9.2) y, con el borrador
 * completo y aceptado por la persona, se abre el formulario de envío, donde ella cotiza y confirma (§7).
 * El asistente nunca evalúa ni confirma envíos. En crédito e inversiones (§13, §14) solo consulta, simula y prepara
 * borradores: la persona pide, acepta, paga, suscribe o rescata en su pantalla.
 */
type Slots = {
  monto: number | null;
  moneda: string | null;
  pais: string | null;
  destinatario_id: string | null;
  nombre: string | null;
  clave: string | null;
  proposito: string | null;
};
type Reply = {
  respuesta: string | null;
  accion: {
    tipo: "ninguna" | "consulta" | "envio" | "pantalla" | "estafa" | "inversion";
    herramienta?: string;
    parametros?: Record<string, string | number>;
    pantalla?: string;
    texto?: string | null;
    inversion?: { fondo: string; nombre: string; tipo: string; monto: number | null; fuera_de_perfil: boolean };
  };
  borrador: Slots | null;
  faltan: string[];
  opciones: { id: string; nombre: string; pais: string }[];
  senal: { nivel: string; explicacion: string | null; pregunta: string | null } | null;
  fuente: "gemini" | "local";
};
type Action = { label: string; run: () => void };
type Msg = { from: "bot" | "me"; text: string; lines?: string[]; actions?: Action[]; tone?: "warn" };
type Tool = { herramienta: string | null; parametros?: Record<string, string | number> };
type Turn = { rol: "persona" | "asistente"; texto: string };

const COUNTRIES: Record<string, string> = {
  AR: "Argentina",
  BO: "Bolivia",
  BR: "Brasil",
  CL: "Chile",
  CO: "Colombia",
  PE: "Perú",
};
const SCREENS: Record<string, [string, string]> = {
  inicio: ["/", "Inicio"],
  enviar: ["/enviar", "Enviar"],
  historial: ["/historial", "Historial"],
  dinero: ["/dinero", "Mi dinero"],
  seguridad: ["/seguridad", "¿Es estafa?"],
  ajustes: ["/ajustes", "Ajustes"],
  credito: ["/credito", "Crédito"],
  inversiones: ["/inversiones", "Inversiones"],
};
const HELLO =
  "Hola, soy tu asistente de Mándale. Te ayudo con tu dinero, tus envíos, tu crédito, tus inversiones y la app. ¿En qué te ayudo?";
const day = (d: string) => date(d);

export function Chat({
  open,
  onOpenChange,
  onDraft,
  onClose,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDraft: (d: MessageDraft) => void;
  onClose?: () => void;
}) {
  const online = useOnline();
  const [msgs, setMsgs] = useState<Msg[]>([{ from: "bot", text: HELLO }]),
    [text, setText] = useState(""),
    [busy, setBusy] = useState(false),
    [mode, setMode] = useState<"" | "estafa">("");
  const draft = useRef<Slots | null>(null),
    signal = useRef<Reply["senal"]>(null),
    history = useRef<Turn[]>([]),
    list = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
  }, [msgs, busy]);
  useEffect(() => {
    if (!open) return;
    input.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onOpenChange(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, onOpenChange]);
  // Diálogo modal: el foco no sale del panel mientras está abierto.
  useEffect(() => {
    if (!open) return;
    const panel = document.getElementById("asistente");
    if (!panel) return;
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const lista = [
        ...panel.querySelectorAll<HTMLElement>(
          'button:not([disabled]), textarea:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      ].filter((el) => el.offsetParent !== null);
      if (!lista.length) return;
      const primero = lista[0];
      const ultimo = lista[lista.length - 1];
      if (e.shiftKey && document.activeElement === primero) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && document.activeElement === ultimo) {
        e.preventDefault();
        primero.focus();
      }
    };
    panel.addEventListener("keydown", onTab);
    return () => panel.removeEventListener("keydown", onTab);
  }, [open]);

  // Lo que dice el asistente también va al historial que recibe el backend (solo texto visible, sin cifras de la app).
  const say = (m: Omit<Msg, "from">, remember = true) => {
    setMsgs((old) => [...old, { from: "bot", ...m }]);
    if (remember) history.current.push({ rol: "asistente", texto: m.text });
  };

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
          text: `En ${month(r.mes)}:`,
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
                    `${date(m.fecha)} · ${m.descripcion}: ${m.monto > 0 ? "+" : ""}${money(m.monto, m.moneda)}`,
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
                text: `Guardaste ${money(r.guardado_usd, "USD")} usando ${money(r.pesos_usados, r.moneda_local)}. Hoy valen ${money(r.valor_hoy_local, r.moneda_local)}: ${r.diferencia_pct >= 0 ? "+" : ""}${percent(r.diferencia_pct)}.`,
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
      case "credito_perfil": {
        const r = await api<Profile>("/credito/perfil");
        say({
          text:
            r.limite > 0
              ? `Te prestamos hasta ${money(r.limite, r.moneda)} (categoría ${r.categoria}). Esto es lo que más pesa:`
              : `Por ahora no tenemos un crédito para ti: ${r.motivo?.mensaje || "revisa cómo mejorar tu perfil"}`,
          lines: [
            ...r.factores.filter((f) => f.puntos !== 0).map((f) => `${f.explicacion} (${f.puntos > 0 ? "+" : ""}${f.puntos})`),
            ...r.como_mejorar.map((t) => "Para mejorar: " + t),
          ],
          actions: [{ label: "Ir a Crédito", run: () => go("/credito") }],
        });
        return true;
      }
      case "simular_credito": {
        if (!p.monto) {
          say({ text: "¿Cuánto quieres pedir y a cuántos meses? Por ejemplo: «500 a 6 meses»." });
          return true;
        }
        const plazo = Number(p.plazo_meses || 6);
        try {
          const r = await api<{
            moneda: string;
            cuota: number;
            cft: number;
            tea: number;
            total_a_pagar: number;
            monto_neto: number;
          }>("/credito/simular", { monto: p.monto, plazo_meses: plazo });
          say({
            text: `Si pides ${money(Number(p.monto), r.moneda)} a ${plazo} meses (es una simulación, no se pidió nada):`,
            lines: [
              `Cuota de ${money(r.cuota, r.moneda)}`,
              `Recibes ${money(r.monto_neto, r.moneda)} y pagas ${money(r.total_a_pagar, r.moneda)} en total`,
              `CFT ${pct(r.cft)} (TEA ${pct(r.tea)})`,
            ],
            actions: [
              {
                label: "Revisar en Crédito",
                run: () => go(`/credito?monto=${p.monto}&plazo=${plazo}`),
              },
            ],
          });
        } catch (e) {
          if (!(e instanceof ApiError) || e.status !== 409) throw e;
          say({ text: e.message, actions: [{ label: "Ver mi perfil de crédito", run: () => go("/credito") }] });
        }
        return true;
      }
      case "mis_creditos": {
        const r = await api<{ creditos: Loan[] }>("/creditos");
        const activos = r.creditos.filter((c) => c.estado === "vigente" || c.estado === "en_mora");
        if (!activos.length) {
          say({ text: "No tienes créditos activos.", actions: [{ label: "¿Cuánto me prestan?", run: () => void send("¿Cuánto me prestan?") }] });
          return true;
        }
        say({
          tone: activos.some((c) => c.estado === "en_mora") ? "warn" : undefined,
          text: activos.length === 1 ? "Tu crédito:" : "Tus créditos:",
          lines: activos.flatMap((c) => [
            ...(c.estado === "en_mora"
              ? [`Tienes ${money(c.deuda_vencida, c.moneda)} vencidos hace ${c.dias_atraso} días`]
              : []),
            ...(c.proxima_cuota
              ? [`Cuota ${c.proxima_cuota.numero} de ${c.plazo_meses}: ${money(c.proxima_cuota.total, c.moneda)} · vence ${day(c.proxima_cuota.vencimiento)}`]
              : []),
            `Saldo de capital: ${money(c.saldo_capital, c.moneda)}`,
          ]),
          actions: [{ label: "Pagar en Crédito", run: () => go("/credito") }],
        });
        return true;
      }
      case "fondos": {
        const r = await api<{ perfil_inversor: string | null; fondos: Fund[] }>("/fondos");
        say({
          text: `Estos son los fondos${r.perfil_inversor ? ` (tu perfil es ${r.perfil_inversor})` : ""}. Lo pasado no garantiza el futuro:`,
          lines: r.fondos.map(
            (f) =>
              `${f.nombre}: ${f.rendimiento_1a === null ? "—" : pct(f.rendimiento_1a)} en el último año · riesgo ${f.riesgo} de 5` +
              (f.compatible_con_perfil === false ? " · más riesgoso que tu perfil" : ""),
          ),
          actions: [{ label: "Ver fondos", run: () => go("/inversiones") }],
        });
        return true;
      }
      case "mis_inversiones": {
        const r = await api<Holdings>("/me/inversiones");
        say(
          r.posiciones.length || r.ordenes_pendientes.length
            ? {
                text: `Tus inversiones valen ${money(r.total_usd, "USD")}:`,
                lines: [
                  ...r.posiciones.map(
                    (x) => `${x.nombre}: ${money(x.valorizacion, "USD")} (${x.ganancia >= 0 ? "+" : ""}${money(x.ganancia, "USD")})`,
                  ),
                  ...(r.ordenes_pendientes.length ? [`${r.ordenes_pendientes.length} orden(es) en curso`] : []),
                  ...(r.por_liquidar_usd > 0 ? [`Por liquidar: ${money(r.por_liquidar_usd, "USD")}`] : []),
                ],
                actions: [{ label: "Ir a Inversiones", run: () => go("/inversiones") }],
              }
            : { text: "Todavía no tienes inversiones.", actions: [{ label: "Ver fondos", run: () => go("/inversiones") }] },
        );
        return true;
      }
    }
    return false;
  }

  // ---------- Inversiones: borrador que la persona revisa y confirma en la pantalla (§14) ----------
  function invest(o: NonNullable<Reply["accion"]["inversion"]>) {
    const q = new URLSearchParams({ fondo: o.fondo, tipo: o.tipo });
    if (o.monto) q.set("monto", String(o.monto));
    say(
      {
        text: "Borrador listo. Yo no invierto ni rescato: revísalo y confírmalo tú en Inversiones.",
        lines: [
          `${o.tipo === "suscripcion" ? "Invertir en" : "Rescatar de"} ${o.nombre}`,
          o.monto ? `Monto: ${money(o.monto, "USD")}` : "Monto: lo eliges en la pantalla",
        ],
        tone: o.fuera_de_perfil ? "warn" : undefined,
        actions: [{ label: "Revisar en Inversiones", run: () => go("/inversiones?" + q) }],
      },
      false,
    );
  }

  // ---------- Envíos: el asistente completa el borrador; la persona lo acepta y confirma en el formulario ----------
  function review(d: Slots) {
    say({
      text: "Revisa estos datos. Yo no envío nada: si están bien, abro el formulario para que cotices y confirmes tú.",
      lines: [
        `Monto: ${money(Number(d.monto), d.moneda || "")}`,
        `País: ${COUNTRIES[d.pais || ""] || d.pais}`,
        `Para: ${d.nombre}${d.destinatario_id ? " (contacto guardado)" : ""}`,
        ...(d.destinatario_id ? [] : [`Cuenta: ${d.clave}`]),
        ...(d.proposito ? [`Mensaje: ${d.proposito}`] : []),
      ],
      actions: [
        {
          label: "Sí, preparar el envío",
          run: () => {
            const ready = draft.current;
            if (!ready) return;
            draft.current = null;
            say({ text: "Listo. Revisa la cotización y confirma el envío en el formulario." });
            onDraft({
              datos: {
                monto: ready.monto,
                moneda: ready.moneda,
                pais: ready.pais,
                nombre: ready.nombre,
                clave: ready.clave,
                proposito: ready.proposito,
              },
              destinatario_id: ready.destinatario_id || undefined,
              senal: signal.current,
              fuente: "gemini",
              origen: "chat",
            });
            onOpenChange(false);
            onClose?.();
          },
        },
        {
          label: "Corregir algo",
          run: () => say({ text: "Dime qué cambio: por ejemplo, «son 300 dólares» o «la cuenta es …»." }),
        },
        {
          label: "Cancelar",
          run: () => {
            draft.current = null;
            say({ text: "Listo, descarté el borrador." });
          },
        },
      ],
    });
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
    if (!t || busy || !online) return;
    setMsgs((old) => [...old, { from: "me", text: t }]);
    setText("");
    setBusy(true);
    try {
      if (mode === "estafa") {
        // El mensaje sospechoso va directo al análisis (§9.2) y no al historial del asistente.
        setMode("");
        await scam(t);
        return;
      }
      history.current.push({ rol: "persona", texto: t });
      const r = await api<Reply>("/ia/asistente", {
        mensajes: history.current.slice(-12),
        borrador: draft.current,
      });
      const a = r.accion;
      if (a.tipo === "envio" && r.borrador) {
        draft.current = r.borrador;
        if (r.senal) {
          signal.current = r.senal;
          say({
            tone: "warn",
            text: "Antes de seguir: " + (r.senal.explicacion || "este pedido tiene señales de riesgo."),
            lines: r.senal.pregunta ? [r.senal.pregunta] : undefined,
          });
        }
        if (r.faltan.length)
          say({
            text: r.respuesta || "¿Me das el dato que falta?",
            actions: r.opciones.length
              ? r.opciones.map((o) => ({
                  label: `${o.nombre} · ${COUNTRIES[o.pais] || o.pais}`,
                  run: () => void send(`Para ${o.nombre} en ${COUNTRIES[o.pais] || o.pais}`),
                }))
              : undefined,
          });
        else review(r.borrador);
        return;
      }
      if (r.respuesta) say({ text: r.respuesta });
      if (a.tipo === "consulta") {
        await answer({ herramienta: a.herramienta || null, parametros: a.parametros });
        if (draft.current) say({ text: "Cuando quieras seguimos con tu envío." });
      } else if (a.tipo === "pantalla" && a.pantalla && SCREENS[a.pantalla]) {
        const [path, label] = SCREENS[a.pantalla];
        say({ text: "Abre la sección cuando quieras.", actions: [{ label: "Ir a " + label, run: () => go(path) }] }, false);
      } else if (a.tipo === "inversion" && a.inversion) {
        invest(a.inversion);
      } else if (a.tipo === "estafa") {
        if (a.texto) await scam(a.texto);
        else {
          setMode("estafa");
          if (!r.respuesta) say({ text: "Pega el mensaje que recibiste y lo reviso. No lo guardo." });
        }
      }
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
    { label: "¿Cuánto me prestan?", run: () => void send("¿Cuánto me prestan?") },
    { label: "Mis inversiones", run: () => void send("¿Cómo van mis inversiones?") },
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
      {open && (
        <>
          <div
            className="chatBackdrop"
            onClick={() => onOpenChange(false)}
            aria-hidden="true"
          />
          <section
            id="asistente"
            className="chatPanel"
            role="dialog"
            aria-modal="true"
            aria-label="Asistente de Mándale"
          >
            <header>
              <div>
                <strong>Asistente</strong>
                <small>
                  Consultas, simulaciones y borradores · no mueve dinero
                </small>
              </div>
              <button
                type="button"
                className="copyMini"
                aria-label="Cerrar asistente"
                onClick={() => onOpenChange(false)}
              >
                <Icon name="equis" size={20} />
              </button>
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
                      <button key={a.label} disabled={busy || !online} onClick={a.run}>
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
              disabled={busy || !online}
              aria-label="Mensaje para el asistente"
              placeholder={
                !online
                  ? "Sin conexión"
                  : mode === "estafa"
                    ? "Pega aquí el mensaje sospechoso"
                    : "Escribe tu consulta o tu envío"
              }
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(text);
                }
              }}
            />
            <button
              className="primary"
              disabled={busy || !text.trim() || !online}
              aria-label="Enviar mensaje"
            >
              <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                <path d="M4 12l16-8-6 8 6 8-16-8Z" fill="currentColor" />
              </svg>
            </button>
          </form>
          </section>
        </>
      )}
    </>
  );
}
