import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ReportsPage from '@/app/(app)/reports/page';
import PrintReportPage from '@/app/(app)/reports/print/page';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { getAllWorkLogReport, getAllWorkLogs, getWorkLogReport, getWorkLogSummary } from '@/lib/api/v2/work-log-queries';
import { getCompany, getCompanyMembers, getCompaniesDetailed } from '@/lib/api/companies';
import { getUsers } from '@/lib/api/users';
import { generateCsv, mkConfig } from 'export-to-csv';

// Pagina de informes de gestor (#496 B). Aun no existe: se importa en cada test
// con una ruta no estatica para que solo fallen los tests de B, no el fichero entero.
const MANAGER_REPORTS_PAGE = '@/app/(app)/manager/reports/page';
async function loadManagerReportsPage(): Promise<React.ComponentType> {
    const mod = await import(/* @vite-ignore */ MANAGER_REPORTS_PAGE);
    return mod.default;
}

vi.mock('next/navigation', () => ({
    useRouter: vi.fn(() => ({ push: vi.fn() })),
    useSearchParams: vi.fn(() => ({
        get: vi.fn((key: string) => {
            if (key === 'start') return '2026-02-01';
            if (key === 'end') return '2026-02-28';
            return null;
        }),
    })),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: vi.fn(),
}));

vi.mock('@/hooks/useModules', () => ({
    useModules: vi.fn(),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
    getCompanyMembers: vi.fn(),
    getCompaniesDetailed: vi.fn(),
}));

vi.mock('@/lib/api/users', () => ({
    getUsers: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getAllWorkLogs: vi.fn(),
    getWorkLogSummary: vi.fn(),
    getWorkLogReport: vi.fn(),
    getAllWorkLogReport: vi.fn(),
}));

// Select nativo: las opciones quedan en el DOM y se pueden consultar sin abrir el desplegable.
vi.mock('@/components/ui/select', () => ({
    Select: ({ value, onValueChange, children }: any) => (
        <select value={value} onChange={(e) => onValueChange(e.target.value)}>
            {children}
        </select>
    ),
    SelectTrigger: () => null,
    SelectValue: () => null,
    SelectContent: ({ children }: any) => <>{children}</>,
    SelectItem: ({ value, children }: any) => <option value={value}>{children}</option>,
}));

vi.mock('export-to-csv', () => ({
    mkConfig: vi.fn(() => ({})),
    generateCsv: vi.fn(() => vi.fn(() => 'csv')),
    download: vi.fn(() => vi.fn()),
}));

const EMPTY_SUMMARY = {
    startDate: '2026-02-01',
    endDate: '2026-02-28',
    totals: { logsCount: 0, totalHours: 0, totalNet: 0, totalGross: 0, uniqueDays: 0, activeUsers: 0, totalDays: 0, fixedCount: 0 },
    byType: [],
    byDay: [],
    byUser: [],
};

const COMPANY = {
    id: 'comp-1',
    name: 'Escuela Norte',
    taxConfig: {},
    worklogDefinitions: { particular: { label: 'Particular', unit: 'hours' } },
};

// Usuario sin rol de gestor: solo puede ver su propio informe.
const WORKER_USER = {
    id: 'u-1',
    email: 'ana@test.com',
    firstName: 'Ana',
    lastName: 'Lopez',
    role: 'user',
    activeRole: 'worker',
    activeCompanyId: 'comp-1',
};

const MANAGER_USER = {
    id: 'u-9',
    email: 'laura@test.com',
    firstName: 'Laura',
    lastName: 'Gil',
    role: 'user',
    activeRole: 'manager',
    activeCompanyId: 'comp-1',
};

// Plataforma admin actuando como gestor en la empresa.
const PLATFORM_ADMIN_AS_MANAGER = {
    ...MANAGER_USER,
    id: 'pa-1',
    role: 'admin',
    isPlatformAdmin: true,
};

