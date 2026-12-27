import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render } from "@testing-library/react";
import {
  Providers,
  beforeSendEvent,
  sanitizeEvent,
  shouldRetryQuery,
  stripUrl,
} from "@/components/providers";
import posthog from "posthog-js";
import {
  getRecordingBlocked,
  maskSensitiveAttribute,
  resetRecordingSession,
  setRecordingSession,
  stripRequestUrl,
  subscribeRecordingSession,
} from "@/lib/posthog";
import type { ErrorNotification } from "@/lib/api";
import { ToastAction, ToastProvider, ToastViewport } from "@/components/ui/toast";

const { toastMock, setErrorNotifierMock, pathnameState } = vi.hoisted(() => ({
  toastMock: vi.fn(),
  setErrorNotifierMock: vi.fn(),
  pathnameState: { current: "/" },
}));

// La ruta actual se controla desde pathnameState para simular navegaciones.
vi.mock("next/navigation", () => ({
  usePathname: () => pathnameState.current,
}));

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast: toastMock }),
}));

// Se captura la funcion que ApiErrorNotifier registra; no se ejecuta el interceptor real.
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, setErrorNotifier: setErrorNotifierMock };
});

// El dialogo real se sustituye por un stub que expone si esta abierto.
vi.mock("@/components/support/support-report-dialog", () => ({
  SupportReportDialog: ({ open, errorTitle }: { open: boolean; errorTitle?: string }) => (
    <div data-testid="support-dialog" data-open={String(open)} data-title={errorTitle ?? ""} />
  ),
}));

vi.mock("posthog-js", () => ({
  default: {
    init: vi.fn(),
    identify: vi.fn(),
    reset: vi.fn(),
    startSessionRecording: vi.fn(),
    stopSessionRecording: vi.fn(),
    __loaded: false,
  },
}));

vi.mock("posthog-js/react", () => ({
  PostHogProvider: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="posthog-provider">{children}</div>
  ),
}));

vi.mock("@tanstack/react-query", () => {
  class MockQueryClient {
    defaultOptions = {};
  }
  return {
    QueryClient: MockQueryClient,
    QueryClientProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  };
});

vi.mock("@/components/ui/toaster", () => ({
  Toaster: () => null,
}));

vi.mock("sonner", () => ({
  Toaster: () => null,
}));

describe("stripUrl utility", () => {
  it("should remove query string and hash from URLs", () => {
    const url = "https://x.com/reset-password?token=abc#section";
    expect(stripUrl(url)).toBe("https://x.com/reset-password");
  });

  it("should return URL with only origin and pathname", () => {
    const url = "https://example.com/path/to/page?foo=bar&baz=qux#anchor";
    expect(stripUrl(url)).toBe("https://example.com/path/to/page");
  });

  it("should return non-string values unchanged", () => {
    expect(stripUrl(null)).toBe(null);
    expect(stripUrl(undefined)).toBe(undefined);
    expect(stripUrl(123)).toBe(123);
    expect(stripUrl(true)).toBe(true);
    expect(stripUrl({ role: "worker" })).toEqual({ role: "worker" });
  });

  it("should return non-URL strings unchanged", () => {
    expect(stripUrl("worker")).toBe("worker");
    expect(stripUrl("admin")).toBe("admin");
  });
});

