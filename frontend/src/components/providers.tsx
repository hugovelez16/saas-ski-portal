"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import { Toaster as SonnerToaster } from "sonner";
import posthog from "posthog-js";
import { PostHogProvider } from "posthog-js/react";

import { Toaster } from "@/components/ui/toaster";
import { ToastAction } from "@/components/ui/toast";
import { SupportReportProvider, useSupportReport } from "@/components/support/support-report-context";
import { NovedadesProvider } from "@/context/NovedadesContext";
import { useToast } from "@/hooks/use-toast";
import { setErrorNotifier, type ErrorNotification } from "@/lib/api";
import {
  SENSITIVE_ATTR,
  getRecordingBlocked,
  isRecordingExcluded,
  maskSensitiveAttribute,
  stripRequestUrl,
  subscribeRecordingSession,
} from "@/lib/posthog";

type CaptureResult = {
  uuid: string;
  event: string;
  properties: Record<string, unknown>;
};

export function stripUrl(value: unknown): unknown {
  if (typeof value !== "string") {
    return value;
  }

  try {
    const url = new URL(value);
    return url.origin + url.pathname;
  } catch {
    return value;
  }
}

// #509: sin sesion resuelta o con sesion suplantada no se envian eventos (decision del usuario en la issue;
// lo conservador es descartar tambien el $pageview inicial anterior a /v2/me). El resto se sanea.
export function beforeSendEvent(event: CaptureResult | null): CaptureResult | null {
  if (getRecordingBlocked()) {
    return null;
  }
  return sanitizeEvent(event);
}

export function sanitizeEvent(event: CaptureResult | null): CaptureResult | null {
  if (!event || !event.properties) {
    return event;
  }

  const urlFields = [
    "$current_url",
    "$referrer",
    "$initial_current_url",
    "$initial_referrer",
    // #481: la URL de entrada de la sesion puede llevar query con datos personales.
    "$session_entry_url",
    "$session_entry_referrer",
  ];

  const sanitizedProperties = { ...event.properties };

  urlFields.forEach((field) => {
    if (field in sanitizedProperties) {
      sanitizedProperties[field] = stripUrl(sanitizedProperties[field]);
    }
  });

  if (
    sanitizedProperties.$set &&
    typeof sanitizedProperties.$set === "object"
  ) {
    const setObj = sanitizedProperties.$set as Record<string, unknown>;
    const sanitizedSet = { ...setObj };
    Object.keys(sanitizedSet).forEach((key) => {
      sanitizedSet[key] = stripUrl(sanitizedSet[key]);
    });
    sanitizedProperties.$set = sanitizedSet;
  }

  if (
    sanitizedProperties.$set_once &&
    typeof sanitizedProperties.$set_once === "object"
  ) {
    const setOnceObj = sanitizedProperties.$set_once as Record<
      string,
      unknown
    >;
    const sanitizedSetOnce = { ...setOnceObj };
    Object.keys(sanitizedSetOnce).forEach((key) => {
      sanitizedSetOnce[key] = stripUrl(sanitizedSetOnce[key]);
    });
    sanitizedProperties.$set_once = sanitizedSetOnce;
  }

  return {
    ...event,
    properties: sanitizedProperties,
  };
}

// No reintenta peticiones rechazadas por autenticacion o permisos (401, 403);
// el resto mantiene la politica por defecto de React Query (3 reintentos).
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  const status = (error as { response?: { status?: number } })?.response?.status;
  if (status === 401 || status === 403) {
    return false;
  }
  return failureCount < 3;
}

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // With SSR, we usually want to set some default staleTime
        // to avoid refetching immediately on the client
        staleTime: 60 * 1000,
        retry: shouldRetryQuery,
      },
    },
  })
}

let browserQueryClient: QueryClient | undefined = undefined