function renderWithQuery(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

function setAuth(user: Record<string, unknown>) {
    vi.mocked(useAuth).mockReturnValue({
        user,
        loading: false,
    } as unknown as ReturnType<typeof useAuth>);
}

function setModules(codes: string[], hasModule?: (code: string) => boolean) {
    vi.mocked(useModules).mockReturnValue({
        modules: codes.map((code) => ({ id: `m-${code}`, codeName: code, name: code, isActive: true })),
        isLoading: false,
        hasModule: hasModule ?? ((code: string) => codes.includes(code)),
    } as unknown as ReturnType<typeof useModules>);
}

// Valores por defecto de los mocks de datos; cada test sobreescribe lo que necesita.
function setDefaultApiMocks() {
    vi.mocked(getCompany).mockResolvedValue(COMPANY as never);
    vi.mocked(getCompanyMembers).mockResolvedValue([] as never);
    vi.mocked(getCompaniesDetailed).mockResolvedValue([] as never);
    vi.mocked(getUsers).mockResolvedValue([] as never);
    vi.mocked(getAllWorkLogs).mockResolvedValue([] as never);
    vi.mocked(getWorkLogSummary).mockResolvedValue(EMPTY_SUMMARY as never);
    vi.mocked(getWorkLogReport).mockResolvedValue({ items: [], total: 0, summary: EMPTY_SUMMARY } as never);
    vi.mocked(getAllWorkLogReport).mockResolvedValue({ items: [], total: 0, summary: EMPTY_SUMMARY } as never);
    vi.mocked(generateCsv).mockReturnValue((() => 'csv') as never);
}

// Parametros con los que se llamo a una funcion mockeada (primer argumento).
function firstArgOf(fn: unknown): Record<string, unknown> {
    const mock = fn as { mock: { calls: unknown[][] } };
    expect(mock.mock.calls.length).toBeGreaterThan(0);
    return mock.mock.calls[0][0] as Record<string, unknown>;
}

function employeeSelect(): HTMLSelectElement {
    const select = screen.getByText('Empleado').parentElement?.querySelector('select');
    expect(select).not.toBeNull();
    return select as HTMLSelectElement;
}

// Comprueba que la pagina no muestra nada de gestion de empresa (#496 A).
async function expectNoManagementControls() {
    await waitFor(() => expect(getCompany).toHaveBeenCalled());
    expect(screen.queryByText('Tipo de Informe')).not.toBeInTheDocument();
    expect(screen.queryByText('Empleado')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Empresa$/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Individual$/ })).not.toBeInTheDocument();
    expect(getCompanyMembers).not.toHaveBeenCalled();
    expect(getUsers).not.toHaveBeenCalled();
    expect(getCompaniesDetailed).not.toHaveBeenCalled();
    expect(getAllWorkLogReport).not.toHaveBeenCalled();
    expect(getWorkLogReport).not.toHaveBeenCalled();
}

