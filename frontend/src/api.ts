const base = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");
let access = "";
let renewal: Promise<boolean> | undefined;
let early: ReturnType<typeof setTimeout> | undefined;
// Huella aleatoria del navegador para la regla R4 (dispositivo nuevo). No identifica a la persona.
function device() {
  // Build de demo: un identificador fijo ya sembrado como confiable en la base.
  const fijo = import.meta.env.VITE_DISPOSITIVO_DEMO as string | undefined;
  if (fijo) return fijo;
  try {
    let id = localStorage.getItem("mandale.dispositivo");
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem("mandale.dispositivo", id);
    }
    return id;
  } catch {
    return "";
  }
}
type Token = { access: string; expires_in?: number };
// §2.2: el acceso vive solo en memoria y se renueva unos 60 s antes de vencer.
function keep(r: Token) {
  access = r.access;
  clearTimeout(early);
  if (r.expires_in)
    early = setTimeout(
      () => void renew().catch(() => undefined),
      Math.max(r.expires_in - 60, 5) * 1000,
    );
}
function drop() {
  access = "";
  clearTimeout(early);
}
export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
    public status?: number,
  ) {
    super(message);
  }
}
async function request<T>(
  path: string,
  data?: unknown,
  method = data === undefined ? "GET" : "POST",
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (path.startsWith("/auth/")) headers["X-Requested-With"] = "mandale-pwa";
  else if (access) headers.Authorization = "Bearer " + access;
  if (path.startsWith("/envios/") || path.startsWith("/me/dispositivos")) {
    const id = device();
    if (id) headers["X-Dispositivo"] = id;
  }
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(base + path, {
    method,
    headers,
    credentials: "same-origin",
    cache: "no-store",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  if (r.status === 204) return undefined as T;
  const json = await r.json().catch(() => ({}));
  if (!r.ok)
    throw new ApiError(
      json.error || "servicio",
      json.mensaje || "El servicio no respondió. Intenta de nuevo.",
      json.detalles,
      r.status,
    );
  return json;
}
export function renew() {
  if (!renewal)
    renewal = request<Token>("/auth/token/renovar", {})
      .then((r) => {
        keep(r);
        return true;
      })
      .catch((e) => {
        if (
          e instanceof ApiError &&
          (e.code === "sesion_expirada" || e.status === 401)
        ) {
          drop();
          return false;
        }
        throw e;
      })
      .finally(() => {
        renewal = undefined;
      });
  return renewal;
}
export async function api<T>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  try {
    return await request<T>(path, data, method);
  } catch (e) {
    if (!(e instanceof ApiError) || e.code !== "token_expirado") throw e;
    if (await renew()) return request<T>(path, data, method);
    window.dispatchEvent(new Event("sesion-vencida"));
    throw e;
  }
}
export async function login(email: string, password: string) {
  keep(await request<Token>("/auth/token", { email, password }));
}
export async function logout() {
  await request("/auth/salir", {});
  drop();
}
export const message = (e: unknown) =>
  e instanceof ApiError
    ? e.message
    : "No pudimos conectar. Comprueba tu conexión y vuelve a intentar.";
export type User = {
  id: string;
  nombre: string;
  pais?: string;
  email?: string;
  segmento?: string;
};
export type Dest = {
  id: string;
  nombre: string;
  pais: string;
  moneda: string;
  metodo: string;
  identificador: string;
  relacion?: string;
  conocido?: boolean;
  fecha_alta?: string;
};
export type Country = { codigo: string; nombre: string; moneda_local: string };
export type Route = {
  ruta: string;
  comision_usd: number;
  monto_destino: number;
  llega_en: string;
  disponible?: boolean;
  recomendada: boolean;
  total_debitado_usd?: number;
  avisos?: { texto: string }[];
  // M5 (contrato §7.2): en la moneda de origen y costo real en USD
  comision_origen?: number;
  debito_origen?: number;
  costo_total_usd?: number;
  ahorro_banco_usd?: number; // referencia del banco − costo total, calculado en el backend
};
export type Quote = {
  monto_usd: number;
  tasa: number;
  moneda_destino: string;
  rutas: Route[];
  recarga: { necesaria: boolean; desde_moneda: string; monto_local: number };
  referencia_banco_tradicional?: {
    costo_usd: number;
    llega_en: string;
    supuesto: boolean;
  };
  // M5 (contrato §7.2), opcionales
  moneda_origen?: string;
  monto_origen?: number;
  tasa_mercado?: number;
  tasa_aplicada?: number;
  costo_total_usd?: { total: number; comision_usd: number; cambio_usd: number };
  saldo_origen?: number;
};
export type Op = {
  operacion_id: string;
  estado: string;
  clave_idempotencia?: string;
  disponible_desde?: string;
  completada_en?: string;
  creado_en?: string; // §7.9: cuándo se cotizó
  vence_en?: string; // §7.9: solo en pendiente (creado_en + 30 min)
  riesgo: null | {
    pedir_proposito: boolean;
    nivel: string;
    opciones: string[];
    senales: string[];
    puntaje?: number;
    monto_parcial_max_usd?: number;
  };
  resumen: {
    destinatario_id: string;
    monto_usd: number;
    comision_usd: number;
    total_debitado_usd?: number;
    ahorro_banco_usd?: number | null;
    monto_destino: number;
    moneda_destino: string;
    ruta: string;
    recarga_usd: number;
    // M5 (contrato §7.3, §7.9), opcionales
    moneda_origen?: string;
    monto_origen?: number;
    debito_origen?: number;
    costo_total_usd?: number;
  };
};
// Sin localStorage para envíos ni montos: el historial, los pendientes y los pausados salen de la API.
// Borra lo que versiones anteriores dejaron guardado en este navegador.
export function limpiarAlmacenamientoAnterior() {
  try {
    for (const k of Object.keys(localStorage))
      if (k === "mandale.ultimo" || k.startsWith("mandale.envios.")) localStorage.removeItem(k);
  } catch {
    // Sin storage: no hay nada que limpiar.
  }
}
// Formato regional en un solo módulo (montos, tasas, fechas). Se reexporta para no cambiar
// los imports existentes.
export { money, date } from "./formato";
export const states: Record<string, string> = {
  completada: "Dinero acreditado",
  pendiente: "Envío solicitado",
  pausada: "En pausa",
  fallida: "Envío fallido",
  cancelada: "Cancelado",
};
export const methods: Record<string, string> = {
  billetera: "Billetera digital",
  cuenta_bancaria: "Cuenta bancaria",
  qr: "Código QR",
};
export const paths: Record<string, string> = {
  dolar_digital_qr: "Dólar digital",
  transferencia_bancaria: "Transferencia bancaria",
};
export function go(path: string, replace = false) {
  // Después de confirmar, el formulario se reemplaza: atrás no vuelve a los datos cargados.
  if (replace) history.replaceState({}, "", path);
  else history.pushState({}, "", path);
  window.dispatchEvent(new Event("popstate"));
  window.scrollTo(0, 0);
}
