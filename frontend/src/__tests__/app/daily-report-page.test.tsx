import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import DailyReportPage from '@/app/(app)/daily-report/page';
import { getDailyReport } from '@/lib/api/v2/daily-report';

const calendarProps = vi.hoisted(() => ({ current: null as any }));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-self', activeCompanyId: 'c1', activeRole: 'worker' },
        loading: false,
    }),
}));

vi.mock('@/lib/api/v2/daily-report', () => ({
    getDailyReport: vi.fn(),
}));

vi.mock('@/components/work-log-calendar', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/components/work-log-calendar')>()),
    WorkLogCalendar: (props: unknown) => {
        calendarProps.current = props;
        return null;
    },
}));

const mockedGetDailyReport = vi.mocked(getDailyReport);

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

const report = {
    companyId: 'c1',
    date: '2026-01-10',
    members: [
        { userId: 'u-self', firstName: 'Ana', lastName: 'Lopez', role: 'worker', isActive: true, sortOrder: 0 },
        { userId: 'u-otro', firstName: 'Luis', lastName: 'Perez', role: 'worker', isActive: false, sortOrder: 1 },
    ],
    workTypes: {},
    logs: [
        {
            id: 'log-ajeno',
            userId: 'u-otro',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            startTime: '09:00',
            endTime: '13:00',
            duration: 4,
            description: 'Clase de snowboard',
            netAmount: 123.45,
            grossAmount: 150,
        },
    ],
};

describe('Parte diario del worker', () => {
    beforeEach(() => {
        calendarProps.current = null;
        mockedGetDailyReport.mockReset();
        mockedGetDailyReport.mockResolvedValue(report as any);
    });

    it('es de solo lectura: sin onEventClick ni onDateClick y en vista de dia', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        expect(calendarProps.current.onEventClick).toBeUndefined();
        expect(calendarProps.current.onDateClick).toBeUndefined();
        expect(calendarProps.current.initialView).toBe('timeGridDay');
    });

    it('muestra el turno ajeno sin importes en extendedProps.log', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        const [event] = calendarProps.current.events;
        expect(event.title).toContain('Clase de snowboard');
        expect(event.title).toContain('Luis');
        expect(event.start).toBe('2026-01-10T09:00:00');
        expect(event.end).toBe('2026-01-10T13:00:00');
        expect(event.extendedProps.log).not.toHaveProperty('netAmount');
        expect(event.extendedProps.log).not.toHaveProperty('grossAmount');
    });

    it('R-TUR-31: pide el parte por empresa y fecha yyyy-MM-dd y lista turnos de miembros inactivos', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        expect(mockedGetDailyReport).toHaveBeenCalledTimes(1);
        const [companyId, date] = mockedGetDailyReport.mock.calls[0] as unknown[];
        expect(companyId).toBe('c1');
        expect(date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        const [event] = calendarProps.current.events;
        expect(event.extendedProps.log.userId).toBe('u-otro');
        expect(event.title).toContain('Luis');
    });

    it('avisa si el modulo no esta activo (403)', async () => {
        mockedGetDailyReport.mockRejectedValue({ response: { status: 403 } });
        render(<DailyReportPage />, { wrapper });

        expect(
            await screen.findByText('El módulo Parte diario no está activo para tu empresa'),
        ).toBeInTheDocument();
    });
});
