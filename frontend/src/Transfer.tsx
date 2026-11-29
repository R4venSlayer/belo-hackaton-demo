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
import { Icon } from "./iconos";
import { Countdown, RiskPanel } from "./Risk";
import { alcanza, decisiones, origenInicial, type CuentaSaldo } from "./envio";
import { useOnline } from "./useOnline";
import { amountInput, countryName, dateTime, rate, setDecimales, time } from "./formato";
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
const metodosCortos: Record<string, string> = {
  billetera: "Billetera",
  cuenta_bancaria: "Cuenta",
  qr: "QR",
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
  const online = useOnline();
  const oldId = new URLSearchParams(location.search).get("revisar"),
    prev = records(user.id).find((x) => x.id === oldId);
  const [countries, setCountries] = useState<Country[]>([]),
    [book, setBook] = useState<Dest[]>([]),
    [country, setCountry] = useState(draft ? draft.datos.pais || "" : ""),
    [dest, setDest] = useState<Dest | null>(null);
  // Fase 1 (¿a quién?) y fase 2 (¿cuánto?) de la misma pantalla. La fase 3 es `quote`.
  const [phase, setPhase] = useState<"quien" | "cuanto">(
    draft || prev || new URLSearchParams(location.search).get("destinatario")
      ? "cuanto"
      : "quien",
  );
  const [q, setQ] = useState("");
  const [counts, setCounts] = useState<Record<string, number>>({});
  // M5: cuentas de la persona (GET /api/me/saldo) y la cuenta desde la que paga.
  const [accounts, setAccounts] = useState<CuentaSaldo[]>([]),
    [origin, setOrigin] = useState("USD"),
    // Otras cuentas que cubren el envío cuando la elegida no alcanza (cotizadas por la API)
    [others, setOthers] = useState<{ moneda: string; quote: Quote }[]>([]);
  const [amount, setAmount] = useState(
      draft ? amountInput(draft.datos.monto) : prev?.amount || "",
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
  const [mode, setMode] = useState<"envia" | "recibe">(
    draft
      ? draft.datos.moneda === "USD" || !draft.datos.moneda
        ? "envia"
        : "recibe"
      : prev?.modo === "recibe"
        ? "recibe"
        : "envia",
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
    const sinHistorial: {
      destinatarios: { destinatario_id: string; n_envios: number }[];
    } = { destinatarios: [] };
    const sinSaldo: { cuentas: { moneda: string; saldo: number }[] } = {
      cuentas: [],
    };
    Promise.all([
      api<{
        paises: Country[];
        monedas?: { codigo: string; decimales: number }[];
      }>("/catalogos"),
      api<{ destinatarios: Dest[] }>("/destinatarios"),
      api<{
        destinatarios: { destinatario_id: string; n_envios: number }[];
      }>(
        "/me/por-destinatario?anio=" + new Date().getFullYear(),
      ).catch(() => sinHistorial),
      api<{ cuentas: { moneda: string; saldo: number }[] }>("/me/saldo").catch(
        () => sinSaldo,
      ),
    ])
      .then(([c, d, h, s]) => {
        if (!live) return;
        setCountries(c.paises);
        setDecimales(c.monedas);
        setBook(d.destinatarios);
        setCounts(
          Object.fromEntries(
            h.destinatarios.map((x) => [x.destinatario_id, x.n_envios]),
          ),
        );
        setAccounts(s.cuentas);
        // Borrador del asistente: si trae moneda_pago de una cuenta propia, se preselecciona; si no, USD.
        setOrigin(origenInicial(s.cuentas, draft?.datos.moneda_pago));
        const wanted =
          draft?.destinatario_id ||
          prev?.dest ||
          new URLSearchParams(location.search).get("destinatario");
        const initial = d.destinatarios.find((x) => x.id === wanted);
        if (initial) {
          setCountry(initial.pais);
          setSelected(initial.id);
          setMethod(initial.metodo);
          setPhase("cuanto");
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
      await quoteFor(d, normalized, mode, origin);
      window.scrollTo(0, 0);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  // Cotiza desde la cuenta elegida (moneda_origen, §7.2). Si no alcanza, pide a la API la cotización
  // desde cada otra cuenta (modo "recibe": que llegue lo mismo) y ofrece las que sí cubren el envío.
  async function quoteFor(d: Dest, monto: string | number, modo: string, moneda: string) {
    const q = await api<Quote>("/envios/cotizar", {
      destinatario_id: d.id,
      monto,
      modo,
      moneda_origen: moneda,
    });
    const r =
      q.rutas.find((x) => x.recomendada && x.disponible !== false) ||
      q.rutas.find((x) => x.disponible !== false);
    setRoute(r?.ruta || "");
    setQuote(q);
    setTop(false);
    setOthers([]);
    key.current = crypto.randomUUID();
    if (r && !alcanza(q.saldo_origen, r.debito_origen)) {
      const alternativas = await Promise.all(
        accounts
          .filter((c) => c.moneda !== moneda && c.saldo > 0)
          .map((c) =>
            api<Quote>("/envios/cotizar", {
              destinatario_id: d.id,
              monto: r.monto_destino,
              modo: "recibe",
              moneda_origen: c.moneda,
            })
              .then((x) => ({ moneda: c.moneda, quote: x }))
              .catch(() => null),
          ),
      );
      setOthers(
        alternativas.filter(
          (a): a is { moneda: string; quote: Quote } =>
            !!a &&
            alcanza(
              a.quote.saldo_origen,
              a.quote.rutas.find((x) => x.ruta === r.ruta)?.debito_origen,
            ),
        ),
      );
    }
  }
  // Cambiar de cuenta vuelve a cotizar (con el mismo monto de destino si ya había cotización).
  async function changeOrigin(moneda: string, alternativa?: Quote) {
    if (moneda === origin || lock.current) return;
    setOrigin(moneda);
    key.current = crypto.randomUUID();
    if (!quote || !dest) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      if (alternativa) {
        setQuote(alternativa);
        setOthers([]);
        setTop(false);
        setMode("recibe");
        setAmount(amountInput(alternativa.rutas.find((x) => x.ruta === route)?.monto_destino));
      } else {
        const destino = quote.rutas.find((x) => x.ruta === route)?.monto_destino;
        setMode("recibe");
        setAmount(amountInput(destino));
        await quoteFor(dest, destino ?? 0, "recibe", moneda);
      }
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
      const desde = quote.moneda_origen || "USD";
      const op = await api<Op>("/envios/evaluar", {
        destinatario_id: dest.id,
        // §7.3: con USD, monto_usd como siempre; con otra cuenta, moneda_origen y monto_origen
        ...(desde === "USD"
          ? { monto_usd: quote.monto_usd }
          : { moneda_origen: desde, monto_origen: quote.monto_origen }),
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
      go("/envios/" + op.operacion_id, true);
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  const chosen = quote?.rutas.find((r) => r.ruta === route);
  function back() {
    if (quote) {
      setQuote(null);
      setError("");
      return;
    }
    if (phase === "cuanto" && !draft && !prev) {
      setPhase("quien");
      return;
    }
    go("/");
  }
  // Fase 1: elegir a quién. La libreta con historial y búsqueda reemplaza al <select>.
  if (!quote && phase === "quien") {
    const filtro = q.trim().toLowerCase();
    const lista = book.filter((c) => c.nombre.toLowerCase().includes(filtro));
    return (
      <>
        <Back onClick={() => go("/")} />
        <div className="heading">
          <div className="kicker">Nuevo envío · Destinatario</div>
          <h1>¿A quién le envías?</h1>
        </div>
        <section className="panel">
          <label>
            Buscar destinatario
            <input
              type="search"
              value={q}
              placeholder="Nombre"
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
          {!online && (
            <p className="info">
              Sin conexión: no podemos cargar tus contactos. Reintenta cuando
              vuelvas.
            </p>
          )}
          <Notice text={online ? error : ""} />
          {!book.length && !error && online && (
            <p role="status">Cargando tus contactos…</p>
          )}
          {book.length > 0 && !lista.length && (
            <p className="emptyNote">No tienes contactos con ese nombre.</p>
          )}
          <div className="contactList">
            {lista.map((c) => {
              const n = counts[c.id] || 0;
              return (
                <button
                  type="button"
                  className="contactRow"
                  key={c.id}
                  onClick={() => {
                    setCountry(c.pais);
                    setSelected(c.id);
                    setMethod(c.metodo);
                    setDest(null);
                    setPhase("cuanto");
                  }}
                >
                  <span className="avatar">
                    {c.nombre.charAt(0).toUpperCase()}
                  </span>
                  <span className="recipient">
                    <strong>{c.nombre}</strong>
                    <small>
                      {countryName(c.pais)} · {metodosCortos[c.metodo] || methods[c.metodo]}
                      {n > 0
                        ? ` · ${n} envío${n === 1 ? "" : "s"}`
                        : c.conocido
                          ? " · ya le enviaste"
                          : " · primera vez"}
                    </small>
                  </span>
                  <Icon name="chevron" size={18} />
                </button>
              );
            })}
          </div>
          <button
            type="button"
            className="primary"
            disabled={!online}
            onClick={() => {
              setSelected("");
              setDest(null);
              setName("");
              setAccount("");
              setCountry("");
              setPhase("cuanto");
            }}
          >
            Nuevo destinatario
          </button>
        </section>
      </>
    );
  }
  return (
    <>
      <Back onClick={back} />
      <div className="heading">
        <div className="kicker">
          Nuevo envío · {quote ? "Cotización" : "Monto"}
        </div>
        <h1>
          {quote
            ? "Revisa tu cotización."
            : draft?.origen === "chat"
              ? "Revisa los datos del envío."
              : draft
                ? "Revisa los datos del mensaje."
                : mode === "envia"
                  ? "¿Cuánto quieres enviar?"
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
                    {draft.origen === "chat"
                      ? "El asistente preparó este borrador."
                      : draft.fuente === "local"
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
                </>
              )}
              {selectedDest ? (
                <div className="recipientCard">
                  <span className="avatar">
                    {selectedDest.nombre.charAt(0).toUpperCase()}
                  </span>
                  <span className="recipient">
                    <strong>{selectedDest.nombre}</strong>
                    <small>
                      {countryName(selectedDest.pais)} ·{" "}
                      {metodosCortos[selectedDest.metodo] || methods[selectedDest.metodo]} ·{" "}
                      {selectedDest.identificador}
                    </small>
                  </span>
                  <button
                    type="button"
                    className="link"
                    onClick={() => setPhase("quien")}
                  >
                    Cambiar
                  </button>
                </div>
              ) : (
                <>
                  <label>
                    País de destino
                    <select
                      required
                      value={country}
                      disabled={busy}
                      onChange={(e) => {
                        const c = e.target.value;
                        setCountry(c);
                        setSelected("");
                        setMethod(
                          (available[c] || ["cuenta_bancaria"])[0],
                        );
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
                    {method === "qr"
                      ? "Identificador QR"
                      : hints[country] || "Cuenta o llave"}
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
              {accounts.length > 1 && (
                <div className="payFrom" role="radiogroup" aria-label="Pagar desde">
                  <span className="label">Pagar desde</span>
                  {accounts.map((c) => (
                    <label className="choice" key={c.moneda}>
                      <input
                        type="radio"
                        name="origen"
                        checked={origin === c.moneda}
                        onChange={() => void changeOrigin(c.moneda)}
                      />
                      <span>
                        <strong>Cuenta {c.moneda}</strong>
                        <small>Saldo {money(c.saldo, c.moneda)}</small>
                      </span>
                    </label>
                  ))}
                </div>
              )}
              {country ? (
                <div
                  className="segmented"
                  role="group"
                  aria-label="Elige la moneda del monto"
                >
                  <button
                    type="button"
                    className={mode === "envia" ? "on" : ""}
                    aria-pressed={mode === "envia"}
                    onClick={() => {
                      setMode("envia");
                      key.current = crypto.randomUUID();
                    }}
                  >
                    Envía {origin}
                  </button>
                  <button
                    type="button"
                    className={mode === "recibe" ? "on" : ""}
                    aria-pressed={mode === "recibe"}
                    onClick={() => {
                      setMode("recibe");
                      key.current = crypto.randomUUID();
                    }}
                  >
                    Recibe {currency}
                  </button>
                </div>
              ) : (
                <p className="info">
                  Elige el país de destino para ver la moneda.
                </p>
              )}
              <label>
                {mode === "envia" ? "Monto que envías" : "Monto de destino"}
                <span className="amount">
                  <input
                    required
                    inputMode="decimal"
                    value={amount}
                    placeholder="0"
                    onChange={(e) => setAmount(e.target.value)}
                  />
                  <b>{mode === "envia" ? origin : currency}</b>
                </span>
              </label>
              {accounts.some((c) => c.moneda === origin) && (
                <small className="fieldHelp">
                  Saldo disponible:{" "}
                  {money(accounts.find((c) => c.moneda === origin)?.saldo, origin)}
                </small>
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
              {!online && (
                <p className="info">
                  Sin conexión: puedes revisar los datos, pero para continuar
                  necesitas internet.
                </p>
              )}
              <button
                className="primary"
                disabled={busy || !countries.length || !country || !online}
              >
                {busy ? "Consultando…" : "Continuar"}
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
                  <b title="Costo total: comisión + cambio">
                    {money(r.costo_total_usd ?? r.comision_usd, "USD")}
                  </b>
                </label>
              ))}
              {chosen && chosen.debito_origen != null && (
                <p className="quoteLine">
                  Pagas{" "}
                  <strong>{money(chosen.debito_origen, quote.moneda_origen)}</strong>{" "}
                  · llegan <strong>{money(chosen.monto_destino, currency)}</strong>
                  {chosen.costo_total_usd != null && (
                    <>
                      {" "}
                      · costo total{" "}
                      <strong>{money(chosen.costo_total_usd, "USD")}</strong> (comisión{" "}
                      {money(chosen.comision_usd, "USD")}
                      {quote.costo_total_usd
                        ? " + cambio " + money(quote.costo_total_usd.cambio_usd, "USD")
                        : ""}
                      )
                    </>
                  )}
                </p>
              )}
              <Line
                name="Tipo de cambio"
                value={
                  "1 " +
                  (quote.moneda_origen || "USD") +
                  " = " +
                  rate(quote.tasa) +
                  " " +
                  currency
                }
              />
              {chosen && quote.referencia_banco_tradicional && (
                <p className="savings">
                  {quote.referencia_banco_tradicional.costo_usd >
                  (chosen.costo_total_usd ?? chosen.comision_usd) ? (
                    <>
                      <strong>
                        Ahorras{" "}
                        {money(
                          Math.round(
                            (quote.referencia_banco_tradicional.costo_usd -
                              (chosen.costo_total_usd ?? chosen.comision_usd)) *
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
              {chosen && !alcanza(quote.saldo_origen, chosen.debito_origen) && (
                <div className="notice" role="status">
                  No te alcanza en tu cuenta {quote.moneda_origen || "USD"}.
                  {others.length > 0 && <> Puedes pagar desde otra cuenta:</>}
                  {others.map((o) => {
                    const r = o.quote.rutas.find((x) => x.ruta === route);
                    return (
                      <button
                        key={o.moneda}
                        type="button"
                        className="link"
                        disabled={busy}
                        onClick={() => void changeOrigin(o.moneda, o.quote)}
                      >
                        Pagar desde {o.moneda} ({money(r?.debito_origen, o.moneda)})
                      </button>
                    );
                  })}
                </div>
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
              {chosen?.debito_origen != null ? (
                <>
                  <Line
                    name="Te descontamos"
                    value={money(chosen.debito_origen, quote.moneda_origen)}
                  />
                  <Line
                    name="Monto"
                    value={money(quote.monto_origen, quote.moneda_origen)}
                  />
                  <Line
                    name="Comisión"
                    value={money(chosen.comision_origen, quote.moneda_origen)}
                  />
                  {chosen.costo_total_usd != null && (
                    <Line
                      name="Costo total"
                      value={money(chosen.costo_total_usd, "USD")}
                    />
                  )}
                </>
              ) : chosen?.total_debitado_usd != null ? (
                <>
                  <Line
                    name="Te descontamos"
                    value={money(chosen.total_debitado_usd, "USD")}
                  />
                  <Line name="Monto" value={money(quote.monto_usd, "USD")} />
                  <Line
                    name="Comisión"
                    value={money(chosen.comision_usd, "USD")}
                  />
                </>
              ) : (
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
  const online = useOnline();
  const [op, setOp] = useState<Op>(),
    [dest, setDest] = useState<Dest>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [expired, setExpired] = useState(false),
    [purpose, setPurpose] = useState(""),
    [uncertain, setUncertain] = useState(false),
    [part, setPart] = useState(""),
    [outcome, setOutcome] = useState("");
  const lock = useRef(false),
    partKey = useRef(crypto.randomUUID()),
    confirmKey = useRef(crypto.randomUUID()),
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
            ? {
                clave_idempotencia:
                  rec?.key || op?.clave_idempotencia || confirmKey.current,
              }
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
      window.scrollTo({ top: 0, behavior: "smooth" });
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
  const [copied, setCopied] = useState("");
  const shortRef = "MND-" + id.replace(/-/g, "").slice(0, 6).toUpperCase();
  useEffect(() => {
    if (!op || !["pendiente", "pausada"].includes(op.estado)) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [op?.estado]);
  async function copyRef() {
    try {
      await navigator.clipboard.writeText(shortRef);
      setCopied("Referencia copiada");
      window.setTimeout(() => setCopied(""), 2500);
    } catch {
      setError("No pudimos copiar la referencia. Selecciónala y cópiala a mano.");
    }
  }
  async function shareReceipt() {
    if (!op) return;
    const texto = `${dest?.nombre || "Tu destinatario"} recibió ${money(
      op.resumen.monto_destino,
      op.resumen.moneda_destino,
    )}. Comprobante ${shortRef} · Mándale.`;
    try {
      if (navigator.share) {
        await navigator.share({ title: "Comprobante de Mándale", text: texto });
        return;
      }
      await navigator.clipboard.writeText(texto);
      setCopied("Comprobante copiado para compartir");
      window.setTimeout(() => setCopied(""), 2500);
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      try {
        await navigator.clipboard.writeText(texto);
        setCopied("Comprobante copiado para compartir");
        window.setTimeout(() => setCopied(""), 2500);
      } catch {
        setError("No pudimos compartir el comprobante.");
      }
    }
  }
  const stale =
    expired ||
    (rec &&
      op?.estado === "pendiente" &&
      now - Date.parse(rec.date) >= 30 * 60 * 1000);
  async function partial(amount?: number) {
    if (lock.current || !op?.riesgo) return;
    const value =
      amount !== undefined ? amount : Number(part.replace(",", "."));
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
        parcial: { operacion_id: string; monto_usd: number; monto_origen?: number; moneda_origen?: string };
        resto: { monto_usd: number; disponible_desde: string; monto_origen?: number; moneda_origen?: string };
      }>("/envios/" + id + "/parcial", {
        monto_usd: value,
        clave_idempotencia: partKey.current,
      });
      partKey.current = crypto.randomUUID();
      setPart("");
      setOutcome(
        "Enviamos " +
          (r.parcial.monto_origen != null
            ? money(r.parcial.monto_origen, r.parcial.moneda_origen)
            : money(r.parcial.monto_usd, "USD")) +
          " ahora. El resto (" +
          (r.resto.monto_origen != null
            ? money(r.resto.monto_origen, r.resto.moneda_origen)
            : money(r.resto.monto_usd, "USD")) +
          ") queda en pausa hasta " +
          dateTime(r.resto.disponible_desde),
      );
      await refresh();
      window.scrollTo({ top: 0, behavior: "smooth" });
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
    acciones = decisiones(op, now),
    parcialMax = op?.riesgo?.monto_parcial_max_usd ?? 0,
    canConfirm = acciones.includes("confirmar"),
    canWait = acciones.includes("esperar"),
    canPartial = acciones.includes("parcial"),
    needsPurpose = acciones.includes("proposito");
  return (
    <>
      <Back onClick={() => go("/")} />
      <div className="heading">
        <div className="kicker">
          {op?.estado === "completada"
            ? "Comprobante de envío"
            : paused
              ? "Pausa de seguridad"
              : op?.estado === "cancelada"
                ? "Envío cancelado"
                : "Seguimiento del envío"}
        </div>
        <h1>
          {op?.estado === "completada"
            ? "El dinero llegó."
            : paused
              ? "Tu envío está en pausa."
              : op?.estado === "cancelada"
                ? "Cancelaste el envío."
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
              Math.abs(rec.requested - op.resumen.monto_destino) >
                Math.max(0.25, Math.abs(rec.requested) * 0.005) && (
                <p className="info">
                  Pediste {money(rec.requested, op.resumen.moneda_destino)}. Al
                  evaluar el envío, el proveedor actualizó el monto que recibirá{" "}
                  {dest?.nombre || "el destinatario"} a{" "}
                  {money(op.resumen.monto_destino, op.resumen.moneda_destino)}.
                  Revisa este importe antes de confirmar.
                </p>
              )}

            {op.estado === "cancelada" && (
              <div className="protected">
                <Icon name="escudo" size={28} />
                <strong>No se movió nada.</strong>
                <p>
                  {op.riesgo?.nivel === "alto"
                    ? `Protegiste ${money(op.resumen.monto_usd, "USD")} de un envío con señales de riesgo.`
                    : "Cancelaste el envío y no se cobró comisión."}
                </p>
              </div>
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
              op.riesgo &&
              (pending || paused) && (
                <RiskPanel riesgo={op.riesgo} paused={paused}>
                  {paused && op.disponible_desde && (
                    <Countdown
                      until={op.disponible_desde}
                      now={now}
                      label={"Disponible a las " + time(op.disponible_desde)}
                    />
                  )}
                  {!online && (
                    <p className="info">
                      Sin conexión: puedes revisar el envío, pero para decidir
                      necesitas internet.
                    </p>
                  )}
                  {uncertain && (
                    <p className="info">
                      Consulta el estado de esta referencia antes de volver a
                      confirmar.
                    </p>
                  )}
                  {!uncertain && needsPurpose && (
                    <>
                      <div
                        className="purposeChips"
                        role="group"
                        aria-label="Propósito del envío"
                      >
                        {Object.entries(purposes).map(([k, v]) => (
                          <button
                            type="button"
                            key={k}
                            className={purpose === k ? "on" : ""}
                            aria-pressed={purpose === k}
                            onClick={() => setPurpose(k)}
                          >
                            {v}
                          </button>
                        ))}
                      </div>
                      <button
                        className="primary"
                        disabled={busy || !purpose || !online}
                        onClick={() => act("proposito")}
                      >
                        Guardar propósito
                      </button>
                    </>
                  )}
                  {!uncertain && canWait && (
                    <button
                      className="primary"
                      disabled={busy || !online}
                      onClick={() => act("esperar")}
                    >
                      Esperar 15 minutos
                    </button>
                  )}
                  {!uncertain && canPartial && (
                    <div className="partial">
                      <label>
                        Enviar solo una parte ahora (máximo{" "}
                        {money(parcialMax, "USD")})
                        <span className="amount">
                          <input
                            inputMode="decimal"
                            value={part}
                            placeholder={String(parcialMax)}
                            onChange={(e) => setPart(e.target.value)}
                          />
                          <b>USD</b>
                        </span>
                      </label>
                      <button
                        disabled={busy || !online}
                        onClick={() =>
                          part.trim() ? partial() : partial(parcialMax)
                        }
                      >
                        {part.trim()
                          ? `Enviar ${part} USD ahora`
                          : `Enviar solo ${money(parcialMax, "USD")} ahora`}
                      </button>
                    </div>
                  )}
                  {!uncertain && !needsPurpose && canConfirm && (
                    <button
                      className="primary"
                      disabled={busy || !online}
                      onClick={() => act("confirmar")}
                    >
                      {busy ? "Consultando…" : "Confirmar envío simulado"}
                    </button>
                  )}
                  {!uncertain && (pending || paused) && (
                    <button
                      className="riskCancel"
                      disabled={busy || !online}
                      onClick={() => act("cancelar")}
                    >
                      Cancelar envío
                    </button>
                  )}
                </RiskPanel>
              )
            )}

            <div className="receiptDetails">
              {op.resumen.debito_origen != null ? (
                <>
                  <Line
                    name="Te descontamos"
                    value={money(op.resumen.debito_origen, op.resumen.moneda_origen)}
                  />
                  {op.resumen.moneda_origen && op.resumen.moneda_origen !== "USD" && (
                    <Line
                      name="Equivale a"
                      value={money(op.resumen.monto_usd, "USD") + " enviados"}
                    />
                  )}
                  {op.resumen.costo_total_usd != null && (
                    <Line
                      name="Costo total"
                      value={money(op.resumen.costo_total_usd, "USD")}
                    />
                  )}
                </>
              ) : op.resumen.total_debitado_usd != null ? (
                <>
                  <Line
                    name="Te descontamos"
                    value={money(op.resumen.total_debitado_usd, "USD")}
                  />
                  <Line name="Monto" value={money(op.resumen.monto_usd, "USD")} />
                  <Line
                    name="Comisión"
                    value={money(op.resumen.comision_usd, "USD")}
                  />
                </>
              ) : (
                <Line
                  name="Cuánto pagas"
                  value={
                    money(op.resumen.monto_usd, "USD") +
                    " + " +
                    money(op.resumen.comision_usd, "USD") +
                    " de comisión"
                  }
                />
              )}
              {op.resumen.ahorro_banco_usd != null &&
                op.resumen.ahorro_banco_usd > 0 && (
                  <div className="line">
                    <span>Ahorraste vs banco</span>
                    <strong className="up">
                      {money(op.resumen.ahorro_banco_usd, "USD")}
                    </strong>
                  </div>
                )}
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
                  value={dateTime(op.completada_en)}
                />
              )}
              <div className="line">
                <span>Referencia</span>
                <strong className="refValue">{shortRef}</strong>
                <button
                  type="button"
                  className="copyMini"
                  aria-label="Copiar referencia"
                  onClick={() => void copyRef()}
                >
                  <Icon name="copiar" size={18} />
                </button>
              </div>
              {pending && rec && (
                <Line
                  name="Confirmar antes de"
                  value={time(
                    new Date(Date.parse(rec.date) + 1800000).toISOString(),
                  )}
                />
              )}
            </div>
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
        <div className="receiptActions">
          {op?.estado === "completada" && (
            <>
              <button
                className="primary"
                disabled={busy}
                onClick={() => void shareReceipt()}
              >
                <Icon name="compartir" size={18} />
                Compartir comprobante
              </button>
              <button className="ghost" onClick={() => go("/enviar")}>
                Enviar otro
              </button>
              <button className="ghost" onClick={() => go("/")}>
                Volver al inicio
              </button>
            </>
          )}
          {op?.estado === "cancelada" && (
            <>
              <button className="primary" onClick={() => go("/radar")}>
                Analizar el mensaje
              </button>
              <button className="ghost" onClick={() => go("/")}>
                Volver al inicio
              </button>
            </>
          )}
          {(pending || paused || op?.estado === "fallida") && (
            <button
              className="ghost"
              disabled={busy || !online}
              onClick={() => act()}
            >
              <Icon name="reloj" size={16} />
              {busy ? "Consultando…" : "Consultar estado"}
            </button>
          )}
          {copied && (
            <p className="info" role="status">
              {copied}
            </p>
          )}
        </div>
      </section>
    </>
  );
}
