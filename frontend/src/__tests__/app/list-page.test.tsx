import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import ListPage from '@/app/(app)/list/page';
import api from '@/lib/api';

// Issue #325: la lista de turnos debe leer /api/v2/work-logs (la ruta v1 /work-logs esta retirada).
// Los IDs se generan en cada ejecucion; ninguna credencial literal en este fichero.
const ids = vi.hoisted(() => ({
    user: crypto.randomUUID(),
    company: crypto.randomUUID(),
}));

const authState = vi.hoisted(() => ({
    current: { user: null as any, loading: false },
}));

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => authState.current,
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
    usePathname: () => '/list',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/lib/api', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/lib/api')>()),
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        patch: vi.fn(),
        delete: vi.fn(),
    },
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn().mockResolvedValue(null),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: () => ({
        isPlatformAdmin: false,
        isReadOnlyView: false,
        role: 'worker',
        isManaged: false,
        canCreateWorkLog: false,
        canEditWorkLog: () => false,
        canManageMembers: false,
        canInviteMembers: false,
        canToggleMemberStatus: () => false,
        canEditCompany: false,
        canEditRates: () => false,
    }),
}));

vi.mock('@/components/work-log/details-dialog', () => ({
    WorkLogDetailsDialog: () => null,
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: () => null,
}));

vi.mock('@/components/work-log/export-dialog', () => ({
    ExportLogsDialog: () => null,
}));

vi.mock('@/components/ui/filter-bar', () => ({
    FilterBar: () => null,
}));

const mockedGet = vi.mocked(api.get);

/** URL de la llamada: primer argumento de api.get (cadena, puede llevar query string). */
const urlOf = (call: unknown[]) => String(call[0]);

/** company_id de la llamada, en la query string o en config.params. */
const companyIdOf = (call: unknown[]) => {
    const url = urlOf(call);
    const fromUrl = new URL(url, 'http://local').searchParams.get('company_id');
    const cfg = call[1] as { params?: Record<string, unknown> } | undefined;
    return fromUrl ?? (cfg?.params?.company_id as string | undefined) ?? null;
};

describe('Lista de turnos (ListPage)', () => {
    beforeEach(() => {
        authState.current = {
            user: {
                id: ids.user,
                activeCompanyId: ids.company,
                activeRole: 'worker',
                isPlatformAdmin: false,
                role: 'user',
            },
            loading: false,
        };
        mockedGet.mockReset();
    });

    it('(#325) pide los turnos a /v2/work-logs de la empresa activa, nunca a la ruta v1 /work-logs', async () => {
        mockedGet.mockResolvedValue({ data: [], headers: { 'x-total-count': '0' } } as any);
        render(<ListPage />);

        await waitFor(() => expect(mockedGet).toHaveBeenCalled());

        const workLogCalls = mockedGet.mock.calls.filter((call) => urlOf(call).includes('work-logs'));
        expect(workLogCalls.length).toBeGreaterThan(0);

        // La ruta v1 retirada no debe pedirse en ningun caso
        for (const call of workLogCalls) {
            expect(urlOf(call)).not.toMatch(/^\/work-logs(\?|$)/);
        }

        // La ruta v2 es la que se usa, con company_id de la empresa activa
        const v2Calls = workLogCalls.filter((call) => /^\/v2\/work-logs(\?|$)/.test(urlOf(call)));
        expect(v2Calls.length).toBeGreaterThan(0);
        expect(companyIdOf(v2Calls[0])).toBe(ids.company);
    });

    it('(#325) con cero turnos muestra el estado vacio y no muestra alerta de error', async () => {
        mockedGet.mockResolvedValue({ data: [], headers: { 'x-total-count': '0' } } as any);
        render(<ListPage />);

        expect(await screen.findByText('No se han encontrado registros.')).toBeInTheDocument();
        expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('(#325) si la carga de turnos falla, muestra la alerta de error en la tabla', async () => {
        mockedGet.mockRejectedValue({ response: { status: 500, data: {} } });
        render(<ListPage />);

        expect(await screen.findByRole('alert')).toHaveTextContent('No se pudieron cargar los turnos.');
        expect(screen.queryByText('No se han encontrado registros.')).not.toBeInTheDocument();
    });
});
