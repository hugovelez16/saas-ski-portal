import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CALENDAR_PAGE_KEYS, CALENDAR_VIEW_KEY_PREFIX } from '@/lib/calendar-preferences';
import CalendarPage from '@/app/(app)/calendar/page';
import { MobileCreateWorkLogDialog } from '@/components/mobile/mobile-create-work-log-dialog';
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
    getCompaniesDetailed: vi.fn().mockResolvedValue([]),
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

const userDialogProps = vi.hoisted(() => ({ current: null as any }));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: (props: any) => {
        userDialogProps.current = props;
        if (!props.open) return null;
        return (
            <div data-testid="mock-user-create-dialog">
                <button
                    type="button"
                    data-testid="trigger-log-update"
                    onClick={() => props.onLogUpdate?.()}
                >
                    Guardar mock
                </button>
            </div>
        );
    },
}));

vi.mock('@/components/work-log/manager-add-log-dialog', () => ({
    ManagerAddWorkLogDialog: () => null,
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

const makeCompany = (
    isManaged: boolean,
    over: Partial<Company> = {},
): Company =>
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
        ...over,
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
        localStorage.clear();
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

describe('CalendarPage en movil: unidades, etiquetas y cambio de empresa (#340)', () => {
    beforeEach(() => {
        localStorage.clear();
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

    it('solo hours: incluye timeGridDay en views movil', async () => {
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    particular: { label: 'Clase particular', unit: 'hours', is_active: true },
                },
            }),
        );

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.views).toContain('timeGridDay');
        });
    });

    it('solo days: oculta timeGridDay y usa la etiqueta de worklogDefinitions cuando falta description', async () => {
        const todayStr = localDateStr(new Date());
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    curso_semanal: { label: 'Curso semanal', unit: 'days', is_active: true },
                },
            }),
        );
        mockedGetWorkLogs.mockResolvedValue([
            makeLog(todayStr, '', {
                type: 'curso_semanal',
                startTime: null,
                endTime: null,
                description: null as any,
            }),
        ]);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.views).toEqual(['dayGridMonth', 'listWeek']);
            expect(calendarProps.current?.events).toHaveLength(1);
        });
        expect(calendarProps.current?.events[0].title).toBe('Curso semanal');
    });

    it('solo fixed: oculta timeGridDay y usa la etiqueta de worklogDefinitions cuando falta description', async () => {
        const todayStr = localDateStr(new Date());
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    guardia_fija: { label: 'Guardia fija', unit: 'fixed', is_active: true },
                },
            }),
        );
        mockedGetWorkLogs.mockResolvedValue([
            makeLog(todayStr, '', {
                type: 'guardia_fija',
                startTime: null,
                endTime: null,
                description: '',
            }),
        ]);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.views).toEqual(['dayGridMonth', 'listWeek']);
            expect(calendarProps.current?.events).toHaveLength(1);
        });
        expect(calendarProps.current?.events[0].title).toBe('Guardia fija');
    });

    it('mezcla (hours activo + days + fixed): incluye timeGridDay', async () => {
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    particular: { label: 'Clase particular', unit: 'hours', is_active: true },
                    curso_semanal: { label: 'Curso semanal', unit: 'days', is_active: true },
                    guardia_fija: { label: 'Guardia fija', unit: 'fixed', is_active: true },
                },
            }),
        );

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.views).toContain('timeGridDay');
        });
    });

    it('hours inactivo + days activo: oculta timeGridDay', async () => {
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    antigua: { label: 'Clase antigua', unit: 'hours', is_active: false },
                    curso_semanal: { label: 'Curso semanal', unit: 'days', is_active: true },
                },
            }),
        );

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.views).toEqual(['dayGridMonth', 'listWeek']);
        });
    });

    it('cambio de empresa con QueryClient compartido separa queryKey, recarga turnos y vuelve a dayGridMonth', async () => {
        const companyAId = crypto.randomUUID();
        const companyBId = crypto.randomUUID();
        const todayStr = localDateStr(new Date());

        const companyA = makeCompany(false, {
            id: companyAId,
            name: 'Escuela A',
            worklogDefinitions: {
                clase_a: { label: 'Clase A', unit: 'hours', is_active: true },
            },
        });
        const companyB = makeCompany(false, {
            id: companyBId,
            name: 'Escuela B',
            worklogDefinitions: {
                curso_b: { label: 'Curso B', unit: 'days', is_active: true },
            },
        });

        const logA = makeLog(todayStr, 'Turno empresa A', { companyId: companyAId, type: 'clase_a' });
        const logB = makeLog(todayStr, 'Turno empresa B', {
            companyId: companyBId,
            type: 'curso_b',
            startTime: null,
            endTime: null,
        });

        mockedGetCompany.mockImplementation(async (id: string) =>
            id === companyAId ? companyA : companyB,
        );
        mockedGetWorkLogs.mockImplementation(async (params?: { companyId?: string }) =>
            params?.companyId === companyBId ? [logB] : [logA],
        );

        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        function SharedWrapper({ children }: { children: React.ReactNode }) {
            return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
        }

        authState.user = { ...authState.user, activeCompanyId: companyAId };
        const { rerender } = render(<CalendarPage />, { wrapper: SharedWrapper });

        expect(await screen.findByRole('button', { name: /Turno empresa A/ })).toBeInTheDocument();
        expect(calendarProps.current?.views).toContain('timeGridDay');

        fireEvent.click(screen.getByTestId('switch-to-day'));
        expect(screen.queryByRole('region', { name: 'Turnos del día' })).toBeNull();

        authState.user = { ...authState.user, activeCompanyId: companyBId };
        rerender(<CalendarPage />);

        expect(await screen.findByRole('button', { name: /Turno empresa B/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Turno empresa A/ })).toBeNull();
        expect(screen.getByRole('region', { name: 'Turnos del día' })).toBeInTheDocument();
        expect(calendarProps.current?.views).toEqual(['dayGridMonth', 'listWeek']);

        expect(mockedGetWorkLogs).toHaveBeenCalledWith({ companyId: companyBId });
        expect(client.getQueryData(['workLogs', companyAId])).toEqual([logA]);
        expect(client.getQueryData(['workLogs', companyBId])).toEqual([logB]);
    });

    it('en escritorio mantiene las 4 vistas y no pasa typeLabel aunque la empresa sea solo days', async () => {
        mockedUseMobileLayout.mockReturnValue(false);
        const todayStr = localDateStr(new Date());
        mockedGetCompany.mockResolvedValue(
            makeCompany(false, {
                worklogDefinitions: {
                    curso_semanal: { label: 'Curso semanal', unit: 'days', is_active: true },
                },
            }),
        );
        mockedGetWorkLogs.mockResolvedValue([
            makeLog(todayStr, '', {
                type: 'curso_semanal',
                startTime: null,
                endTime: null,
                description: null as any,
            }),
        ]);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => {
            expect(calendarProps.current?.events).toHaveLength(1);
        });
        expect(calendarProps.current?.mobile).toBeFalsy();
        expect(calendarProps.current?.views).toEqual([
            'dayGridMonth',
            'timeGridWeek',
            'timeGridDay',
            'listWeek',
        ]);
        expect(calendarProps.current?.events[0].title).toBe('curso_semanal');
        expect(calendarProps.current?.events[0].extendedProps?.typeLabel).toBeUndefined();
    });
});