describe('ReportsPage (/reports): informe propio, gratis para todos los roles (#496 A, R-MOD-15)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setDefaultApiMocks();
        // Febrero 2026: el periodo por defecto (mes) coincide con los search params del mock.
        vi.useFakeTimers({ toFake: ['Date'] });
        vi.setSystemTime(new Date('2026-02-15T10:00:00'));
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    // #496 A: no comprueba el modulo reports y nunca muestra el bloqueo.
    it('worker sin modulo reports ve "Mis informes" sin bloqueo y sin consultar el modulo', async () => {
        setAuth(WORKER_USER);
        const hasModule = vi.fn(() => false);
        setModules([], hasModule);

        renderWithQuery(<ReportsPage />);

        expect(screen.getByRole('heading', { level: 1, name: 'Mis informes' })).toBeInTheDocument();
        expect(screen.queryByText('Módulo de informes no habilitado')).not.toBeInTheDocument();
        expect(hasModule).not.toHaveBeenCalledWith('reports');
        await waitFor(() => expect(getCompany).toHaveBeenCalledWith('comp-1'));
    });

    // #496 A: un gestor con modulo reports sigue viendo solo su informe propio.
    it('manager con modulo reports no ve selectores de tipo, empleado ni empresa', async () => {
        setAuth(MANAGER_USER);
        setModules(['reports']);

        renderWithQuery(<ReportsPage />);

        expect(screen.getByRole('heading', { level: 1, name: 'Mis informes' })).toBeInTheDocument();
        await expectNoManagementControls();
    });

    // #496 A: la plataforma admin en contexto gestor tampoco ve el informe de empresa.
    it('plataforma admin en contexto gestor no ve selectores ni consulta datos de empresa', async () => {
        setAuth(PLATFORM_ADMIN_AS_MANAGER);
        setModules(['reports']);

        renderWithQuery(<ReportsPage />);

        expect(screen.getByRole('heading', { level: 1, name: 'Mis informes' })).toBeInTheDocument();
        await expectNoManagementControls();
    });

    // #496 A: CSV con getAllWorkLogs filtrado por la empresa activa y el usuario propio.
    it('Descargar CSV usa getAllWorkLogs con companyId y userId propios y no consulta informes de empresa', async () => {
        setAuth(WORKER_USER);
        setModules([]);

        renderWithQuery(<ReportsPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Descargar CSV/i }));

        await waitFor(() => expect(getAllWorkLogs).toHaveBeenCalled());
        expect(firstArgOf(getAllWorkLogs)).toEqual({
            companyId: 'comp-1',
            userId: 'u-1',
            startDate: '2026-02-01',
            endDate: '2026-02-28',
        });
        expect(getAllWorkLogReport).not.toHaveBeenCalled();
        expect(getWorkLogReport).not.toHaveBeenCalled();
    });

    // #496 A: "Copiar Resumen" usa getWorkLogSummary con los mismos parametros.
    it('Copiar Resumen usa getWorkLogSummary con los mismos parametros y no getAllWorkLogReport', async () => {
        setAuth(WORKER_USER);
        setModules([]);

        renderWithQuery(<ReportsPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Copiar Resumen/i }));

        await waitFor(() => expect(getWorkLogSummary).toHaveBeenCalled());
        expect(firstArgOf(getWorkLogSummary)).toEqual({
            companyId: 'comp-1',
            userId: 'u-1',
            startDate: '2026-02-01',
            endDate: '2026-02-28',
        });
        expect(getAllWorkLogReport).not.toHaveBeenCalled();
    });

    // #496 A: "Descargar PDF" usa getWorkLogSummary con los mismos parametros.
    it('Descargar PDF usa getWorkLogSummary con los mismos parametros', async () => {
        setAuth(WORKER_USER);
        setModules([]);

        renderWithQuery(<ReportsPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Descargar PDF/i }));

        await waitFor(() => expect(getWorkLogSummary).toHaveBeenCalled());
        expect(firstArgOf(getWorkLogSummary)).toEqual({
            companyId: 'comp-1',
            userId: 'u-1',
            startDate: '2026-02-01',
            endDate: '2026-02-28',
        });
        expect(getAllWorkLogReport).not.toHaveBeenCalled();
    });

    // #496 A: la columna Usuario del CSV es el nombre del usuario, no su id.
    it('la columna Usuario del CSV contiene el nombre y apellidos del usuario', async () => {
        setAuth(WORKER_USER);
        setModules([]);
        vi.mocked(getAllWorkLogs).mockResolvedValue([
            { id: 'wl-1', userId: 'u-1', companyId: 'comp-1', type: 'particular', startDate: '2026-02-10', netAmount: 40 },
        ] as never);
        let rows: Record<string, unknown>[] = [];
        vi.mocked(generateCsv).mockReturnValue(((data: Record<string, unknown>[]) => {
            rows = data;
            return 'csv';
        }) as never);

        renderWithQuery(<ReportsPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Descargar CSV/i }));

        await waitFor(() => expect(rows).toHaveLength(1));
        expect(rows[0].Usuario).toBe('Ana Lopez');
    });

    // #496 A: CSV en espanol: separador ";", coma decimal y textos saneados (nombre de usuario incluido).
    it('CSV de informes: fichero en espanol, separador ";", coma decimal y textos saneados', async () => {
        vi.setSystemTime(new Date('2026-12-26T10:00:00'));
        setAuth({ ...WORKER_USER, firstName: '=Ana' });
        setModules([]);
        vi.mocked(getCompany).mockResolvedValue({
            id: 'comp-1',
            name: '=Escuela',
            worklogDefinitions: { particular: { label: 'Clase particular', unit: 'hours' } },
        } as never);
        vi.mocked(getAllWorkLogs).mockResolvedValue([
            { id: 'wl-1', userId: 'u-1', companyId: 'comp-1', type: 'particular', startDate: '2026-12-10', netAmount: 40.5 },
        ] as never);
        let rows: Record<string, unknown>[] = [];
        vi.mocked(generateCsv).mockReturnValue(((data: Record<string, unknown>[]) => {
            rows = data;
            return 'csv';
        }) as never);

        renderWithQuery(<ReportsPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Descargar CSV/i }));

        await waitFor(() => expect(rows).toHaveLength(1));
        expect(mkConfig).toHaveBeenCalledWith(
            expect.objectContaining({ fieldSeparator: ';', filename: 'Report_diciembre_2026' })
        );
        expect(rows[0]).toMatchObject({
            Fecha: '2026-12-10',
            Tipo: 'Clase particular',
            Empresa: "'=Escuela",
            Usuario: "'=Ana Lopez",
            Importe: '40,50',
        });
    });
});

