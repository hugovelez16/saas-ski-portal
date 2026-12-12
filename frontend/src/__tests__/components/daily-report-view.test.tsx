import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DailyReportView } from '@/components/admin/daily-report-view';
import { getDailyReport } from '@/lib/api/v2/daily-report';

// Issue #430: parte diario de solo lectura por empresa, usado en el detalle de empresa del PA.
// R-TUR-31: parte por empresa y fecha yyyy-MM-dd. R-ACC-24: 403 cuando el modulo no esta suscrito.

const calendarProps = vi.hoisted(() => ({ current: null as any }));

vi.mock('@/components/work-log-calendar', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/components/work-log-calendar')>()),
    WorkLogCalendar: (props: unknown) => {
        calendarProps.current = props;
        return <div data-testid="cal" />;
    },
}));

vi.mock('@/lib/api/v2/daily-report', () => ({
    getDailyReport: vi.fn(),
}));

const mockedGetDailyReport = vi.mocked(getDailyReport);

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

const member = { userId: 'u-ana', firstName: 'Ana', lastName: 'Lopez', role: 'worker', isActive: true, sortOrder: 0 };

const reportDay1 = {
    companyId: 'c1',
    date: '2026-01-10',
    members: [member],
    workTypes: {},
    logs: [
        {
            id: 'log-dia1',
            userId: 'u-ana',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            startTime: '09:00',
            endTime: '13:00',
            duration: 4,
            description: 'Clase de snowboard',
            netAmount: 10,
            grossAmount: 12,
        },
    ],
};

const reportDay2 = {
    companyId: 'c1',
    date: '2026-01-15',
    members: [member],
    workTypes: {},
    logs: [
        {
            id: 'log-dia2',
            userId: 'u-ana',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-15',
            endDate: '2026-01-15',
            startTime: '10:00',
            endTime: '12:00',
            duration: 2,
            description: 'Clase de esqui',
            netAmount: 5,
            grossAmount: 6,
        },
    ],
};

describe('DailyReportView', () => {
    beforeEach(() => {
        calendarProps.current = null;
        mockedGetDailyReport.mockReset();
        mockedGetDailyReport.mockImplementation(async (_companyId: string, date: string) =>
            (date === '2026-01-15' ? reportDay2 : reportDay1) as any,
        );
    });

    it('R-TUR-31: el calendario se renderiza dentro de un contenedor con altura explicita', async () => {
        render(<DailyReportView companyId="c1" />, { wrapper });

        const cal = await screen.findByTestId('cal');
        const className = cal.parentElement?.className ?? '';
        expect(className).toContain('min-h-[28rem]');
        expect(className).toMatch(/(^|\s)h-\[/);
    });

    it('R-TUR-31: al cambiar de dia pide el parte de la nueva fecha y actualiza los eventos', async () => {
        render(<DailyReportView companyId="c1" />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        act(() => {
            calendarProps.current.onRangeChange({ start: new Date(2026, 0, 15), end: new Date(2026, 0, 15) });
        });

        await waitFor(() => expect(mockedGetDailyReport).toHaveBeenCalledWith('c1', '2026-01-15'));
        await waitFor(() => expect(calendarProps.current.events[0]?.title).toContain('Clase de esqui'));
        expect(calendarProps.current.events).toHaveLength(1);
        expect(calendarProps.current.events[0].start).toBe('2026-01-15T10:00:00');
        expect(calendarProps.current.events[0].end).toBe('2026-01-15T12:00:00');
    });

    it('R-TUR-31: mientras carga el dia nuevo conserva los turnos del dia anterior (sin parpadeo)', async () => {
        mockedGetDailyReport.mockImplementation(async (_companyId: string, date: string) => {
            if (date === '2026-01-15') return new Promise(() => {}) as any;
            return reportDay1 as any;
        });
        render(<DailyReportView companyId="c1" />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        act(() => {
            calendarProps.current.onRangeChange({ start: new Date(2026, 0, 15), end: new Date(2026, 0, 15) });
        });

        await waitFor(() => expect(mockedGetDailyReport).toHaveBeenCalledWith('c1', '2026-01-15'));
        expect(calendarProps.current.events).toHaveLength(1);
        expect(calendarProps.current.events[0].title).toContain('Clase de snowboard');
    });

    it('R-ACC-24: error 500 al cargar el parte muestra un aviso role="alert" con el mensaje de carga fallida', async () => {
        mockedGetDailyReport.mockRejectedValue({ response: { status: 500 } });
        render(<DailyReportView companyId="c1" />, { wrapper });

        const alert = await screen.findByRole('alert');
        expect(alert).toHaveTextContent('No se pudo cargar el parte diario');
    });

    it('R-ACC-24: error 403 (modulo no suscrito) muestra el aviso de modulo inactivo para esta empresa', async () => {
        mockedGetDailyReport.mockRejectedValue({ response: { status: 403 } });
        render(<DailyReportView companyId="c1" />, { wrapper });

        const alert = await screen.findByRole('alert');
        expect(alert).toHaveTextContent('El módulo Parte diario no está activo para esta empresa');
    });
});