describe("sanitizeEvent utility", () => {
  it("should sanitize URL fields by removing query string and hash", () => {
    const event = {
      uuid: "evt1",
      event: "pageview",
      properties: {
        $current_url: "https://app.com/dashboard?param=value#top",
        $referrer: "https://app.com/login?from=reset#hash",
        $initial_current_url: "https://app.com/page?id=123#section",
        $initial_referrer: "https://app.com/home?state=active#nav",
      },
    };

    const result = sanitizeEvent(event);

    expect(result?.properties.$current_url).toBe("https://app.com/dashboard");
    expect(result?.properties.$referrer).toBe("https://app.com/login");
    expect(result?.properties.$initial_current_url).toBe("https://app.com/page");
    expect(result?.properties.$initial_referrer).toBe("https://app.com/home");
  });

  // #481: la URL y el referrer de entrada de la sesion tambien se limpian de query y hash.
  it("should sanitize $session_entry_url and $session_entry_referrer removing query and hash", () => {
    const event = {
      uuid: "evt1",
      event: "$pageview",
      properties: {
        $session_entry_url: "https://app.com/dashboard?token=abc#top",
        $session_entry_referrer: "https://app.com/login?from=reset#hash",
      },
    };

    const result = sanitizeEvent(event);

    expect(result?.properties.$session_entry_url).toBe("https://app.com/dashboard");
    expect(result?.properties.$session_entry_referrer).toBe("https://app.com/login");
  });

  it("should sanitize URLs within $set object", () => {
    const event = {
      uuid: "evt1",
      event: "identify",
      properties: {
        $set: {
          custom_url: "https://example.com/path?query=1#hash",
          name: "John",
        } as Record<string, unknown>,
      },
    };

    const result = sanitizeEvent(event);

    expect((result?.properties.$set as any)?.custom_url).toBe("https://example.com/path");
    expect((result?.properties.$set as any)?.name).toBe("John");
  });

  it("should sanitize URLs within $set_once object", () => {
    const event = {
      uuid: "evt1",
      event: "identify",
      properties: {
        $set_once: {
          first_url: "https://app.com/initial?token=abc#section",
          email: "user@example.com",
        } as Record<string, unknown>,
      },
    };

    const result = sanitizeEvent(event);

    expect((result?.properties.$set_once as any)?.first_url).toBe("https://app.com/initial");
    expect((result?.properties.$set_once as any)?.email).toBe("user@example.com");
  });

  it("should leave non-URL values unchanged in all fields", () => {
    const event = {
      uuid: "evt1",
      event: "custom",
      properties: {
        $current_url: "https://app.com/page?x=1#y",
        role: "worker",
        count: 42,
        active: true,
        tags: null,
        $set: {
          name: "Alice",
          role: "admin",
        } as Record<string, unknown>,
        $set_once: {
          timestamp: 1234567890,
          status: undefined,
        } as Record<string, unknown>,
      },
    };

    const result = sanitizeEvent(event);

    expect(result?.properties.role).toBe("worker");
    expect(result?.properties.count).toBe(42);
    expect(result?.properties.active).toBe(true);
    expect(result?.properties.tags).toBe(null);
    expect((result?.properties.$set as any)?.name).toBe("Alice");
    expect((result?.properties.$set as any)?.role).toBe("admin");
    expect((result?.properties.$set_once as any)?.timestamp).toBe(1234567890);
    expect((result?.properties.$set_once as any)?.status).toBeUndefined();
  });

  it("should not mutate the original event object", () => {
    const event = {
      uuid: "evt1",
      event: "pageview",
      properties: {
        $current_url: "https://app.com/page?param=value#hash",
      },
    };

    const originalUrl = event.properties.$current_url;
    sanitizeEvent(event);

    expect(event.properties.$current_url).toBe(originalUrl);
  });

  it("should handle events without URL fields gracefully", () => {
    const event = {
      uuid: "evt1",
      event: "custom_event",
      properties: {
        data: "value",
      },
    };

    expect(() => sanitizeEvent(event)).not.toThrow();
    expect(sanitizeEvent(event)).toEqual(event);
  });

  it("should return null event unchanged", () => {
    expect(sanitizeEvent(null)).toBe(null);
  });

  it("should handle event without properties gracefully", () => {
    const event = {
      uuid: "evt1",
      event: "test",
      properties: {} as Record<string, unknown>,
    };

    const result = sanitizeEvent(event);
    expect(result?.properties).toEqual({});
  });

  it("should handle empty properties object", () => {
    const event = {
      uuid: "evt1",
      event: "test",
      properties: {},
    };

    const result = sanitizeEvent(event);
    expect(result?.properties).toEqual({});
  });
});

