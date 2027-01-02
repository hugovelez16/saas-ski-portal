import { describe, it, expect, vi, beforeAll, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ManagerAddWorkLogDialog } from '@/components/work-log/manager-add-log-dialog';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { createWorkLog, createWorkLogBulk, previewWorkLogRecalculation, updateWorkLog } from '@/lib/api/v2/work-logs';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';

// Issue #671: los tres dialogos de turno (admin, manager y usuario) deben mostrar los errores 422
// de FastAPI traducidos al espanol con formatErrorDetail de @/lib/api, sin el prefijo "Value error, ".
// Issue #758: el error de guardado se muestra dentro del dialogo (role="alert"), sin toast.
// Las reglas de dominio de estos dialogos no tienen ID propio: se citan por issue.

const toastMock = vi.hoisted(() => vi.fn());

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
    useToast: () => ({ toast: toastMock }),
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
const mockedPreviewWorkLogRecalculation = vi.mocked(previewWorkLogRecalculation);
const mockedGetWorkLogs = vi.mocked(getWorkLogs);

const COMPANY_ID = 'c-1';
const USER = { id: 'u-1', firstName: 'Ana', lastName: 'Lopez', activeCompanyId: COMPANY_ID };
const DEFS = {
    particular: { label: 'Particular', unit: 'hours', options: [], is_active: true },
    clase: { label: 'Clase', unit: 'hours', options: [], is_active: true },
};

// Error tal como llega de axios con respuesta del servidor.
const httpError = (status: number, data: unknown) =>
    Object.assign(new Error(`Request failed with status code ${status}`), {
        response: { status, data },
    });

// Error 422 con el detail de FastAPI/Pydantic v2.
const apiError = (detail: unknown) => httpError(422, { detail });

// Sin respuesta del servidor: error de red de axios.
const networkError = () => Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' });

// Pydantic v2 antepone "Value error, " al mensaje de un validador que lanza ValueError.
const LIST_DETAIL = [
    {
        type: 'value_error',
        loc: ['body'],
        msg: 'Value error, La hora de fin debe ser posterior a la de inicio',
        ctx: {},
    },
];
const LIST_TEXT = 'La hora de fin debe ser posterior a la de inicio';

const STRING_DETAIL = 'Ya existe un turno en ese horario';
const OTHER_DETAIL = 'El turno se solapa con otro turno';
const NETWORK_TEXT = 'No se ha podido conectar con el servidor. Comprueba tu conexión.';

function renderWithClient(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const wrap = (node: React.ReactElement) => (
        <QueryClientProvider client={queryClient}>{node}</QueryClientProvider>
    );
    const result = render(wrap(ui));
    return { ...result, rerenderUi: (node: React.ReactElement) => result.rerender(wrap(node)) };
}

const dialogAlert = () => within(screen.getByRole('dialog')).queryByRole('alert');

function expectNoDestructiveToast() {
    expect(toastMock).not.toHaveBeenCalledWith(expect.objectContaining({ variant: 'destructive' }));
}

// Comprueba la alerta dentro del dialogo: texto, sin prefijo de Pydantic y sin toast.
async function expectInlineError(text: string) {
    await waitFor(() => expect(dialogAlert()).toHaveTextContent(text));
    expect(dialogAlert()).not.toHaveTextContent('Value error, ');
    expectNoDestructiveToast();
}

const fillHours = (start: string, end: string) => {
    fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: start } });
    fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: end } });
};

beforeAll(() => {
    // Radix Select usa estas APIs de DOM que jsdom no implementa.
    Element.prototype.hasPointerCapture = vi.fn(() => false) as any;
    Element.prototype.releasePointerCapture = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
});

beforeEach(() => {
    vi.clearAllMocks();
    mockedCreateWorkLog.mockReset();
    mockedCreateWorkLog.mockRejectedValue(apiError(LIST_DETAIL));
    mockedCreateWorkLogBulk.mockRejectedValue(apiError(LIST_DETAIL));
    mockedUpdateWorkLog.mockResolvedValue({ id: 'wl-1' } as any);
    mockedPreviewWorkLogRecalculation.mockResolvedValue({} as any);
    mockedGetWorkLogs.mockResolvedValue([]);
});

const userDialog = (open: boolean) => (
    <UserCreateWorkLogDialog
        user={USER}
        open={open}
        onOpenChange={vi.fn()}
        companies={[{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions: DEFS }]}
        initialDate={INITIAL_DATE}
    />
);
const INITIAL_DATE = new Date('2026-12-09T12:00:00Z');

