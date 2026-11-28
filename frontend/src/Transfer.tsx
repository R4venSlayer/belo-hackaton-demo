import { FormEvent, useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  Country,
  date,
  Dest,
  go,
  message,
  methods,
  money,
  Op,
  paths,
  Quote,
  records,
  remember,
  states,
  User,
} from "./api";
import type { MessageDraft } from "./ClipboardAction";
import { Notice, Status } from "./App";

const available: Record<string, string[]> = {
  CO: ["billetera"],
  PE: ["cuenta_bancaria"],
  AR: ["cuenta_bancaria", "billetera"],
  CL: ["cuenta_bancaria"],
  BO: ["billetera", "cuenta_bancaria", "qr"],
  BR: ["cuenta_bancaria"],
};
const hints: Record<string, string> = {
  CO: "Llave Bre-B (celular, correo, cédula o @llave)",
  PE: "CCI de 20 dígitos",
  CL: "RUT con dígito verificador",
  BR: "Clave Pix",
  AR: "CBU, CVU o alias",
  BO: "Celular de billetera o número de cuenta",
};
const purposes: Record<string, string> = {
  familia: "Apoyo familiar",
  compra: "Compra",
  servicio: "Pago de un servicio",
  trabajo: "Trabajo",
  inversion: "Inversión",
  pedido_por_mensaje: "Pedido por mensaje",
};
export function Line({ name, value }: { name: string; value: string }) {
  return (
    <div className="line">
      <span>{name}</span>
      <strong>{value}</strong>
    </div>
  );
}
function Back({ onClick }: { onClick: () => void }) {
  return (
    <button className="back" onClick={onClick}>
      ‹　Volver
    </button>
  );
}
export function Send({
  user,
  draft,
}: {
  user: User;
  draft: MessageDraft | null;
}) {
  const oldId = new URLSearchParams(location.search).get("revisar"),
    prev = records(user.id).find((x) => x.id === oldId);
  const [countries, setCountries] = useState<Country[]>([]),
    [book, setBook] = useState<Dest[]>([]),
    [country, setCountry] = useState(draft ? draft.datos.pais || "" : "CO"),
    [dest, setDest] = useState<Dest | null>(null);
  const [amount, setAmount] = useState(
      draft
        ? (draft.datos.monto?.toLocaleString("es-CO", {
            useGrouping: false,
            maximumFractionDigits: 6,
          }) ?? "")
        : prev?.amount || "450.000",
    ),
    [name, setName] = useState(draft?.datos.nombre || ""),
    [account, setAccount] = useState(draft?.datos.clave || ""),
    [method, setMethod] = useState(
      available[country]?.[0] || "cuenta_bancaria",
    ),
    [selected, setSelected] = useState(""),
    // Una cuenta escrita en el chat del asistente no cuenta como pegada (R9).
    [pasted, setPasted] = useState(
      Boolean(draft?.datos.clave) && draft?.origen !== "chat",
    ),
    [note, setNote] = useState(draft?.datos.proposito || "");
  const [mode, setMode] = useState(
    draft
      ? draft.datos.moneda === "USD"
        ? "envia"
        : draft.datos.moneda && draft.datos.pais
          ? "recibe"
          : ""
      : prev?.modo || "recibe",
  );
  const [quote, setQuote] = useState<Quote | null>(null),
    [route, setRoute] = useState(""),
    [top, setTop] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [field, setField] = useState(""),
    [retry, setRetry] = useState(0);
  const lock = useRef(false),
    input = useRef<HTMLInputElement>(null),
    key = useRef(crypto.randomUUID()),
    // §7.3: veces que la persona salió de la app y volvió desde que abrió "Enviar" (regla R5)
    tabs = useRef(0),
    created = useRef("");
  useEffect(() => {
    let away = document.visibilityState === "hidden";
    const watch = () => {
      if (document.visibilityState === "hidden") away = true;
      else if (away) {
        away = false;
        tabs.current += 1;
      }
    };
    document.addEventListener("visibilitychange", watch);
    return () => document.removeEventListener("visibilitychange", watch);
  }, []);
  useEffect(() => {
    let live = true;
    Promise.all([
      api<{ paises: Country[] }>("/catalogos"),
      api<{ destinatarios: Dest[] }>("/destinatarios"),
    ])
      .then(([c, d]) => {
        if (!live) return;
        setCountries(c.paises);
        setBook(d.destinatarios);
        const initial = d.destinatarios.find(
          (x) => x.id === (draft?.destinatario_id || prev?.dest),
        );
        if (initial) {
          setCountry(initial.pais);
          setSelected(initial.id);
          setMethod(initial.metodo);
        }
        setError("");
      })
      .catch((e) => {
        if (live) setError(message(e));
      });
    return () => {
      live = false;
    };
  }, [retry, prev?.dest, draft?.destinatario_id]);
  const currency =
    countries.find((p) => p.codigo === country)?.moneda_local || "—";
  const selectedDest = book.find((d) => d.id === selected),
    options = available[country] || ["cuenta_bancaria"];
  async function review(e: FormEvent) {
    e.preventDefault();
    if (lock.current) return;
    setError("");
    setField("");
    const raw = amount.trim();
    const normalized = raw.replace(/\./g, "").replace(",", ".");
    if (
      !/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,6})?$/.test(raw) ||
      !/[1-9]/.test(normalized)
    ) {
      setError("Ingresa un monto mayor que cero. Usa coma para los decimales.");
      return;
    }
    lock.current = true;
    setBusy(true);
    try {
      let d = selectedDest;
      if (!d) {
        try {
          d = await api<Dest>("/destinatarios", {
            nombre: name,
            pais: country,
            metodo: method,
            identificador: account,
            pego_identificador: pasted,
          });
        } catch (e) {
          if (e instanceof ApiError && e.details.identificador) {
            setField(String(e.details.identificador));
            input.current?.focus();
            return;
          }
          throw e;
        }
        created.current = d.id;
        setBook((list) => [d!, ...list.filter((x) => x.id !== d!.id)]);
        setSelected(d.id);
      }
      setDest(d);
      const q = await api<Quote>("/envios/cotizar", {
        destinatario_id: d.id,
        monto: normalized,
        modo: mode,
      });
      setRoute(
        (
          q.rutas.find((r) => r.recomendada && r.disponible !== false) ||
          q.rutas.find((r) => r.disponible !== false)
        )?.ruta || "",
      );
      setQuote(q);
      setTop(false);
      key.current = crypto.randomUUID();
      window.scrollTo(0, 0);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  async function evaluate() {
    if (lock.current || !quote || !dest) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const op = await api<Op>("/envios/evaluar", {
        destinatario_id: dest.id,
        monto_usd: quote.monto_usd,
        ruta: route,
        recargar: top,
        mensaje: note.trim(),
        senales: {
          pego_cuenta: pasted && created.current === dest.id,
          cambios_pestana: tabs.current },
        clave_idempotencia: key.current,
      });
      remember(user.id, {
        id: op.operacion_id,
        key: key.current,
        date: new Date().toISOString(),
        amount,
        modo: mode,
        dest: dest.id,
        requested: quote.rutas.find((r) => r.ruta === route)?.monto_destino,
        old: quote.monto_usd,
        oldFee: quote.rutas.find((r) => r.ruta === route)?.comision_usd,
      });
      go("/envios/" + op.operacion_id);
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  const chosen = quote?.rutas.find((r) => r.ruta === route);
  return (
    <>
      <Back
        onClick={() => (quote ? (setQuote(null), setError("")) : go("/"))}
      />
      <div className="heading">
        <div className="kicker">
          Nuevo envío · {quote ? "Cotización" : "Destino"}
        </div>
        <h1>
          {quote
            ? "Revisa tu cotización."
            : draft
              ? "Revisa los datos del mensaje."
              : "¿Cuánto quieres que reciba?"}
        </h1>
      </div>
      <div className="grid">
        <section className="panel">
          {!quote ? (
            <form onSubmit={review}>
              {draft && (
                <>
                  <p className="info">
                    {draft.fuente === "local"
                      ? "El lector local preparó este borrador."
                      : "El agente preparó este borrador."}{" "}
                    Revisa el monto y la cuenta, y completa los datos que
                    falten.
                  </p>
                  {draft.senal && draft.senal.nivel !== "bajo" && (
                    <div className="notice" role="alert">
                      <strong>Verifica el pedido antes de enviar</strong>
                      <p>{draft.senal.explicacion}</p>
                      {draft.senal.pregunta}
                    </div>
                  )}
                  <label>
                    Moneda del monto indicado
                    <select
                      value={mode}
                      required
                      onChange={(e) => setMode(e.target.value)}
                    >
                      <option value="">Elige la moneda</option>
                      <option value="recibe">
                        Moneda del destino{country ? " · " + currency : ""}
                      </option>
                      <option value="envia">Dólares · USD</option>
                    </select>
                  </label>
                </>
              )}
              <label>
                {mode === "envia" ? "Monto que envías" : "Monto de destino"}
                <span className="amount">
                  <input
                    required
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                  <b>
                    {mode === "envia"
                      ? "USD"
                      : mode === "recibe"
                        ? currency
                        : "—"}
                  </b>
                </span>
              </label>
              <label>
                País de destino
                <select
                  required
                  value={country}
                  disabled={busy}
                  onChange={(e) => {
                    const c = e.target.value;
                    if (draft && country && c !== country && mode === "recibe")
                      setMode("");
                    setCountry(c);
                    setSelected("");
                    setMethod((available[c] || ["cuenta_bancaria"])[0]);
                    setField("");
                  }}
                >
                  {!country && <option value="">Elige un país</option>}
                  {countries.map((p) => (
                    <option key={p.codigo} value={p.codigo}>
                      {p.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <h2>Quién recibe</h2>
              <label>
                Destinatario
                <select
                  value={selected}
                  onChange={(e) => {
                    setSelected(e.target.value);
                    setField("");
                  }}
                >
                  <option value="">Nuevo destinatario</option>
                  {book
                    .filter((d) => d.pais === country)
                    .map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.nombre} · {d.identificador}
                      </option>
                    ))}
                </select>
              </label>
              {selectedDest ? (
                <Line
                  name={methods[selectedDest.metodo]}
                  value={selectedDest.identificador}
                />
              ) : (
                <>
                  <label>
                    Nombre del destinatario
                    <input
                      required
                      maxLength={120}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </label>
                  {options.length > 1 ? (
                    <label>
                      Medio de recepción
                      <select
                        value={method}
                        onChange={(e) => setMethod(e.target.value)}
                      >
                        {options.map((m) => (
                          <option key={m} value={m}>
                            {methods[m]}
                          </option>
                        ))}
                      </select>
                    </label>
                  ) : (
                    <Line
                      name="Medio de recepción"
                      value={methods[options[0]]}
                    />
                  )}
                  <label>
                    {method === "qr" ? "Identificador QR" : hints[country]}
                    <input
                      required
                      ref={input}
                      value={account}
                      aria-invalid={!!field}
                      aria-describedby={field ? "dest-error" : undefined}
                      onPaste={() => setPasted(true)}
                      onChange={(e) => {
                        setAccount(e.target.value);
                        setField("");
                      }}
                    />
                  </label>
                  {field && (
                    <div id="dest-error" className="notice" role="alert">
                      {field}{" "}
                      <button
                        type="button"
                        className="link"
                        onClick={() => {
                          input.current?.focus();
                          input.current?.select();
                        }}
                      >
                        Cambiar cuenta
                      </button>
                    </div>
                  )}
                </>
              )}
              <label>
                Mensaje para quien recibe (opcional)
                <input
                  maxLength={200}
                  value={note}
                  placeholder="Por ejemplo: Para la medicina"
                  onChange={(e) => {
                    setNote(e.target.value);
                    key.current = crypto.randomUUID();
                  }}
                />
              </label>
              <Notice text={error} />
              {!countries.length && error && (
                <button type="button" onClick={() => setRetry(retry + 1)}>
                  Reintentar
                </button>
              )}
              <button className="primary" disabled={busy || !countries.length}>
                {busy ? "Consultando…" : "Revisar envío"}
              </button>
            </form>
          ) : (
            <>
              <h2>Elige cómo llega</h2>
              {prev && (
                <p className="info">
                  Cotización actualizada. Antes:{" "}
                  {prev.old !== undefined ? money(prev.old, "USD") : "—"} más{" "}
                  {money(prev.oldFee || 0, "USD")} de comisión. Ahora:{" "}
                  {money(quote.monto_usd, "USD")} más{" "}
                  {chosen ? money(chosen.comision_usd, "USD") : "—"}.
                </p>
              )}
              {quote.rutas.map((r) => (
                <label className="choice" key={r.ruta}>
                  <input
                    type="radio"
                    name="ruta"
                    checked={route === r.ruta}
                    disabled={busy || r.disponible === false}
                    onChange={() => {
                      setRoute(r.ruta);
                      key.current = crypto.randomUUID();
                    }}
                  />
                  <span>
                    <strong>{paths[r.ruta]}</strong>
                    <small>
                      {r.llega_en} · Recibe {money(r.monto_destino, currency)}
                    </small>
                    {r.avisos?.map((a) => (
                      <small key={a.texto}>{a.texto}</small>
                    ))}
                  </span>
                  <b>{money(r.comision_usd, "USD")}</b>
                </label>
              ))}
              <Line
                name="Tipo de cambio"
                value={"1 USD = " + money(quote.tasa, currency)}
              />
              {chosen && quote.referencia_banco_tradicional && (
                <p className="savings">
                  {quote.referencia_banco_tradicional.costo_usd >
                  chosen.comision_usd ? (
                    <>
                      <strong>
                        Ahorras{" "}
                        {money(
                          Math.round(
                            (quote.referencia_banco_tradicional.costo_usd -
                              chosen.comision_usd) *
                              100,
                          ) / 100,
                          "USD",
                        )}
                      </strong>{" "}
                      frente a una transferencia bancaria internacional
                    </>
                  ) : (
                    "Costo similar a una transferencia bancaria internacional"
                  )}{" "}
                  (≈ {money(quote.referencia_banco_tradicional.costo_usd, "USD")}
                  , {quote.referencia_banco_tradicional.llega_en}
                  {quote.referencia_banco_tradicional.supuesto
                    ? ", valor de referencia"
                    : ""}
                  ).
                </p>
              )}
              {quote.recarga.necesaria && (
                <label className="choice">
                  <input
                    type="checkbox"
                    checked={top}
                    onChange={(e) => {
                      setTop(e.target.checked);
                      key.current = crypto.randomUUID();
                    }}
                  />{" "}
                  Autorizar recarga desde {quote.recarga.desde_moneda} para
                  cubrir el faltante
                </label>
              )}
              <Notice text={error} />
              <button
                className="primary"
                disabled={busy || !chosen}
                onClick={evaluate}
              >
                {busy ? "Preparando…" : "Continuar a confirmación"}
              </button>
              <button
                className="link"
                disabled={busy}
                onClick={() => setQuote(null)}
              >
                Editar datos
              </button>
            </>
          )}
        </section>
        <aside className="summary">
          <div className="kicker">Resumen del envío</div>
          <h2>{selectedDest?.nombre || name || "Destinatario"}</h2>
          <Line
            name={
              !chosen && mode === "envia" ? "Cuánto envías" : "Cuánto recibe"
            }
            value={
              chosen
                ? money(chosen.monto_destino, currency)
                : (amount || "—") +
                  " " +
                  (mode === "envia" ? "USD" : mode === "recibe" ? currency : "")
            }
          />
          {quote && (
            <>
              <Line
                name="Cuánto pagas"
                value={money(quote.monto_usd, "USD") + " + comisión"}
              />
              <Line
                name="Comisión"
                value={chosen ? money(chosen.comision_usd, "USD") : "—"}
              />
            </>
          )}
          {selectedDest && (
            <Line
              name={methods[selectedDest.metodo]}
              value={selectedDest.identificador}
            />
          )}
          <p>El dinero se mueve cuando confirmas el envío simulado.</p>
        </aside>
      </div>
    </>
  );
}

export function Tracking({ id, user }: { id: string; user: User }) {
  const [op, setOp] = useState<Op>(),
    [dest, setDest] = useState<Dest>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [expired, setExpired] = useState(false),
    [purpose, setPurpose] = useState("familia"),
    [uncertain, setUncertain] = useState(false),
    [part, setPart] = useState(""),
    [outcome, setOutcome] = useState("");
  const lock = useRef(false),
    partKey = useRef(crypto.randomUUID()),
    rec = records(user.id).find((x) => x.id === id);
  async function refresh() {
    const [o, d] = await Promise.all([
      api<Op>("/envios/" + id),
      api<{ destinatarios: Dest[] }>("/destinatarios"),
    ]);
    setOp(o);
    setDest(d.destinatarios.find((x) => x.id === o.resumen.destinatario_id));
    setUncertain(false);
  }
  async function act(action?: string) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      if (action) {
        const r = await api<{
          estafa_evitada?: boolean;
          monto_protegido_usd?: number;
        }>(
          "/envios/" + id + "/" + action,
          action === "confirmar"
            ? { clave_idempotencia: rec?.key }
            : action === "proposito"
              ? { proposito: purpose }
              : {},
        );
        if (action === "cancelar" && r?.estafa_evitada)
          setOutcome(
            "Cancelaste a tiempo: protegiste " +
              money(r.monto_protegido_usd || 0, "USD") +
              " de un envío con señales de riesgo.",
          );
      }
      await refresh();
    } catch (e) {
      setError(message(e));
      if (action === "confirmar") {
        if (
          e instanceof ApiError &&
          e.code === "estado_invalido" &&
          e.message.includes("venció")
        )
          setExpired(true);
        else setUncertain(true);
      }
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  useEffect(() => {
    void act();
  }, [id]);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!op || !["pendiente", "pausada"].includes(op.estado)) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [op?.estado]);
  const stale =
    expired ||
    (rec &&
      op?.estado === "pendiente" &&
      now - Date.parse(rec.date) >= 30 * 60 * 1000);
  async function partial() {
    if (lock.current || !op?.riesgo) return;
    const value = Number(part.replace(",", "."));
    const max = op.riesgo.monto_parcial_max_usd ?? 0;
    if (!(value > 0) || value > max) {
      setError("Ingresa un monto entre 0 y " + money(max, "USD") + ".");
      return;
    }
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const r = await api<{
        parcial: { operacion_id: string; monto_usd: number };
        resto: { monto_usd: number; disponible_desde: string };
      }>("/envios/" + id + "/parcial", {
        monto_usd: value,
        clave_idempotencia: partKey.current,
      });
      partKey.current = crypto.randomUUID();
      setPart("");
      setOutcome(
        "Enviamos " +
          money(r.parcial.monto_usd, "USD") +
          " ahora. El resto (" +
          money(r.resto.monto_usd, "USD") +
          ") queda en pausa hasta " +
          new Date(r.resto.disponible_desde).toLocaleString("es-CO", {
            dateStyle: "short",
            timeStyle: "short",
            hourCycle: "h23",
          }),
      );
      await refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function requote() {
    if (!rec || lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await api("/envios/" + id + "/cancelar", {});
      go("/enviar?revisar=" + id);
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  const pending = op?.estado === "pendiente",
    paused = op?.estado === "pausada",
    canConfirm =
      op?.riesgo?.opciones.includes("confirmar") ||
      (paused &&
        op?.disponible_desde &&
        now >= Date.parse(op.disponible_desde));
  return (
    <>
      <Back onClick={() => go("/")} />
      <div className="heading">
        <div className="kicker">
          {op?.estado === "completada"
            ? "Comprobante de envío"
            : "Seguimiento del envío"}
        </div>
        <h1>
          {op?.estado === "completada"
            ? "El dinero llegó."
            : pending
              ? "Revisa tu envío."
              : op
                ? states[op.estado]
                : "Consultando envío…"}
        </h1>
      </div>
      <section className="receipt">
        {op && (
          <>
            <Status state={op.estado} />
            <p>
              {dest?.nombre || "Destinatario"}{" "}
              {op.estado === "completada" ? "recibió" : "· monto de destino"}
            </p>
            <h2 className="big">
              {money(op.resumen.monto_destino, op.resumen.moneda_destino)}
            </h2>
            {pending &&
              rec?.requested !== undefined &&
              rec.requested !== op.resumen.monto_destino && (
                <p className="info">
                  Pediste {money(rec.requested, op.resumen.moneda_destino)}. Al
                  evaluar el envío, el proveedor actualizó el monto que recibirá{" "}
                  {dest?.nombre || "el destinatario"} a{" "}
                  {money(op.resumen.monto_destino, op.resumen.moneda_destino)}.
                  Revisa este importe antes de confirmar.
                </p>
              )}
            <Line
              name="Cuánto pagas"
              value={
                money(op.resumen.monto_usd, "USD") +
                " + " +
                money(op.resumen.comision_usd, "USD") +
                " de comisión"
              }
            />
            {dest && (
              <Line name={methods[dest.metodo]} value={dest.identificador} />
            )}
            <Line
              name="Ruta"
              value={paths[op.resumen.ruta] || op.resumen.ruta}
            />
            {op.resumen.recarga_usd > 0 && (
              <Line
                name="Recarga autorizada"
                value={money(op.resumen.recarga_usd, "USD")}
              />
            )}
            {op.completada_en && (
              <Line
                name="Fecha de acreditación"
                value={date(op.completada_en)}
              />
            )}
            <Line name="Referencia" value={id} />
            {pending && rec && (
              <Line
                name="Confirmar antes de"
                value={new Date(
                  Date.parse(rec.date) + 1800000,
                ).toLocaleTimeString("es-CO", {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              />
            )}
            {paused && op.disponible_desde && (
              <p className="info">
                Puedes confirmar desde el{" "}
                {new Date(op.disponible_desde).toLocaleString("es-CO", {
                  dateStyle: "short",
                  timeStyle: "short",
            hourCycle: "h23",
                })}
                . El envío requiere tu confirmación.
              </p>
            )}
            {(pending || paused) &&
              !stale &&
              op.riesgo?.senales.map((x) => (
                <p className="info" key={x}>
                  {x}
                </p>
              ))}
            {uncertain && (
              <p className="info">
                Consulta el estado de esta referencia antes de volver a
                confirmar.
              </p>
            )}
            {stale ? (
              <>
                <p className="notice">
                  La cotización venció. Revisa el nuevo importe antes de
                  confirmar.
                </p>
                <button disabled={busy} className="primary" onClick={requote}>
                  Actualizar cotización
                </button>
              </>
            ) : (
              !uncertain && (
                <>
                  {pending && op.riesgo?.pedir_proposito && (
                    <>
                      <label>
                        ¿Para qué es el envío?
                        <select
                          value={purpose}
                          onChange={(e) => setPurpose(e.target.value)}
                        >
                          {Object.entries(purposes).map(([k, v]) => (
                            <option key={k} value={k}>
                              {v}
                            </option>
                          ))}
                        </select>
                      </label>
                      <button
                        disabled={busy}
                        className="primary"
                        onClick={() => act("proposito")}
                      >
                        Guardar propósito
                      </button>
                    </>
                  )}
                  {pending &&
                    op.riesgo?.opciones.includes("parcial") &&
                    (op.riesgo.monto_parcial_max_usd ?? 0) > 0 && (
                      <div className="partial">
                        <label>
                          Enviar solo una parte ahora (máximo{" "}
                          {money(op.riesgo.monto_parcial_max_usd!, "USD")})
                          <span className="amount">
                            <input
                              inputMode="decimal"
                              value={part}
                              placeholder={String(
                                op.riesgo.monto_parcial_max_usd,
                              )}
                              onChange={(e) => setPart(e.target.value)}
                            />
                            <b>USD</b>
                          </span>
                        </label>
                        <button disabled={busy || !part} onClick={partial}>
                          Enviar parte y pausar el resto
                        </button>
                      </div>
                    )}
                  {pending && op.riesgo?.opciones.includes("esperar") && (
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() => act("esperar")}
                    >
                      Iniciar pausa de seguridad
                    </button>
                  )}
                  {(pending || paused) && canConfirm && rec && (
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() => act("confirmar")}
                    >
                      {busy ? "Consultando…" : "Confirmar envío simulado"}
                    </button>
                  )}
                  {pending && rec && (
                    <button className="link" disabled={busy} onClick={requote}>
                      Editar y volver a cotizar
                    </button>
                  )}
                  {(pending || paused) && (
                    <button
                      className="link"
                      disabled={busy}
                      onClick={() => act("cancelar")}
                    >
                      Cancelar envío
                    </button>
                  )}
                </>
              )
            )}
            {op.estado === "fallida" && (
              <p className="notice">
                El envío falló. Consulta el estado antes de intentar otro envío.
              </p>
            )}
          </>
        )}
        {outcome && (
          <p className="info" role="status">
            {outcome}
          </p>
        )}
        <Notice text={error} />
        <button disabled={busy} onClick={() => act()}>
          {busy ? "Consultando…" : "Consultar estado"}
        </button>
      </section>
    </>
  );
}