describe("shouldRetryQuery", () => {
  const axiosError = (status: number) => ({ response: { status } });

  it("should not retry on 401", () => {
    expect(shouldRetryQuery(0, axiosError(401))).toBe(false);
  });

  it("should not retry on 403", () => {
    expect(shouldRetryQuery(0, axiosError(403))).toBe(false);
  });

  it("should retry on 500 while failureCount is below 3", () => {
    expect(shouldRetryQuery(0, axiosError(500))).toBe(true);
    expect(shouldRetryQuery(2, axiosError(500))).toBe(true);
  });

  it("should stop retrying on 500 when failureCount reaches 3", () => {
    expect(shouldRetryQuery(3, axiosError(500))).toBe(false);
  });

  it("should retry on errors without response (network error)", () => {
    expect(shouldRetryQuery(0, new Error("Network Error"))).toBe(true);
  });
});

describe("PostHogInit component", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRecordingSession();
    pathnameState.current = "/";
    Object.defineProperty(posthog, "__loaded", {
      value: false,
      writable: true,
      configurable: true,
    });
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("should not call init and render children when NEXT_PUBLIC_POSTHOG_KEY is not set", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "");

    render(
      <Providers>
        <div data-testid="test-child">Test Content</div>
      </Providers>
    );

    expect(posthog.init).not.toHaveBeenCalled();
  });

  it("should call init once with correct config when NEXT_PUBLIC_POSTHOG_KEY is set", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_HOST", "https://eu.i.posthog.com");

    render(
      <Providers>
        <div data-testid="test-child">Test Content</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledOnce();
    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        person_profiles: "identified_only",
        capture_pageview: "history_change",
        persistence: "memory",
        disable_session_recording: expect.any(Boolean),
        session_recording: expect.objectContaining({
          maskAllInputs: true,
          maskTextSelector: "[data-sensitive]",
        }),
        before_send: expect.any(Function),
      })
    );
  });

  // #481 contrato 1: sin autocaptura, rage clicks, dead clicks ni heatmaps.
  it("desactiva autocapture, rageclick, capture_dead_clicks y capture_heatmaps en init", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        autocapture: false,
        rageclick: false,
        capture_dead_clicks: false,
        capture_heatmaps: false,
      })
    );
  });

  // #481 revision: web vitals llevan la URL con query; no se activan desde la configuracion remota.
  it("desactiva web_vitals en capture_performance sin tocar el resto de capture_performance", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        capture_performance: expect.objectContaining({ web_vitals: false }),
      })
    );
  });

  // #481 revision: enmascara propiedades personales (query de URL) en propiedades de persona y de evento.
  it("activa mask_personal_data_properties y enmascara el parametro token", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        mask_personal_data_properties: true,
        custom_personal_data_properties: ["token", "next"],
      })
    );
  });

  // #479 contrato 1: la grabacion usa la funcion de enmascarado de atributos sensibles.
  it("registra maskAttributeFn como maskSensitiveAttribute en session_recording", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    const config = vi.mocked(posthog.init).mock.calls[0][1] as {
      session_recording: { maskAttributeFn?: unknown };
    };
    expect(typeof config.session_recording.maskAttributeFn).toBe("function");
    expect(config.session_recording.maskAttributeFn).toBe(maskSensitiveAttribute);
  });

  // #479 contrato 3 (CLAUDE.md regla 9, RGPD): la grabacion no captura consola ni cabeceras ni cuerpos,
  // y las URLs de red se limpian de query y hash con stripRequestUrl.
  it("desactiva consola, cabeceras y cuerpo, y limpia las URLs de red en session_recording", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    const config = vi.mocked(posthog.init).mock.calls[0][1] as {
      enable_recording_console_log?: unknown;
      session_recording: {
        maskCapturedNetworkRequestFn?: unknown;
        recordHeaders?: unknown;
        recordBody?: unknown;
      };
    };
    expect(config.enable_recording_console_log).toBe(false);
    expect(typeof config.session_recording.maskCapturedNetworkRequestFn).toBe("function");
    expect(config.session_recording.maskCapturedNetworkRequestFn).toBe(stripRequestUrl);
    expect(config.session_recording.recordHeaders).toBe(false);
    expect(config.session_recording.recordBody).toBe(false);
  });

  // #479 contrato 2: el selector de enmascarado es el atributo data-sensitive.
  it("usa el selector [data-sensitive] para enmascarar texto", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    const config = vi.mocked(posthog.init).mock.calls[0][1] as {
      session_recording: { maskTextSelector: string; maskAllInputs: boolean };
    };
    expect(config.session_recording.maskTextSelector).toBe("[data-sensitive]");
    expect(config.session_recording.maskAllInputs).toBe(true);
  });

  it("should not reinitialize when posthog.__loaded is already true", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    Object.defineProperty(posthog, "__loaded", {
      value: true,
      writable: true,
      configurable: true,
    });

    render(
      <Providers>
        <div data-testid="test-child">Test Content</div>
      </Providers>
    );

    expect(posthog.init).not.toHaveBeenCalled();
  });

  it("should use custom NEXT_PUBLIC_POSTHOG_HOST if provided", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_HOST", "https://custom.host.com");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        api_host: "https://custom.host.com",
      })
    );
  });

  // #479 contrato 2: la grabacion se desactiva al iniciar en una ruta excluida.
  it.each([
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
    "/force-change-password",
    "/profile",
    "/admin",
    "/invitations/accept",
  ])("desactiva la grabacion al iniciar en %s", (pathname) => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    pathnameState.current = pathname;

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({
        disable_session_recording: true,
      })
    );
  });

  // #479 contrato 2: rutas no excluidas (incluidas las que solo comparten prefijo) graban.
  it.each(["/dashboard", "/administracion", "/manager/users", "/"])(
    "habilita la grabacion al iniciar en %s",
    (pathname) => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      pathnameState.current = pathname;
      // #481: la sesion debe estar resuelta como no suplantada para que la grabacion arranque.
      act(() => setRecordingSession(false));

      render(
        <Providers>
          <div>Test</div>
        </Providers>
      );

      expect(posthog.init).toHaveBeenCalledWith(
        "phc_test",
        expect.objectContaining({
          disable_session_recording: false,
        })
      );
    }
  );

  // #479 contrato 2: al entrar en una ruta excluida se detiene la grabacion.
  it("detiene la grabacion al navegar a una ruta excluida", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    pathnameState.current = "/dashboard";
    // #481: sesion resuelta como no suplantada antes del render.
    act(() => setRecordingSession(false));

    const { rerender } = render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    // Solo se cuentan las llamadas posteriores a la navegacion.
    vi.mocked(posthog.stopSessionRecording).mockClear();
    vi.mocked(posthog.startSessionRecording).mockClear();

    pathnameState.current = "/reset-password/abc";
    rerender(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.stopSessionRecording).toHaveBeenCalledTimes(1);
    expect(posthog.startSessionRecording).not.toHaveBeenCalled();
  });

  // #479 contrato 2: al salir de una ruta excluida se reanuda la grabacion.
  it("reanuda la grabacion al navegar desde una ruta excluida a una no excluida", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    pathnameState.current = "/login";
    // #481: sesion resuelta como no suplantada antes del render.
    act(() => setRecordingSession(false));

    const { rerender } = render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    vi.mocked(posthog.stopSessionRecording).mockClear();
    vi.mocked(posthog.startSessionRecording).mockClear();

    pathnameState.current = "/dashboard";
    rerender(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.startSessionRecording).toHaveBeenCalledTimes(1);
    expect(posthog.stopSessionRecording).not.toHaveBeenCalled();
  });

  // #479 contrato 2: en cada cambio de ruta se aplica la decision segun la ruta nueva.
  it("alterna stop y start en las navegaciones sucesivas", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    pathnameState.current = "/dashboard";
    // #481: sesion resuelta como no suplantada antes del render.
    act(() => setRecordingSession(false));

    const { rerender } = render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    const navigate = (pathname: string) => {
      pathnameState.current = pathname;
      rerender(
        <Providers>
          <div>Test</div>
        </Providers>
      );
    };

    vi.mocked(posthog.stopSessionRecording).mockClear();
    vi.mocked(posthog.startSessionRecording).mockClear();
    navigate("/profile");
    navigate("/manager/users");
    navigate("/admin/companies");

    expect(posthog.stopSessionRecording).toHaveBeenCalledTimes(2);
    expect(posthog.startSessionRecording).toHaveBeenCalledTimes(1);
  });

  // #479 contrato 2: sin NEXT_PUBLIC_POSTHOG_KEY no se controla la grabacion.
  it("no detiene ni reanuda la grabacion sin NEXT_PUBLIC_POSTHOG_KEY", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "");
    pathnameState.current = "/login";

    const { rerender } = render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    pathnameState.current = "/dashboard";
    rerender(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.stopSessionRecording).not.toHaveBeenCalled();
    expect(posthog.startSessionRecording).not.toHaveBeenCalled();
  });

  it("should render PostHogProvider when NEXT_PUBLIC_POSTHOG_KEY is set", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    const { getByTestId } = render(
      <Providers>
        <div data-testid="test-child">Test Content</div>
      </Providers>
    );

    expect(getByTestId("posthog-provider")).toBeTruthy();
  });

  it("should not render PostHogProvider when NEXT_PUBLIC_POSTHOG_KEY is not set", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "");

    const { queryByTestId } = render(
      <Providers>
        <div data-testid="test-child">Test Content</div>
      </Providers>
    );

    expect(queryByTestId("posthog-provider")).toBeNull();
  });
});