describe('PrintReportPage (sin cambios)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setDefaultApiMocks();
    });

    it('PrintReportPage bloquea el acceso sin modulo reports y no consulta turnos', () => {
        setAuth({
            id: 'u-1',
            email: 'worker@test.com',
            role: 'user',
            activeRole: 'worker',
            activeCompanyId: 'comp-1',
        });
        setModules([], () => false);

        renderWithQuery(<PrintReportPage />);

        expect(screen.getByText('Módulo de informes no habilitado')).toBeInTheDocument();
        expect(getAllWorkLogReport).not.toHaveBeenCalled();
        expect(getAllWorkLogs).not.toHaveBeenCalled();
    });

    it('PrintReportPage consulta getAllWorkLogReport cuando el usuario tiene modulo reports', async () => {
        setAuth({
            id: 'u-1',
            email: 'manager@test.com',
            role: 'user',
            activeRole: 'manager',
            activeCompanyId: 'comp-1',
        });
        setModules(['reports'], (code: string) => code === 'reports');

        vi.mocked(getAllWorkLogReport).mockResolvedValue({
            items: [],
            total: 0,
            summary: {
                startDate: '2026-02-01',
                endDate: '2026-02-28',
                totals: { logsCount: 0, totalHours: 0, totalNet: 0, totalGross: 0, uniqueDays: 0, activeUsers: 0, totalDays: 0, fixedCount: 0 },
                byType: [],
                byDay: [],
                byUser: [],
            },
        });

        renderWithQuery(<PrintReportPage />);

        await waitFor(() => {
            expect(getAllWorkLogReport).toHaveBeenCalledWith({
                companyId: 'comp-1',
                userId: undefined,
                startDate: '2026-02-01',
                endDate: '2026-02-28',
            });
        });
        expect(getAllWorkLogs).not.toHaveBeenCalled();
        expect(getWorkLogSummary).not.toHaveBeenCalled();
    });
});

