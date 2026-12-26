import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, cleanup, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { mkConfig, generateCsv } from 'export-to-csv';
import { ExportLogsDialog } from '@/components/work-log/export-dialog';
import { ReportGenerationDialog } from '@/components/work-log/report-generation-dialog';
import { CompanyDashboard } from '@/components/manager/company-dashboard';
import BillingPage from '@/app/(app)/manager/billing/BillingPageClient';
import { getAllWorkLogs, getBillingSummary } from '@/lib/api/v2/work-log-queries';
import { getCompany, getCompaniesDetailed } from '@/lib/api/companies';
import { getCompanyDashboardSummary } from '@/lib/api/v2/dashboard';

// Los CSV usan ";" y coma decimal, y neutralizan las formulas en las celdas de texto.
const captured = vi.hoisted(() => ({
    rows: [] as Record<string, unknown>[],
    distribution: [] as { typeKey: string; name: string }[],
    company: crypto.randomUUID(),
}));

vi.mock('export-to-csv', () => ({
    mkConfig: vi.fn((config) => config),
    generateCsv: vi.fn(() => (rows: Record<string, unknown>[]) => {
        captured.rows = rows;
        return 'csv';
    }),
    download: vi.fn(() => vi.fn()),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: captured.company, activeRole: 'manager' }, loading: false }),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getAllWorkLogs: vi.fn(),
    getBillingSummary: vi.fn(),
}));
vi.mock('@/lib/api/companies', () => ({ getCompany: vi.fn(), getCompaniesDetailed: vi.fn() }));
vi.mock('@/lib/api/v2/dashboard', () => ({ getCompanyDashboardSummary: vi.fn() }));

vi.mock('@/components/manager/dashboard/dashboard-header-actions', () => ({
    DashboardHeaderActions: ({ onExportCsv }: { onExportCsv: () => void }) => (
        <button onClick={onExportCsv}>exportar</button>
    ),
}));
vi.mock('@/components/manager/dashboard/dashboard-today-card', () => ({ DashboardTodayCard: () => null }));
vi.mock('@/components/manager/dashboard/dashboard-kpis', () => ({ DashboardKpis: () => null }));
vi.mock('@/components/manager/dashboard/dashboard-team-table', () => ({ DashboardTeamTable: () => null }));
vi.mock('@/components/manager/dashboard/dashboard-charts', () => ({
    DashboardCharts: ({ typeDistribution }: { typeDistribution: { typeKey: string; name: string }[] }) => {
        captured.distribution = typeDistribution;
        return null;
    },
}));
vi.mock('@/components/manager/date-range-filter', () => ({ DateRangeFilter: () => null }));
vi.mock('@/components/manager/billing-table', () => ({ BillingTable: () => null }));
vi.mock('@/components/manager/usage-panel', () => ({ UsagePanel: () => null }));

const company = {
    id: captured.company,
    name: '=Escuela',
    worklogDefinitions: {
        particular: { label: '@Particular', unit: 'hours' },
        clases_surf: { unit: 'hours' },
    },
};

const log = {
    id: 'l-1',
    userId: 'u-1',
    companyId: captured.company,
    type: 'particular',
    date: '2026-12-01',
    startDate: '2026-12-01',
    description: '=HYPERLINK("x")',
    duration: 1.5,
    durationHours: 1.5,
    amount: 40.5,
    grossAmount: 50.25,
    netAmount: 40.5,
    calculationSnapshot: { rate_applied: 27 },
    extraData: { client: '+cliente' },
};

function renderWithQuery(ui: React.ReactElement) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const lastConfig = () => vi.mocked(mkConfig).mock.calls.at(-1)?.[0];

beforeEach(() => {
    vi.clearAllMocks();
    captured.rows = [];
    captured.distribution = [];
    vi.mocked(getCompany).mockResolvedValue(company as never);
    vi.mocked(getCompaniesDetailed).mockResolvedValue([
        { ...company, members: [{ userId: 'u-1', user: { id: 'u-1', firstName: '-Ana', lastName: 'Ruiz' } }] },
    ] as never);
    vi.mocked(getAllWorkLogs).mockResolvedValue([{ ...log }] as never);
});

afterEach(cleanup);

