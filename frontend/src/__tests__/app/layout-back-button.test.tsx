import React, { Suspense } from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import AppLayout from "@/app/(app)/layout";
import AdminUserDetailPage from "@/app/(app)/admin/users/[userId]/page";
import ManagerUserDetailsPage from "@/app/(app)/manager/users/[userId]/page";
import ModuleDetailPage from "@/app/(app)/admin/modules/[moduleId]/page";
import PrintReportPage from "@/app/(app)/reports/print/page";

// Issue #756: una sola flecha "Volver" por pantalla no raiz. La pone el layout (movil y escritorio);
// las paginas de detalle no llevan flecha ni boton "Volver" propio; las raices de la barra no la muestran.

type Usuario = Record<string, unknown> | null;

const mocks = vi.hoisted(() => ({
    pathname: "/dashboard",
    search: "",
    mobile: false,
    user: null as Record<string, unknown> | null,
    push: vi.fn(),
    back: vi.fn(),
    getMyCompanies: vi.fn(),
    getUser: vi.fn(),
    getUserCompanies: vi.fn(),
    getWorkLogsPage: vi.fn(),
    getWorkLogs: vi.fn(),
    getAllWorkLogReport: vi.fn(),
    getCompany: vi.fn(),
    getCompaniesDetailed: vi.fn(),
    getCompanies: vi.fn(),
    getModule: vi.fn(),
    updateModule: vi.fn(),
    getSubscriptions: vi.fn(),
    createSubscription: vi.fn(),
    updateSubscription: vi.fn(),
    updateMemberRates: vi.fn(),
    updateMemberRole: vi.fn(),
    updateMemberStatus: vi.fn(),
    deleteWorkLog: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    usePathname: () => mocks.pathname,
    useRouter: () => ({ push: mocks.push, back: mocks.back, replace: vi.fn() }),
    useSearchParams: () => new URLSearchParams(mocks.search),
    useParams: () => ({ userId: "u1", moduleId: "m1" }),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: mocks.user, loading: false, logout: vi.fn(), checkAuth: vi.fn() }),
}));

vi.mock("@/hooks/useModules", () => ({
    useModules: () => ({ modules: [], isLoading: false, hasModule: () => true }),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
    useMobileLayout: () => mocks.mobile,
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => {
        const role = (mocks.user?.activeRole as string | undefined) ?? "worker";
        return {
            role,
            canEditRates: () => true,
            canToggleMemberStatus: () => false,
        };
    },
}));

// Componentes pesados o ajenos a la cabecera: se sustituyen por nulos.
vi.mock("@/components/push/push-preferences", () => ({
    PushInvitation: () => null,
    PushPreferences: () => null,
}));
vi.mock("@/components/push/sw-register", () => ({ SwRegister: () => null }));
vi.mock("@/components/auth/two-factor-card", () => ({ TwoFactorCard: () => null }));
vi.mock("@/components/calendar-feed/calendar-feed-settings", () => ({ CalendarFeedSettings: () => null }));
vi.mock("@/components/push/push-settings", () => ({ PushSettings: () => null }));
vi.mock("@/components/work-log/work-logs-table", () => ({ WorkLogsTable: () => null }));
vi.mock("@/components/admin/user-edit-dialog", () => ({ UserEditDialog: () => null }));
vi.mock("@/components/work-log/user-dialog", () => ({ UserCreateWorkLogDialog: () => null }));
vi.mock("@/components/work-log/details-dialog", () => ({ WorkLogDetailsDialog: () => null }));
vi.mock("@/components/dashboard/overview-v2", () => ({ OverviewV3: () => null }));
vi.mock("@/components/dashboard/analytics-v2", () => ({ AnalyticsV2: () => null }));
vi.mock("@/components/ui/filter-bar", () => ({ FilterBar: () => null }));
vi.mock("@/components/reports/PrintableReport", () => ({
    PrintableReport: () => <div data-testid="informe-impreso" />,
}));

// APIs: se mockean las funciones que usan las paginas reales (datos de prueba, sin credenciales).
vi.mock("@/lib/api/companies", () => ({
    getMyCompanies: (...args: unknown[]) => mocks.getMyCompanies(...args),
    getCompany: (...args: unknown[]) => mocks.getCompany(...args),
    getCompaniesDetailed: (...args: unknown[]) => mocks.getCompaniesDetailed(...args),
    getCompanies: (...args: unknown[]) => mocks.getCompanies(...args),
    updateMemberRates: (...args: unknown[]) => mocks.updateMemberRates(...args),
    updateMemberRole: (...args: unknown[]) => mocks.updateMemberRole(...args),
    updateMemberStatus: (...args: unknown[]) => mocks.updateMemberStatus(...args),
}));

