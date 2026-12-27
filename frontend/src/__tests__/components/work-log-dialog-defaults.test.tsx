import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { ManagerAddWorkLogDialog } from '@/components/work-log/manager-add-log-dialog';
import { createWorkLog, createWorkLogBulk, previewWorkLogRecalculation, updateWorkLog } from '@/lib/api/v2/work-logs';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';
import { useWorkLogDefaults } from '@/hooks/use-work-log-defaults';
import type { WorkLogCreate } from '@/lib/types';

// Issue #561: formulario de nuevo turno. Validacion de obligatorios por campo, fecha y horas
// por defecto, sugerencias desde el ultimo turno y etiqueta "Pluses".
// Las reglas de dominio de estos comportamientos de UI no tienen ID propio: se citan por issue.

// jsdom no implementa ResizeObserver, que usan los componentes Radix.
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverStub);

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-1', role: 'user', isPlatformAdmin: false, activeCompanyId: 'c-1' },
        loading: false,
    }),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
    getMyCompanies: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    createWorkLog: vi.fn(),
    createWorkLogBulk: vi.fn(),
    updateWorkLog: vi.fn(),
    previewWorkLogRecalculation: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(),
}));

vi.mock('@/lib/work-log-warnings', () => ({
    notifyWorkLogWarnings: vi.fn(),
}));

const mockedCreateWorkLog = vi.mocked(createWorkLog);
const mockedCreateWorkLogBulk = vi.mocked(createWorkLogBulk);
const mockedUpdateWorkLog = vi.mocked(updateWorkLog);
const mockedGetWorkLogs = vi.mocked(getWorkLogs);
const mockedPreviewWorkLogRecalculation = vi.mocked(previewWorkLogRecalculation);

// Hora local fija: el alta usa la fecha local de hoy. 10:30 evita cambios de dia por zona horaria.
const NOW = new Date(2026, 11, 26, 10, 30, 0);
const TODAY = '2026-12-26';

const COMPANY_ID = 'c-1';
const USER = { id: 'u-1', firstName: 'Ana', lastName: 'Lopez', activeCompanyId: COMPANY_ID };
const USER_2 = { id: 'u-2', firstName: 'Luis', lastName: 'Perez' };

const DEFS = {
    particular: { label: 'Particular', unit: 'hours', options: [], is_active: true },
    clase: { label: 'Clase', unit: 'hours', options: [], is_active: true },
};

// Turno tal como lo devuelve getWorkLogs (camelCase, horas HH:MM:SS).
const turn = (type: string, startTime: string, endTime: string) => ({
    id: `wl-${type}-${startTime}`,
    userId: 'u-1',
    type,
    startTime,
    endTime,
    startDate: '2026-12-25',
    endDate: '2026-12-25',
// Solo los campos que usa el hook; el resto de WorkLog no interviene.
}) as any;

function deferred<T>() {
    let resolve!: (value: T) => void;
    const promise = new Promise<T>((r) => {
        resolve = r;
    });
    return { promise, resolve };
}