describe('ManagerReportsPage (/manager/reports): informes de empresa e individuales (#496 B, R-MOD-15)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setDefaultApiMocks();
    });

    // #496 B: exige modulo reports.
    it('sin modulo reports muestra "Módulo de informes no habilitado" y no consulta informes', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(MANAGER_USER);
        setModules([], () => false);

        renderWithQuery(<Page />);

        expect(screen.getByText('Módulo de informes no habilitado')).toBeInTheDocument();
        expect(getAllWorkLogReport).not.toHaveBeenCalled();
        expect(getWorkLogReport).not.toHaveBeenCalled();
    });

    // #496 B: plataforma admin exenta del modulo.
    it('plataforma admin queda exenta del modulo y ve la pagina sin bloqueo', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(PLATFORM_ADMIN_AS_MANAGER);
        setModules([], () => false);

        renderWithQuery(<Page />);

        expect(screen.queryByText('Módulo de informes no habilitado')).not.toBeInTheDocument();
        expect(screen.getByRole('heading', { level: 1, name: 'Informes y Exportación' })).toBeInTheDocument();
    });

    // #496 B: por defecto el tipo es Empresa; el selector de empleado no aparece.
    it('muestra los botones Empresa e Individual y arranca en Empresa sin selector de empleado', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(MANAGER_USER);
        setModules(['reports']);

        renderWithQuery(<Page />);

        expect(screen.getByRole('heading', { level: 1, name: 'Informes y Exportación' })).toBeInTheDocument();
        expect(screen.getByText('Tipo de Informe')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /^Empresa$/ })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /^Individual$/ })).toBeInTheDocument();
        expect(screen.queryByText('Empleado')).not.toBeInTheDocument();
    });

    // #496 B: en Individual aparece el selector de empleado sin "Mi mismo".
    it('en Individual el selector Empleado lista a los miembros y no incluye "Mí mismo"', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(MANAGER_USER);
        setModules(['reports']);
        vi.mocked(getCompanyMembers).mockResolvedValue([
            { userId: 'u-2', role: 'worker', user: { firstName: 'Luis', lastName: 'Perez' } },
        ] as never);

        renderWithQuery(<Page />);
        fireEvent.click(await screen.findByRole('button', { name: /^Individual$/ }));

        expect(await screen.findByText('Empleado')).toBeInTheDocument();
        const select = employeeSelect();
        expect(await within(select).findByRole('option', { name: /Luis Perez/ })).toBeInTheDocument();
        expect(within(select).queryByRole('option', { name: /Mí mismo/ })).not.toBeInTheDocument();
    });

    // #496 B: CSV en modo Empresa: getAllWorkLogReport con includeLogs y sin userId.
    it('CSV en modo Empresa llama a getAllWorkLogReport con includeLogs y sin userId', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(MANAGER_USER);
        setModules(['reports']);

        renderWithQuery(<Page />);
        fireEvent.click(await screen.findByRole('button', { name: /Descargar CSV/i }));

        await waitFor(() => expect(getAllWorkLogReport).toHaveBeenCalled());
        const params = firstArgOf(getAllWorkLogReport);
        expect(params).toMatchObject({ companyId: 'comp-1', includeLogs: true });
        expect(params.userId).toBeUndefined();
        expect(getAllWorkLogs).not.toHaveBeenCalled();
        expect(getWorkLogSummary).not.toHaveBeenCalled();
    });

    // #496 B (inferido): en Individual el CSV se filtra por el empleado elegido.
    it('CSV en modo Individual filtra por el userId del empleado seleccionado', async () => {
        const Page = await loadManagerReportsPage();
        setAuth(MANAGER_USER);
        setModules(['reports']);
        vi.mocked(getCompanyMembers).mockResolvedValue([
            { userId: 'u-2', role: 'worker', user: { firstName: 'Luis', lastName: 'Perez' } },
        ] as never);

        renderWithQuery(<Page />);
        fireEvent.click(await screen.findByRole('button', { name: /^Individual$/ }));
        const select = employeeSelect();
        await within(select).findByRole('option', { name: /Luis Perez/ });
        fireEvent.change(select, { target: { value: 'u-2' } });
        fireEvent.click(screen.getByRole('button', { name: /Descargar CSV/i }));

        await waitFor(() => expect(getAllWorkLogReport).toHaveBeenCalled());
        expect(firstArgOf(getAllWorkLogReport)).toMatchObject({ companyId: 'comp-1', userId: 'u-2' });
    });
});
