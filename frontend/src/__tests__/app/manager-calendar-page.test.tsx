import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CALENDAR_PAGE_KEYS, CALENDAR_VIEW_KEY_PREFIX } from '@/lib/calendar-preferences';
import ManagerCalendarPage from '@/app/(app)/manager/calendar/page';

const calendarProps = vi.hoisted(() => ({ current: null as any }));
const detailsDialogProps = vi.hoisted(() => ({ current: null as any }));
const addDialogProps = vi.hoisted(() => ({ current: null as any }));
const authUser = vi.hoisted(() => ({
    current: { id: 'u-manager', activeCompanyId: 'c1', activeRole: 'manager', isReadOnlyView: false } as any,
}));
const todayStr = vi.hoisted(() => {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
});

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    usePathname: () => '/manager/calendar',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: authUser.current,
        loading: false,
    }),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn().mockResolvedValue({ id: 'c1', name: 'Escuela', isManaged: true, role: 'manager' }),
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
            startDate: todayStr,
            endDate: todayStr,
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
            startDate: todayStr,
            endDate: todayStr,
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
    WorkLogDetailsDialog: (props: unknown) => {
        detailsDialogProps.current = props;
        return null;
    },
}));

vi.mock('@/components/work-log/manager-add-log-dialog', () => ({
    ManagerAddWorkLogDialog: (props: unknown) => {
        addDialogProps.current = props;
        return null;
    },
}));

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