function renderWithClient(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

function renderUserDialog(
    options: {
        defs?: Record<string, any>;
        logToEdit?: any;
        initialDate?: Date | null;
    } = {},
) {
    const companies = [{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions: options.defs ?? DEFS }];
    return renderWithClient(
        <UserCreateWorkLogDialog
            user={USER}
            open={true}
            onOpenChange={vi.fn()}
            companies={companies}
            logToEdit={options.logToEdit}
            initialDate={options.initialDate}
        />,
    );
}

function renderManagerDialog(
    options: {
        defs?: Record<string, any>;
        initialData?: any;
    } = {},
) {
    return renderWithClient(
        <ManagerAddWorkLogDialog
            companyId={COMPANY_ID}
            companyName="Escuela Norte"
            users={[USER, USER_2]}
            worklogDefinitions={options.defs ?? DEFS}
            open={true}
            onOpenChange={vi.fn()}
            initialData={options.initialData}
        />,
    );
}

// El error del campo es un elemento con role="alert" que contiene el texto.
function expectFieldError(message: string) {
    const el = screen.getByText(message);
    expect(el.closest('[role="alert"]')).not.toBeNull();
}

function expectNoFieldError(message: string) {
    expect(screen.queryByText(message)).not.toBeInTheDocument();
}

describe('Formulario de turno (#561): validacion de obligatorios', () => {
    beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] });
        vi.setSystemTime(NOW);
        vi.clearAllMocks();
        mockedCreateWorkLog.mockResolvedValue({ id: 'wl-new' } as any);
        mockedCreateWorkLogBulk.mockResolvedValue([] as any);
        mockedUpdateWorkLog.mockResolvedValue({ id: 'wl-1' } as any);
        mockedGetWorkLogs.mockResolvedValue([]);
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    // #561: al pulsar Crear con horas vacias, cada hora muestra su error y no se llama a la API
    it('Crear con horas vacias muestra un error bajo cada hora y no llama a createWorkLog', async () => {
        renderUserDialog();

        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        expectFieldError('La hora de inicio es obligatoria.');
        expectFieldError('La hora de fin es obligatoria.');
        expect(screen.getByLabelText('Hora de inicio')).toHaveAttribute('aria-invalid', 'true');
        expect(screen.getByLabelText('Hora de fin')).toHaveAttribute('aria-invalid', 'true');
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
    });

    // #561: el foco va al primer campo invalido en orden visual (hora de inicio antes que fin)
    it('el foco va a la hora de inicio cuando faltan ambas horas', () => {
        renderUserDialog();

        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        expect(screen.getByLabelText('Hora de inicio')).toHaveFocus();
    });

    // #561: con solo la hora de fin vacia, el foco va a la hora de fin
    it('el foco va a la hora de fin cuando solo falta esa hora', () => {
        renderUserDialog();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        expectNoFieldError('La hora de inicio es obligatoria.');
        expectFieldError('La hora de fin es obligatoria.');
        expect(screen.getByLabelText('Hora de fin')).toHaveFocus();
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
    });

    // #561: al rellenar un campo su error desaparece; el del otro campo se mantiene
    it('rellenar la hora de inicio quita su error y deja el de la hora de fin', () => {
        renderUserDialog();

        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));
        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });

        expectNoFieldError('La hora de inicio es obligatoria.');
        expect(screen.getByLabelText('Hora de inicio')).not.toHaveAttribute('aria-invalid', 'true');
        expectFieldError('La hora de fin es obligatoria.');
    });

    // #561: en edicion de un turno por rango, un rango vacio muestra su error en el selector de fechas
    it('Guardar con rango vacio en un tipo por dias muestra "Selecciona el rango de fechas."', () => {
        const defs = {
            viaje: { label: 'Viaje', unit: 'days', options: [], is_active: true },
        };
        renderManagerDialog({
            defs,
            initialData: {
                id: 'wl-1',
                companyId: COMPANY_ID,
                userId: 'u-1',
                type: 'viaje',
                startDate: '',
                endDate: '',
            },
        });

        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        expectFieldError('Selecciona el rango de fechas.');
        expect(screen.getByRole('button', { name: /Selecciona un rango/ })).toHaveAttribute('aria-invalid', 'true');
        expect(mockedUpdateWorkLog).not.toHaveBeenCalled();
    });

    // #561: en edicion sin fecha, Guardar muestra "La fecha es obligatoria." y no guarda
    it('Guardar con fecha vacia muestra "La fecha es obligatoria." en el selector de fecha', () => {
        renderManagerDialog({
            initialData: {
                id: 'wl-1',
                companyId: COMPANY_ID,
                userId: 'u-1',
                type: 'clase',
                date: '',
                startTime: '09:00',
                endTime: '10:00',
            },
        });

        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        expectFieldError('La fecha es obligatoria.');
        expect(screen.getByRole('button', { name: /Elige una fecha/ })).toHaveAttribute('aria-invalid', 'true');
        expect(mockedUpdateWorkLog).not.toHaveBeenCalled();
    });

    // #561: en el alta de varios usuarios, sin usuarios seleccionados el error va en el buscador
    it('Guardar sin usuarios muestra "Selecciona al menos un usuario." y enfoca el buscador', () => {
        renderManagerDialog();

        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        expectFieldError('Selecciona al menos un usuario.');
        const buscador = screen.getByPlaceholderText('Buscar usuario por nombre o email...');
        expect(buscador).toHaveAttribute('aria-invalid', 'true');
        expect(buscador).toHaveFocus();
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
        expect(mockedCreateWorkLogBulk).not.toHaveBeenCalled();
    });

    // #561: con usuario seleccionado pero sin horas, el manager muestra los errores de horas
    it('Guardar con usuario y sin horas muestra los errores de hora y no llama a la API', () => {
        renderManagerDialog();

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        expectFieldError('La hora de inicio es obligatoria.');
        expectFieldError('La hora de fin es obligatoria.');
        expectNoFieldError('Selecciona al menos un usuario.');
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
        expect(mockedCreateWorkLogBulk).not.toHaveBeenCalled();
    });
});