// #481: estado de la sesion de grabacion (store de src/lib/posthog.ts).
describe("estado de la sesion de grabacion (#481)", () => {
  beforeEach(() => {
    resetRecordingSession();
  });

  afterEach(() => {
    resetRecordingSession();
  });

  it("bloquea la grabacion mientras la sesion no esta resuelta", () => {
    expect(getRecordingBlocked()).toBe(true);
  });

  it("permite la grabacion tras resolver una sesion no suplantada", () => {
    act(() => setRecordingSession(false));
    expect(getRecordingBlocked()).toBe(false);
  });

  it("bloquea la grabacion tras resolver una sesion suplantada", () => {
    act(() => setRecordingSession(true));
    expect(getRecordingBlocked()).toBe(true);
  });

  it("mantiene el bloqueo aunque despues llegue una sesion no suplantada (latch)", () => {
    act(() => setRecordingSession(true));
    act(() => setRecordingSession(false));
    expect(getRecordingBlocked()).toBe(true);
  });

  it("mantiene el bloqueo aunque la sesion vuelva a null (latch)", () => {
    act(() => setRecordingSession(true));
    act(() => setRecordingSession(null));
    expect(getRecordingBlocked()).toBe(true);
  });

  it("notifica a los suscriptores en cada cambio y deja de hacerlo tras desuscribirse", () => {
    const listener = vi.fn();
    const unsubscribe = subscribeRecordingSession(listener);

    act(() => setRecordingSession(false));
    expect(listener).toHaveBeenCalledTimes(1);

    unsubscribe();
    act(() => setRecordingSession(true));
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("resetRecordingSession vuelve a null y quita el latch", () => {
    act(() => setRecordingSession(true));
    resetRecordingSession();
    expect(getRecordingBlocked()).toBe(true);

    act(() => setRecordingSession(false));
    expect(getRecordingBlocked()).toBe(false);
  });
});

// #481 contrato 4: la grabacion reacciona al estado de la sesion.
describe("grabacion condicionada a la sesion (#481)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRecordingSession();
    pathnameState.current = "/dashboard";
    Object.defineProperty(posthog, "__loaded", {
      value: false,
      writable: true,
      configurable: true,
    });
    // Como el SDK real, init marca la instancia como cargada.
    vi.mocked(posthog.init).mockImplementation(() => {
      Object.defineProperty(posthog, "__loaded", {
        value: true,
        writable: true,
        configurable: true,
      });
      return posthog;
    });
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.mocked(posthog.init).mockReset();
    resetRecordingSession();
  });

  it("deshabilita la grabacion en init mientras la sesion no esta resuelta", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({ disable_session_recording: true })
    );
  });

  it("inicia la grabacion al resolverse la sesion como no suplantada", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    vi.mocked(posthog.startSessionRecording).mockClear();
    vi.mocked(posthog.stopSessionRecording).mockClear();

    act(() => setRecordingSession(false));

    expect(posthog.startSessionRecording).toHaveBeenCalledTimes(1);
    expect(posthog.stopSessionRecording).not.toHaveBeenCalled();
  });

  it("deshabilita la grabacion en init si la sesion ya esta resuelta como suplantada", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    act(() => setRecordingSession(true));

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.init).toHaveBeenCalledWith(
      "phc_test",
      expect.objectContaining({ disable_session_recording: true })
    );
  });

  it("detiene la grabacion al resolverse la sesion como suplantada", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
    act(() => setRecordingSession(false));

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    vi.mocked(posthog.startSessionRecording).mockClear();
    vi.mocked(posthog.stopSessionRecording).mockClear();

    act(() => setRecordingSession(true));

    expect(posthog.stopSessionRecording).toHaveBeenCalledTimes(1);
    expect(posthog.startSessionRecording).not.toHaveBeenCalled();
  });

  it("no reanuda la grabacion de una sesion suplantada al cambiar de ruta", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    const { rerender } = render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    act(() => setRecordingSession(true));
    vi.mocked(posthog.startSessionRecording).mockClear();
    vi.mocked(posthog.stopSessionRecording).mockClear();

    pathnameState.current = "/manager/users";
    rerender(
      <Providers>
        <div>Test</div>
      </Providers>
    );

    expect(posthog.startSessionRecording).not.toHaveBeenCalled();
  });

  it("no reanuda la grabacion aunque despues la sesion se resuelva como no suplantada (latch)", () => {
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

    render(
      <Providers>
        <div>Test</div>
      </Providers>
    );
    act(() => setRecordingSession(true));
    act(() => setRecordingSession(false));

    expect(posthog.startSessionRecording).not.toHaveBeenCalled();
  });
});

