import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";
import { UserProfile } from "@/lib/types";
import posthog from "posthog-js";
import { clearSessionHint } from "@/lib/session-hint";

// Issue #436: la pista de sesion (cookie session_hint) se limpia al caducar o cerrar sesion
vi.mock("@/lib/session-hint", () => ({
  SESSION_HINT_COOKIE: "session_hint",
  hasSessionHint: vi.fn(),
  clearSessionHint: vi.fn(),
}));

// Mock posthog-js
vi.mock("posthog-js", () => ({
  default: {
    init: vi.fn(),
    identify: vi.fn(),
    reset: vi.fn(),
    __loaded: true,
  },
}));

// Mock posthog-js/react
vi.mock("posthog-js/react", () => ({
  PostHogProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

// Mock API
vi.mock("@/lib/api", () => {
  return {
    default: {
      get: vi.fn(),
      post: vi.fn(),
    },
    setAuthToken: vi.fn(),
    setSessionExpiredHandler: vi.fn(),
  };
});

// Mock next/navigation
const routerPushMock = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({
    push: routerPushMock,
  })),
}));

// Import after mocks are set up
import { AuthProvider, useAuth } from "@/context/AuthContext";
import api, { setSessionExpiredHandler } from "@/lib/api";

// Test component that uses useAuth
const TestComponent = ({ onAuthReady }: { onAuthReady?: (auth: any) => void }) => {
  const auth = useAuth();

  if (onAuthReady && !auth.loading) {
    onAuthReady(auth);
  }

  return (
    <div>
      <div data-testid="user-email">{auth.user?.email || "no-user"}</div>
      <div data-testid="loading">{auth.loading ? "loading" : "ready"}</div>
    </div>
  );
};

// Issue #480: respuestas de api.get segun la URL (/v2/me y /v2/companies/{id}).
// Un valor Error en `empresas` simula que getCompany falla para esa empresa.
// Un string es una empresa gestionada (is_managed: true); un objeto permite fijar is_managed.
const apiPorUrl = (
  user: UserProfile,
  empresas: Record<string, string | Error | { name: string; is_managed: boolean; has_single_active_member?: boolean }> = { c1: "Escuela Uno" }
) => {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url === "/v2/me") return Promise.resolve({ data: user });
    const match = /^\/v2\/companies\/(.+)$/.exec(url);
    const valor = match ? empresas[match[1]] : undefined;
    if (valor instanceof Error) return Promise.reject(valor);
    if (typeof valor === "string") return Promise.resolve({ data: { name: valor, is_managed: true } });
    if (valor) return Promise.resolve({ data: valor });
    return Promise.reject(new Error(`URL no mockeada: ${url}`));
  });
};

