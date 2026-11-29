/* Último estado conocido para abrir la app sin red. Solo datos de la demo. */
export type Ultimo = {
  nombre?: string;
  saldo?: number;
  ahorro?: number;
  mes?: string;
  fecha: string;
};
const CLAVE = "mandale.ultimo";

export function leerUltimo(): Ultimo | null {
  try {
    const crudo = localStorage.getItem(CLAVE);
    if (!crudo) return null;
    const d = JSON.parse(crudo) as Ultimo;
    return d && typeof d.fecha === "string" ? d : null;
  } catch {
    return null;
  }
}

export function guardarUltimo(patch: Partial<Omit<Ultimo, "fecha">>) {
  try {
    const previo = leerUltimo() || {};
    const limpio = Object.fromEntries(
      Object.entries(patch).filter(([, v]) => v !== undefined),
    );
    localStorage.setItem(
      CLAVE,
      JSON.stringify({ ...previo, ...limpio, fecha: new Date().toISOString() }),
    );
  } catch {
    // Sin storage: el resto de la app sigue funcionando.
  }
}
