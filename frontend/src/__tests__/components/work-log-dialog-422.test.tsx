import { describe, it, expect, vi, beforeAll, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ManagerAddWorkLogDialog } from '@/components/work-log/manager-add-log-dialog';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { createWorkLog, createWorkLogBulk, previewWorkLogRecalculation, updateWorkLog } from '@/lib/api/v2/work-logs';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';

// Issue #671: los tres dialogos de turno (admin, manager y usuario) deben mostrar los errores 422
// de FastAPI traducidos al espanol con formatErrorDetail de @/lib/api, sin el prefijo "Value error, ".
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

// Error 422 tal como llega de axios con el detail de FastAPI/Pydantic v2.
const apiError = (detail: unknown) =>
    Object.assign(new Error('Request failed with status code 422'), {
        response: { status: 422, data: { detail } },
    });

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

function renderWithClient(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

// Comprueba el toast de error: el texto exacto y que no aparece el prefijo de Pydantic.
function expectErrorToast(description: string) {
    expect(toastMock).toHaveBeenCalledWith(
        expect.objectContaining({ variant: 'destructive', description }),
    );
    expect(toastMock).not.toHaveBeenCalledWith(
        expect.objectContaining({ description: expect.stringContaining('Value error, ') }),
    );
}

beforeAll(() => {
    // Radix Select usa estas APIs de DOM que jsdom no implementa.
    Element.prototype.hasPointerCapture = vi.fn(() => false) as any;
    Element.prototype.releasePointerCapture = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
});

beforeEach(() => {
    vi.clearAllMocks();
    mockedCreateWorkLog.mockRejectedValue(apiError(LIST_DETAIL));
    mockedCreateWorkLogBulk.mockRejectedValue(apiError(LIST_DETAIL));
    mockedUpdateWorkLog.mockResolvedValue({ id: 'wl-1' } as any);
    mockedPreviewWorkLogRecalculation.mockResolvedValue({} as any);
    mockedGetWorkLogs.mockResolvedValue([]);
});

describe('UserCreateWorkLogDialog: errores 422 (#671)', () => {
    function renderUserDialog() {
        return renderWithClient(
            <UserCreateWorkLogDialog
                user={USER}
                open={true}
                onOpenChange={vi.fn()}
                companies={[{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions: DEFS }]}
                initialDate={new Date('2026-12-09T12:00:00Z')}
            />,
        );
    }

    // #671: detail en lista de Pydantic se traduce y sin prefijo "Value error, "
    it('422 con lista de Pydantic muestra el mensaje traducido sin "Value error, "', async () => {
        renderUserDialog();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '11:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '09:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        await waitFor(() => expectErrorToast(LIST_TEXT));
    });

    // #671: un detail en cadena se muestra tal cual
    it('422 con detail en cadena muestra la cadena tal cual', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(STRING_DETAIL));
        renderUserDialog();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '11:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Crear' }));

        await waitFor(() => expectErrorToast(STRING_DETAIL));
    });
});

describe('ManagerAddWorkLogDialog: errores 422 (#671)', () => {
    function renderManagerDialog() {
        return renderWithClient(
            <ManagerAddWorkLogDialog
                companyId={COMPANY_ID}
                companyName="Escuela Norte"
                users={[USER, { id: 'u-2', firstName: 'Luis', lastName: 'Perez' }]}
                worklogDefinitions={DEFS}
                open={true}
                onOpenChange={vi.fn()}
            />,
        );
    }

    // #671: detail en lista de Pydantic se traduce y sin prefijo "Value error, "
    it('422 con lista de Pydantic muestra el mensaje traducido sin "Value error, "', async () => {
        renderManagerDialog();

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '11:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '09:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        await waitFor(() => expectErrorToast(LIST_TEXT));
    });

    // #671: un detail en cadena se muestra tal cual
    it('422 con detail en cadena muestra la cadena tal cual', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(STRING_DETAIL));
        renderManagerDialog();

        fireEvent.click(screen.getByRole('checkbox', { name: 'Ana Lopez' }));
        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '11:00' } });
        fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));

        await waitFor(() => expectErrorToast(STRING_DETAIL));
    });
});