describe("ApiErrorNotifier con soporte", () => {
  const registeredNotifier = (): ((n: ErrorNotification) => void) => {
    const calls = setErrorNotifierMock.mock.calls.filter(
      (call) => typeof call[0] === "function",
    );
    expect(calls.length).toBeGreaterThan(0);
    return calls[calls.length - 1][0];
  };

  const renderWithToastHost = (action: React.ReactElement) =>
    render(
      <ToastProvider>
        {action}
        <ToastViewport />
      </ToastProvider>,
    );

  beforeEach(() => {
    toastMock.mockClear();
    setErrorNotifierMock.mockClear();
  });

  // #94:la notificacion con supportDetail ofrece la accion "Enviar a soporte".
  it("muestra la accion 'Enviar a soporte' cuando la notificacion trae supportDetail", () => {
    render(
      <Providers>
        <div>Contenido</div>
      </Providers>,
    );

    act(() => {
      registeredNotifier()({
        variant: "destructive",
        title: "Error del servidor",
        description: "Mensaje del backend",
        supportDetail: { endpoint: "/x", method: "GET", status: 500, message: "Mensaje del backend" },
      });
    });

    expect(toastMock).toHaveBeenCalledWith(
      expect.objectContaining({
        variant: "destructive",
        title: "Error del servidor",
        description: "Mensaje del backend",
      }),
    );
    const arg = toastMock.mock.calls[0][0];
    expect(arg.action).toBeDefined();
    expect(arg.action.type).toBe(ToastAction);
    expect(arg.action.props.altText).toBe("Enviar a soporte");
  });

  // #94: al pulsar la accion se abre el dialogo en modo error con el titulo de la notificacion.
  it("la accion abre el dialogo de soporte en modo error", () => {
    const { getByTestId } = render(
      <Providers>
        <div>Contenido</div>
      </Providers>,
    );

    act(() => {
      registeredNotifier()({
        variant: "destructive",
        title: "Error de conexion",
        description: "No se ha podido conectar con el servidor. Comprueba tu conexion.",
        supportDetail: { endpoint: "/x", method: "GET", message: "Network Error" },
      });
    });

    expect(getByTestId("support-dialog").getAttribute("data-open")).toBe("false");

    const arg = toastMock.mock.calls[0][0];
    const { getByRole } = renderWithToastHost(arg.action);
    fireEvent.click(getByRole("button", { name: "Enviar a soporte" }));

    expect(getByTestId("support-dialog").getAttribute("data-open")).toBe("true");
    expect(getByTestId("support-dialog").getAttribute("data-title")).toBe("Error de conexion");
  });

  // #94: sin supportDetail no hay accion de soporte.
  it("no ofrece accion de soporte sin supportDetail", () => {
    render(
      <Providers>
        <div>Contenido</div>
      </Providers>,
    );

    act(() => {
      registeredNotifier()({
        variant: "destructive",
        title: "Sin permiso",
        description: "No tienes acceso a esta empresa",
      });
    });

    expect(toastMock).toHaveBeenCalledWith(
      expect.objectContaining({ title: "Sin permiso", description: "No tienes acceso a esta empresa" }),
    );
    expect(toastMock.mock.calls[0][0].action).toBeUndefined();
  });
});

