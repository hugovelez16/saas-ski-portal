import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { createWorkLog } from '@/lib/api/v2/work-logs';

// Issue #338: el alta de turno (UserCreateWorkLogDialog) no se puede enviar si la empresa
// no tiene tipos de turno activos. R-EMP-41: un tipo desactivado no sale al crear turnos.
// Este fichero es de work-log/user-dialog; el de admin/user-dialog tiene su propio test.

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

vi.mock('@/lib/api/v2/work-logs', () => ({
    createWorkLog: vi.fn(),
    updateWorkLog: vi.fn(),
    previewWorkLogRecalculation: vi.fn(),
}));

vi.mock('@/lib/work-log-warnings', () => ({
    notifyWorkLogWarnings: vi.fn(),
}));

const mockedCreateWorkLog = vi.mocked(createWorkLog);

// Fecha fija en UTC mediodia: el dialogo la convierte a YYYY-MM-DD con toISOString.
const INITIAL_DATE = new Date('2026-12-09T12:00:00Z');

const USER = { id: 'u-1', firstName: 'Ana', lastName: 'Lopez', activeCompanyId: 'c-1' };

const companyWith = (worklogDefinitions: Record<string, any>) => [
    { id: 'c-1', name: 'Escuela Norte', worklogDefinitions },
];

function renderDialog(companies: any[]) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserCreateWorkLogDialog
                user={USER}
                open={true}
                onOpenChange={vi.fn()}
                companies={companies}
                initialDate={INITIAL_DATE}
            />
        </QueryClientProvider>,
    );
}

describe('UserCreateWorkLogDialog sin tipos de turno activos (#338)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockedCreateWorkLog.mockResolvedValue({ id: 'wl-new' } as any);
    });

    // #338: sin definiciones el boton Crear queda deshabilitado y no se llama a la API
    it('sin definiciones deshabilita "Crear" y no llama a createWorkLog', () => {
        renderDialog(companyWith({}));

        const crear = screen.getByRole('button', { name: 'Crear' });
        expect(crear).toBeDisabled();
        expect(screen.queryByLabelText('Hora de inicio')).not.toBeInTheDocument();

        fireEvent.click(crear);
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
    });

    // #338: todas las definiciones inactivas equivale a no tener tipos
    it('con todas las definiciones inactivas deshabilita "Crear" y no llama a createWorkLog', () => {
        renderDialog(
            companyWith({
                antiguo: { label: 'Tipo antiguo', unit: 'hours', options: [], is_active: false },
            }),
        );

        expect(screen.getByRole('button', { name: 'Crear' })).toBeDisabled();
        expect(mockedCreateWorkLog).not.toHaveBeenCalled();
    });

    // Regresion: con un tipo activo el alta envia la clave de la definicion, no "particular"
    it('con un tipo activo envia el type de la definicion y no "particular"', async () => {
        renderDialog(
            companyWith({
                clase: { label: 'Clase particular', unit: 'hours', options: [], is_active: true },
            }),
        );

        const crear = screen.getByRole('button', { name: 'Crear' });
        expect(crear).toBeEnabled();

        fireEvent.change(screen.getByLabelText('Hora de inicio'), { target: { value: '09:00' } });
        fireEvent.change(screen.getByLabelText('Hora de fin'), { target: { value: '11:00' } });
        fireEvent.click(crear);

        await waitFor(() => {
            expect(mockedCreateWorkLog).toHaveBeenCalledTimes(1);
        });
        expect(mockedCreateWorkLog.mock.calls[0][0]).toMatchObject({
            companyId: 'c-1',
            type: 'clase',
            startTime: '09:00',
            endTime: '11:00',
        });
        expect(mockedCreateWorkLog.mock.calls[0][0]).not.toMatchObject({ type: 'particular' });
    });

    // #360: el dialogo de alta usa animacion centrada (fundido + zoom) sin entrada lateral.
    it('usa animacion centrada sin slide-in-from-left y con zoom-in-95 y fade-in-0 (#360)', () => {
        renderDialog(
            companyWith({
                clase: { label: 'Clase particular', unit: 'hours', options: [], is_active: true },
            }),
        );

        const dialog = screen.getByRole('dialog');
        expect(dialog.className).not.toContain('slide-in-from-left');
        expect(dialog.className).not.toContain('slide-out-to-left');
        expect(dialog).toHaveClass('data-[state=open]:zoom-in-95', 'data-[state=open]:fade-in-0');
    });
});
