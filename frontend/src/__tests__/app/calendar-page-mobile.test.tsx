import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CalendarPage from '@/app/(app)/calendar/page';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { getCompany } from '@/lib/api/companies';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';
import type { Company, WorkLog } from '@/lib/types';

const ids = vi.hoisted(() => ({
    user: crypto.randomUUID(),
    company: crypto.randomUUID(),
}));

const authState = vi.hoisted(() => ({
    user: null as any,
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: authState.user, loading: false }),
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    usePathname: () => '/calendar',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    deleteWorkLog: vi.fn(),
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: () => null,
}));

const calendarProps = vi.hoisted(() => ({ current: null as any }));

vi.mock('@/components/work-log-calendar', async (importOriginal) => {
    const actual = await importOriginal<typeof import('@/components/work-log-calendar')>();
    return {
        ...actual,
        WorkLogCalendar: (props: any) => {
            calendarProps.current = props;
            return (
                <div data-testid="mock-calendar" data-mobile={String(Boolean(props.mobile))} data-selected-date={props.selectedDate ?? ''}>
                    {props.onDaySelect && (
                        <>
                            <button
                                type="button"
                                data-testid="select-other-day"
                                onClick={() => {
                                    const now = new Date();
                                    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() === 15 ? 16 : 15);
                                    props.onDaySelect(d);
                                }}
                            >
                                Otro dia
                            </button>
                            <button
                                type="button"
                                data-testid="select-empty-day"
                                onClick={() => {
                                    const now = new Date();
                                    const emptyD = now.getDate() === 20 ? 21 : 20;
                                    props.onDaySelect(new Date(now.getFullYear(), now.getMonth(), emptyD));
                                }}
                            >
                                Dia vacio
                            </button>
                        </>
                    )}
                    {props.onViewChange && (
                        <button
                            type="button"
                            data-testid="switch-to-day"
                            onClick={() => props.onViewChange('timeGridDay')}
                        >
                            Vista dia
                        </button>
                    )}
                    {props.onEventClick && (
                        <button
                            type="button"
                            data-testid="click-first-event"
                            onClick={() => props.onEventClick(props.events?.[0]?.extendedProps?.log)}
                        >
                            Primer evento
                        </button>
                    )}
                </div>
            );
        },
    };
});

const mockedUseMobileLayout = vi.mocked(useMobileLayout);
const mockedGetCompany = vi.mocked(getCompany);
const mockedGetWorkLogs = vi.mocked(getWorkLogs);

const pad = (n: number) => String(n).padStart(2, '0');
const localDateStr = (date: Date) =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

const makeWrapper = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Wrapper({ children }: { children: React.ReactNode }) {
        return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    }
    return Wrapper;
};

const makeCompany = (isManaged: boolean): Company =>
    ({
        id: ids.company,
        name: 'Escuela Nieve',
        isManaged,
        taxConfig: { social_security: 0, irpf_base: 0 },
        worklogDefinitions: {
            particular: { label: 'Clase particular', unit: 'hours' },
        },
        createdAt: '',
        updatedAt: '',
    }) as unknown as Company;

const makeLog = (dateStr: string, description: string, over: Partial<WorkLog> = {}): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: ids.user,
        companyId: ids.company,
        type: 'particular',
        startDate: dateStr,
        endDate: dateStr,
        startTime: '09:00',
        endTime: '11:00',
        durationHours: 2,
        netAmount: 80,
        grossAmount: 80,
        extraData: { datos: {}, opciones: {} },
        description,
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