function getQueryClient() {
  if (typeof window === 'undefined') {
    // Server: always make a new query client
    return makeQueryClient()
  } else {
    // Browser: make a new query client if we don't already have one
    // This is very important, so we don't re-make a new client if React
    // suspends during initial render. This may not be needed if we
    // have a suspense boundary ABOVE the component but better safe than sorry.
    if (!browserQueryClient) browserQueryClient = makeQueryClient()
    return browserQueryClient
  }
}

function PostHogInit({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  // #481: sin sesion resuelta o con sesion suplantada no se graba.
  const blocked = useSyncExternalStore(subscribeRecordingSession, getRecordingBlocked, () => true);

  // Layout effect para parar antes de que rrweb (MutationObserver, microtarea) serialice la pantalla excluida.
  useLayoutEffect(() => {
    const apiKey = process.env.NEXT_PUBLIC_POSTHOG_KEY;

    if (!apiKey) {
      return;
    }

    const excluded = isRecordingExcluded(pathname) || blocked;

    if (!posthog.__loaded) {
      posthog.init(apiKey, {
        api_host: process.env.NEXT_PUBLIC_POSTHOG_HOST || "https://eu.i.posthog.com",
        person_profiles: "identified_only",
        capture_pageview: "history_change",
        persistence: "memory",
        // #481: el texto y los atributos de los elementos pueden llevar datos personales;
        // la configuracion remota del proyecto no debe activar estas capturas.
        autocapture: false,
        rageclick: false,
        capture_dead_clicks: false,
        capture_heatmaps: false,
        // #481: las web vitals llevan la URL con su query; no se activan desde la configuracion remota.
        capture_performance: { web_vitals: false },
        // #481: enmascara los parametros de campana y, ademas, token y next (puede anidar un token).
        mask_personal_data_properties: true,
        custom_personal_data_properties: ["token", "next"],
        session_recording: {
          maskAllInputs: true,
          maskTextSelector: `[${SENSITIVE_ATTR}]`,
          maskAttributeFn: maskSensitiveAttribute,
          // La captura de red se puede activar desde el proyecto de PostHog: sin query, cabeceras ni cuerpo.
          maskCapturedNetworkRequestFn: stripRequestUrl,
          recordHeaders: false,
          recordBody: false,
        },
        enable_recording_console_log: false,
        disable_session_recording: excluded,
        before_send: (event) => beforeSendEvent(event),
      });
    }

    if (excluded) {
      posthog.stopSessionRecording();
    } else {
      posthog.startSessionRecording();
    }
  }, [pathname, blocked]);

  const apiKey = process.env.NEXT_PUBLIC_POSTHOG_KEY;

  if (!apiKey) {
    return <>{children}</>;
  }

  return (
    <PostHogProvider client={posthog}>
      {children}
    </PostHogProvider>
  );
}

function ApiErrorNotifier() {
  const { toast } = useToast();
  const { openSupportReport } = useSupportReport();

  useEffect(() => {
    setErrorNotifier((notification: ErrorNotification) => {
      const { supportDetail, ...visible } = notification;
      if (!supportDetail) {
        toast(visible);
        return;
      }
      toast({
        ...visible,
        action: (
          <ToastAction
            altText="Enviar a soporte"
            onClick={() => openSupportReport(supportDetail, notification.title)}
          >
            Enviar a soporte
          </ToastAction>
        ),
      });
    });
    return () => setErrorNotifier(null);
  }, [toast, openSupportReport]);

  return null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  // NOTE: Avoid useState for QueryClient in Next.js App Router if you encounter SSR issues.
  // Instead, use the singleton pattern or useMemo with careful checks.
  const queryClient = getQueryClient()

  return (
    <PostHogInit>
      <QueryClientProvider client={queryClient}>
        <SupportReportProvider>
          <NovedadesProvider>
            {children}
            <ApiErrorNotifier />
            <Toaster />
            <SonnerToaster />
          </NovedadesProvider>
        </SupportReportProvider>
      </QueryClientProvider>
    </PostHogInit>
  );
}