describe('Exportaciones CSV', () => {
    it('listado de turnos: sanea textos y usa coma decimal', () => {
        renderWithQuery(<ExportLogsDialog workLogs={[log] as never} companies={[company] as never} />);
        fireEvent.click(screen.getByRole('button', { name: /Exportar CSV/ }));
        fireEvent.click(screen.getByRole('button', { name: /Descargar CSV/ }));

        expect(lastConfig()).toMatchObject({ fieldSeparator: ';' });
        expect(captured.rows[0]).toMatchObject({
            Tipo: "'@Particular",
            'Descripción': `'=HYPERLINK("x")`,
            'Duración (horas)': '1,50',
            Importe: '40,50',
            'Tarifa por hora': '27,00',
        });
    });

    it('informe por mes: separador ";", coma decimal y textos saneados', async () => {
        renderWithQuery(<ReportGenerationDialog companies={[company] as never} open onOpenChange={vi.fn()} />);
        fireEvent.click(screen.getByRole('button', { name: /Generar Informe/ }));

        await waitFor(() => expect(generateCsv).toHaveBeenCalled());
        expect(lastConfig()).toMatchObject({ fieldSeparator: ';' });
        expect(captured.rows[0]).toMatchObject({
            Tipo: "'@Particular",
            'Descripción': `'=HYPERLINK("x")`,
            Horas: '1,50',
            Tarifa: '27,00',
            Total: '40,50',
            Cliente: "'+cliente",
            Empresa: "'=Escuela",
        });
    });

    it('panel de empresa: separador ";", coma decimal y textos saneados', async () => {
        vi.mocked(getCompanyDashboardSummary).mockResolvedValue({
            periodMetrics: { totalLogs: 1 },
            typeBreakdown: [],
            dailyBreakdown: [],
            workersSummary: [],
        } as never);
        renderWithQuery(<CompanyDashboard companyId={captured.company} companyName="Escuela" />);
        await waitFor(() => expect(getCompaniesDetailed).toHaveBeenCalled());
        fireEvent.click(await screen.findByRole('button', { name: 'exportar' }));

        await waitFor(() => expect(generateCsv).toHaveBeenCalled());
        expect(lastConfig()).toMatchObject({ fieldSeparator: ';', decimalSeparator: ',' });
        expect(captured.rows[0]).toMatchObject({
            Monitor: "'-Ana Ruiz",
            Tipo: "'@Particular",
            Horas: '1,50',
            Importe_Bruto: '50,25',
            Importe_Neto: '40,50',
            'Descripción': `'=HYPERLINK("x")`,
        });
    });

    it('facturacion: sanea nombre, correo y cabeceras', async () => {
        vi.mocked(getBillingSummary).mockResolvedValue([
            {
                userId: 'u-1', firstName: '=Ana', lastName: 'Ruiz', email: '+ana@test.com', type: 'particular',
                totalHours: 1.5, logsCount: 1, uniqueDays: 1, totalNet: 40.5, totalGross: 50.25,
            },
        ] as never);
        renderWithQuery(<BillingPage />);
        fireEvent.click(await screen.findByRole('button', { name: /Exportar CSV/ }));

        expect(captured.rows[0]).toMatchObject({
            Nombre: "'=Ana Ruiz",
            Correo: "'+ana@test.com",
            "'@Particular (h)": '1,50',
            'Total Bruto (€)': '50,25',
        });
    });
});

describe('Panel de empresa: nombre de los tipos', () => {
    it('usa la definicion, si no item.label del backend y si no la clave humanizada', async () => {
        const item = { unit: 'hours', hours: 1, net: 1, gross: 1, count: 1 };
        vi.mocked(getCompanyDashboardSummary).mockResolvedValue({
            periodMetrics: { totalLogs: 1 },
            typeBreakdown: [
                { ...item, type: 'particular', label: 'Otra' },
                { ...item, type: 'antiguo', label: 'Tipo del servidor' },
                // El backend, sin definicion, devuelve la clave capitalizada: no sirve de etiqueta
                { ...item, type: 'clases_nieve', label: 'Clases_nieve' },
            ],
            dailyBreakdown: [],
            workersSummary: [],
        } as never);
        renderWithQuery(<CompanyDashboard companyId={captured.company} companyName="Escuela" />);

        await waitFor(() =>
            expect(captured.distribution.map((d) => d.name)).toEqual(['@Particular', 'Tipo del servidor', 'Clases nieve']),
        );
    });
});
