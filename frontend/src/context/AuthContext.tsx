"use client";

import React, { createContext, useContext, useState, useEffect, useLayoutEffect, useRef } from 'react';
import api, { setAuthToken, setSessionExpiredHandler } from "@/lib/api";
import { UserProfile } from "@/lib/types";
import { fromV2User } from "@/lib/api/v2/adapters";
import type { UserV2 } from "@/lib/api/v2/users";
import { devLoginV2, loginWithPasswordV2, logoutV2, stopImpersonationV2, switchScopeV2, verify2faV2 } from "@/lib/api/v2/auth";
import { getCompany } from "@/lib/api/v2/companies";
import { deletePushSubscription } from "@/lib/api/push";
import { getLastCompanyId, setLastCompanyId, LAST_COMPANY_KEY } from "@/lib/last-company";
import { LEGAL_LINKS } from "@/lib/legal-config";
import { isSafeInternalPath } from "@/lib/safe-internal-path";
import { isActingPlatformAdmin, isPlatformAdminUser } from "@/lib/acting-platform-admin";
import { clearSessionHint } from "@/lib/session-hint";
import { clearAssistantConversation } from "@/lib/assistant-conversation";
import { onImpersonationStartedElsewhere, setRecordingSession } from "@/lib/posthog";
import { useRouter } from 'next/navigation';
import posthog from 'posthog-js';
import { allowUnload, confirmNavigation, hasUnsavedChanges } from "@/hooks/use-unsaved-changes";

