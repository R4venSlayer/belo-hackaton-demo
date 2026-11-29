import type { ReactNode } from "react";

/*
 * Iconos del chrome (Lucide, trazo 1,75, 24×24). Se inlinean para no añadir una
 * dependencia ni pedir nada a terceros (CSP `script-src 'self'`).
 */
export type IconName =
  | "inicio"
  | "enviar"
  | "actividad"
  | "radar"
  | "usuario"
  | "asistente"
  | "flecha-izq"
  | "chevron"
  | "reloj"
  | "escudo"
  | "check"
  | "equis"
  | "alerta"
  | "compartir"
  | "copiar"
  | "ojo"
  | "ojo-tachado"
  | "telegram"
  | "mas"
  | "menos"
  | "candado"
  | "billete"
  | "tendencia";

const TRAZOS: Record<IconName, ReactNode> = {
  inicio: (
    <>
      <path d="m3 10 9-7 9 7" />
      <path d="M5 9v12h14V9" />
      <path d="M9 21v-7h6v7" />
    </>
  ),
  enviar: (
    <>
      <path d="m22 2-7 20-4-9-9-4Z" />
      <path d="M22 2 11 13" />
    </>
  ),
  actividad: <path d="M3 12h4l3 8 4-16 3 8h4" />,
  radar: (
    <>
      <path d="M19.07 4.93A10 10 0 1 0 21 12" />
      <path d="M15.54 8.46A5 5 0 1 0 17 12" />
      <path d="m12 12 7-7" />
      <circle cx="12" cy="12" r="0.75" />
    </>
  ),
  usuario: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4 4-6.5 8-6.5s8 2.5 8 6.5" />
    </>
  ),
  asistente: (
    <>
      <path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9.6 9.6 0 0 1-4.3-1L3 20l1.2-4A8.3 8.3 0 0 1 3 11.5a8.4 8.4 0 0 1 9-8.4 8.4 8.4 0 0 1 9 8.4Z" />
      <path d="M8 10h8M8 14h5" />
    </>
  ),
  "flecha-izq": (
    <>
      <path d="M19 12H5" />
      <path d="m12 19-7-7 7-7" />
    </>
  ),
  chevron: <path d="m9 18 6-6-6-6" />,
  reloj: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  escudo: (
    <>
      <path d="M12 3 4 6v6c0 5 3.5 8.5 8 9 4.5-.5 8-4 8-9V6Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  check: <path d="m4 12 5 5L20 6" />,
  equis: <path d="M6 6l12 12M18 6 6 18" />,
  alerta: (
    <>
      <path d="M12 3 2 21h20Z" />
      <path d="M12 9v5" />
      <path d="M12 17h.01" />
    </>
  ),
  compartir: (
    <>
      <path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7" />
      <path d="M12 16V3" />
      <path d="m7 8 5-5 5 5" />
    </>
  ),
  copiar: (
    <>
      <rect x="9" y="9" width="12" height="12" rx="2" />
      <path d="M5 15V5a2 2 0 0 1 2-2h10" />
    </>
  ),
  ojo: (
    <>
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  "ojo-tachado": (
    <>
      <path d="m3 3 18 18" />
      <path d="M10.58 10.58A2 2 0 0 0 12 14a2 2 0 0 0 1.42-.58" />
      <path d="M9.88 5.09A10.94 10.94 0 0 1 12 5c6.5 0 10 7 10 7a17.6 17.6 0 0 1-3.22 4.19" />
      <path d="M6.61 6.61A17.6 17.6 0 0 0 2 12s3.5 7 10 7a10.9 10.9 0 0 0 5.39-1.39" />
    </>
  ),
  telegram: (
    <>
      <path d="m21 3-9 18-2-7-7-2Z" />
      <path d="M21 3 10 14" />
    </>
  ),
  mas: <path d="M12 5v14M5 12h14" />,
  menos: <path d="M5 12h14" />,
  candado: (
    <>
      <rect x="4" y="11" width="16" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </>
  ),
  billete: (
    <>
      <rect x="2" y="6" width="20" height="12" rx="2" />
      <circle cx="12" cy="12" r="2" />
      <path d="M6 12h.01M18 12h.01" />
    </>
  ),
  tendencia: (
    <>
      <path d="m22 7-8.5 8.5-5-5L2 17" />
      <path d="M16 7h6v6" />
    </>
  ),
};

export function Icon({
  name,
  size = 24,
  filled = false,
  className,
}: {
  name: IconName;
  size?: number;
  filled?: boolean;
  className?: string;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {TRAZOS[name]}
    </svg>
  );
}
