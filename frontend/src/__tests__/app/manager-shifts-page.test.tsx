import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ManagerShiftsPage from '@/app/(app)/manager/shifts/page';
import api from '@/lib/api';

// Issue #325: Turnos y Partes del manager debe leer /api/v2/work-logs (la ruta v1 /work-logs esta retirada).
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

vi.mock('@/lib/api/companies', () => ({
    getCompaniesDetailed: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/components/ui/filter-bar', () => ({
    FilterBar: () => null,
}));

vi.mock('@/components/work-log/work-logs-table', () => ({
    WorkLogsTable: () => null,
}));

const mockedGet = vi.mocked(api.get);

/** URL de la llamada: primer argumento de api.get (cadena, puede llevar query string). */
const urlOf = (call: unknown[]) => String(call[0]);

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

describe('Turnos y Partes del manager (ManagerShiftsPage)', () => {
    beforeEach(() => {
        authState.current = {
            user: {
                id: ids.user,
                activeCompanyId: ids.company,
                activeRole: 'manager',
                isPlatformAdmin: false,
                role: 'user',
            },
            loading: false,
        };
        mockedGet.mockReset();
        mockedGet.mockResolvedValue({ data: [], headers: { 'x-total-count': '0' } } as any);
    });

    it('(#325) pide los turnos a /v2/work-logs y nunca a /work-logs (ruta v1 retirada)', async () => {
        render(<ManagerShiftsPage />, { wrapper });

        await waitFor(() => expect(mockedGet).toHaveBeenCalled());

        const urls = mockedGet.mock.calls.map(urlOf);
        for (const url of urls) {
            expect(url).not.toMatch(/^\/work-logs(\?|$)/);
        }
        expect(urls.some((url) => /^\/v2\/work-logs(\?|$)/.test(url))).toBe(true);
    });

    it('(#325) la llamada v2 filtra por la empresa activa', async () => {
        render(<ManagerShiftsPage />, { wrapper });

        await waitFor(() => expect(mockedGet).toHaveBeenCalled());

        const [url, config] = mockedGet.mock.calls[0] as unknown[];
        const companyIdFromUrl = new URL(String(url), 'http://local').searchParams.get('company_id');
        const companyIdFromParams = (config as { params?: Record<string, unknown> } | undefined)?.params?.company_id;
        expect(companyIdFromUrl ?? companyIdFromParams).toBe(ids.company);
    });
});
