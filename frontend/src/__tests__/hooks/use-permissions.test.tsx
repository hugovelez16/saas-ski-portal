import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { usePermissions } from '@/hooks/use-permissions';
import { getCompany } from '@/lib/api/companies';
import type { CompanyResponse } from '@/lib/types';

const authState = vi.hoisted(() => ({ user: null as any }));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: authState.user }),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

const mockedGetCompany = vi.mocked(getCompany);

const makeWrapper = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Wrapper({ children }: { children: ReactNode }) {
        return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    }
    return Wrapper;
};

const company = (over: Partial<CompanyResponse> = {}): CompanyResponse => ({
    id: 'c1',
    name: 'Empresa',
    taxConfig: { social_security: 0, irpf_base: 0 },
    createdAt: '',
    updatedAt: '',
    ...over,
} as CompanyResponse);

const baseUser = { id: 'u-self', email: 'x@x.com', role: 'user', isPlatformAdmin: false, activeCompanyId: 'c1' };

describe('usePermissions', () => {
    beforeEach(() => {
        mockedGetCompany.mockReset();
        mockedGetCompany.mockResolvedValue(company());
    });

    it('platform admin sin rol de empresa puede todo', () => {
        authState.user = { ...baseUser, role: 'admin', isPlatformAdmin: true, activeRole: null };
        const { result } = renderHook(() => usePermissions(company()), { wrapper: makeWrapper() });

        expect(result.current.isPlatformAdmin).toBe(true);
        expect(result.current.role).toBe('platform_admin');
        expect(result.current.canManageMembers).toBe(true);
        expect(result.current.canInviteMembers).toBe(true);
        expect(result.current.canToggleMemberStatus('worker')).toBe(true);
        expect(result.current.canToggleMemberStatus('manager')).toBe(true);
        expect(result.current.canEditCompany).toBe(true);
        expect(result.current.canCreateWorkLog).toBe(true);
        expect(result.current.canEditRates('u-otro')).toBe(true);
        expect(result.current.canEditWorkLog({ userId: 'u-otro' })).toBe(true);
    });

    it('manager edita tarifas de su equipo pero no gestiona miembros ni empresa', () => {
        authState.user = { ...baseUser, activeRole: 'manager' };
        const { result } = renderHook(() => usePermissions(company()), { wrapper: makeWrapper() });

        expect(result.current.role).toBe('manager');
        expect(result.current.canEditRates('u-equipo')).toBe(true);
        expect(result.current.canEditWorkLog({ userId: 'u-equipo' })).toBe(true);
        expect(result.current.canCreateWorkLog).toBe(true);
        expect(result.current.canManageMembers).toBe(false);
        expect(result.current.canInviteMembers).toBe(true);
        expect(result.current.canToggleMemberStatus('worker')).toBe(true);
        expect(result.current.canToggleMemberStatus('manager')).toBe(false);
        expect(result.current.canEditCompany).toBe(false);
    });

    it('worker en empresa autonoma solo edita lo propio', () => {
        authState.user = { ...baseUser, activeRole: 'worker' };
        const { result } = renderHook(() => usePermissions(company({ isManaged: false })), { wrapper: makeWrapper() });

        expect(result.current.role).toBe('worker');
        expect(result.current.isManaged).toBe(false);
        expect(result.current.canCreateWorkLog).toBe(true);
        expect(result.current.canEditRates('u-self')).toBe(true);
        expect(result.current.canEditRates('u-otro')).toBe(false);
        expect(result.current.canEditWorkLog({ userId: 'u-self' })).toBe(true);
        expect(result.current.canEditWorkLog({ userId: 'u-otro' })).toBe(false);
        expect(result.current.canManageMembers).toBe(false);
        expect(result.current.canInviteMembers).toBe(false);
        expect(result.current.canToggleMemberStatus('worker')).toBe(false);
    });

    it('worker en empresa gestionada no puede registrar ni editar', () => {
        authState.user = { ...baseUser, activeRole: 'worker' };
        const { result } = renderHook(() => usePermissions(company({ isManaged: true })), { wrapper: makeWrapper() });

        expect(result.current.isManaged).toBe(true);
        expect(result.current.canCreateWorkLog).toBe(false);
        expect(result.current.canEditRates('u-self')).toBe(false);
        expect(result.current.canEditWorkLog({ userId: 'u-self' })).toBe(false);
    });

    it('platform admin en vista de solo lectura tiene todos los can* en false', () => {
        authState.user = {
            ...baseUser,
            role: 'admin',
            isPlatformAdmin: true,
            activeRole: 'worker',
            isReadOnlyView: true,
        };
        const { result } = renderHook(() => usePermissions(company({ isManaged: false })), { wrapper: makeWrapper() });

        expect(result.current.isReadOnlyView).toBe(true);
        expect(result.current.canCreateWorkLog).toBe(false);
        expect(result.current.canEditWorkLog({ userId: 'u-self' })).toBe(false);
        expect(result.current.canManageMembers).toBe(false);
        expect(result.current.canInviteMembers).toBe(false);
        expect(result.current.canToggleMemberStatus('worker')).toBe(false);
        expect(result.current.canToggleMemberStatus('manager')).toBe(false);
        expect(result.current.canEditCompany).toBe(false);
        expect(result.current.canEditRates('u-self')).toBe(false);
    });

    // R-ACC-26 / "ver como": el PA que actua como manager pierde la identidad de PA en el hook
    it('platform admin en ver como manager se comporta como manager de solo lectura', () => {
        authState.user = {
            ...baseUser,
            role: 'admin',
            isPlatformAdmin: true,
            activeRole: 'manager',
            viewAs: 'manager',
            isReadOnlyView: true,
        };
        const { result } = renderHook(() => usePermissions(company({ isManaged: false })), { wrapper: makeWrapper() });

        expect(result.current.isPlatformAdmin).toBe(false);
        expect(result.current.role).toBe('manager');
        expect(result.current.canCreateWorkLog).toBe(false);
        expect(result.current.canEditWorkLog({ userId: 'u-otro' })).toBe(false);
        expect(result.current.canManageMembers).toBe(false);
        expect(result.current.canInviteMembers).toBe(false);
        expect(result.current.canToggleMemberStatus('worker')).toBe(false);
        expect(result.current.canToggleMemberStatus('manager')).toBe(false);
        expect(result.current.canEditCompany).toBe(false);
        expect(result.current.canEditRates('u-otro')).toBe(false);
    });

    // R-ACC-26: sin "ver como" el PA conserva todos sus permisos (sin cambios)
    it('platform admin sin viewAs ni activeRole sigue siendo platform admin', () => {
        authState.user = { ...baseUser, role: 'admin', isPlatformAdmin: true, viewAs: null };
        const { result } = renderHook(() => usePermissions(company()), { wrapper: makeWrapper() });

        expect(result.current.isPlatformAdmin).toBe(true);
        expect(result.current.role).toBe('platform_admin');
        expect(result.current.canEditCompany).toBe(true);
    });

    it('sin empresa pasada usa la empresa activa de getCompany', async () => {
        authState.user = { ...baseUser, activeRole: 'worker' };
        mockedGetCompany.mockResolvedValue(company({ id: 'c1', isManaged: true }));
        const { result } = renderHook(() => usePermissions(), { wrapper: makeWrapper() });

        await waitFor(() => expect(result.current.isManaged).toBe(true));
        expect(mockedGetCompany).toHaveBeenCalledWith('c1');
        expect(result.current.canCreateWorkLog).toBe(false);
    });

    it('con empresa pasada no consulta getCompany', () => {
        authState.user = { ...baseUser, activeRole: 'manager' };
        renderHook(() => usePermissions(company()), { wrapper: makeWrapper() });

        expect(mockedGetCompany).not.toHaveBeenCalled();
    });

    // Issue #338: el alta de turno requiere al menos un tipo de turno activo en la empresa
    describe('hasActiveWorkLogTypes (#338)', () => {
        const worklogCompany = (worklogDefinitions: Record<string, any> | undefined) =>
            company({ worklogDefinitions } as Partial<CompanyResponse>);

        it('es true cuando la empresa pasada tiene un tipo activo', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            const { result } = renderHook(
                () =>
                    usePermissions(
                        worklogCompany({
                            clase: { label: 'Clase', unit: 'hours', options: [], is_active: true },
                        }),
                    ),
                { wrapper: makeWrapper() },
            );

            expect(result.current.hasActiveWorkLogTypes).toBe(true);
        });

        // R-EMP-41: un tipo desactivado no cuenta como alta posible
        it('es false cuando todos los tipos de la empresa pasada estan inactivos', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            const { result } = renderHook(
                () =>
                    usePermissions(
                        worklogCompany({
                            antiguo: { label: 'Antiguo', unit: 'hours', options: [], is_active: false },
                        }),
                    ),
                { wrapper: makeWrapper() },
            );

            expect(result.current.hasActiveWorkLogTypes).toBe(false);
        });

        // #338: sin definiciones no hay fallback a "particular"
        it('es false cuando la empresa pasada no tiene definiciones', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            const { result } = renderHook(() => usePermissions(worklogCompany(undefined)), {
                wrapper: makeWrapper(),
            });

            expect(result.current.hasActiveWorkLogTypes).toBe(false);
        });

        it('es true cuando la empresa activa cargada por getCompany tiene un tipo activo', async () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            mockedGetCompany.mockResolvedValue(
                company({
                    worklogDefinitions: {
                        viaje: { label: 'Viaje', unit: 'days', options: [], is_active: true },
                    },
                } as Partial<CompanyResponse>),
            );
            const { result } = renderHook(() => usePermissions(), { wrapper: makeWrapper() });

            await waitFor(() => expect(result.current.hasActiveWorkLogTypes).toBe(true));
        });

        // #338: mientras la empresa no esta cargada no se ofrece el alta
        it('es false mientras la empresa activa aun no esta cargada', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            mockedGetCompany.mockReturnValue(new Promise(() => {}));
            const { result } = renderHook(() => usePermissions(), { wrapper: makeWrapper() });

            expect(result.current.hasActiveWorkLogTypes).toBe(false);
        });
    });

    // Issue #466: edicion de tipos de turno y pluses. Reglas de referencia: R-ACC-71 (empresa autonoma)
    // y R-ACC-72 (el manager edita worklog_definitions de su empresa activa).
    describe('canEditWorklogDefinitions (#466)', () => {
        const withFlags = (over: Record<string, unknown>) =>
            company(over as Partial<CompanyResponse>);

        it('manager puede editar los tipos de turno', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            const { result } = renderHook(() => usePermissions(withFlags({ isManaged: true })), {
                wrapper: makeWrapper(),
            });

            expect(result.current.canEditWorklogDefinitions).toBe(true);
        });

        it('PA actuando puede editar los tipos de turno', () => {
            authState.user = { ...baseUser, role: 'admin', isPlatformAdmin: true, activeRole: null };
            const { result } = renderHook(() => usePermissions(withFlags({ isManaged: true })), {
                wrapper: makeWrapper(),
            });

            expect(result.current.canEditWorklogDefinitions).toBe(true);
        });

        // R-ACC-71 + #466: worker de empresa autonoma unico miembro activo
        it('worker en empresa autonoma con un unico miembro activo puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canEditWorklogDefinitions).toBe(true);
        });

        // #466: con mas de un miembro activo el worker autonomo no edita los tipos
        it('worker en empresa autonoma con varios miembros activos no puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: false })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        // #466: indicador ausente o desconocido (undefined o null) cuenta como no confirmado
        it('worker con hasSingleActiveMember undefined no puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(() => usePermissions(withFlags({ isManaged: false })), {
                wrapper: makeWrapper(),
            });

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        it('worker con hasSingleActiveMember null no puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: null })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        // R-ACC-70: en empresa gestionada el worker es espectador aunque sea unico miembro
        it('worker en empresa gestionada no puede editar aunque sea unico miembro activo', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: true, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        it('worker sin empresa pasada no puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(() => usePermissions(null), { wrapper: makeWrapper() });

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        // Vista de solo lectura: ningun can* activo
        it('manager en vista de solo lectura no puede editar', () => {
            authState.user = { ...baseUser, activeRole: 'manager', isReadOnlyView: true };
            const { result } = renderHook(() => usePermissions(withFlags({ isManaged: false })), {
                wrapper: makeWrapper(),
            });

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });

        it('PA en vista de solo lectura no puede editar', () => {
            authState.user = {
                ...baseUser,
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: 'worker',
                isReadOnlyView: true,
            };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canEditWorklogDefinitions).toBe(false);
        });
    });

    describe('canRenameCompany (#495)', () => {
        const withFlags = (over: Record<string, unknown>) =>
            company(over as Partial<CompanyResponse>);

        // R-EMP-07: el PA puede renombrar cualquier empresa que esta actuando
        it('PA actuando puede renombrar la empresa', () => {
            authState.user = { ...baseUser, role: 'admin', isPlatformAdmin: true, activeRole: null };
            const { result } = renderHook(() => usePermissions(withFlags({ isManaged: true })), {
                wrapper: makeWrapper(),
            });

            expect(result.current.canRenameCompany).toBe(true);
        });

        // R-EMP-07 + #495: worker unico miembro de empresa autonoma (no gestionada)
        it('worker en empresa autonoma con un unico miembro activo puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(true);
        });

        // R-EMP-07: el manager no renombra la empresa aunque sea autonoma con un unico miembro
        it('manager en empresa autonoma con un unico miembro activo no puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'manager' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });

        // R-EMP-07: en empresa gestionada el worker no renombra aunque sea unico miembro
        it('worker en empresa gestionada no puede renombrar aunque sea unico miembro activo', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: true, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });

        // #466/#495: con mas de un miembro activo el worker autonomo no renombra
        it('worker en empresa autonoma con varios miembros activos no puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: false })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });

        // #466/#495: indicador null cuenta como no confirmado
        it('worker con hasSingleActiveMember null no puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: null })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });

        it('worker sin empresa pasada no puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'worker' };
            const { result } = renderHook(() => usePermissions(null), { wrapper: makeWrapper() });

            expect(result.current.canRenameCompany).toBe(false);
        });

        // Vista de solo lectura: ningun can* activo
        it('worker en empresa autonoma unica en vista de solo lectura no puede renombrar', () => {
            authState.user = { ...baseUser, activeRole: 'worker', isReadOnlyView: true };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });

        it('PA en vista de solo lectura no puede renombrar', () => {
            authState.user = {
                ...baseUser,
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: 'worker',
                isReadOnlyView: true,
            };
            const { result } = renderHook(
                () => usePermissions(withFlags({ isManaged: false, hasSingleActiveMember: true })),
                { wrapper: makeWrapper() },
            );

            expect(result.current.canRenameCompany).toBe(false);
        });
    });
});
