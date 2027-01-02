import axios from 'axios';
import { getPlanLimitFromError } from '@/lib/api/v2/plan-limit';

// Ensure this matches your backend URL.
// In Docker, client-side requests go to localhost:8000 externally.
// Use same origin with /api prefix, which Next.js will proxy
// This avoids CORS and IP issues entirely
const API_URL = process.env.NEXT_PUBLIC_API_URL || '/api';

/**
 * Global Axios instance configured with base URL and default headers.
 * Used for all API requests to the backend.
 */
const api = axios.create({
  baseURL: API_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Sets the authentication token for all future API requests (Fallback/Compatibility).
 * In Cookie mode, this is mostly ignored as cookies are handled by the browser.
 * 
 * @param token - The JWT access token or null to clear it.
 */
export const setAuthToken = (token: string | null) => {
  if (token && token !== 'cookie') {
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`;
  } else {
    delete api.defaults.headers.common['Authorization'];
  }
};

declare module 'axios' {
  interface AxiosRequestConfig {
    /** `silent: true` evita el toast automatico del interceptor de errores. */
    meta?: {
      silent?: boolean;
      /** La peticion gestiona su propio 401 y no dispara el manejador de sesion caducada. */
      skipSessionExpired?: boolean;
    };
    /** Flag interno: la peticion ya se repitio tras renovar la sesion. */
    _retriedAfterRefresh?: boolean;
  }
}

/** Datos tecnicos minimos que viajan con un reporte de error a soporte. */
export type SupportErrorDetail = {
  endpoint?: string;
  method?: string;
  status?: number;
  message?: string;
  request_id?: string;
};

export interface ErrorNotification {
  variant: 'destructive';
  title: string;
  description: string;
  supportDetail?: SupportErrorDetail;
}

type ErrorNotifier = (notification: ErrorNotification) => void;

let errorNotifier: ErrorNotifier | null = null;

/**
 * Registra la funcion que muestra los errores de la API al usuario
 * (`providers.tsx` la conecta con `useToast`). `null` la desregistra.
 */
export const setErrorNotifier = (fn: ErrorNotifier | null) => {
  errorNotifier = fn;
};

const notifiedErrors = new WeakSet<object>();

/**
 * True si el interceptor ya aviso de este error. El aviso local de la pantalla
 * no debe lanzarse: sustituiria al global (solo se ve un aviso a la vez).
 */
export function wasErrorNotified(error: unknown): boolean {
  return typeof error === 'object' && error !== null && notifiedErrors.has(error);
}

type SessionExpiredHandler = () => void;

let sessionExpiredHandler: SessionExpiredHandler | null = null;

/**
 * Registra la funcion que se llama cuando la sesion no se puede renovar
 * (AuthContext cierra la sesion). `null` la desregistra.
 */
export const setSessionExpiredHandler = (fn: SessionExpiredHandler | null) => {
  sessionExpiredHandler = fn;
};

const REFRESH_PATH = '/v2/auth/refresh-token';
// Rutas de autenticacion que nunca intentan renovar la sesion ante un 401.
const NO_REFRESH_PATHS = [REFRESH_PATH, '/v2/auth/token', '/v2/auth/logout', '/v2/auth/verify-2fa', '/v2/auth/dev-login'];

let refreshPromise: Promise<void> | null = null;

/**
 * Renueva el access token con el refresh token (cookie). Las peticiones que fallan
 * a la vez comparten un unico refresh en curso.
 */
function refreshSession(): Promise<void> {
  if (!refreshPromise) {
    refreshPromise = api
      .post(REFRESH_PATH, undefined, { meta: { silent: true } })
      .then(() => undefined)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

function notifySessionExpired(config: { meta?: { skipSessionExpired?: boolean } }) {
  if (config.meta?.skipSessionExpired) return;
  sessionExpiredHandler?.();
}

const FALLBACK_DESCRIPTION = 'Ha ocurrido un error inesperado. Intentalo de nuevo.';

type ErrorContext = Record<string, unknown> | null | undefined;

/** Texto por `type` de Pydantic; una funcion cuando necesita un valor de `ctx`. */
const TEXT_BY_TYPE: Record<string, string | ((ctx: ErrorContext) => string | undefined)> = {
  missing: 'Campo obligatorio',
  string_too_short: withValue('min_length', (v) => `Debe tener al menos ${v} caracteres`),
  string_too_long: withValue('max_length', (v) => `Debe tener como máximo ${v} caracteres`),
  greater_than: withValue('gt', (v) => `Debe ser mayor que ${v}`),
  greater_than_equal: withValue('ge', (v) => `Debe ser como mínimo ${v}`),
  less_than: withValue('lt', (v) => `Debe ser menor que ${v}`),
  less_than_equal: withValue('le', (v) => `Debe ser como máximo ${v}`),
  int_parsing: 'Debe ser un número válido',
  int_type: 'Debe ser un número válido',
  float_parsing: 'Debe ser un número válido',
  float_type: 'Debe ser un número válido',
  decimal_parsing: 'Debe ser un número válido',
  decimal_type: 'Debe ser un número válido',
  finite_number: 'Debe ser un número válido',
  date_parsing: 'Fecha no válida',
  date_type: 'Fecha no válida',
  date_from_datetime_parsing: 'Fecha no válida',
  datetime_parsing: 'Fecha no válida',
  datetime_type: 'Fecha no válida',
  datetime_from_date_parsing: 'Fecha no válida',
  time_parsing: 'Hora no válida',
  time_type: 'Hora no válida',
};

function withValue(key: string, buildText: (value: string) => string) {
  return (ctx: ErrorContext) => {
    const value = ctx?.[key];
    return typeof value === 'number' || typeof value === 'string' ? buildText(String(value)) : undefined;
  };
}

/** Traduce un error 422 de Pydantic al español; si no hay traducción, "Valor no válido". */
function translateMessage(error: { type?: unknown; msg: string; ctx?: unknown }): string {
  const { type, msg } = error;
  if (typeof type !== 'string') return msg;

  const ownMessage = /^(?:Value error|Assertion failed), ([\s\S]*)$/.exec(msg);
  if (ownMessage) return ownMessage[1];
  if (msg.startsWith('value is not a valid email address')) return 'Correo electrónico no válido';

  if (Object.prototype.hasOwnProperty.call(TEXT_BY_TYPE, type)) {
    const entry = TEXT_BY_TYPE[type];
    const text = typeof entry === 'string' ? entry : entry(error.ctx as ErrorContext);
    if (text) return text;
  }
  return 'Valor no válido';
}

/**
 * Convierte el `detail` de FastAPI en texto legible. Acepta una cadena o la
 * lista de errores 422 (`[{ type, msg, loc, ctx }]`), traducidos al espanol; lo demas da cadena vacia.
 */
export function formatErrorDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (!Array.isArray(detail)) return '';

  return detail
    .map((item) => {
      if (!item || typeof item !== 'object') return '';
      const { msg, loc, type, ctx } = item as { msg?: unknown; loc?: unknown; type?: unknown; ctx?: unknown };
      if (typeof msg !== 'string' || !msg) return '';
      const text = translateMessage({ type, msg, ctx });
      const field = Array.isArray(loc)
        ? loc.filter((part) => part !== 'body' && part !== 'query').join('.')
        : '';
      return field ? `${field}: ${text}` : text;
    })
    .filter(Boolean)
    .join('; ');
}

export const SUSPENDED_COMPANY_DETAIL = 'Empresa inactiva o suspendida';
export const SUSPENDED_COMPANY_MESSAGE = 'Tu empresa esta suspendida. Contacta con el administrador';

// Issue #307: aviso al redirigir por falta de permiso (guard de /manager y parte diario).
export const NO_ACCESS_MESSAGE = 'No tienes acceso a esta página';

/** Issue #307: true si el error es un 403 (falta de permiso para la operacion). */
export function isForbiddenError(error: unknown): boolean {
  return (error as { response?: { status?: number } } | null)?.response?.status === 403;
}

/** True si el error es el 403 que el backend devuelve para una empresa suspendida. */
export function isSuspendedCompanyError(error: unknown): boolean {
  const response = (error as { response?: { status?: number; data?: { detail?: unknown } } })?.response;
  return response?.status === 403 && response.data?.detail === SUSPENDED_COMPANY_DETAIL;
}

/**
 * Texto de error para mostrar en pantalla cuando una carga falla (en vez de
 * pintar una lista vacia): mensaje de empresa suspendida, `detail` del backend o `fallback`.
 */
export function describeLoadError(error: unknown, fallback: string): string {
  if (isSuspendedCompanyError(error)) return SUSPENDED_COMPANY_MESSAGE;
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return formatErrorDetail(detail) || fallback;
}

function titleForStatus(status: number): string | null {
  switch (status) {
    case 403:
      return 'Sin permiso';
    case 404:
      return 'No encontrado';
    case 409:
      return 'Conflicto';
    case 422:
      return 'Datos no validos';
    default:
      return status >= 500 ? 'Error del servidor' : null;
  }
}

const NETWORK_TITLE = 'Error de conexion';
const NETWORK_DESCRIPTION = 'No se ha podido conectar con el servidor. Comprueba tu conexion.';
const OFFLINE_TITLE = 'Sin conexión';
const OFFLINE_DESCRIPTION = 'Comprueba tu conexión a internet e inténtalo de nuevo.';
const SUPPORT_REPORTS_PATH = '/v2/support/reports';
const SUPPORT_MESSAGE_MAX = 1000;

/** Ruta de la peticion sin query string ni hash. */
function endpointOf(url: unknown): string | undefined {
  if (typeof url !== 'string' || !url) return undefined;
  return url.split(/[?#]/)[0];
}

function requestIdOf(headers: unknown): string | undefined {
  const value = (headers as Record<string, unknown> | undefined)?.['x-request-id'];
  return typeof value === 'string' && value ? value : undefined;
}

/** Quita las claves undefined para no enviar campos vacios. */
function withoutUndefined(detail: SupportErrorDetail): SupportErrorDetail {
  return Object.fromEntries(
    Object.entries(detail).filter(([, value]) => value !== undefined),
  ) as SupportErrorDetail;
}

// El 401 intenta una vez renovar la sesion con el refresh token y repite la peticion
// una sola vez. Si la renovacion falla con 401 o 403, avisa al manejador de sesion
// caducada (AuthContext cierra la sesion) y no muestra toast. Un fallo de red o del
// servidor (5xx, 429, otros) solo rechaza la peticion. Las peticiones canceladas no
// notifican. El 409 `plan_limit_confirmation_required` no notifica: lo muestra el
// dialogo PlanLimitWarning de la pantalla, que permite confirmar el cargo extra.
// El 409 `plan_hard_limit` y el resto de 409 notifican como conflicto. Los errores
// de negocio (4xx) notifican sin datos de soporte; los 5xx y los fallos de red
// ofrecen "Enviar a soporte" salvo en el propio endpoint de soporte.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status: number | undefined = error?.response?.status;
    const silent = Boolean(error?.config?.meta?.silent);
    const isCancelled = axios.isCancel(error) || error?.code === 'ERR_CANCELED';
    const config = error?.config;

    if (status === 401 && config && !isCancelled) {
      const endpoint = endpointOf(config.url);
      if (!config._retriedAfterRefresh && !(endpoint && NO_REFRESH_PATHS.includes(endpoint))) {
        config._retriedAfterRefresh = true;
        return refreshSession().then(
          () => api.request(config),
          (refreshError) => {
            const refreshStatus: number | undefined = refreshError?.response?.status;
            if (refreshStatus === 401 || refreshStatus === 403) notifySessionExpired(config);
            return Promise.reject(error);
          },
        );
      }
      if (config._retriedAfterRefresh) notifySessionExpired(config);
    }

    const isConfirmableLimit = getPlanLimitFromError(error)?.code === 'plan_limit_confirmation_required';

    if (!silent && !isConfirmableLimit && errorNotifier) {
      const endpoint = endpointOf(error?.config?.url);
      const method: string | undefined =
        typeof error?.config?.method === 'string' ? error.config.method.toUpperCase() : undefined;
      const supportAllowed = endpoint !== SUPPORT_REPORTS_PATH;

      if (status) {
        const title = titleForStatus(status);
        if (title) {
          const description = formatErrorDetail(error.response.data?.detail) || FALLBACK_DESCRIPTION;
          const notification: ErrorNotification = { variant: 'destructive', title, description };
          if (status >= 500 && supportAllowed) {
            notification.supportDetail = withoutUndefined({
              endpoint,
              method,
              status,
              message: description.slice(0, SUPPORT_MESSAGE_MAX),
              request_id: requestIdOf(error.response.headers),
            });
          }
          errorNotifier(notification);
          notifiedErrors.add(error);
        }
      } else if (!error?.response && !isCancelled && typeof navigator !== 'undefined' && navigator.onLine === false) {
        // #764: sin conexion del dispositivo no hay nada que enviar a soporte.
        errorNotifier({
          variant: 'destructive',
          title: OFFLINE_TITLE,
          description: OFFLINE_DESCRIPTION,
        });
        notifiedErrors.add(error);
      } else if (!error?.response && !isCancelled) {
        const notification: ErrorNotification = {
          variant: 'destructive',
          title: NETWORK_TITLE,
          description: NETWORK_DESCRIPTION,
        };
        if (supportAllowed) {
          const message = typeof error?.message === 'string' && error.message ? error.message : NETWORK_DESCRIPTION;
          notification.supportDetail = withoutUndefined({
            endpoint,
            method,
            message: message.slice(0, SUPPORT_MESSAGE_MAX),
          });
        }
        errorNotifier(notification);
        notifiedErrors.add(error);
      }
    }

    return Promise.reject(error);
  },
);

// Initialization from storage removed - now relying on HttpOnly cookies
export default api;
