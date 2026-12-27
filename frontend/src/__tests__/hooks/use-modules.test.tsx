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

// #535: con mustChangePassword la API responde 403 a casi todo, asi que el hook no pide los modulos.
describe('useModules con cambio de contrasena obligatorio (#535)', () => {
    beforeEach(() => {
        mockedGetMyModules.mockReset();
        mockedGetMyModules.mockResolvedValue([]);
    });

    // #535: mientras debe cambiar la contrasena no se llama a getMyModules
    it('con mustChangePassword true no llama a getMyModules', async () => {
        authState.user = {
            id: 'u-worker',
            email: 'ana@test.com',
            role: 'user',
            isPlatformAdmin: false,
            activeRole: 'worker',
            activeCompanyId: 'c1',
            mustChangePassword: true,
        };
        const { result } = renderHook(() => useModules(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isLoading).toBe(false));
        expect(mockedGetMyModules).not.toHaveBeenCalled();
    });

    // #535: una vez cambiada la contrasena (mustChangePassword false) se piden los modulos con normalidad
    it('con mustChangePassword false llama a getMyModules con la empresa activa', async () => {
        authState.user = {
            id: 'u-worker',
            email: 'ana@test.com',
            role: 'user',
            isPlatformAdmin: false,
            activeRole: 'worker',
            activeCompanyId: 'c1',
            mustChangePassword: false,
        };
        const { result } = renderHook(() => useModules(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isLoading).toBe(false));
        expect(mockedGetMyModules).toHaveBeenCalledWith('c1');
    });
});

// #588: el operador suplantado con mustChangePassword no esta obligado a cambiar la contrasena; los modulos se piden.
describe('useModules con suplantacion y cambio de contrasena (#588)', () => {
    beforeEach(() => {
        mockedGetMyModules.mockReset();
        mockedGetMyModules.mockResolvedValue([]);
    });

    // #588: con mustChangePassword true e isImpersonated true SI se llama a getMyModules con la empresa activa
    it('con mustChangePassword true e isImpersonated true llama a getMyModules con la empresa activa', async () => {
        authState.user = {
            id: 'u-worker',
            email: 'ana@test.com',
            role: 'user',
            isPlatformAdmin: false,
            activeRole: 'worker',
            activeCompanyId: 'c1',
            mustChangePassword: true,
            isImpersonated: true,
        };
        const { result } = renderHook(() => useModules(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isLoading).toBe(false));
        expect(mockedGetMyModules).toHaveBeenCalledWith('c1');
    });
});