describe('Formulario de turno (#561): fecha y horas por defecto', () => {
    beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] });
        vi.setSystemTime(NOW);
        vi.clearAllMocks();
        mockedCreateWorkLog.mockResolvedValue({ id: 'wl-new' } as any);
        mockedUpdateWorkLog.mockResolvedValue({ id: 'wl-1' } as any);
        mockedGetWorkLogs.mockResolvedValue([]);
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    // #561: en el alta la fecha por defecto es hoy (local) y el rango de tipos por dias tambien
    it('sin initialDate el alta usa la fecha de hoy en local', async () => {
        renderUserDialog();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '11:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedCreateWorkLog.mock.calls[0][0]).toMatchObject({
            startDate: TODAY,
            endDate: TODAY,
        });
    });

    // #561: initialDate tiene prioridad sobre la fecha de hoy
    it('initialDate tiene prioridad sobre la fecha de hoy', async () => {
        renderUserDialog({ initialDate: new Date('2026-12-09T12:00:00Z') });

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '11:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedCreateWorkLog.mock.calls[0][0]).toMatchObject({
            startDate: '2026-12-09',
            endDate: '2026-12-09',
        });
    });

    // #561: camino frecuente: con un turno previo, solo "Crear" envia tipo, hoy y horas del ultimo turno
    it('con un turno previo, pulsar solo "Crear" envia el tipo, hoy y las horas del ultimo turno', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '09:00:00', '11:00:00')]);
        renderUserDialog();

        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('09:00'));
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedCreateWorkLog.mock.calls[0][0]).toMatchObject({
            companyId: COMPANY_ID,
            type: 'clase',
            startDate: TODAY,
            endDate: TODAY,
            startTime: '09:00',
            endTime: '11:00',
        });
    });

    // #561: la consulta de sugerencias va por usuario, empresa y maximo 50 turnos
    it('pide los ultimos turnos del usuario en la empresa, con limit 50', async () => {
        renderUserDialog();

        await waitFor(() =>
            expect(mockedGetWorkLogs).toHaveBeenCalledWith({ companyId: COMPANY_ID, userId: 'u-1', limit: 50 }),
        );
    });

    // #561: el tipo preseleccionado es el del turno mas reciente si sigue activo
    it('preselecciona el tipo del turno mas reciente y sus horas', async () => {
        mockedGetWorkLogs.mockResolvedValue([
            turn('clase', '10:00:00', '12:00:00'),
            turn('particular', '08:00:00', '09:00:00'),
        ]);
        renderUserDialog();

        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('10:00'));
        expect(screen.getByRole('radio', { name: 'Clase' })).toBeChecked();
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('12:00');
    });

    // #561: si el tipo del turno mas reciente ya no esta activo, no se preselecciona y no hay horas
    it('un turno reciente de tipo inactivo no se preselecciona', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('antiguo', '10:00:00', '12:00:00')]);
        renderUserDialog();

        await waitFor(() => expect(mockedGetWorkLogs).toHaveBeenCalled());
        expect(screen.getByRole('radio', { name: 'Particular' })).toBeChecked();
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('');
    });

    // #561: sin datos, las horas quedan vacias y no aparece ningun error
    it('sin turnos previos las horas quedan vacias sin errores', async () => {
        renderUserDialog();

        await waitFor(() => expect(mockedGetWorkLogs).toHaveBeenCalled());
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('');
        expectNoFieldError('La hora de inicio es obligatoria.');
    });

    // #561: al cambiar de tipo se sugieren las horas del ultimo turno de ese nuevo tipo
    it('al cambiar de tipo se sugieren las horas del ultimo turno del nuevo tipo', async () => {
        mockedGetWorkLogs.mockResolvedValue([
            turn('clase', '10:00:00', '12:00:00'),
            turn('particular', '08:00:00', '09:00:00'),
        ]);
        renderUserDialog();

        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('10:00'));
        fireEvent.click(screen.getByRole('radio', { name: 'Particular' }));

        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('08:00'));
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('09:00');
    });

    // #561: una hora escrita por el usuario no se pisa al llegar las sugerencias
    it('una hora escrita por el usuario no se pisa con la sugerencia tardia', async () => {
        const pendiente = deferred<any[]>();
        mockedGetWorkLogs.mockReturnValue(pendiente.promise);
        renderUserDialog();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '07:30' } });

        await act(async () => {
            pendiente.resolve([turn('clase', '10:00:00', '12:00:00')]);
        });

        await waitFor(() => expect(screen.getByLabelText('Hora de fin')).toHaveValue('12:00'));
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('07:30');
    });

    // #561: con un tipo elegido a mano, los datos tardios no cambian el tipo
    it('un tipo elegido a mano no lo cambian los datos tardios', async () => {
        const pendiente = deferred<any[]>();
        mockedGetWorkLogs.mockReturnValue(pendiente.promise);
        renderUserDialog();

        fireEvent.click(screen.getByRole('radio', { name: 'Clase' }));

        await act(async () => {
            pendiente.resolve([turn('particular', '08:00:00', '09:00:00')]);
        });

        await waitFor(() => expect(mockedGetWorkLogs).toHaveBeenCalled());
        expect(screen.getByRole('radio', { name: 'Clase' })).toBeChecked();
        expect(screen.getByRole('radio', { name: 'Particular' })).not.toBeChecked();
    });

    // #561: en edicion no hay sugerencias: se conservan el tipo, las horas y la fecha del turno
    it('en edicion no hay sugerencias ni fecha por defecto', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '10:00:00', '12:00:00')]);
        renderUserDialog({
            logToEdit: {
                id: 'wl-1',
                companyId: COMPANY_ID,
                userId: 'u-1',
                type: 'particular',
                startDate: '2026-12-20',
                endDate: '2026-12-20',
                startTime: '13:00',
                endTime: '14:00',
                description: '',
                extraData: { datos: {}, opciones: {} },
            },
        });

        expect(screen.getByRole('radio', { name: 'Particular' })).toBeChecked();
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('13:00');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('14:00');

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('13:00');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('14:00');

        fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }));
        await waitFor(() => expect(mockedUpdateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedUpdateWorkLog.mock.calls[0][1]).toMatchObject({ startDate: '2026-12-20' });
    });

    // #561: manager con dos usuarios seleccionados no aplica sugerencias
    it('manager con dos usuarios seleccionados no aplica sugerencias', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '10:00:00', '12:00:00')]);
        renderManagerDialog();

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
        fireEvent.click(screen.getByRole('checkbox', { name: 'Luis Perez' }));

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('');
    });

    // #561: manager con exactamente un usuario seleccionado pide sus turnos y sugiere horas
    it('manager con un usuario seleccionado sugiere las horas de su ultimo turno', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '10:00:00', '12:00:00')]);
        renderManagerDialog();

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));

        await waitFor(() =>
            expect(mockedGetWorkLogs).toHaveBeenCalledWith({ companyId: COMPANY_ID, userId: 'u-1', limit: 50 }),
        );
        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('10:00'));
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('12:00');
    });

    // #561: manager en edicion no recibe sugerencias y conserva las horas del registro
    it('manager en edicion conserva las horas del registro sin sugerencias', async () => {
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '10:00:00', '12:00:00')]);
        renderManagerDialog({
            initialData: {
                id: 'wl-1',
                companyId: COMPANY_ID,
                userId: 'u-1',
                type: 'clase',
                date: '2026-12-20',
                startTime: '09:00',
                endTime: '10:00',
            },
        });

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.getByLabelText('Hora de inicio')).toHaveValue('09:00');
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('10:00');
    });
});