// #509: beforeSendEvent descarta los eventos de una sesion suplantada y sanea el resto.
describe("beforeSendEvent (#509)", () => {
  const eventoConUrl = () => {
    const token = crypto.randomUUID();
    return {
      uuid: crypto.randomUUID(),
      event: "$pageview",
      properties: {
        $current_url: `https://app.example.test/dashboard?token=${token}#seccion`,
      },
    };
  };

  beforeEach(() => {
    resetRecordingSession();
  });

  afterEach(() => {
    resetRecordingSession();
  });

  // Sesion no suplantada: el evento pasa saneado (sin query ni hash).
  it("devuelve el evento saneado para una sesion no suplantada (#509)", () => {
    setRecordingSession(false);
    const evento = eventoConUrl();

    const resultado = beforeSendEvent(evento);

    expect(resultado?.properties.$current_url).toBe("https://app.example.test/dashboard");
  });

  // Sesion suplantada: el evento se descarta (null) y no llega a PostHog.
  it("devuelve null para una sesion suplantada (#509)", () => {
    setRecordingSession(true);

    expect(beforeSendEvent(eventoConUrl())).toBeNull();
  });

  // Latch: tras detectar la suplantacion, una sesion posterior no suplantada sigue descartando eventos.
  it("sigue devolviendo null tras una sesion no suplantada posterior (#509)", () => {
    setRecordingSession(true);
    setRecordingSession(false);

    expect(beforeSendEvent(eventoConUrl())).toBeNull();
  });

  // Sesion aun sin resolver: no se sabe si es suplantada, el evento se descarta.
  it("devuelve null mientras la sesion no esta resuelta (#509)", () => {
    setRecordingSession(null);

    expect(beforeSendEvent(eventoConUrl())).toBeNull();
  });

  // Tras resetRecordingSession (solo tests) la marca desaparece y los eventos vuelven a enviarse.
  it("vuelve a enviar eventos saneados al resolverse una sesion normal tras resetRecordingSession (#509)", () => {
    setRecordingSession(true);
    resetRecordingSession();
    setRecordingSession(false);

    const resultado = beforeSendEvent(eventoConUrl());

    expect(resultado?.properties.$current_url).toBe("https://app.example.test/dashboard");
  });

  // Evento nulo con sesion normal: se mantiene el comportamiento de sanitizeEvent.
  it("devuelve null para un evento nulo con sesion no suplantada (#509)", () => {
    setRecordingSession(false);

    expect(beforeSendEvent(null)).toBeNull();
  });
});