describe('CalendarPage y alta de turno movil (#360)', () => {
    beforeEach(() => {
        userDialogProps.current = null;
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

    it('tras crear el turno desde MobileCreateWorkLogDialog invalida ["workLogs"] y recarga la vista visible', async () => {
        const todayStr = localDateStr(new Date());
        const createdLog = makeLog(todayStr, 'Turno recien creado');
        mockedGetWorkLogs
            .mockResolvedValueOnce([])
            .mockResolvedValueOnce([createdLog]);

        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        const invalidateSpy = vi.spyOn(client, 'invalidateQueries');

        render(
            <QueryClientProvider client={client}>
                <CalendarPage />
                <MobileCreateWorkLogDialog
                    open={true}
                    onOpenChange={vi.fn()}
                    activeRole="worker"
                    user={authState.user}
                />
            </QueryClientProvider>,
        );

        await waitFor(() => expect(mockedGetWorkLogs).toHaveBeenCalledTimes(1));
        expect(screen.getByText('No hay turnos este día.')).toBeInTheDocument();

        fireEvent.click(screen.getByTestId('trigger-log-update'));

        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['workLogs'] });
        expect(await screen.findByRole('button', { name: /Turno recien creado/ })).toBeInTheDocument();
    });

    it('en escritorio el boton "Añadir registro" sigue abriendo UserCreateWorkLogDialog', async () => {
        mockedUseMobileLayout.mockReturnValue(false);

        render(<CalendarPage />, { wrapper: makeWrapper() });

        const addButton = await screen.findByRole('button', { name: 'Añadir registro' });
        fireEvent.click(addButton);

        await waitFor(() => expect(userDialogProps.current?.open).toBe(true));
    });
});

describe('CalendarPage: vista recordada (#362)', () => {
    beforeEach(() => {
        localStorage.clear();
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

    it('en movil convierte timeGridWeek guardada en listWeek y hace fallback a dayGridMonth ante vista no permitida', async () => {
        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.worker}`, 'timeGridWeek');
        const { unmount } = render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => expect(calendarProps.current?.initialView).toBe('listWeek'));
        expect(calendarProps.current?.persistenceKey).toBe(CALENDAR_PAGE_KEYS.worker);
        expect(screen.queryByRole('region', { name: 'Turnos del día' })).toBeNull();
        unmount();

        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.worker}`, 'vistaInvalida');
        render(<CalendarPage />, { wrapper: makeWrapper() });

        await waitFor(() => expect(calendarProps.current?.initialView).toBe('dayGridMonth'));
    });
});
