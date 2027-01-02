import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import CalendarBetaPage from '@/app/(app)/calendar-beta/page';
import { getMobileCreateDate } from '@/lib/mobile-create-date';
import { getCompany } from '@/lib/api/companies';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';
import { deleteWorkLog } from '@/lib/api/v2/work-logs';
import type { WorkLog } from '@/lib/types';
import { makeLog } from '../components/work-log-calendar-beta/fixtures';

// Spec #822, seccion 3: pagina /calendar-beta (worker gestionado vs autonomo, manager redirige,
// vista Mes por defecto, sin h1 en movil, detalle al tocar turno, alta con fecha y hora).

const ids = vi.hoisted(() => ({
    user: crypto.randomUUID(),
    company: crypto.randomUUID(),
}));

const mocks = vi.hoisted(() => ({
    replace: vi.fn(),
    mobile: false,
    perms: {} as Record<string, unknown>,
    confirm: vi.fn(async () => true),
    calendar: null as any,
    sheet: null as any,
    dialog: null as any,
    logs: [] as WorkLog[],
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: mocks.replace }),
    usePathname: () => '/calendar-beta',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: ids.company }, loading: false }),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: () => mocks.perms,
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: () => mocks.mobile,
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(async () => []),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    deleteWorkLog: vi.fn(async () => undefined),
}));

vi.mock('@/components/ui/confirm-dialog', () => ({
    useConfirm: () => ({ confirm: mocks.confirm, confirmDialog: null }),
}));

vi.mock('@/components/work-log-calendar-beta/calendar-beta', () => ({
    CalendarBeta: (props: any) => {
        mocks.calendar = props;
        return (
            <div data-testid="calendar-beta-mock">
                <button type="button" onClick={() => props.onSelectLog(mocks.logs[0])}>Seleccionar turno</button>
                <button type="button" onClick={() => props.onCreate(new Date(2027, 0, 6, 12), '10:00')}>Crear a las 10</button>
                <button type="button" onClick={() => props.onSelectedDateChange(new Date(2027, 0, 15, 12))}>Cambiar fecha</button>
            </div>
        );
    },
}));

vi.mock('@/components/work-log/work-log-detail-sheet', () => ({
    WorkLogDetailSheet: (props: any) => {
        mocks.sheet = props;
        if (!props.open) return null;
        return (
            <div data-testid="detail-sheet">
                <button type="button" onClick={() => props.onEdit(props.log)}>Editar</button>
                <button type="button" onClick={() => props.onDelete(props.log)}>Eliminar</button>
            </div>
        );
    },
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: (props: any) => {
        mocks.dialog = props;
        return null;
    },
}));

const mockedGetCompany = vi.mocked(getCompany);
const mockedGetWorkLogs = vi.mocked(getWorkLogs);
const mockedDeleteWorkLog = vi.mocked(deleteWorkLog);

const HOY = new Date(2027, 0, 6, 12);

const setPerms = (perms: Record<string, unknown>) => {
    mocks.perms = {
        role: 'worker',
        isManaged: false,
        canCreateWorkLog: true,
        hasActiveWorkLogTypes: true,
        ...perms,
    };
};

const makeWrapper = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const Wrapper = ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    return { client, Wrapper };
};

const renderPage = () => {
    const { client, Wrapper } = makeWrapper();
    const utils = render(<CalendarBetaPage />, { wrapper: Wrapper });
    return { client, ...utils };
};

beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(HOY);
    vi.clearAllMocks();
    mocks.mobile = false;
    mocks.calendar = null;
    mocks.sheet = null;
    mocks.dialog = null;
    mocks.logs = [];
    setPerms({});
    mockedGetCompany.mockResolvedValue({ id: ids.company, name: 'Escuela Norte', worklogDefinitions: {} } as any);
    mockedGetWorkLogs.mockResolvedValue([]);
});

afterEach(() => {
    vi.useRealTimers();
});

describe('variante y alta segun permisos', () => {
    // Spec #822, seccion 3: gestionada: variant managed, sin alta y con el aviso de gestor.
    it('worker gestionado no puede crear y ve el aviso del equipo gestor', async () => {
        setPerms({ isManaged: true, canCreateWorkLog: false });
        renderPage();

        expect(await screen.findByText('En esta empresa los turnos los registra el equipo gestor')).toBeInTheDocument();
        expect(mocks.calendar.variant).toBe('managed');
        expect(mocks.calendar.canCreate).toBe(false);
    });

    // Spec #822, seccion 3: autonomo: variant autonomous; canCreate exige tipos de turno activos.
    it('worker autonomo puede crear con tipos activos', async () => {
        renderPage();

        await waitFor(() => expect(mocks.calendar.variant).toBe('autonomous'));
        expect(mocks.calendar.canCreate).toBe(true);
    });

    // Spec #822, seccion 3: sin empresa cargada no se muestran importes (variant managed).
    it('mientras la empresa no ha cargado la variante es managed', async () => {
        mockedGetCompany.mockReturnValue(new Promise(() => {}));
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        expect(mocks.calendar.variant).toBe('managed');
        expect(mocks.calendar.canCreate).toBe(true);
    });

    it('worker autonomo sin tipos activos no puede crear', async () => {
        setPerms({ hasActiveWorkLogTypes: false });
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        expect(mocks.calendar.canCreate).toBe(false);
    });
});

