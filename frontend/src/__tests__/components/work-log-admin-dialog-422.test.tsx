import { describe, it, expect, vi, beforeAll, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AdminCreateWorkLogDialog } from '@/components/work-log/admin-dialog';
import { createWorkLog } from '@/lib/api/v2/work-logs';

// Issue #671: el dialogo de admin debe mostrar los errores 422 traducidos con formatErrorDetail
// de @/lib/api, sin el prefijo "Value error, ".
// WorkLogForm se sustituye por un doble: con companies=[] el formulario real oculta fecha, horas y
// descripcion (solo se muestran con tipos de turno), y el dialogo no podria llegar a guardar.
// Este fichero prueba solo el manejo del error; el resto de dialogos usa el formulario real
// (work-log-dialog-422.test.tsx).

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
        user: { id: 'u-1', role: 'admin', isPlatformAdmin: false, activeCompanyId: 'c-1' },
        loading: false,
    }),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: toastMock }),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    createWorkLog: vi.fn(),
}));

// Doble de WorkLogForm: campos de fecha, horas y descripcion que escriben en formData.
vi.mock('@/components/work-log/work-log-form', async () => {
    const ReactModule = await import('react');
    const h = ReactModule.createElement;
    return {
        WorkLogForm: ({ formData, setFormData }: { formData: any; setFormData: any }) =>
            h(
                'div',
                null,
                h('label', { htmlFor: 'fecha-doble' }, 'Fecha'),
                h('input', {
                    id: 'fecha-doble',
                    value: formData.date ?? '',
                    onChange: (e: any) => setFormData((p: any) => ({ ...p, date: e.target.value })),
                }),
                h('label', { htmlFor: 'startTime' }, 'Hora de inicio'),
                h('input', {
                    id: 'startTime',
                    value: formData.startTime ?? '',
                    onChange: (e: any) => setFormData((p: any) => ({ ...p, startTime: e.target.value })),
                }),
                h('label', { htmlFor: 'endTime' }, 'Hora de fin'),
                h('input', {
                    id: 'endTime',
                    value: formData.endTime ?? '',
                    onChange: (e: any) => setFormData((p: any) => ({ ...p, endTime: e.target.value })),
                }),
                h('label', { htmlFor: 'description' }, 'Descripción'),
                h('input', {
                    id: 'description',
                    value: formData.description ?? '',
                    onChange: (e: any) => setFormData((p: any) => ({ ...p, description: e.target.value })),
                }),
            ),
    };
});

const mockedCreateWorkLog = vi.mocked(createWorkLog);

const USER = { id: 'u-1', firstName: 'Ana', lastName: 'Lopez', activeCompanyId: 'c-1' };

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

// Rellena el alta de admin: usuario (Radix Select), fecha, horas y descripcion.
function fillAdminForm(startTime: string, endTime: string) {
    fireEvent.click(screen.getByRole('button', { name: 'Crear Nuevo Registro' }));

    fireEvent.pointerDown(screen.getByRole('combobox'), { button: 0, ctrlKey: false, pointerType: 'mouse' });
    fireEvent.click(screen.getByRole('option', { name: 'Ana Lopez' }));

    fireEvent.change(screen.getByLabelText('Fecha'), { target: { value: '2026-12-09' } });
    fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: startTime } });
    fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: endTime } });
    fireEvent.change(screen.getByLabelText('Descripción'), { target: { value: 'Clase de prueba' } });
}

function renderAdminDialog() {
    return renderWithClient(
        <AdminCreateWorkLogDialog
            users={[USER] as any[]}
            allUserSettings={[{ userId: 'u-1' }] as any[]}
        />,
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
    mockedCreateWorkLog.mockResolvedValue({ id: 'wl-new' } as any);
});

describe('AdminCreateWorkLogDialog: errores 422 (#671)', () => {
    // #671: detail en lista de Pydantic se traduce y sin prefijo "Value error, "
    it('422 con lista de Pydantic muestra el mensaje traducido sin "Value error, "', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(LIST_DETAIL));
        renderAdminDialog();
        fillAdminForm('11:00', '09:00');

        fireEvent.click(screen.getByRole('button', { name: 'Guardar Registro' }));

        await waitFor(() => expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1));
        await waitFor(() => expectErrorToast(LIST_TEXT));
    });

    // #671: un detail en cadena se muestra tal cual
    it('422 con detail en cadena muestra la cadena tal cual', async () => {
        mockedCreateWorkLog.mockRejectedValue(apiError(STRING_DETAIL));
        renderAdminDialog();
        fillAdminForm('09:00', '11:00');

        fireEvent.click(screen.getByRole('button', { name: 'Guardar Registro' }));

        await waitFor(() => expectErrorToast(STRING_DETAIL));
    });
});