const USERS = [USER, { id: 'u-2', firstName: 'Luis', lastName: 'Perez' }];
const managerDialog = (open: boolean) => (
    <ManagerAddWorkLogDialog
        companyId={COMPANY_ID}
        companyName="Escuela Norte"
        users={USERS}
        worklogDefinitions={DEFS}
        open={open}
        onOpenChange={vi.fn()}
    />
);

const SCENARIOS = [
    {
        name: 'UserCreateWorkLogDialog',
        dialog: userDialog,
        button: 'Crear',
        fill: () => fillHours('09:00', '11:00'),
    },
    {
        name: 'ManagerAddWorkLogDialog',
        dialog: managerDialog,
        button: 'Guardar',
        fill: () => {
            fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
            fillHours('09:00', '11:00');
        },
    },
];

describe.each(SCENARIOS)('$name: error de guardado en linea (#671, #758)', ({ dialog, button, fill }) => {
    const submit = () => fireEvent.click(screen.getByRole('button', { name: button }));
    const waitForCalls = (n: number) => waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(n));
    const waitForIdle = () =>
        waitFor(() => expect(screen.getByRole('button', { name: button })).not.toBeDisabled());

    function open() {
        const view = renderWithClient(dialog(true));
        fill();
        return view;
    }

    // #671, #758: detail en lista de Pydantic se traduce y sin prefijo "Value error, "
    it('422 con lista de Pydantic muestra el mensaje traducido dentro del dialogo', async () => {
        open();
        submit();

        await waitForCalls(1);
        await expectInlineError(LIST_TEXT);
    });

    // #671, #758: un detail en cadena se muestra tal cual
    it('422 con detail en cadena muestra la cadena tal cual', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(STRING_DETAIL));
        open();
        submit();

        await expectInlineError(STRING_DETAIL);
    });

    // #758: un 5xx sin detail tambien se muestra en el dialogo
    it('500 sin detail muestra una alerta dentro del dialogo y no lanza toast', async () => {
        mockedCreateWorkLog.mockRejectedValue(httpError(500, {}));
        open();
        submit();

        await waitFor(() => expect(dialogAlert()).toHaveTextContent(/\S/));
        expect(dialogAlert()).not.toHaveTextContent(NETWORK_TEXT);
        expectNoDestructiveToast();
    });

    // #758: sin respuesta del servidor se muestra el texto de conexion
    it('error de red muestra el aviso de conexion dentro del dialogo', async () => {
        mockedCreateWorkLog.mockRejectedValue(networkError());
        open();
        submit();

        await expectInlineError(NETWORK_TEXT);
    });

    // #758: el mensaje se borra al reintentar
    it('el mensaje desaparece al reintentar, antes de que responda el servidor y tras el exito', async () => {
        let resolve!: (value: any) => void;
        mockedCreateWorkLog
            .mockRejectedValueOnce(apiError(STRING_DETAIL))
            .mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
        open();
        submit();
        await expectInlineError(STRING_DETAIL);
        await waitForIdle();

        submit();
        await waitForCalls(2);
        expect(dialogAlert()).toBeNull();

        resolve({ id: 'wl-1' });
        await waitFor(() =>
            expect(toastMock).toHaveBeenCalledWith(expect.objectContaining({ title: 'Éxito' })),
        );
        expect(screen.queryByText(STRING_DETAIL)).toBeNull();
    });

    // #758: un segundo fallo distinto sustituye al anterior
    it('al fallar distinto solo queda el mensaje nuevo', async () => {
        mockedCreateWorkLog
            .mockRejectedValueOnce(apiError(STRING_DETAIL))
            .mockRejectedValueOnce(httpError(409, { detail: OTHER_DETAIL }));
        open();
        submit();
        await expectInlineError(STRING_DETAIL);
        await waitForIdle();

        submit();
        await expectInlineError(OTHER_DETAIL);
        expect(screen.queryByText(STRING_DETAIL)).toBeNull();
    });

    // #758: el mensaje no sobrevive a cerrar y reabrir
    it('el mensaje se borra al cerrar y reabrir', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(STRING_DETAIL));
        const view = open();
        submit();
        await expectInlineError(STRING_DETAIL);

        view.rerenderUi(dialog(false));
        await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
        view.rerenderUi(dialog(true));

        await screen.findByRole('dialog');
        expect(screen.queryByText(STRING_DETAIL)).toBeNull();
    });
});
