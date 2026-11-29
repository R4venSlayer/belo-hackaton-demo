import type { ReactNode } from "react";
import type { Op } from "./api";
import { Icon } from "./iconos";

export type Risk = NonNullable<Op["riesgo"]>;

const COPY: Record<
  string,
  { kicker: string; titulo: string; intro: string }
> = {
  alto: {
    kicker: "Riesgo alto",
    titulo: "Este envío pide una pausa.",
    intro:
      "Encontramos señales que no cierran. No se movió nada: puedes esperar, enviar una parte o cancelar.",
  },
  medio: {
    kicker: "Riesgo medio",
    titulo: "Una pregunta antes de seguir.",
    intro: "Necesitamos saber para qué es el envío antes de confirmarlo.",
  },
  bajo: {
    kicker: "Riesgo bajo",
    titulo: "Todo en orden.",
    intro: "No encontramos señales que frenen este envío.",
  },
};

/**
 * Panel de riesgo: nivel explícito, señales con jerarquía y las decisiones que manda el
 * backend en `riesgo.opciones`. Las acciones las ordena quien lo usa (la recomendada primero).
 */
export function RiskPanel({
  riesgo,
  paused = false,
  children,
}: {
  riesgo: Risk;
  paused?: boolean;
  children?: ReactNode;
}) {
  const copy = COPY[riesgo.nivel] || COPY.bajo;
  const titulo =
    paused && riesgo.nivel === "alto" ? "La pausa está corriendo." : copy.titulo;
  const intro =
    paused && riesgo.nivel === "alto"
      ? "No se movió nada. Cuando termine el tiempo, tú decides si confirmar o cancelar."
      : copy.intro;
  const senales = riesgo.senales || [];
  return (
    <section
      className={"riskPanel " + riesgo.nivel}
      aria-labelledby="risk-title"
    >
      <div className="kicker">
        {copy.kicker}
        {typeof riesgo.puntaje === "number" ? ` · ${riesgo.puntaje} puntos` : ""}
      </div>
      <h2 id="risk-title">{titulo}</h2>
      <p>{intro}</p>
      {senales.length > 0 && (
        <ul className="riskSignals">
          {senales.map((senal) => (
            <li key={senal}>
              <span className="riskDot" aria-hidden="true" />
              {senal}
            </li>
          ))}
        </ul>
      )}
      {children && <div className="riskActions">{children}</div>}
      <p className="riskFoot">
        <Icon name="escudo" size={16} />
        Tú decides. Mándale no mueve el dinero sin tu confirmación.
      </p>
    </section>
  );
}

/** Cuenta atrás de la pausa: dígitos tabulares y la hora real del backend. */
export function Countdown({
  until,
  now,
  label,
}: {
  until: string;
  now: number;
  label: string;
}) {
  const left = Math.max(0, Date.parse(until) - now);
  const minutos = String(Math.floor(left / 60_000)).padStart(2, "0");
  const segundos = String(Math.floor((left % 60_000) / 1_000)).padStart(2, "0");
  return (
    <div className="countdown" role="timer">
      <strong aria-hidden="true">
        {minutos}:{segundos}
      </strong>
      <span>{left === 0 ? "Ya puedes confirmar" : label}</span>
      <span className="srOnly">
        {left === 0
          ? "Ya puedes confirmar"
          : `Faltan ${minutos} minutos y ${segundos} segundos`}
      </span>
    </div>
  );
}