describe('CalendarPage en movil (#303)', () => {
    beforeEach(() => {
        calendarProps.current = null;
        mockedUseMobileLayout.mockReturnValue(true);
        authState.user = {
            id: ids.user,
            email: 'worker@example.com',
            role: 'user',
            isPlatformAdmin: false,
            activeCompanyId: ids.company,
            activeRole: 'worker',
        };
        mockedGetCompany.mockResolvedValue(makeCompany(false));
        mockedGetWorkLogs.mockResolvedValue([]);
    });

    afterEach(() => {
        cleanup();
        vi.clearAllMocks();
    });

    it('oculta el boton textual Añadir registro en movil aunque tenga permiso y lo mantiene en escritorio', async () => {
        const { unmount } = render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => expect(mockedGetCompany).toHaveBeenCalledWith(ids.company));
        expect(screen.queryByRole('button', { name: 'Añadir registro' })).toBeNull();
        unmount();

        mockedUseMobileLayout.mockReturnValue(false);
        render(<CalendarPage />, { wrapper: makeWrapper() });

        expect(await screen.findByRole('button', { name: 'Añadir registro' })).toBeInTheDocument();
    });

    it('muestra turnos del dia en el panel inferior y actualiza al seleccionar otro dia o un dia vacio', async () => {
        const now = new Date();
        const todayStr = localDateStr(now);
        const otherDay = new Date(now.getFullYear(), now.getMonth(), now.getDate() === 15 ? 16 : 15);
        const emptyDay = new Date(now.getFullYear(), now.getMonth(), now.getDate() === 20 || otherDay.getDate() === 20 ? 21 : 20);
        const otherStr = localDateStr(otherDay);
        const emptyStr = localDateStr(emptyDay);

        mockedGetWorkLogs.mockResolvedValue([
            makeLog(todayStr, 'Turno de hoy'),
            makeLog(otherStr, 'Turno del otro dia'),
        ]);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        expect(await screen.findByRole('button', { name: /Turno de hoy/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Turno del otro dia/ })).toBeNull();
        expect(calendarProps.current?.mobile).toBe(true);
        expect(calendarProps.current?.selectedDate).toBe(todayStr);

        fireEvent.click(screen.getByTestId('select-other-day'));

        expect(await screen.findByRole('button', { name: /Turno del otro dia/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Turno de hoy/ })).toBeNull();
        expect(calendarProps.current?.selectedDate).toBe(otherStr);

        fireEvent.click(screen.getByTestId('select-empty-day'));

        expect(await screen.findByText('No hay turnos este día.')).toBeInTheDocument();
        expect(calendarProps.current?.selectedDate).toBe(emptyStr);
    });

    it('al pulsar una WorkLogCard del panel inferior abre WorkLogDetailSheet (sin importes en gestionada)', async () => {
        const todayStr = localDateStr(new Date());
        mockedGetCompany.mockResolvedValue(makeCompany(true));
        mockedGetWorkLogs.mockResolvedValue([makeLog(todayStr, 'Clase gestionada', { netAmount: 95, grossAmount: 95 })]);

        const { container } = render(<CalendarPage />, { wrapper: makeWrapper() });

        const card = await screen.findByRole('button', { name: /Clase gestionada/ });
        fireEvent.click(card);

        expect(await screen.findByText('Detalle del turno')).toBeInTheDocument();
        expect(container.innerHTML).not.toContain('indigo');
        expect(screen.queryByText(/€/)).toBeNull();
    });

    it('al cambiar a vista diaria oculta el panel Turnos del dia y al pulsar un evento abre WorkLogDetailSheet', async () => {
        const todayStr = localDateStr(new Date());
        mockedGetWorkLogs.mockResolvedValue([makeLog(todayStr, 'Turno desde vista dia')]);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await screen.findByRole('button', { name: /Turno desde vista dia/ });
        expect(screen.getByRole('region', { name: 'Turnos del día' })).toBeInTheDocument();

        fireEvent.click(screen.getByTestId('switch-to-day'));
        expect(screen.queryByRole('region', { name: 'Turnos del día' })).toBeNull();

        fireEvent.click(screen.getByTestId('click-first-event'));
        expect(await screen.findByText('Detalle del turno')).toBeInTheDocument();
    });
});