interface AuthContextType {
    user: UserProfile | null;
    loading: boolean;
    login: (email: string, password: string, redirectTo?: string) => Promise<{ requires2FA: boolean }>;
    devLogin: (options?: { silent?: boolean }) => Promise<{ requires2FA: boolean }>;
    verify2FA: (code: string, companyId?: string, redirectTo?: string) => Promise<void>;
    logout: () => void;
    stopImpersonation: () => Promise<void>;
    switchScope: (companyId: string | null, viewAs?: 'manager' | 'worker') => Promise<void>;
    checkAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType>({
    user: null,
    loading: true,
    login: async () => { return { requires2FA: false } },
    devLogin: async () => { return { requires2FA: false } },
    verify2FA: async () => { },
    logout: () => { },
    stopImpersonation: async () => { },
    switchScope: async () => { },
    checkAuth: async () => { },
});

export const useAuth = () => useContext(AuthContext);

const analyticsEnabled = () => Boolean(process.env.NEXT_PUBLIC_POSTHOG_KEY) && posthog.__loaded;

// Issue #480: contador de secuencia. Cada identifyUser y cada resetAnalytics lo incrementan; una
// respuesta obsoleta (logout o cambio de empresa durante la peticion) no vuelve a identificar.
let secuenciaAnalytics = 0;

// Issue #480: no bloquea fetchUser (se llama con void). Si getCompany falla, identifica sin company_name.
async function identifyUser(u: UserProfile) {
  const secuencia = ++secuenciaAnalytics;
  // #509: una sesion suplantada no se identifica en PostHog.
  if (!analyticsEnabled() || !u?.id || u.isImpersonated) return;
  const companyId = u.activeCompanyId ?? null;
  const propiedades: Record<string, string | null> = { role: u.role, company_id: companyId };
  if (!companyId) {
    propiedades.company_name = null;
  } else {
    try {
      const empresa = await getCompany(companyId, { meta: { silent: true } });
      // Empresa unipersonal (has_single_active_member) con nombre libre elegido por la persona (#495) o con el
      // nombre por defecto ("Empresa de <Nombre> <Apellido>"): no se envia el nombre real.
      // El prefijo lo fija build_autonomous_company_name en el backend (R-ACC-75); si cambia, hay que cambiar este filtro.
      const esUnipersonal = "has_single_active_member" in empresa && empresa.has_single_active_member === true;
      propiedades.company_name = esUnipersonal || empresa.name.startsWith("Empresa de ") ? "usuario" : empresa.name;
    } catch {
      // Sin company_name: el identify se envia igualmente
    }
  }
  if (secuencia !== secuenciaAnalytics) return;
  posthog.identify(String(u.id), propiedades);
}

function resetAnalytics() {
  secuenciaAnalytics++;
  if (!analyticsEnabled()) return;
  posthog.reset();
}

// Issue #440: viven en lib para que los hooks las usen aunque los tests mockeen este modulo.
export { isPlatformAdminUser, isActingPlatformAdmin };

// Pantalla de inicio tras iniciar sesion, segun el rol.
export function homePathFor(u: UserProfile | null | undefined): string {
    if (isPlatformAdminUser(u)) return '/admin/companies';
    // Issue #307: isManager vale para cualquier empresa; manda el rol activo de la empresa actual (R-ACC-04).
    if (u?.activeRole === 'manager') return '/manager/calendar';
    return '/dashboard';
}

// Rutas que un visitante sin sesion puede abrir: un 401 en ellas no cierra sesion ni redirige a /login.
const VISITOR_PATHS: string[] = ['/', '/home', '/invitations/accept', ...LEGAL_LINKS.map((link) => link.href)];
const PUBLIC_PATHS: string[] = [...VISITOR_PATHS, '/login', '/register', '/verify-email', '/forgot-password', '/reset-password'];

function safeInternalPath(path?: string): string | null {
    return isSafeInternalPath(path) ? path : null;
}

const TIEMPO_MAX_SERVICE_WORKER_MS = 2000;

// Issue #441: da de baja en el navegador la suscripcion push (best-effort, nunca bloquea el cierre de sesion).
async function darDeBajaSuscripcionNavegador() {
  if (typeof window === 'undefined' || !('serviceWorker' in navigator)) return;
  let temporizador: ReturnType<typeof setTimeout> | undefined;
  try {
    const sinServiceWorker = new Promise<never>((_, reject) => {
      temporizador = setTimeout(() => reject(new Error('Service worker no listo')), TIEMPO_MAX_SERVICE_WORKER_MS);
    });
    const registration = await Promise.race([navigator.serviceWorker.ready, sinServiceWorker]);
    const suscripcion = await registration.pushManager.getSubscription();
    await suscripcion?.unsubscribe();
  } catch (error) {
    console.error("No se pudo dar de baja la suscripcion push del navegador:", error);
  } finally {
    clearTimeout(temporizador);
  }
}

// Da de baja la suscripcion push de este dispositivo (issue #96 y #441). Un fallo no impide cerrar sesion.
async function darDeBajaSuscripcionPush() {
  let suscripcionId: string | null = null;
  try {
    suscripcionId = localStorage.getItem('push_subscription_id');
  } catch {
    suscripcionId = null;
  }
  if (suscripcionId) {
    try {
      await deletePushSubscription(suscripcionId);
    } catch (error) {
      console.error("No se pudo dar de baja la suscripcion push:", error);
    } finally {
      try {
        localStorage.removeItem('push_subscription_id');
      } catch {
        // Sin acceso a localStorage no hay id que limpiar
      }
    }
  }
  // Tambien sin id guardado: el navegador puede conservar una suscripcion huerfana.
  await darDeBajaSuscripcionNavegador();
}

// Un PA o una sesion suplantada no guardan empresa recordada.
function rememberActiveCompany(u: UserProfile | null | undefined) {
  if (!u || isPlatformAdminUser(u) || u.isImpersonated || !u.activeCompanyId) return;
  setLastCompanyId(LAST_COMPANY_KEY, u.activeCompanyId);
}

// Issue #547: las acciones del usuario que abandonan la pantalla piden confirmacion ANTES de llamar al
// backend. Las llamadas internas (sesion caducada, fallback) usan la accion sin envolver.
function guardUnsaved<A extends unknown[]>(action: (...args: A) => Promise<void>): (...args: A) => Promise<void> {
    return (...args: A) => {
        if (!hasUnsavedChanges()) return action(...args);
        confirmNavigation(() => {
            allowUnload(true);
            void action(...args);
        });
        return Promise.resolve();
    };
}

export const AuthProvider = ({ children }: { children: React.ReactNode }) => {
    const [user, setUser] = useState<UserProfile | null>(null);
    const [loading, setLoading] = useState(true);
    // #481: el ultimo /v2/me fallo sin 401 (red, 500, 429): la sesion no se sabe y no se graba.
    const [sesionIncierta, setSesionIncierta] = useState(false);
    const router = useRouter();
    const loggingOutRef = useRef(false);

    const fetchUser = async (retryDev: boolean = true): Promise<UserProfile | null> => {
        try {
            // En la landing y en las paginas legales la comprobacion de sesion es silenciosa: un visitante no debe ver errores del backend.
            const onVisitorPage = typeof window !== 'undefined' && VISITOR_PATHS.includes(window.location.pathname);
            const response = await api.get<UserV2>('/v2/me', { meta: { silent: onVisitorPage, skipSessionExpired: true } });
            const profile = fromV2User(response.data);
            setUser(profile);
            setSesionIncierta(false);
            void identifyUser(profile);
            rememberActiveCompany(profile);
            return profile;
        } catch (error: any) {
            if (error.response?.status === 401 && retryDev && process.env.NEXT_PUBLIC_DEV_LOGIN_BYPASS === 'true') {
                try {
                    await devLoginV2({ silent: true });
                    return await fetchUser(false);
                } catch {
                    // Si falla el auto-login en dev, continuar con flujo habitual
                }
            }

            // #481: solo un 401 prueba que no hay sesion; otros fallos dejan la sesion sin resolver.
            setSesionIncierta(error.response?.status !== 401);

            // Suppress 401 errors from console to avoid Next.js error overlay
            if (error.response?.status !== 401) {
                console.error("Failed to fetch user:", error);
            } else {
                // La sesion caduca: la pista de sesion deja de ser valida.
                clearSessionHint();
                const path = typeof window !== 'undefined' ? window.location.pathname : '';
                if (!PUBLIC_PATHS.includes(path)) {
                    logout();
                } else {
                    setAuthToken(null);
                    setUser(null);
                    // Issue #622: la conversacion del asistente no sobrevive a la sesion caducada.
                    clearAssistantConversation();
                    // Issue #480: invalida una identificacion pendiente de la sesion anterior (sin posthog.reset).
                    secuenciaAnalytics++;
                }
            }
            return null;
        } finally {
            setLoading(false);
        }
    };

    const checkAuth = async () => {
        // In Cookie mode, we just try to fetch the user. 
        // If the browser has the HttpOnly cookie, this will succeed.
        await fetchUser();
    };

    useEffect(() => {
        checkAuth();
    }, []);

    // #481: la grabacion queda bloqueada hasta resolver la sesion y si es una suplantacion.
    useLayoutEffect(() => {
        setRecordingSession(loading || sesionIncierta ? null : Boolean(user?.isImpersonated));
    }, [user, loading, sesionIncierta]);

    // #509: otra pestana inicio una suplantacion (las cookies son compartidas): esta deja de grabar y
    // de enviar eventos. Al recuperar el foco se revalida la sesion por si el aviso no llego.
    useEffect(() => {
        const bloquear = () => setRecordingSession(true);
        const revalidar = async () => {
            if (document.visibilityState !== 'visible') return;
            try {
                const response = await api.get<UserV2>('/v2/me', { meta: { silent: true, skipSessionExpired: true } });
                if (response.data.is_impersonated) bloquear();
            } catch {
                // Sin respuesta no se decide nada: el estado actual se mantiene.
            }
        };
        const cancelarAviso = onImpersonationStartedElsewhere(bloquear);
        document.addEventListener('visibilitychange', revalidar);
        window.addEventListener('focus', revalidar);
        return () => {
            cancelarAviso();
            document.removeEventListener('visibilitychange', revalidar);
            window.removeEventListener('focus', revalidar);
        };
    }, []);

    const devLogin = async (options?: { silent?: boolean }) => {
        try {
            const tokenData = await devLoginV2(options);
            setAuthToken(tokenData.access_token);
            const userData = await fetchUser();

            router.push(homePathFor(userData));
            return { requires2FA: false };
        } catch (error) {
            if (!options?.silent) {
                console.error("Error en bypass de inicio de sesión en desarrollo:", error);
            }
            throw error;
        }
    };

    const login = async (email: string, password: string, redirectTo?: string) => {
        const formData = new URLSearchParams();
        formData.append('username', email);
        formData.append('password', password);

        // Add Device Token if exists
        let deviceToken: string | null = null;
        try {
            deviceToken = localStorage.getItem('device_token');
        } catch {
            deviceToken = null;
        }
        if (deviceToken) {
            formData.append('device_token', deviceToken);
        }

        // Sugerencia de empresa; el backend valida la membresia
        const lastCompanyId = getLastCompanyId(LAST_COMPANY_KEY);
        if (lastCompanyId) {
            formData.append('company_id', lastCompanyId);
        }

        const tokenData = await loginWithPasswordV2(formData);

        if (tokenData.requires_2fa) {
            // Provisional token is also in a cookie now
            return { requires2FA: true };
        }

        setAuthToken(tokenData.access_token);

        const userData = await fetchUser();

        router.push(safeInternalPath(redirectTo) ?? homePathFor(userData));
        return { requires2FA: false };
    };

    const verify2FA = async (code: string, companyId?: string, redirectTo?: string) => {
        const body: { code: string; company_id?: string } = { code };
        if (companyId) {
            body.company_id = companyId;
        }
        const tokenData = await verify2faV2(body);
        // setAuthToken handles the 'cookie' signal
        setAuthToken(tokenData.access_token);

        const userData = await fetchUser();

        const safeNext = safeInternalPath(redirectTo);
        if (safeNext) {
            router.push(safeNext);
        } else if (userData?.role === 'admin') {
            router.push('/admin/companies');
        } else if (userData?.activeRole === 'manager') {
            router.push('/manager/calendar');
        } else {
            router.push('/dashboard');
        }
    };

    const logout = async () => {
        // Idempotente: las peticiones que fallan durante el cierre no relanzan otro logout.
        if (loggingOutRef.current) return;
        loggingOutRef.current = true;
        // La baja push necesita la sesion activa: va antes de cerrarla en el servidor.
        await darDeBajaSuscripcionPush();
        try {
            await logoutV2();
        } catch (error) {
            console.error("Logout failed on server:", error);
        } finally {
            setAuthToken(null);
            setUser(null);
            clearSessionHint();
            // Issue #622: el cierre de sesion borra la conversacion del asistente.
            clearAssistantConversation();
            resetAnalytics();
            localStorage.removeItem('token');
            sessionStorage.removeItem('token');
            router.push('/login');
            loggingOutRef.current = false;
        }
    };

    // Ultima version de logout para el manejador de sesion caducada (evita closures viejas).
    const logoutRef = useRef(logout);
    logoutRef.current = logout;

    // Issue #349: si el interceptor no puede renovar la sesion, cierra sesion (o limpia el estado en paginas publicas).
    useEffect(() => {
        setSessionExpiredHandler(() => {
            const path = window.location.pathname;
            if (!PUBLIC_PATHS.includes(path)) {
                logoutRef.current();
            } else {
                setAuthToken(null);
                setUser(null);
                // Issue #622: la conversacion del asistente no sobrevive a la sesion caducada.
                clearAssistantConversation();
                // Issue #480: invalida una identificacion pendiente de la sesion anterior (sin posthog.reset).
                secuenciaAnalytics++;
            }
        });
        return () => setSessionExpiredHandler(null);
    }, []);

    const stopImpersonation = async () => {
        try {
            await stopImpersonationV2();
            // Recarga completa (issue #507): actualizar el usuario en React relanzaria las consultas de la pagina suplantada como administrador sin empresa (422).
            window.location.href = '/admin/users';
        } catch (error) {
            console.error("Failed to stop impersonation:", error);
            allowUnload(false);
            logout(); // Fallback to logout on error
        }
    };

    const switchScope = async (companyId: string | null, viewAs?: 'manager' | 'worker') => {
        try {
            await switchScopeV2({ company_id: companyId, view_as: viewAs });
            // fetchUser guarda activeCompanyId en el navegador (no aplica a PA)
            const userData = await fetchUser();
            // Force a full page reload to clear all caches and ensure everything (Sidebar, etc) reflects the new context
            if (!companyId) {
                window.location.href = '/admin/companies';
            } else if (isPlatformAdminUser(userData) && !viewAs) {
                window.location.href = `/admin/companies/${companyId}`;
            } else if (userData?.activeRole === 'manager') {
                window.location.href = '/manager/dashboard';
            } else {
                window.location.href = '/dashboard';
            }
        } catch (error) {
            console.error("Failed to switch scope:", error);
            allowUnload(false);
        }
    };

    return (
        <AuthContext.Provider
            value={{
                user,
                loading,
                login,
                devLogin,
                verify2FA,
                logout: guardUnsaved(logout),
                stopImpersonation: guardUnsaved(stopImpersonation),
                switchScope: guardUnsaved(switchScope),
                checkAuth,
            }}
        >
            {children}
        </AuthContext.Provider>
    );
};