// #651: la API v2 devuelve el turno sin campo `date` (solo startDate/endDate). Al editar, la fecha
// debe mostrarse igualmente y no quedar como "Elige una fecha".
describe('Formulario de turno (#651): edicion de turno sin campo date', () => {
    const DAYS_DEFS = {
        vacaciones: { label: 'Vacaciones', unit: 'days', options: [], is_active: true },
    };

    // Turno tal como lo devuelve la API v2: sin `date`.
    const logWithoutDate = (overrides: Record<string, unknown> = {}) => ({
        id: 'wl-1',
        companyId: COMPANY_ID,
        userId: 'u-1',
        type: 'particular',
        startDate: '2026-12-20',
        endDate: '2026-12-20',
        startTime: '13:00',
        endTime: '14:00',
        description: '',
        extraData: { datos: {}, opciones: {} },
        ...overrides,
    });

    beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] });
        vi.setSystemTime(NOW);
        vi.clearAllMocks();
        mockedGetWorkLogs.mockResolvedValue([]);
        mockedUpdateWorkLog.mockResolvedValue({ id: 'wl-1' } as any);
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    // #651: el campo Fecha del alta de usuario muestra la fecha del turno en edicion
    it('UserCreateWorkLogDialog en edicion muestra la fecha del turno sin date', async () => {
        renderUserDialog({ logToEdit: logWithoutDate() });

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.queryByText('Elige una fecha')).not.toBeInTheDocument();
        expect(screen.getByRole('button', { name: /20 de diciembre de 2026/ })).toBeInTheDocument();
    });

    // #651: "Actualizar" sin tocar nada envia las fechas del turno y no recalcula
    it('UserCreateWorkLogDialog en edicion sin date: Actualizar envia startDate y endDate del turno', async () => {
        renderUserDialog({ logToEdit: logWithoutDate() });

        fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }));
        await waitFor(() => expect(mockedUpdateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedUpdateWorkLog.mock.calls[0][1]).toMatchObject({
            startDate: '2026-12-20',
            endDate: '2026-12-20',
        });
        expect(mockedPreviewWorkLogRecalculation).not.toHaveBeenCalled();
    });

    // #651: el campo Fecha del manager en edicion muestra la fecha del turno sin date
    it('ManagerAddWorkLogDialog en edicion muestra la fecha del turno sin date', async () => {
        renderManagerDialog({
            initialData: {
                id: 'wl-1',
                companyId: COMPANY_ID,
                userId: 'u-1',
                type: 'clase',
                startDate: '2026-12-20',
                endDate: '2026-12-20',
                startTime: '09:00',
                endTime: '10:00',
            },
        });

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.queryByText('Elige una fecha')).not.toBeInTheDocument();
        expect(screen.getByRole('button', { name: /20 de diciembre de 2026/ })).toBeInTheDocument();
    });

    // #651: turno por dias en edicion sin date: se muestran inicio y fin, y Actualizar envia ambos
    it('turno por dias en edicion sin date conserva inicio y fin y los envia al actualizar', async () => {
        renderUserDialog({
            defs: DAYS_DEFS,
            logToEdit: logWithoutDate({
                type: 'vacaciones',
                startDate: '2026-12-20',
                endDate: '2026-12-23',
                startTime: undefined,
                endTime: undefined,
            }),
        });

        await act(async () => {
            await Promise.resolve();
        });
        expect(screen.getByRole('button', { name: /20 de diciembre de 2026.*23 de diciembre de 2026/ })).toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }));
        await waitFor(() => expect(mockedUpdateWorkLog).toHaveBeenCalledTimes(1));
        expect(mockedUpdateWorkLog.mock.calls[0][1]).toMatchObject({
            startDate: '2026-12-20',
            endDate: '2026-12-23',
        });
    });
});

