// Issue #339, R-TUR-25: la pagina pide al servidor el resumen del mes en lugar de sumar filas en cliente.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { endOfMonth, format, startOfMonth } from 'date-fns';
import DashboardPage from '@/app/(app)/dashboard/page';
import { OverviewV3 } from '@/components/dashboard/overview-v2';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { WorkLogDetailSheet } from '@/components/work-log/work-log-detail-sheet';
import { getCompany } from '@/lib/api/companies';
import { getWorkLogs, getWorkLogSummary } from '@/lib/api/v2/work-log-queries';
import { deleteWorkLog } from '@/lib/api/v2/work-logs';
import type { Company, WorkLog, WorkLogSummary } from '@/lib/types';

// Issue #339: la pagina del dashboard pide el resumen del mes al servidor (getWorkLogSummary)
// con la empresa activa y el rango del mes de selectedDate, lo pasa a OverviewV3 como `summary`
// y las mutaciones invalidan la clave ["workLogSummary"].

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-1', role: 'user', isPlatformAdmin: false, activeCompanyId: 'c-1', activeRole: 'worker' },
        loading: false,
    }),
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: () => true,
}));

vi.mock('@/lib/api', () => ({ default: {} }));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(),
    getWorkLogSummary: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    deleteWorkLog: vi.fn(),
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: vi.fn(() => null),
}));

vi.mock('@/components/work-log/details-dialog', () => ({
    WorkLogDetailsDialog: () => null,
}));

vi.mock('@/components/work-log/work-log-detail-sheet', () => ({
    WorkLogDetailSheet: vi.fn(() => null),
}));

vi.mock('@/components/dashboard/overview-v2', () => ({
    OverviewV3: vi.fn(() => null),
}));

vi.mock('@/components/dashboard/analytics-v2', () => ({
    AnalyticsV2: () => null,
}));

const mockedGetCompany = vi.mocked(getCompany);
const mockedGetWorkLogs = vi.mocked(getWorkLogs);
const mockedGetWorkLogSummary = vi.mocked(getWorkLogSummary);
const mockedDeleteWorkLog = vi.mocked(deleteWorkLog);
const mockedOverview = vi.mocked(OverviewV3);
const mockedDialog = vi.mocked(UserCreateWorkLogDialog);
const mockedDetailSheet = vi.mocked(WorkLogDetailSheet);

const company = {
    id: 'c-1',
    name: 'Escuela Norte',
    taxConfig: {},
    worklogDefinitions: { clase: { label: 'Clase particular', unit: 'hours', options: [], is_active: true } },
    createdAt: '',
    updatedAt: '',
} as unknown as Company;

const summary: WorkLogSummary = {
    startDate: '2026-12-01',
    endDate: '2026-12-31',
    totals: {
        logsCount: 4,
        totalHours: 7,
        totalDays: 3,
        fixedCount: 0,
        totalNet: 110,
        totalGross: 130,
        uniqueDays: 3,
        activeUsers: 1,
    },
    byType: [],
    byDay: [],
    byUser: [],
};

const makeLog = (over: Partial<WorkLog> = {}): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: 'u-1',
        companyId: 'c-1',
        type: 'clase',
        startDate: '2026-12-02',
        endDate: '2026-12-02',
        startTime: '09:00',
        endTime: '10:00',
        netAmount: 10,
        grossAmount: 10,
        extraData: { datos: {}, opciones: {} },
        description: null,
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

/** Rango esperado del mes actual en formato yyyy-MM-dd, igual que lo calcula la pagina. */
const currentMonthRange = () => {
    const now = new Date();
    return {
        startDate: format(startOfMonth(now), 'yyyy-MM-dd'),
        endDate: format(endOfMonth(now), 'yyyy-MM-dd'),
    };
};

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries');
    render(
        <QueryClientProvider client={queryClient}>
            <DashboardPage />
        </QueryClientProvider>,
    );
    return { queryClient, invalidateSpy };
}

/** Ultimas props con las que se monto OverviewV3. */
const lastOverviewProps = () => {
    const calls = mockedOverview.mock.calls;
    return calls.length > 0 ? (calls[calls.length - 1][0] as { summary?: WorkLogSummary }) : undefined;
};

