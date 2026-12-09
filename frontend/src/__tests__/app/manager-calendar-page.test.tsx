import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ManagerCalendarPage from '@/app/(app)/manager/calendar/page';

const calendarProps = vi.hoisted(() => ({ current: null as any }));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    usePathname: () => '/manager/calendar',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-manager', activeCompanyId: 'c1', activeRole: 'manager' },
        loading: false,
    }),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock('@/lib/api/companies', () => ({
    getMyCompanies: vi.fn().mockResolvedValue([{ id: 'c1', name: 'Escuela' }]),
    getCompaniesDetailed: vi.fn().mockResolvedValue([
        {
            id: 'c1',
            name: 'Escuela',
            worklogDefinitions: [],
            members: [
                { userId: 'u-ana', role: 'worker', isActive: true, user: { id: 'u-ana', firstName: 'Ana', lastName: 'Lopez' } },
                { userId: 'u-luis', role: 'worker', isActive: true, user: { id: 'u-luis', firstName: 'Luis', lastName: 'Perez' } },
            ],
        },
    ]),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getAllWorkLogs: vi.fn().mockResolvedValue([
        {
            id: 'log-ana',
            userId: 'u-ana',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            startTime: '09:00',
            endTime: '11:00',
            description: 'Clase de esqui',
            netAmount: 123.45,
        },
        {
            id: 'log-luis',
            userId: 'u-luis',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            startTime: '12:00',
            endTime: '14:00',
            description: 'Clase de snowboard',
        },
    ]),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    deleteWorkLog: vi.fn(),
}));

vi.mock('@/components/work-log-calendar', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/components/work-log-calendar')>()),
    WorkLogCalendar: (props: unknown) => {
        calendarProps.current = props;
        return null;
    },
}));

vi.mock('@/components/work-log/details-dialog', () => ({
    WorkLogDetailsDialog: () => null,
}));

vi.mock('@/components/work-log/manager-add-log-dialog', () => ({
    ManagerAddWorkLogDialog: () => null,
}));

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

async function renderWithEvents() {
    render(<ManagerCalendarPage />, { wrapper });
    await waitFor(() => expect(calendarProps.current?.onRangeChange).toBeDefined());
    calendarProps.current.onRangeChange({
        start: new Date(2026, 0, 10),
        end: new Date(2026, 0, 11),
    });
    await waitFor(() => expect(calendarProps.current?.events).toHaveLength(2));
    return calendarProps.current.events as any[];
}

describe('Calendario del manager', () => {
    beforeEach(() => {
        calendarProps.current = null;
    });

    it('R-ACC-78: abre en la vista de dia', async () => {
        await renderWithEvents();

        expect(calendarProps.current.initialView).toBe('timeGridDay');
    });

    it('R-ACC-78: asigna un color distinto a cada monitor y pone su nombre en el titulo', async () => {
        const events = await renderWithEvents();

        const ana = events.find((e) => e.id === 'log-ana');
        const luis = events.find((e) => e.id === 'log-luis');
        expect(ana.title).toContain('Ana');
        expect(luis.title).toContain('Luis');
        expect(ana.classNames).toHaveLength(1);
        expect(luis.classNames).toHaveLength(1);
        expect(ana.classNames[0]).not.toBe(luis.classNames[0]);
    });

    it('R-ACC-62 y R-TUR-32: el manager conserva los importes en extendedProps.log', async () => {
        const events = await renderWithEvents();

        const ana = events.find((e) => e.id === 'log-ana');
        expect(ana.extendedProps.log.netAmount).toBe(123.45);
    });
});