describe('Formulario de turno (#561): etiqueta de pluses', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockedGetWorkLogs.mockResolvedValue([]);
    });

    // #561: la seccion de pluses se llama "Pluses", no "Opciones"
    it('la seccion de pluses se etiqueta "Pluses" y no "Opciones"', () => {
        renderUserDialog({
            defs: {
                clase: { label: 'Clase', unit: 'hours', options: [{ name: 'Nocturno', per_unit: false }], is_active: true },
            },
        });

        expect(screen.getByText('Pluses')).toBeInTheDocument();
        expect(screen.queryByText('Opciones')).not.toBeInTheDocument();
    });
});

// Revision #561: reapertura del alta de manager y cambio de usuario con la consulta pendiente.
function ControlledManager() {
    const [open, setOpen] = React.useState(true);
    return (
        <>
            <button type="button" onClick={() => setOpen(true)}>Reabrir</button>
            <ManagerAddWorkLogDialog
                companyId={COMPANY_ID}
                companyName="Escuela Norte"
                users={[USER, USER_2]}
                worklogDefinitions={DEFS}
                open={open}
                onOpenChange={setOpen}
            />
        </>
    );
}

function HookHarness({ userId }: { userId: string | null }) {
    const [formData, setFormData] = React.useState<Partial<WorkLogCreate>>({});
    const [logType, setLogType] = React.useState('clase');
    const typePickedRef = React.useRef(true);
    useWorkLogDefaults({
        open: true,
        enabled: true,
        companyId: COMPANY_ID,
        userId,
        definitions: DEFS,
        logType,
        setLogType,
        setFormData,
        typePickedRef,
    });
    return (
        <>
            <input aria-label="Inicio sugerido" value={formData.startTime ?? ''} readOnly />
            <input aria-label="Fin sugerido" value={formData.endTime ?? ''} readOnly />
        </>
    );
}