vi.mock("@/lib/api/users", () => ({
    getUser: (...args: unknown[]) => mocks.getUser(...args),
    getUsers: vi.fn(async () => []),
    getUserCompanies: (...args: unknown[]) => mocks.getUserCompanies(...args),
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({
    getWorkLogsPage: (...args: unknown[]) => mocks.getWorkLogsPage(...args),
    getWorkLogs: (...args: unknown[]) => mocks.getWorkLogs(...args),
    getAllWorkLogReport: (...args: unknown[]) => mocks.getAllWorkLogReport(...args),
}));

vi.mock("@/lib/api/v2/work-logs", () => ({
    deleteWorkLog: (...args: unknown[]) => mocks.deleteWorkLog(...args),
}));

vi.mock("@/lib/api/v2/modules", () => ({
    getModule: (...args: unknown[]) => mocks.getModule(...args),
    updateModule: (...args: unknown[]) => mocks.updateModule(...args),
    getSubscriptions: (...args: unknown[]) => mocks.getSubscriptions(...args),
    createSubscription: (...args: unknown[]) => mocks.createSubscription(...args),
    updateSubscription: (...args: unknown[]) => mocks.updateSubscription(...args),
}));

const COMPANY_ID = "c1";
const ADMIN: Record<string, unknown> = {
    id: "admin-id",
    email: "admin@example.com",
    role: "admin",
    isPlatformAdmin: true,
    activeRole: null,
    activeCompanyId: null,
};
const WORKER: Record<string, unknown> = {
    id: "worker-id",
    email: "worker@example.com",
    role: "user",
    isPlatformAdmin: false,
    activeRole: "worker",
    activeCompanyId: COMPANY_ID,
};
const MANAGER: Record<string, unknown> = {
    id: "manager-id",
    email: "manager@example.com",
    role: "user",
    isPlatformAdmin: false,
    activeRole: "manager",
    activeCompanyId: COMPANY_ID,
};

const USUARIO_DETALLE = {
    id: "u1",
    email: "ana@test.com",
    firstName: "Ana",
    lastName: "Monitora",
    role: "user",
    isActive: true,
};

const MODULO_DETALLE = {
    id: "m1",
    codeName: "reports",
    name: "Informes",
    description: null,
    isActive: true,
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z",
};

function preparar(pathname: string, user: Usuario, mobile: boolean, search = "") {
    mocks.pathname = pathname;
    mocks.user = user;
    mocks.mobile = mobile;
    mocks.search = search;
}

function renderizar(children: React.ReactNode) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <AppLayout>
                <div data-testid="pagina">{children}</div>
            </AppLayout>
        </QueryClientProvider>
    );
}

const volverTodos = () => screen.queryAllByRole("button", { name: /volver/i });
const volverExacto = () => screen.queryAllByRole("button", { name: "Volver" });

// Comprueba que la pagina hija no aporta flecha propia: ni texto "Volver" ni icono de retroceso
// en la cabecera (primer bloque del contenido). Otros iconos de la pagina (p. ej. navegar de mes) no cuentan.
function expectSinFlechaPropia(pagina: HTMLElement) {
    expect(within(pagina).queryAllByRole("button", { name: /volver/i })).toHaveLength(0);
    const raiz = pagina.firstElementChild;
    const cabecera = raiz ? Array.from(raiz.children).slice(0, 1) : [];
    for (const bloque of cabecera) {
        expect(bloque.querySelectorAll("svg.lucide-arrow-left, svg.lucide-chevron-left")).toHaveLength(0);
    }
}

beforeEach(() => {
    vi.clearAllMocks();
    mocks.getMyCompanies.mockResolvedValue([{ id: COMPANY_ID, name: "Escuela Autonoma", role: "manager", isActiveMember: true }]);
    mocks.getUser.mockResolvedValue(USUARIO_DETALLE);
    mocks.getUserCompanies.mockResolvedValue([]);
    mocks.getWorkLogsPage.mockResolvedValue({ items: [], total: 0 });
    mocks.getWorkLogs.mockResolvedValue([]);
    mocks.getAllWorkLogReport.mockResolvedValue([]);
    mocks.getCompany.mockResolvedValue({ id: COMPANY_ID, name: "Escuela Autonoma", taxConfig: {} });
    mocks.getCompaniesDetailed.mockResolvedValue([]);
    mocks.getCompanies.mockResolvedValue([]);
    mocks.getModule.mockResolvedValue(MODULO_DETALLE);
    mocks.getSubscriptions.mockResolvedValue([]);
    mocks.updateMemberRates.mockResolvedValue({});
    mocks.updateMemberRole.mockResolvedValue({});
    mocks.updateMemberStatus.mockResolvedValue({});
});

// Las paginas de manager y modulos reciben params como Promise (React 19 use()).
function paramsDe<T extends object>(valor: T) {
    return Promise.resolve(valor);
}