describe('acceso y vista', () => {
    // Spec #822, seccion 3: manager y platform_admin redirigen a /calendar y no renderizan el calendario.
    it.each(['manager', 'platform_admin'])('el rol %s redirige a /calendar', (role) => {
        setPerms({ role });
        renderPage();

        expect(mocks.replace).toHaveBeenCalledWith('/calendar');
        expect(screen.queryByTestId('calendar-beta-mock')).toBeNull();
    });

    // Spec #822, seccion 3: sin rol no se renderiza el calendario.
    it('sin rol muestra el texto de carga', () => {
        setPerms({ role: null });
        renderPage();

        expect(screen.getByText('Cargando calendario...')).toBeInTheDocument();
        expect(screen.queryByTestId('calendar-beta-mock')).toBeNull();
    });

    // Spec #822, seccion 3: vista Mes por defecto y fecha seleccionada de hoy.
    it('abre en vista Mes con la fecha de hoy', async () => {
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        expect(mocks.calendar.view).toBe('month');
        expect(mocks.calendar.selectedDate.getDate()).toBe(6);
        expect(mocks.calendar.selectedDate.getMonth()).toBe(0);
    });

    // Spec #822, seccion 3: movil sin h1 (lo pone la barra); escritorio con h1 "Calendario".
    it('en movil no pinta h1 y en escritorio pinta "Calendario"', async () => {
        mocks.mobile = true;
        const movil = renderPage();
        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
        movil.unmount();

        mocks.mobile = false;
        const escritorio = renderPage();
        expect(await screen.findByRole('heading', { level: 1, name: 'Calendario' })).toBeInTheDocument();
        expect(escritorio.container.querySelector('.max-w-md')).not.toBeNull();
    });

    // Spec #822, seccion 3: mismas consultas y queryKeys que la pagina actual.
    it('consulta la empresa y los turnos con las claves de la pagina actual', async () => {
        const { client } = renderPage();

        await waitFor(() => expect(mockedGetCompany).toHaveBeenCalledWith(ids.company));
        expect(mockedGetWorkLogs).toHaveBeenCalledWith({ companyId: ids.company });
        expect(client.getQueryData(['workLogs', ids.company])).toEqual([]);
    });
});

describe('detalle y alta', () => {
    // Spec #822, seccion 3: tocar un turno abre WorkLogDetailSheet; eliminar pide confirmacion y borra.
    it('tocar un turno abre el detalle y Eliminar borra tras confirmar', async () => {
        const log = makeLog();
        mocks.logs = [log];
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Seleccionar turno' }));
        fireEvent.click(await screen.findByRole('button', { name: 'Eliminar' }));

        await waitFor(() => expect(mockedDeleteWorkLog).toHaveBeenCalledWith(log.id));
        expect(mocks.confirm).toHaveBeenCalled();
    });

    // Spec #822, seccion 3: sin empresa cargada el detalle no se abre (evita tratarla como no gestionada).
    it('con la empresa pendiente, tocar un turno no abre el detalle', async () => {
        mockedGetCompany.mockReturnValue(new Promise(() => {}));
        mocks.logs = [makeLog()];
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Seleccionar turno' }));

        expect(mocks.sheet.open).toBe(false);
        expect(screen.queryByTestId('detail-sheet')).toBeNull();
        expect(screen.queryByRole('button', { name: 'Eliminar' })).toBeNull();
    });

    // Spec #822, seccion 3: Editar abre UserCreateWorkLogDialog con logToEdit.
    it('Editar abre el dialogo de alta con el turno a editar', async () => {
        const log = makeLog();
        mocks.logs = [log];
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Seleccionar turno' }));
        fireEvent.click(await screen.findByRole('button', { name: 'Editar' }));

        expect(mocks.dialog.open).toBe(true);
        expect(mocks.dialog.logToEdit).toBe(log);
    });

    // Spec #822, seccion 3: alta con initialDate a mediodia (estable) e initialStartTime; onLogUpdate refresca.
    it('onCreate abre el alta con la hora y una fecha a mediodia estable entre renders', async () => {
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Crear a las 10' }));

        expect(mocks.dialog.open).toBe(true);
        expect(mocks.dialog.initialStartTime).toBe('10:00');
        expect(mocks.dialog.initialDate.getHours()).toBe(12);
        const primera = mocks.dialog.initialDate;

        fireEvent.click(screen.getByRole('button', { name: 'Cambiar fecha' }));
        expect(mocks.dialog.initialDate).toBe(primera);
    });

    it('onLogUpdate vuelve a consultar los turnos', async () => {
        renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Crear a las 10' }));
        const antes = mockedGetWorkLogs.mock.calls.length;

        mocks.dialog.onLogUpdate();

        await waitFor(() => expect(mockedGetWorkLogs.mock.calls.length).toBeGreaterThan(antes));
    });

    // Spec #822, seccion 3: publica la fecha seleccionada para el "+" y la limpia al salir.
    it('publica la fecha seleccionada para el + y la limpia al desmontar', async () => {
        const { unmount } = renderPage();

        await waitFor(() => expect(mocks.calendar).not.toBeNull());
        fireEvent.click(screen.getByRole('button', { name: 'Cambiar fecha' }));
        expect(getMobileCreateDate()?.getDate()).toBe(15);

        unmount();
        expect(getMobileCreateDate()).toBeNull();
    });
});
