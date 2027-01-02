import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { UserCreateWorkLogDialog } from '@/components/work-log/user-dialog';
import { getWorkLogs } from '@/lib/api/v2/work-log-queries';

// Spec #822, seccion 5: UserCreateWorkLogDialog acepta initialStartTime en alta.
// El formulario real se sustituye por un espejo que expone la hora inicial y la final del estado.

vi.mock('@/components/work-log/work-log-form', () => ({
    WorkLogForm: ({
        formData,
        logType,
    }: {
        formData: { startTime?: string | null; endTime?: string | null };
        logType: string;
    }) => (
        <div>
            <div data-testid="start-time">{formData.startTime ?? ''}</div>
            <div data-testid="end-time">{formData.endTime ?? ''}</div>
            <div data-testid="log-type">{logType}</div>
        </div>
    ),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: 'c-1' }, loading: false }),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(async () => ({
        id: 'c-1',
        worklogDefinitions: {
            particular: { label: 'Particular', unit: 'hours', options: [], is_active: true },
        },
    })),
    getMyCompanies: vi.fn(async () => []),
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn(async () => []),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    createWorkLog: vi.fn(),
    previewWorkLogRecalculation: vi.fn(),
    updateWorkLog: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(),
}));

vi.mock('@/hooks/use-toast', () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

const mockedGetWorkLogs = vi.mocked(getWorkLogs);

const user = { id: 'u-1', activeCompanyId: 'c-1' };

const renderDialog = (initialStartTime?: string | null) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <UserCreateWorkLogDialog
                user={user}
                open
                onOpenChange={vi.fn()}
                initialDate={new Date(2027, 0, 6, 12)}
                initialStartTime={initialStartTime}
            />
        </QueryClientProvider>,
    );
};

// Turno tal como lo devuelve getWorkLogs (horas HH:MM:SS). Solo los campos que usa el hook.
const ultimoTurno = (startTime: string, endTime: string) =>
    ({
        id: `wl-${startTime}`,
        userId: 'u-1',
        type: 'particular',
        startTime,
        endTime,
        startDate: '2027-01-05',
        endDate: '2027-01-05',
    }) as any;

beforeEach(() => {
    vi.clearAllMocks();
    mockedGetWorkLogs.mockResolvedValue([]);
});

describe('UserCreateWorkLogDialog con initialStartTime', () => {
    // Spec #822, seccion 5: en alta, la hora inicial es la recibida.
    it('usa initialStartTime como hora de inicio en alta', async () => {
        renderDialog('10:00');

        expect(await screen.findByTestId('start-time')).toHaveTextContent('10:00');
    });

    // Spec #822, seccion 5: sin la prop nada cambia (hora vacia en alta).
    it('sin initialStartTime la hora de inicio queda vacia', async () => {
        renderDialog();

        expect(await screen.findByTestId('start-time')).toHaveTextContent('');
    });

    // Spec #822, seccion 5: si la hora inicial es posterior al fin del ultimo turno, el fin sugerido no se aplica.
    it('con initialStartTime 18:00 y ultimo turno 10:00-12:00 la hora de fin queda vacia', async () => {
        mockedGetWorkLogs.mockResolvedValue([ultimoTurno('10:00:00', '12:00:00')]);
        renderDialog('18:00');

        // El tipo se preselecciona con el ultimo turno; al verlo, la sugerencia de horas ya se ha aplicado.
        await waitFor(() => expect(screen.getByTestId('log-type')).toHaveTextContent('particular'));
        await act(async () => {});
        expect(screen.getByTestId('start-time')).toHaveTextContent('18:00');
        expect(screen.getByTestId('end-time')).toHaveTextContent(/^$/);
    });

    // Control: sin hora inicial propia, la sugerencia completa (10:00-12:00) se aplica.
    it('sin initialStartTime el ultimo turno sugiere 10:00-12:00', async () => {
        mockedGetWorkLogs.mockResolvedValue([ultimoTurno('10:00:00', '12:00:00')]);
        renderDialog();

        await waitFor(() => expect(screen.getByTestId('start-time')).toHaveTextContent('10:00'));
        expect(screen.getByTestId('end-time')).toHaveTextContent('12:00');
    });
});