describe("Issue #756: una flecha Volver en cada pantalla no raiz", () => {
    // Issue #756: el layout pone exactamente una flecha "Volver" fuera de las raices de la barra.
    const detalles = [
        { nombre: "admin /admin/users/u1", pathname: "/admin/users/u1", user: ADMIN },
        { nombre: "admin /admin/modules/m1", pathname: "/admin/modules/m1", user: ADMIN },
        { nombre: "manager /manager/users/u1", pathname: "/manager/users/u1", user: MANAGER },
    ];

    const paginaDetalle = (pathname: string) => {
        if (pathname === "/admin/users/u1") return <AdminUserDetailPage />;
        if (pathname === "/manager/users/u1") {
            return <ManagerUserDetailsPage params={paramsDe({ userId: "u1" })} />;
        }
        return (
            <Suspense fallback={null}>
                <ModuleDetailPage params={paramsDe({ moduleId: "m1" })} />
            </Suspense>
        );
    };

    for (const mobile of [false, true]) {
        const capa = mobile ? "movil" : "escritorio";

        for (const caso of detalles) {
            it(`${caso.nombre} (${capa}): una sola flecha Volver y la pagina no aporta la suya`, async () => {
                // Issue #756 (criterio: una flecha Volver por pantalla no raiz; el detalle no lleva flecha propia).
                preparar(caso.pathname, caso.user, mobile);
                renderizar(paginaDetalle(caso.pathname));

                // Espera a que la pagina real cargue sus datos antes de contar.
                await waitFor(() =>
                    expect(screen.getByTestId("pagina").textContent ?? "").toMatch(/Ana|Informes/)
                );

                const pagina = screen.getByTestId("pagina");
                expect(volverExacto()).toHaveLength(1);
                expect(volverTodos()).toHaveLength(1);
                expectSinFlechaPropia(pagina);
                expect(volverExacto()[0]).toHaveAttribute("aria-label", "Volver");
            });
        }
    }

    it("modulo no encontrado (escritorio): no queda el boton 'Volver a la lista' y la flecha es unica", async () => {
        // Issue #756: el estado "Modulo no encontrado" tambien pierde su boton Volver propio.
        mocks.getModule.mockResolvedValue(null);
        preparar("/admin/modules/m1", ADMIN, false);
        renderizar(
            <Suspense fallback={null}>
                <ModuleDetailPage params={paramsDe({ moduleId: "m1" })} />
            </Suspense>
        );

        await waitFor(() => expect(screen.getByText("Módulo no encontrado")).toBeInTheDocument());

        expect(screen.queryByRole("button", { name: "Volver a la lista" })).toBeNull();
        expect(volverTodos()).toHaveLength(1);
        expect(volverExacto()).toHaveLength(1);
    });

    it("informe de impresion (escritorio): con el layout queda exactamente una flecha Volver", async () => {
        // Issue #756: reports/print pierde su boton "← Volver" propio; la flecha la pone el layout.
        preparar("/reports/print", MANAGER, false, "start=2026-01-01&end=2026-01-31&title=Informe");
        renderizar(<PrintReportPage />);

        // Espera a que la pagina termine de cargar: aparece su control de impresion.
        await screen.findByRole("button", { name: "Imprimir / Guardar como PDF" });

        expect(volverExacto()).toHaveLength(1);
        expect(volverTodos()).toHaveLength(1);
        expectSinFlechaPropia(screen.getByTestId("pagina"));
    });
});

describe("Issue #756: raices de la barra inferior sin flecha", () => {
    // Issue #756: las raices de la barra no muestran flecha ni en movil ni en escritorio.
    const raices: Array<{ rol: string; user: Record<string, unknown>; rutas: string[] }> = [
        { rol: "worker", user: WORKER, rutas: ["/dashboard", "/calendar", "/list"] },
        { rol: "manager", user: MANAGER, rutas: ["/manager/dashboard", "/manager/calendar", "/manager/shifts"] },
        { rol: "admin plataforma", user: ADMIN, rutas: ["/admin/companies", "/admin/users", "/admin/modules"] },
    ];

    for (const mobile of [false, true]) {
        const capa = mobile ? "movil" : "escritorio";
        for (const grupo of raices) {
            for (const ruta of grupo.rutas) {
                it(`${grupo.rol} en ${ruta} (${capa}): no muestra Volver`, async () => {
                    // Issue #756: raiz de la barra inferior, sin flecha.
                    preparar(ruta, grupo.user, mobile);
                    renderizar(<div>Contenido raiz</div>);

                    expect(await screen.findByText("Contenido raiz")).toBeInTheDocument();
                    expect(volverTodos()).toHaveLength(0);
                });
            }
        }
    }
});

describe("Issue #756: paginas no raiz fuera de la pagina de detalle", () => {
    // Issue #756: perfil, tarifas y ayuda reciben la flecha unica del layout.
    const rutas = ["/profile", "/my-rates", "/help"];
    const roles: Array<{ rol: string; user: Record<string, unknown> }> = [
        { rol: "worker", user: WORKER },
        { rol: "manager", user: MANAGER },
    ];

    for (const mobile of [false, true]) {
        const capa = mobile ? "movil" : "escritorio";
        for (const ruta of rutas) {
            for (const rol of roles) {
                it(`${rol.rol} en ${ruta} (${capa}): exactamente una flecha Volver`, async () => {
                    // Issue #756: el layout pone la flecha en cada pantalla no raiz.
                    preparar(ruta, rol.user, mobile);
                    renderizar(<div>Contenido no raiz</div>);

                    expect(await screen.findByText("Contenido no raiz")).toBeInTheDocument();
                    expect(volverExacto()).toHaveLength(1);
                    expect(volverTodos()).toHaveLength(1);
                });
            }
        }
    }
});