describe('Dashboard: resumen del servidor del mes (#339)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockedGetCompany.mockResolvedValue(company);
        mockedGetWorkLogs.mockResolvedValue([]);
        mockedGetWorkLogSummary.mockResolvedValue(summary);
        mockedDeleteWorkLog.mockResolvedValue(undefined as never);
    });

    // Issue #339: la pagina pide el resumen con la empresa activa y el rango del mes de selectedDate.
    it('llama a getWorkLogSummary con la empresa activa y el primer y ultimo dia del mes', async () => {
        renderPage();

        const range = currentMonthRange();
        await waitFor(() =>
            expect(mockedGetWorkLogSummary).toHaveBeenCalledWith(
                expect.objectContaining({
                    companyId: 'c-1',
                    startDate: range.startDate,
                    endDate: range.endDate,
                }),
            ),
        );
    });

    // Issue #339: el resultado de getWorkLogSummary se pasa a OverviewV3 como prop summary.
    it('pasa el resumen devuelto por el servidor a OverviewV3 como summary', async () => {
        renderPage();

        await waitFor(() => expect(lastOverviewProps()?.summary).toEqual(summary));
    });

    // Issue #339: la consulta del resumen usa la clave ["workLogSummary", companyId, startDate, endDate].
    it('registra la consulta del resumen con la clave ["workLogSummary", companyId, startDate, endDate]', async () => {
        const { queryClient } = renderPage();
        const range = currentMonthRange();

        await waitFor(() =>
            expect(queryClient.getQueryData(['workLogSummary', 'c-1', range.startDate, range.endDate])).toEqual(summary),
        );
    });

    // Issue #339: el alta de turno invalida ["workLogSummary"] ademas de ["workLogs"].
    it('el alta de turno invalida la clave ["workLogSummary"]', async () => {
        const { invalidateSpy } = renderPage();

        await waitFor(() => expect(mockedDialog).toHaveBeenCalled());
        const withHandler = mockedDialog.mock.calls.find(([props]) => typeof props.onLogUpdate === 'function');
        expect(withHandler).toBeDefined();
        withHandler![0].onLogUpdate?.();

        expect(invalidateSpy).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ['workLogSummary'] }));
    });

    // Issue #339: el borrado de un turno invalida ["workLogSummary"].
    // #644: la confirmacion de borrado usa el dialogo propio (useConfirm), no window.confirm.
    it('borrar un turno invalida la clave ["workLogSummary"]', async () => {
        const { invalidateSpy } = renderPage();

        await waitFor(() => expect(mockedDetailSheet).toHaveBeenCalled());
        const withDelete = mockedDetailSheet.mock.calls.find(([props]) => typeof props.onDelete === 'function');
        expect(withDelete).toBeDefined();
        const log = makeLog();
        let pendingDelete: Promise<void> | undefined;
        act(() => {
            // La prop se declara como void, pero el manejador del panel es asincrono.
            pendingDelete = withDelete![0].onDelete?.(log) as unknown as Promise<void>;
        });

        const confirmDialog = await screen.findByRole('dialog', { name: 'Eliminar turno' });
        fireEvent.click(within(confirmDialog).getByRole('button', { name: 'Eliminar' }));
        await pendingDelete;

        expect(mockedDeleteWorkLog).toHaveBeenCalledWith(log.id);
        await waitFor(() =>
            expect(invalidateSpy).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ['workLogSummary'] })),
        );
    });

    // Issue #339: la edicion de un turno invalida ["workLogSummary"].
    it('editar un turno invalida la clave ["workLogSummary"]', async () => {
        const { invalidateSpy } = renderPage();

        await waitFor(() => expect(mockedDialog).toHaveBeenCalled());
        // El dialogo de edicion es el que recibe logToEdit; se usa su onLogUpdate.
        const editCall = mockedDialog.mock.calls.find(([props]) => 'logToEdit' in props && typeof props.onLogUpdate === 'function');
        expect(editCall).toBeDefined();
        editCall![0].onLogUpdate?.();

        expect(invalidateSpy).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ['workLogSummary'] }));
    });
});