describe('Calendario del manager', () => {
    beforeEach(() => {
        localStorage.clear();
        calendarProps.current = null;
        detailsDialogProps.current = null;
        addDialogProps.current = null;
        authUser.current = { id: 'u-manager', activeCompanyId: 'c1', activeRole: 'manager', isReadOnlyView: false };
    });

    // #518 / R-ACC-66: el boton Añadir Registro solo aparece fuera del modo solo lectura
    it('#518 R-ACC-66: el manager sin solo lectura ve el boton Añadir Registro', async () => {
        render(<ManagerCalendarPage />, { wrapper });

        expect(await screen.findByRole('button', { name: 'Añadir Registro' })).not.toBeNull();
    });

    it('#518 R-ACC-66: en suplantacion (solo lectura) no aparece el boton Añadir Registro', async () => {
        authUser.current = { ...authUser.current, isImpersonated: true, isReadOnlyView: true };
        render(<ManagerCalendarPage />, { wrapper });

        await screen.findByRole('button', { name: 'Semana' });
        expect(screen.queryByRole('button', { name: 'Añadir Registro' })).toBeNull();
    });

    it('R-ACC-78: abre por defecto en el parte diario por monitor con colores distintos e importes visibles', async () => {
        const { container } = render(<ManagerCalendarPage />, { wrapper });

        await waitFor(() => expect(container.querySelector('[data-log-id="log-ana"]')).not.toBeNull());
        expect(calendarProps.current).toBeNull();

        const barAna = container.querySelector('[data-log-id="log-ana"]') as HTMLElement;
        const barLuis = container.querySelector('[data-log-id="log-luis"]') as HTMLElement;
        expect(barAna.textContent).toContain('Clase de esqui');
        expect(barAna.textContent).toContain('123,45');
        expect(barLuis.textContent).toContain('Clase de snowboard');
        expect(barAna.dataset.color).not.toBe(barLuis.dataset.color);
    });

    it('#643: solo la vista de dia marca la raiz con data-fill-viewport', async () => {
        const { container } = render(<ManagerCalendarPage />, { wrapper });

        const weekBtn = await screen.findByRole('button', { name: 'Semana' });
        expect(container.querySelector('[data-fill-viewport]')).not.toBeNull();

        fireEvent.click(weekBtn);
        expect(container.querySelector('[data-fill-viewport]')).toBeNull();
    });

    it('cambia a FullCalendar en Semana sin timeGridDay y mantiene eventos con colores e importes', async () => {
        render(<ManagerCalendarPage />, { wrapper });

        const weekBtn = await screen.findByRole('button', { name: 'Semana' });
        fireEvent.click(weekBtn);

        await waitFor(() => expect(calendarProps.current?.initialView).toBe('timeGridWeek'));
        expect(calendarProps.current.views).toEqual(['timeGridWeek', 'dayGridMonth', 'listMonth']);
        expect(calendarProps.current.views).not.toContain('timeGridDay');

        calendarProps.current.onRangeChange({
            start: new Date(2026, 0, 10),
            end: new Date(2026, 0, 17),
        });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(2));
        const events = calendarProps.current.events as any[];
        const ana = events.find((e) => e.id === 'log-ana');
        const luis = events.find((e) => e.id === 'log-luis');
        expect(ana.title).toContain('Ana');
        expect(luis.title).toContain('Luis');
        expect(ana.classNames[0]).not.toBe(luis.classNames[0]);
        expect(ana.extendedProps.log.netAmount).toBe(123.45);
    });

    it('abre WorkLogDetailsDialog al pulsar una barra en el parte diario', async () => {
        const { container } = render(<ManagerCalendarPage />, { wrapper });

        const barAna = await waitFor(() => {
            const el = container.querySelector('[data-log-id="log-ana"]');
            expect(el).not.toBeNull();
            return el as HTMLElement;
        });

        fireEvent.click(barAna);

        await waitFor(() => expect(detailsDialogProps.current?.open).toBe(true));
        expect(detailsDialogProps.current.log.id).toBe('log-ana');
    });

    it('abre ManagerAddWorkLogDialog con monitor y hora preseleccionados al pulsar un hueco vacio', async () => {
        render(<ManagerCalendarPage />, { wrapper });

        const slot = await screen.findByTestId('day-timeline-slot-u-ana-10');
        fireEvent.click(slot);

        await waitFor(() => expect(addDialogProps.current?.open).toBe(true));
        expect(addDialogProps.current.initialData).toMatchObject({
            userId: 'u-ana',
            date: todayStr,
            startDate: todayStr,
            startTime: '10:00',
            endTime: '11:00',
        });
    });

    // #431 criterio 4: el boton Lista pasa a la vista mensual de lista y se guarda la preferencia
    it('#431: al pulsar Lista abre listMonth, guarda listMonth y oculta los botones de vista de FullCalendar', async () => {
        render(<ManagerCalendarPage />, { wrapper });

        const listBtn = await screen.findByRole('button', { name: 'Lista' });
        fireEvent.click(listBtn);

        await waitFor(() => expect(calendarProps.current?.initialView).toBe('listMonth'));
        expect(calendarProps.current.views).toEqual(['timeGridWeek', 'dayGridMonth', 'listMonth']);
        expect(calendarProps.current.showViewButtons).toBe(false);
        expect(
            localStorage.getItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.manager}`),
        ).toBe('listMonth');

        // #431 criterio 4: la clase del calendario no oculta chunks de la cabecera (los botones ya no existen)
        expect(String(calendarProps.current.className ?? '')).not.toContain('fc-toolbar-chunk');
    });

    // #431 criterio 4: un valor guardado listWeek (anterior al cambio) abre listMonth sin romper la pagina
    it('#431: con listWeek guardado en localStorage abre WorkLogCalendar con initialView listMonth', async () => {
        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.manager}`, 'listWeek');

        render(<ManagerCalendarPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.initialView).toBe('listMonth'));
        expect(calendarProps.current.views).not.toContain('listWeek');
    });

    it('recuerda la ultima vista elegida en localStorage y hace fallback a day si el valor es invalido (#362)', async () => {
        const { unmount } = render(<ManagerCalendarPage />, { wrapper });

        const monthBtn = await screen.findByRole('button', { name: 'Mes' });
        fireEvent.click(monthBtn);

        expect(
            localStorage.getItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.manager}`),
        ).toBe('dayGridMonth');
        unmount();

        calendarProps.current = null;
        const { unmount: unmountReload } = render(<ManagerCalendarPage />, { wrapper });
        await waitFor(() => expect(calendarProps.current?.initialView).toBe('dayGridMonth'));
        unmountReload();

        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}${CALENDAR_PAGE_KEYS.manager}`, 'vistaInvalida');
        calendarProps.current = null;
        const { container } = render(<ManagerCalendarPage />, { wrapper });
        await waitFor(() => expect(container.querySelector('[data-log-id="log-ana"]')).not.toBeNull());
        expect(calendarProps.current).toBeNull();
    });
});