describe('Formulario de turno (#561): reapertura y cambio de usuario', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('al reabrir el alta del manager, seleccionar de nuevo el usuario sugiere tipo y horas', async () => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        mockedGetWorkLogs.mockResolvedValue([turn('clase', '10:00:00', '12:00:00')]);
        render(
            <QueryClientProvider client={client}>
                <ControlledManager />
            </QueryClientProvider>,
        );

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('10:00'));

        fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
        await waitFor(() => expect(screen.queryByLabelText('Hora de inicio')).not.toBeInTheDocument());

        fireEvent.click(screen.getByRole('button', { name: 'Reabrir' }));
        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));

        await waitFor(() => expect(screen.getByLabelText('Hora de inicio')).toHaveValue('10:00'));
        expect(screen.getByLabelText('Hora de fin')).toHaveValue('12:00');
        expect(screen.getByRole('radio', { name: 'Clase' })).toBeChecked();
    });

    it('al cambiar de usuario con la consulta del nuevo pendiente, las horas del anterior no quedan', async () => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        const pendiente = deferred<any[]>();
        mockedGetWorkLogs.mockImplementation(async (params) =>
            params?.userId === 'u-1' ? [turn('clase', '10:00:00', '12:00:00')] : pendiente.promise,
        );
        const wrap = (userId: string) => (
            <QueryClientProvider client={client}>
                <HookHarness userId={userId} />
            </QueryClientProvider>
        );
        const { rerender } = render(wrap('u-1'));

        await waitFor(() => expect(screen.getByLabelText('Inicio sugerido')).toHaveValue('10:00'));

        rerender(wrap('u-2'));

        await waitFor(() => expect(screen.getByLabelText('Inicio sugerido')).toHaveValue(''));
        expect(screen.getByLabelText('Fin sugerido')).toHaveValue('');
    });
});
