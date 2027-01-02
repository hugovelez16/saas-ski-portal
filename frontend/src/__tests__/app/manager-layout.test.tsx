import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import ManagerLayout from '@/app/(app)/manager/layout';
import { NO_ACCESS_MESSAGE } from '@/lib/api';
import { toast } from '@/hooks/use-toast';

// Issue #307: guard de acceso a /manager. Solo entran el manager con rol activo en la empresa
// actual (R-ACC-04, rol activo desde GET /api/v2/me) y el admin de plataforma (isPlatformAdmin
// o role 'admin'); el resto se redirige a /dashboard con aviso. El backend responde 403 a
// quien no alcanza el minimo (R-ACC-23); el guard solo evita pintar la zona.

const authState = vi.hoisted(() => ({
    current: { user: null as any, loading: false, logout: vi.fn() },
}));
const replace = vi.hoisted(() => vi.fn());

vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace }),
}));

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => authState.current,
}));

// Issue #744: un solo sistema de avisos; useToast y toast comparten el mismo mock.
vi.mock('@/hooks/use-toast', () => {
    const toast = vi.fn();
    return { toast, useToast: () => ({ toast, dismiss: vi.fn(), toasts: [] }) };
});

const CHILD_TEXT = 'Contenido de manager';

const renderLayout = () =>
    render(
        <ManagerLayout>
            <p>{CHILD_TEXT}</p>
        </ManagerLayout>,
    );

const setAuth = (user: unknown, loading = false) => {
    authState.current = { user, loading, logout: vi.fn() };
};

describe('ManagerLayout (guard de acceso a /manager)', () => {
    beforeEach(() => {
        replace.mockClear();
        vi.mocked(toast).mockClear();
        setAuth(null);
    });

    it('expone el mensaje de acceso denegado esperado', () => {
        // Issue #307: texto fijo del contrato con api.ts
        expect(NO_ACCESS_MESSAGE).toBe('No tienes acceso a esta página');
    });

    it('worker sin rol manager: no ve el contenido, avisa y redirige a /dashboard sin cerrar sesion', () => {
        // Issue #307: worker no puede entrar en /manager. El guard solo redirige; el 403 del
        // backend para un rol que no alcanza el minimo es R-ACC-23.
        const logout = vi.fn();
        authState.current = {
            user: { id: 'u-worker', activeCompanyId: 'c1', activeRole: 'worker', isManager: false, isPlatformAdmin: false, role: 'user' },
            loading: false,
            logout,
        };

        renderLayout();

        expect(screen.queryByText(CHILD_TEXT)).not.toBeInTheDocument();
        expect(replace).toHaveBeenCalledTimes(1);
        expect(replace).toHaveBeenCalledWith('/dashboard');
        expect(toast).toHaveBeenCalledTimes(1);
        expect(toast).toHaveBeenCalledWith({ title: NO_ACCESS_MESSAGE });
        expect(logout).not.toHaveBeenCalled();
    });

    it('manager activo: renderiza el contenido sin redirigir ni avisar', () => {
        // Issue #307: manager con rol activo entra
        setAuth({ id: 'u-manager', activeCompanyId: 'c1', activeRole: 'manager', isManager: true, role: 'user' });

        renderLayout();

        expect(screen.getByText(CHILD_TEXT)).toBeInTheDocument();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });

    it('administrador de plataforma sin rol activo: entra al contenido', () => {
        // Issue #307: admin de plataforma entra aunque no tenga rol activo
        setAuth({ id: 'u-pa', activeCompanyId: null, activeRole: null, isPlatformAdmin: true, role: 'user' });

        renderLayout();

        expect(screen.getByText(CHILD_TEXT)).toBeInTheDocument();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });

    it('manager de otra empresa con rol activo worker: redirige a /dashboard', () => {
        // Issue #307: isManager no basta; manda el rol activo de la empresa actual (R-ACC-04)
        setAuth({ id: 'u-x', activeCompanyId: 'c2', activeRole: 'worker', isManager: true, role: 'user' });

        renderLayout();

        expect(screen.queryByText(CHILD_TEXT)).not.toBeInTheDocument();
        expect(replace).toHaveBeenCalledWith('/dashboard');
        expect(toast).toHaveBeenCalledWith({ title: NO_ACCESS_MESSAGE });
    });

    it('mientras carga la sesion no renderiza ni redirige', () => {
        // Issue #307: no decidir antes de conocer el usuario
        setAuth({ id: 'u-manager', activeCompanyId: 'c1', activeRole: 'manager', role: 'user' }, true);

        const { container } = renderLayout();

        expect(container).toBeEmptyDOMElement();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });

    it('sin usuario no renderiza ni redirige', () => {
        // Issue #307: sin sesion el layout no decide; la proteccion de sesion es de otra capa
        setAuth(null, false);

        const { container } = renderLayout();

        expect(container).toBeEmptyDOMElement();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });
});
