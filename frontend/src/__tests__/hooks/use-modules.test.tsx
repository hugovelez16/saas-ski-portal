import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { useModules } from '@/hooks/useModules';
import { getMyModules } from '@/lib/api/v2/modules';

const authState = vi.hoisted(() => ({ user: null as any }));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: authState.user }),
}));

vi.mock('@/lib/api/v2/modules', () => ({
    getMyModules: vi.fn(),
}));

const mockedGetMyModules = vi.mocked(getMyModules);

const makeWrapper = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Wrapper({ children }: { children: ReactNode }) {
        return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    }
    return Wrapper;
};

const baseUser = { id: 'u-pa', email: 'pa@x.com', role: 'admin', isPlatformAdmin: true, activeCompanyId: 'c1' };

describe('useModules con platform admin', () => {
    beforeEach(() => {
        mockedGetMyModules.mockReset();
        mockedGetMyModules.mockResolvedValue([]);
    });

    // R-ACC-26 / "ver como": el PA en modo manager accede a los modulos como el manager de la empresa,
    // no con el bypass de platform admin.
    it('platform admin en ver como manager no tiene modulos que no tenga la empresa', async () => {
        authState.user = { ...baseUser, activeRole: 'manager', viewAs: 'manager', isReadOnlyView: true };
        const { result } = renderHook(() => useModules(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isLoading).toBe(false));
        expect(mockedGetMyModules).toHaveBeenCalledWith('c1');
        expect(result.current.hasModule('x')).toBe(false);
    });

    // R-ACC-26: sin "ver como" el platform admin conserva el acceso total a modulos (sin cambios)
    it('platform admin sin viewAs tiene acceso a cualquier modulo', async () => {
        authState.user = { ...baseUser, viewAs: null };
        const { result } = renderHook(() => useModules(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isLoading).toBe(false));
        expect(result.current.hasModule('x')).toBe(true);
    });
});
