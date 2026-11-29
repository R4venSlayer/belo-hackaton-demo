import { useRef, useState, type FormEvent } from "react";
import { api, message } from "./api";

export type MessageDraft = {
  // Solo del chat del asistente: contacto guardado elegido y origen del borrador.
  destinatario_id?: string;
  origen?: "chat";
  datos: {
    monto: number | null;
    moneda: string | null;
    pais: string | null;
    nombre: string | null;
    clave: string | null;
    proposito: string | null;
    // §9.3/§9.4: cuenta desde la que se paga (opcional; la llenará el asistente en M4)
    moneda_pago?: string | null;
  };
  fuente: "gemini" | "local";
  respuesta?: string | null;
  senal: {
    nivel: string;
    explicacion: string | null;
    pregunta: string | null;
  } | null;
};

export function ClipboardAction({
  onDraft,
}: {
  onDraft: (draft: MessageDraft) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const generation = useRef(0);
  const edited = useRef(false);
  const submitting = useRef(false);
  const [text, setText] = useState("");
  const [hint, setHint] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function open() {
    const current = ++generation.current;
    edited.current = false;
    setText("");
    setError("");
    setHint("");
    dialog.current?.showModal();
    try {
      const content = await navigator.clipboard.readText();
      if (current === generation.current && !edited.current) {
        if (content.length > 4000)
          setHint(
            "El mensaje supera los 4.000 caracteres. Pega solo el pedido de envío.",
          );
        else setText(content);
      }
    } catch {
      if (current === generation.current)
        setHint("Pega el mensaje en el campo para continuar.");
    }
  }
  async function interpret(event: FormEvent) {
    event.preventDefault();
    if (submitting.current || !text.trim()) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    const current = generation.current;
    try {
      const draft = await api<MessageDraft>("/ia/interpretar-envio", {
        texto: text.trim(),
      });
      if (current === generation.current && dialog.current?.open) {
        dialog.current.close();
        onDraft(draft);
      }
    } catch (e) {
      if (current === generation.current) setError(message(e));
    } finally {
      if (current === generation.current) {
        submitting.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <>
      <button className="clipboard-button" onClick={open}>
        Pegar mensaje
      </button>
      <dialog
        className="paste-dialog"
        ref={dialog}
        aria-labelledby="paste-title"
        onClose={() => {
          ++generation.current;
          submitting.current = false;
          setBusy(false);
          setText("");
        }}
      >
        <form onSubmit={interpret}>
          <div className="kicker">Nuevo envío</div>
          <h2 id="paste-title">Preparar desde un mensaje</h2>
          <label>
            Mensaje recibido
            <textarea
              autoFocus
              rows={5}
              maxLength={4000}
              required
              disabled={busy}
              placeholder="Por ejemplo: Envíame 450 mil pesos a Colombia, mi llave es @maria."
              value={text}
              onChange={(e) => {
                edited.current = true;
                setText(e.target.value);
              }}
            />
          </label>
          {hint && <p role="status">{hint}</p>}
          <p>
            Al preparar el envío, el agente analiza este texto. Podrás revisar y
            corregir los datos antes de cotizar.
          </p>
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          <div className="send-actions">
            <button className="primary" disabled={busy || !text.trim()}>
              {busy ? "Interpretando…" : "Preparar envío"}
            </button>
            <button type="button" onClick={() => dialog.current?.close()}>
              Cancelar
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