describe("AuthContext", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Reset __loaded to true for all tests
    Object.defineProperty(posthog, "__loaded", {
      value: true,
      writable: true,
      configurable: true,
    });
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  describe("identifyUser integration", () => {
    it("should call posthog.identify with correct user data after fetchUser", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      // Issue #480: identify espera el nombre de la empresa activa
      apiPorUrl(mockUser);

      const authCapture: any = { user: null };

      render(
        <AuthProvider>
          <TestComponent
            onAuthReady={(auth) => {
              authCapture.user = auth.user;
            }}
          />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(authCapture.user).not.toBeNull();
      });

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "Escuela Uno",
        });
      });
    });

    it("should not include email, firstName, or lastName in identify payload", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      // Issue #480: el payload incluye company_name y ningun dato personal
      apiPorUrl(mockUser);

      const authCapture: any = { user: null };

      render(
        <AuthProvider>
          <TestComponent
            onAuthReady={(auth) => {
              authCapture.user = auth.user;
            }}
          />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(authCapture.user).not.toBeNull();
      });

      await waitFor(() => {
        expect((posthog.identify as any).mock.calls.length).toBeGreaterThan(0);
      });

      const callArgs = (posthog.identify as any).mock.calls[0];
      expect(callArgs[1]).toEqual({
        role: "worker",
        company_id: "c1",
        company_name: "Escuela Uno",
      });
      expect(callArgs[1]).not.toHaveProperty("email");
      expect(callArgs[1]).not.toHaveProperty("firstName");
      expect(callArgs[1]).not.toHaveProperty("lastName");
    });

    it("should set company_id to null when activeCompanyId is not set", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "admin",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      // Issue #480: sin empresa activa, company_name es null y no se pide la empresa
      apiPorUrl(mockUser);

      const authCapture: any = { user: null };

      render(
        <AuthProvider>
          <TestComponent
            onAuthReady={(auth) => {
              authCapture.user = auth.user;
            }}
          />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(authCapture.user).not.toBeNull();
      });

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "admin",
          company_id: null,
          company_name: null,
        });
      });
      expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/^\/v2\/companies/), expect.anything());
    });
  });

  describe("logout integration", () => {
    it("should call posthog.reset on logout", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      vi.mocked(api.get).mockResolvedValue({ data: mockUser });
      vi.mocked(api.post).mockResolvedValue({});

      const logoutFnRef = { current: null as any };

      const LogoutTestComponent = () => {
        const auth = useAuth();
        logoutFnRef.current = auth.logout;
        return <div data-testid="logout-ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <LogoutTestComponent />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId("logout-ready")).toBeTruthy();
      });

      vi.clearAllMocks();

      await logoutFnRef.current();

      expect(posthog.reset).toHaveBeenCalledOnce();
    });
  });

  describe("without analytics", () => {
    it("should not call identify or reset when NEXT_PUBLIC_POSTHOG_KEY is not set", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      vi.mocked(api.get).mockResolvedValue({ data: mockUser });
      vi.mocked(api.post).mockResolvedValue({});

      const authCapture: any = { user: null };
      const logoutFnRef = { current: null as any };

      const TestComponentWithLogout = () => {
        const auth = useAuth();
        logoutFnRef.current = auth.logout;
        if (!auth.loading) {
          authCapture.user = auth.user;
        }
        return <div data-testid="ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <TestComponentWithLogout />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(authCapture.user).not.toBeNull();
      });

      expect(posthog.identify).not.toHaveBeenCalled();

      vi.clearAllMocks();

      await logoutFnRef.current();

      expect(posthog.reset).not.toHaveBeenCalled();
    });

    it("should not call identify or reset when posthog.__loaded is false", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      Object.defineProperty(posthog, "__loaded", {
        value: false,
        writable: true,
        configurable: true,
      });

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      vi.mocked(api.get).mockResolvedValue({ data: mockUser });
      vi.mocked(api.post).mockResolvedValue({});

      const authCapture: any = { user: null };
      const logoutFnRef = { current: null as any };

      const TestComponentWithLogout = () => {
        const auth = useAuth();
        logoutFnRef.current = auth.logout;
        if (!auth.loading) {
          authCapture.user = auth.user;
        }
        return <div data-testid="ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <TestComponentWithLogout />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(authCapture.user).not.toBeNull();
      });

      expect(posthog.identify).not.toHaveBeenCalled();

      vi.clearAllMocks();

      await logoutFnRef.current();

      expect(posthog.reset).not.toHaveBeenCalled();
    });
  });

  describe("login method", () => {
    it("should call identifyUser with user data after successful login", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const mockUser: UserProfile = {
        id: "u1",
        email: "a@b.c",
        firstName: "A",
        lastName: "B",
        role: "worker",
        activeCompanyId: "c1",
        isActive: true,
        createdAt: "2026-01-01T00:00:00",
      };

      apiPorUrl(mockUser);

      const postMock = vi.mocked(api.post);
      postMock.mockImplementation((url: string) => {
        if (url === "/v2/auth/token") {
          return Promise.resolve({ data: { access_token: "token123" } });
        }
        return Promise.resolve({});
      });

      const loginFnRef = { current: null as any };

      const TestComponentWithLogin = () => {
        const auth = useAuth();
        loginFnRef.current = auth.login;
        return <div data-testid="ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <TestComponentWithLogin />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId("ready")).toBeTruthy();
      });

      vi.clearAllMocks();
      postMock.mockImplementation((url: string) => {
        if (url === "/v2/auth/token") {
          return Promise.resolve({ data: { access_token: "token123" } });
        }
        return Promise.resolve({});
      });
      apiPorUrl(mockUser);

      await act(async () => {
        await loginFnRef.current("test@example.com", "password123");
      });

      expect(postMock).toHaveBeenCalledWith(
        "/v2/auth/token",
        expect.any(URLSearchParams),
        expect.any(Object)
      );
      // Issue #480: el identify tras el login tambien lleva company_name
      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "Escuela Uno",
        });
      });
    });

    it("should return requires2FA true when 2FA is required", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const error401 = { response: { status: 401 } };
      vi.mocked(api.get).mockRejectedValueOnce(error401);
      vi.mocked(api.post).mockResolvedValue({ data: { requires_2fa: true } });

      const loginFnRef = { current: null as any };
      const resultRef = { current: { requires2FA: false } };

      const TestComponentWithLogin = () => {
        const auth = useAuth();
        loginFnRef.current = auth.login;
        return <div data-testid="ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <TestComponentWithLogin />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId("ready")).toBeTruthy();
      });

      vi.clearAllMocks();
      vi.mocked(api.post).mockResolvedValue({ data: { requires_2fa: true } });

      await act(async () => {
        resultRef.current = await loginFnRef.current("test@example.com", "password123");
      });

      expect(resultRef.current.requires2FA).toBe(true);
      expect(posthog.identify).not.toHaveBeenCalled();
    });
  });

  describe("401 error handling in fetchUser", () => {
    it("should call logout and resetAnalytics when 401 occurs on non-public page", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname: "/dashboard" };

      const error401 = {
        response: { status: 401 },
      };

      vi.mocked(api.get).mockRejectedValueOnce(error401);
      vi.mocked(api.post).mockResolvedValue({});

      try {
        render(
          <AuthProvider>
            <TestComponent />
          </AuthProvider>
        );

        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });

        expect(posthog.reset).toHaveBeenCalled();
      } finally {
        (window as any).location = originalLocation;
      }
    });

    it("should not call logout when 401 occurs on public page", async () => {
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");

      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname: "/login" };

      const error401 = {
        response: { status: 401 },
      };

      vi.mocked(api.get).mockRejectedValueOnce(error401);

      try {
        render(
          <AuthProvider>
            <TestComponent />
          </AuthProvider>
        );

        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });

        expect(posthog.reset).not.toHaveBeenCalled();
      } finally {
        (window as any).location = originalLocation;
      }
    });

    it.each(["/aviso-legal", "/privacidad", "/cookies", "/terminos"])(
      "no cierra sesion ni redirige con 401 en la pagina legal %s",
      async (pathname) => {
        const originalLocation = window.location;
        delete (window as any).location;
        (window as any).location = { ...originalLocation, pathname };

        vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });

        try {
          render(
            <AuthProvider>
              <TestComponent />
            </AuthProvider>
          );

          await waitFor(() => {
            expect(screen.getByTestId("loading")).toHaveTextContent("ready");
          });

          expect(api.post).not.toHaveBeenCalledWith("/v2/auth/logout");
        } finally {
          (window as any).location = originalLocation;
        }
      }
    );
  });

  // Issue #349: AuthProvider registra el manejador de sesion expirada del interceptor de api.ts.
  // #673: el auto-login de desarrollo tras un 401 en /v2/me es silencioso
  describe("bypass de desarrollo en fetchUser", () => {
    it("llama a dev-login con silent cuando falla el bypass tras un 401 en /v2/me", async () => {
      vi.stubEnv("NEXT_PUBLIC_DEV_LOGIN_BYPASS", "true");

      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname: "/login" };

      vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });
      vi.mocked(api.post).mockRejectedValueOnce({ response: { status: 401 } });

      try {
        render(
          <AuthProvider>
            <TestComponent />
          </AuthProvider>
        );

        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });

        expect(api.post).toHaveBeenCalledWith("/v2/auth/dev-login", undefined, { meta: { silent: true } });
      } finally {
        (window as any).location = originalLocation;
      }
    });

    // #673: devLogin({ silent: true }) relanza el error sin registrarlo en consola
    it("devLogin silent relanza el error del bypass sin console.error", async () => {
      let auth: any;
      vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });
      const errorBypass = { response: { status: 401 } };
      vi.mocked(api.post).mockRejectedValueOnce(errorBypass);
      const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

      try {
        render(
          <AuthProvider>
            <TestComponent onAuthReady={(a) => { auth = a; }} />
          </AuthProvider>
        );

        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });

        await act(async () => {
          await expect(auth.devLogin({ silent: true })).rejects.toBe(errorBypass);
        });

        expect(api.post).toHaveBeenCalledWith("/v2/auth/dev-login", undefined, { meta: { silent: true } });
        const errorBypassLogueado = consoleError.mock.calls.some((args) =>
          String(args[0]).includes("Error en bypass")
        );
        expect(errorBypassLogueado).toBe(false);
      } finally {
        consoleError.mockRestore();
      }
    });
  });

  describe("manejador de sesion expirada (issue #349)", () => {
    const registeredHandler = (): (() => void) => {
      const calls = vi.mocked(setSessionExpiredHandler).mock.calls;
      const handler = calls.at(-1)?.[0];
      expect(handler).toBeTypeOf("function");
      return handler as () => void;
    };

    const sessionUser: UserProfile = {
      id: "u1",
      email: "a@b.c",
      firstName: "A",
      lastName: "B",
      role: "worker",
      activeCompanyId: "c1",
      isActive: true,
      createdAt: "2026-01-01T00:00:00",
    };

    const renderReady = async () => {
      vi.mocked(api.get).mockResolvedValueOnce({ data: sessionUser });
      render(
        <AuthProvider>
          <TestComponent />
        </AuthProvider>
      );
      await waitFor(() => {
        expect(screen.getByTestId("loading")).toHaveTextContent("ready");
      });
    };

    const withLocation = async (pathname: string, run: () => Promise<void>) => {
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname };
      try {
        await run();
      } finally {
        (window as any).location = originalLocation;
      }
    };

    it("registra un manejador con setSessionExpiredHandler al montar", async () => {
      await renderReady();

      expect(setSessionExpiredHandler).toHaveBeenCalledWith(expect.any(Function));
    });

    it("el manejador en una ruta no publica cierra sesion y redirige a /login", async () => {
      await withLocation("/dashboard", async () => {
        await renderReady();
        const handler = registeredHandler();
        vi.mocked(api.post).mockClear();
        vi.mocked(api.post).mockResolvedValue({});
        routerPushMock.mockClear();

        await act(async () => {
          handler();
        });

        await waitFor(() => {
          expect(routerPushMock).toHaveBeenCalledWith("/login");
        });
        expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
      });
    });

    it("el manejador en una ruta publica (/login) no redirige ni llama a logout", async () => {
      await withLocation("/login", async () => {
        await renderReady();
        const handler = registeredHandler();
        vi.mocked(api.post).mockClear();
        routerPushMock.mockClear();

        await act(async () => {
          handler();
          await Promise.resolve();
        });

        expect(routerPushMock).not.toHaveBeenCalled();
        expect(api.post).not.toHaveBeenCalledWith("/v2/auth/logout");
      });
    });

    it("la comprobacion de sesion pide /v2/me con meta.skipSessionExpired", async () => {
      await renderReady();

      expect(api.get).toHaveBeenCalledWith(
        "/v2/me",
        expect.objectContaining({
          meta: expect.objectContaining({ skipSessionExpired: true }),
        })
      );
    });
  });

  describe("comprobacion de sesion silenciosa en la landing", () => {
    const renderOn = async (pathname: string) => {
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname };
      vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 502 } });
      try {
        render(
          <AuthProvider>
            <TestComponent />
          </AuthProvider>
        );
        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });
      } finally {
        (window as any).location = originalLocation;
      }
    };

    it("en / pide /v2/me sin notificar errores", async () => {
      await renderOn("/");
      expect(api.get).toHaveBeenCalledWith("/v2/me", expect.objectContaining({ meta: expect.objectContaining({ silent: true }) }));
    });

    it("en una pagina legal pide /v2/me sin notificar errores", async () => {
      await renderOn("/privacidad");
      expect(api.get).toHaveBeenCalledWith("/v2/me", expect.objectContaining({ meta: expect.objectContaining({ silent: true }) }));
    });

    it("fuera de la landing mantiene las notificaciones de error", async () => {
      await renderOn("/dashboard");
      expect(api.get).toHaveBeenCalledWith("/v2/me", expect.objectContaining({ meta: expect.objectContaining({ silent: false }) }));
    });
  });

  // Issue #436: pista de sesion y ruta puente /home.
  describe("pista de sesion (issue #436)", () => {
    const sessionUser: UserProfile = {
      id: "u1",
      email: "a@b.c",
      firstName: "A",
      lastName: "B",
      role: "worker",
      activeCompanyId: "c1",
      isActive: true,
      createdAt: "2026-01-01T00:00:00",
    };

    const withLocation = async (pathname: string, run: () => Promise<void>) => {
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname };
      try {
        await run();
      } finally {
        (window as any).location = originalLocation;
      }
    };

    const renderReady = async () => {
      render(
        <AuthProvider>
          <TestComponent />
        </AuthProvider>
      );
      await waitFor(() => {
        expect(screen.getByTestId("loading")).toHaveTextContent("ready");
      });
    };

    it.each(["/dashboard", "/login"])(
      "R-ACC-01: un 401 de /v2/me en %s limpia la pista de sesion",
      async (pathname) => {
        // R-ACC-01 (#436): la sesion caducada no debe dejar la cookie de pista
        await withLocation(pathname, async () => {
          vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });
          vi.mocked(api.post).mockResolvedValue({});

          await renderReady();

          expect(clearSessionHint).toHaveBeenCalled();
        });
      }
    );

    it("logout limpia la pista de sesion", async () => {
      // Issue #436: cerrar sesion borra la pista para que la landing vuelva a verse
      vi.mocked(api.get).mockResolvedValue({ data: sessionUser });
      vi.mocked(api.post).mockResolvedValue({});

      const logoutFnRef = { current: null as any };
      const LogoutHintComponent = () => {
        const auth = useAuth();
        logoutFnRef.current = auth.logout;
        return <div data-testid="logout-ready">Ready</div>;
      };

      render(
        <AuthProvider>
          <LogoutHintComponent />
        </AuthProvider>
      );
      await waitFor(() => {
        expect(screen.getByTestId("logout-ready")).toBeTruthy();
      });

      vi.clearAllMocks();

      await logoutFnRef.current();

      expect(clearSessionHint).toHaveBeenCalled();
    });

    it("un 401 de /v2/me en /home es silencioso: no cierra sesion ni redirige a /login", async () => {
      // Issue #436: /home es ruta de visitante (VISITOR_PATHS); un 401 no debe expulsar al usuario
      await withLocation("/home", async () => {
        vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });
        vi.mocked(api.post).mockResolvedValue({});
        routerPushMock.mockClear();

        await renderReady();

        expect(routerPushMock).not.toHaveBeenCalledWith("/login");
        expect(api.post).not.toHaveBeenCalledWith("/v2/auth/logout");
      });
    });

    it("el manejador de sesion expirada en /home no redirige a /login", async () => {
      // Issue #436: /home figura en PUBLIC_PATHS, igual que la landing
      await withLocation("/home", async () => {
        vi.mocked(api.get).mockResolvedValueOnce({ data: sessionUser });
        render(
          <AuthProvider>
            <TestComponent />
          </AuthProvider>
        );
        await waitFor(() => {
          expect(screen.getByTestId("loading")).toHaveTextContent("ready");
        });

        const calls = vi.mocked(setSessionExpiredHandler).mock.calls;
        const handler = calls.at(-1)?.[0] as () => void;
        expect(handler).toBeTypeOf("function");

        vi.mocked(api.post).mockClear();
        routerPushMock.mockClear();

        await act(async () => {
          handler();
          await Promise.resolve();
        });

        expect(routerPushMock).not.toHaveBeenCalledWith("/login");
        expect(api.post).not.toHaveBeenCalledWith("/v2/auth/logout");
      });
    });
  });

  describe("company scope (lastCompanyId)", () => {
    const LAST_KEY = "lastCompanyId";

    const workerUser = (over: Partial<UserProfile> = {}): UserProfile => ({
      id: "u1",
      email: "a@b.c",
      firstName: "A",
      lastName: "B",
      role: "user",
      isActive: true,
      isManager: false,
      activeCompanyId: "c1",
      activeRole: "worker",
      createdAt: "2026-01-01T00:00:00",
      ...over,
    });

    const adminUser = (over: Partial<UserProfile> = {}): UserProfile =>
      workerUser({ role: "admin", isPlatformAdmin: true, activeRole: null, ...over });

    // Renderiza el provider con un usuario inicial (o sin sesion si es null)
    const renderAuth = async (initialUser: UserProfile | null) => {
      const ref: { current: any } = { current: null };
      if (initialUser) {
        vi.mocked(api.get).mockResolvedValueOnce({ data: initialUser });
      } else {
        vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 401 } });
      }
      const Probe = () => {
        const auth = useAuth();
        ref.current = auth;
        return <div data-testid="probe">{auth.loading ? "loading" : "ready"}</div>;
      };
      render(
        <AuthProvider>
          <Probe />
        </AuthProvider>
      );
      await waitFor(() => expect(screen.getByTestId("probe")).toHaveTextContent("ready"));
      vi.clearAllMocks();
      return ref;
    };

    const loginWith = async (
      ref: { current: any },
      tokenResponse: Record<string, unknown> = { accessToken: "t1" }
    ) => {
      vi.mocked(api.post).mockImplementation((url: string) => {
        if (url === "/v2/auth/token") return Promise.resolve({ data: tokenResponse });
        if (url === "/v2/auth/verify-2fa") return Promise.resolve({ data: { access_token: "t2" } });
        return Promise.resolve({});
      });
      vi.mocked(api.get).mockResolvedValue({ data: workerUser() });
      let result: { requires2FA: boolean } | undefined;
      await act(async () => {
        result = await ref.current.login("a@b.c", "password123");
      });
      return result;
    };

    const bodyOf = (url: string) => {
      const call = vi.mocked(api.post).mock.calls.find((c) => c[0] === url);
      return call?.[1] as any;
    };

    // Navegacion simulada: devuelve el href asignado tras switchScope
    const switchAndGetHref = async (
      ref: { current: any },
      companyId: string | null,
      returnedUser: UserProfile,
      viewAs?: "manager" | "worker"
    ) => {
      vi.mocked(api.post).mockResolvedValue({});
      vi.mocked(api.get).mockResolvedValue({ data: returnedUser });
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, href: "" };
      try {
        await act(async () => {
          await ref.current.switchScope(companyId, viewAs);
        });
        return (window as any).location.href as string;
      } finally {
        (window as any).location = originalLocation;
      }
    };

    beforeEach(() => {
      localStorage.clear();
    });

    it("login envia company_id guardado en el formulario de /v2/auth/token", async () => {
      localStorage.setItem(LAST_KEY, "c9");
      const ref = await renderAuth(null);

      await loginWith(ref);

      const form = vi.mocked(api.post).mock.calls.find((c) => c[0] === "/v2/auth/token")![1] as URLSearchParams;
      expect(form.get("company_id")).toBe("c9");
    });

    it("login sin valor guardado no envia company_id", async () => {
      const ref = await renderAuth(null);

      await loginWith(ref);

      const form = vi.mocked(api.post).mock.calls.find((c) => c[0] === "/v2/auth/token")![1] as URLSearchParams;
      expect(form.has("company_id")).toBe(false);
    });

    it("un localStorage que lanza no rompe el login", async () => {
      const ref = await renderAuth(null);
      const spy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
        throw new Error("SecurityError");
      });
      try {
        const result = await loginWith(ref);
        expect(result?.requires2FA).toBe(false);
      } finally {
        spy.mockRestore();
      }
    });

    it("tras requires_2fa, el paso 2FA envia company_id guardado", async () => {
      localStorage.setItem(LAST_KEY, "c9");
      const ref = await renderAuth(null);

      const result = await loginWith(ref, { requires_2fa: true });
      expect(result?.requires2FA).toBe(true);

      await act(async () => {
        await ref.current.verify2FA("123456", localStorage.getItem(LAST_KEY) ?? undefined);
      });

      expect(bodyOf("/v2/auth/verify-2fa")).toEqual({ code: "123456", company_id: "c9" });
    });

    it("tras requires_2fa, sin valor guardado el paso 2FA no envia company_id", async () => {
      const ref = await renderAuth(null);

      const result = await loginWith(ref, { requires_2fa: true });
      expect(result?.requires2FA).toBe(true);

      await act(async () => {
        await ref.current.verify2FA("123456", localStorage.getItem(LAST_KEY) ?? undefined);
      });

      expect(bodyOf("/v2/auth/verify-2fa")).toEqual({ code: "123456" });
      expect(bodyOf("/v2/auth/verify-2fa")).not.toHaveProperty("company_id");
    });

    it("fetchUser guarda activeCompanyId de un worker", async () => {
      await renderAuth(workerUser({ activeCompanyId: "c5" }));

      expect(localStorage.getItem(LAST_KEY)).toBe("c5");
    });

    it("fetchUser no guarda empresa para un PA", async () => {
      await renderAuth(adminUser({ activeCompanyId: "c5" }));

      expect(localStorage.getItem(LAST_KEY)).toBeNull();
    });

    it("switchScope(id) envia company_id sin companyRole", async () => {
      const ref = await renderAuth(workerUser());

      await switchAndGetHref(ref, "c2", workerUser({ activeCompanyId: "c2" }));

      const body = bodyOf("/v2/auth/switch-scope");
      expect(body).toMatchObject({ company_id: "c2" });
      expect(body).not.toHaveProperty("companyRole");
      expect(body.view_as).toBeUndefined();
    });

    it("switchScope(id, 'worker') envia view_as", async () => {
      const ref = await renderAuth(adminUser());

      await switchAndGetHref(ref, "c2", adminUser({ activeCompanyId: "c2" }), "worker");

      expect(api.post).toHaveBeenCalledWith("/v2/auth/switch-scope", { company_id: "c2", view_as: "worker" });
    });

    it("switchScope guarda la empresa activa en la clave unica", async () => {
      const ref = await renderAuth(workerUser({ activeCompanyId: null }));

      await switchAndGetHref(ref, "c2", workerUser({ activeCompanyId: "c2" }));

      expect(localStorage.getItem(LAST_KEY)).toBe("c2");
    });

    it("switchScope de un PA no guarda empresa", async () => {
      const ref = await renderAuth(adminUser({ activeCompanyId: null }));

      await switchAndGetHref(ref, "c2", adminUser({ activeCompanyId: "c2" }));

      expect(localStorage.getItem(LAST_KEY)).toBeNull();
    });

    it("un localStorage que lanza en setItem no rompe switchScope", async () => {
      const ref = await renderAuth(workerUser({ activeCompanyId: null }));
      const spy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new Error("QuotaExceededError");
      });
      try {
        const href = await switchAndGetHref(ref, "c2", workerUser({ activeCompanyId: "c2" }));
        expect(href).toBe("/dashboard");
      } finally {
        spy.mockRestore();
      }
    });

    it("redirige a /dashboard para un worker", async () => {
      const ref = await renderAuth(workerUser());

      const href = await switchAndGetHref(ref, "c2", workerUser({ activeCompanyId: "c2", activeRole: "worker" }));

      expect(href).toBe("/dashboard");
    });

    it("redirige a /manager/dashboard cuando el usuario devuelto es manager", async () => {
      const ref = await renderAuth(workerUser());

      const href = await switchAndGetHref(ref, "c2", workerUser({ activeCompanyId: "c2", activeRole: "manager" }));

      expect(href).toBe("/manager/dashboard");
    });

    it("un PA sin viewAs va a /admin/companies/{id}", async () => {
      const ref = await renderAuth(adminUser());

      const href = await switchAndGetHref(ref, "c2", adminUser({ activeCompanyId: "c2", activeRole: null }));

      expect(href).toBe("/admin/companies/c2");
    });

    it("un PA con viewAs worker va a /dashboard", async () => {
      const ref = await renderAuth(adminUser());

      const href = await switchAndGetHref(
        ref,
        "c2",
        adminUser({ activeCompanyId: "c2", activeRole: "worker", viewAs: "worker", isReadOnlyView: true }),
        "worker"
      );

      expect(href).toBe("/dashboard");
    });

    it("switchScope(null) vuelve a /admin/companies", async () => {
      const ref = await renderAuth(adminUser());

      const href = await switchAndGetHref(ref, null, adminUser({ activeCompanyId: null, activeRole: null }));

      expect(api.post).toHaveBeenCalledWith("/v2/auth/switch-scope", { company_id: null, view_as: undefined });
      expect(href).toBe("/admin/companies");
    });

    // Issue #507: al detener la suplantacion no se recarga /v2/me ni se cambia el usuario del estado
    // (las consultas de la pagina suplantada no deben relanzarse como administrador sin empresa),
    // y la navegacion es con recarga completa (window.location.href), no con router.push.
    const stopAndGetHref = async (ref: { current: any }) => {
      vi.mocked(api.post).mockResolvedValue({ data: { message: "Returned to admin session" } });
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, href: "" };
      try {
        await act(async () => {
          await ref.current.stopImpersonation();
        });
        return (window as any).location.href as string;
      } finally {
        (window as any).location = originalLocation;
      }
    };

    it("stopImpersonation llama a /v2/auth/stop-impersonation", async () => {
      // Issue #507: el servidor restaura la sesion de administrador
      const ref = await renderAuth(workerUser({ isImpersonated: true }));

      await stopAndGetHref(ref);

      expect(api.post).toHaveBeenCalledWith("/v2/auth/stop-impersonation");
    });

    it("stopImpersonation no vuelve a pedir /v2/me tras detener la suplantacion", async () => {
      // Issue #507: sin nueva peticion a /v2/me no se relanzan las consultas como administrador sin empresa
      const ref = await renderAuth(workerUser({ isImpersonated: true }));
      vi.mocked(api.get).mockResolvedValue({ data: adminUser() });

      await stopAndGetHref(ref);

      expect(api.get).not.toHaveBeenCalledWith("/v2/me", expect.anything());
      expect(api.get).not.toHaveBeenCalled();
    });

    it("stopImpersonation no actualiza el usuario del estado de React", async () => {
      // Issue #507: el estado conserva el usuario suplantado hasta la recarga completa
      const ref = await renderAuth(workerUser({ isImpersonated: true }));
      const usuarioAntes = ref.current.user;

      await stopAndGetHref(ref);

      expect(ref.current.user).toBe(usuarioAntes);
    });

    it("stopImpersonation navega con recarga completa a /admin/users sin router.push", async () => {
      // Issue #507: window.location.href en lugar de router.push
      const ref = await renderAuth(workerUser({ isImpersonated: true }));

      const href = await stopAndGetHref(ref);

      expect(href).toBe("/admin/users");
      expect(routerPushMock).not.toHaveBeenCalled();
    });

    it("si stop-impersonation falla, stopImpersonation cierra sesion y no navega a /admin/users", async () => {
      // Issue #507: fallback a logout() si la peticion de restauracion falla
      const ref = await renderAuth(workerUser({ isImpersonated: true }));
      vi.mocked(api.post).mockImplementation((url: string) => {
        if (url === "/v2/auth/stop-impersonation") return Promise.reject(new Error("500"));
        return Promise.resolve({});
      });
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, href: "" };
      try {
        await act(async () => {
          await ref.current.stopImpersonation();
        });
        await waitFor(() => expect(routerPushMock).toHaveBeenCalledWith("/login"));
        expect((window as any).location.href).not.toBe("/admin/users");
      } finally {
        (window as any).location = originalLocation;
      }
    });
  });

  // Issue #480: el identify incluye el nombre de la empresa activa (company_name),
  // obtenido con getCompany(activeCompanyId, { meta: { silent: true } }).
  describe("nombre de empresa en identify (issue #480)", () => {
    const workerUser = (over: Partial<UserProfile> = {}): UserProfile => ({
      id: "u1",
      email: "a@b.c",
      firstName: "A",
      lastName: "B",
      role: "worker",
      activeCompanyId: "c1",
      isActive: true,
      createdAt: "2026-01-01T00:00:00",
      ...over,
    });

    const renderProbe = () => {
      const ref: { current: any } = { current: null };
      const Probe = () => {
        const auth = useAuth();
        ref.current = auth;
        return <div data-testid="probe">{auth.loading ? "loading" : "ready"}</div>;
      };
      render(
        <AuthProvider>
          <Probe />
        </AuthProvider>
      );
      return ref;
    };

    it("identify envia company_name obtenido de getCompany con meta.silent", async () => {
      // Issue #480: getCompany se pide en silencio y su campo name viaja en identify
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser());

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "Escuela Uno",
        });
      });
      expect(api.get).toHaveBeenCalledWith("/v2/companies/c1", { meta: { silent: true } });
    });

    it("empresa con nombre por defecto 'Empresa de <Nombre> <Apellido>' identifica con company_name 'usuario'", async () => {
      // Issue #480: la empresa unipersonal con el nombre por defecto no envia el nombre real
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser(), { c1: { name: "Empresa de Ana Lopez", is_managed: false } });

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "usuario",
        });
      });
      const llamadas = vi.mocked(posthog.identify).mock.calls.flat();
      expect(JSON.stringify(llamadas)).not.toContain("Ana Lopez");
    });

    it("empresa unipersonal con nombre libre elegido por la persona identifica con company_name 'usuario'", async () => {
      // #495: el nombre de un trabajo propio lo escribe una persona; con un unico miembro activo no se envia
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser(), {
        c1: { name: "Clases con Ana Lopez", is_managed: false, has_single_active_member: true },
      });

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "usuario",
        });
      });
      const llamadas = vi.mocked(posthog.identify).mock.calls.flat();
      expect(JSON.stringify(llamadas)).not.toContain("Ana Lopez");
    });

    it("autonoma con nombre propio (is_managed false) identifica con el nombre real", async () => {
      // Issue #480: solo el nombre por defecto se sustituye; un nombre propio se envia tal cual
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser(), { c1: { name: "Esquí Sierra Norte", is_managed: false } });

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "Esquí Sierra Norte",
        });
      });
    });

    it("en ruta publica, un 401 de /v2/me no deja identificar con la empresa de la sesion anterior", async () => {
      // Issue #480: el 401 en "/" limpia el usuario sin logout; el getCompany pendiente no debe identificar tras el reset
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, pathname: "/" };
      let resolverEmpresa: (valor: unknown) => void = () => {};
      let llamadasMe = 0;
      vi.mocked(api.get).mockImplementation((url: string) => {
        if (url === "/v2/me") {
          llamadasMe++;
          if (llamadasMe === 1) return Promise.resolve({ data: workerUser() });
          return Promise.reject({ response: { status: 401 } });
        }
        if (url === "/v2/companies/c1") {
          return new Promise((resolve) => {
            resolverEmpresa = resolve;
          });
        }
        return Promise.reject(new Error(`URL no mockeada: ${url}`));
      });

      const ref = renderProbe();
      try {
        await waitFor(() => {
          expect(api.get).toHaveBeenCalledWith("/v2/companies/c1", expect.anything());
        });
        await act(async () => {
          await ref.current.checkAuth();
        });
        await act(async () => {
          resolverEmpresa({ data: { name: "Escuela Uno", is_managed: true } });
          await new Promise((r) => setTimeout(r, 0));
        });
      } finally {
        (window as any).location = originalLocation;
      }

      expect(ref.current.user).toBeNull();
      expect(posthog.identify).not.toHaveBeenCalled();
    });

    it("sin empresa activa identifica con company_name null y no pide ninguna empresa", async () => {
      // Issue #480: sin activeCompanyId no hay peticion a /v2/companies
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser({ activeCompanyId: undefined }));

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: null,
          company_name: null,
        });
      });
      expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/^\/v2\/companies/), expect.anything());
    });

    it("con PostHog inactivo no identifica ni pide la empresa", async () => {
      // Issue #480: sin NEXT_PUBLIC_POSTHOG_KEY no se llama a getCompany
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "");
      apiPorUrl(workerUser());

      const ref = renderProbe();

      await waitFor(() => {
        expect(screen.getByTestId("probe")).toHaveTextContent("ready");
      });
      expect(ref.current.user).not.toBeNull();
      expect(posthog.identify).not.toHaveBeenCalled();
      expect(api.get).not.toHaveBeenCalledWith(expect.stringMatching(/^\/v2\/companies/), expect.anything());
    });

    it("si getCompany falla identifica sin la clave company_name", async () => {
      // Issue #480: un fallo de la empresa no impide identificar al usuario
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      apiPorUrl(workerUser(), { c1: new Error("Request failed with status code 500") });

      renderProbe();

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalled();
      });
      const ultimo = vi.mocked(posthog.identify).mock.calls.at(-1)!;
      expect(ultimo[0]).toBe("u1");
      expect(ultimo[1]).toEqual({ role: "worker", company_id: "c1" });
      expect(ultimo[1]).not.toHaveProperty("company_name");
    });

    it("al cambiar de empresa activa identifica con el nombre de la nueva", async () => {
      // Issue #480: switchScope recarga /v2/me y el identify usa el nombre de la nueva empresa
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      let usuarioActual = workerUser({ activeCompanyId: "c1" });
      vi.mocked(api.get).mockImplementation((url: string) => {
        if (url === "/v2/me") return Promise.resolve({ data: usuarioActual });
        if (url === "/v2/companies/c1") return Promise.resolve({ data: { name: "Escuela Uno", is_managed: true } });
        if (url === "/v2/companies/c2") return Promise.resolve({ data: { name: "Escuela Dos", is_managed: true } });
        return Promise.reject(new Error(`URL no mockeada: ${url}`));
      });
      vi.mocked(api.post).mockResolvedValue({});

      const ref = renderProbe();
      await waitFor(() => {
        expect(screen.getByTestId("probe")).toHaveTextContent("ready");
      });
      await waitFor(() => {
        expect(posthog.identify).toHaveBeenCalledWith("u1", {
          role: "worker",
          company_id: "c1",
          company_name: "Escuela Uno",
        });
      });

      usuarioActual = workerUser({ activeCompanyId: "c2" });
      const originalLocation = window.location;
      delete (window as any).location;
      (window as any).location = { ...originalLocation, href: "" };
      try {
        await act(async () => {
          await ref.current.switchScope("c2");
        });
      } finally {
        (window as any).location = originalLocation;
      }

      await waitFor(() => {
        expect(posthog.identify).toHaveBeenLastCalledWith("u1", {
          role: "worker",
          company_id: "c2",
          company_name: "Escuela Dos",
        });
      });
    });

    it("si se cierra sesion antes de resolver getCompany no identifica tras el reset", async () => {
      // Issue #480: carrera logout/getCompany; el identify no puede ocurrir despues del reset
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      let resolverEmpresa: (valor: unknown) => void = () => {};
      vi.mocked(api.get).mockImplementation((url: string) => {
        if (url === "/v2/me") return Promise.resolve({ data: workerUser() });
        if (url === "/v2/companies/c1") {
          return new Promise((resolve) => {
            resolverEmpresa = resolve;
          });
        }
        return Promise.reject(new Error(`URL no mockeada: ${url}`));
      });
      vi.mocked(api.post).mockResolvedValue({});

      const ref = renderProbe();
      await waitFor(() => {
        expect(screen.getByTestId("probe")).toHaveTextContent("ready");
      });
      await waitFor(() => {
        expect(api.get).toHaveBeenCalledWith("/v2/companies/c1", expect.anything());
      });

      await act(async () => {
        await ref.current.logout();
      });
      await act(async () => {
        resolverEmpresa({ data: { name: "Escuela Uno", is_managed: true } });
        await new Promise((r) => setTimeout(r, 0));
      });

      const ordenReset = vi.mocked(posthog.reset).mock.invocationCallOrder[0];
      expect(ordenReset).toBeDefined();
      const identifyTrasReset = vi
        .mocked(posthog.identify)
        .mock.invocationCallOrder.filter((orden) => orden > ordenReset);
      expect(identifyTrasReset).toEqual([]);
    });

    it("getCompany pendiente no bloquea la carga de sesion", async () => {
      // Issue #480: identify no bloquea; loading pasa a ready aunque la empresa no resuelva
      vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
      vi.mocked(api.get).mockImplementation((url: string) => {
        if (url === "/v2/me") return Promise.resolve({ data: workerUser() });
        if (url === "/v2/companies/c1") return new Promise(() => {});
        return Promise.reject(new Error(`URL no mockeada: ${url}`));
      });

      render(
        <AuthProvider>
          <TestComponent />
        </AuthProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId("loading")).toHaveTextContent("ready");
      });
    });
  });
});
