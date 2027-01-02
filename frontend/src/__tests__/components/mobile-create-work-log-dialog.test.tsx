import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MobileCreateWorkLogDialog } from '@/components/mobile/mobile-create-work-log-dialog';

// Spec #822, seccion 5: MobileCreateWorkLogDialog pasa initialDate e initialStartTime a la rama worker.

const captured = vi.hoisted(() => ({ props: null as any }));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: (props: any) => {
        captured.props = props;
        return null;
    },
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(async () => null),
    getCompaniesDetailed: vi.fn(async () => []),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: 'c-1' }, loading: false }),
}));

const user = { id: 'u-1', activeCompanyId: 'c-1' };

beforeEach(() => {
    captured.props = null;
});

describe('MobileCreateWorkLogDialog', () => {
    it('pasa initialDate e initialStartTime al dialogo de alta del worker', () => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        const fecha = new Date(2027, 0, 6, 12);

        render(
            <QueryClientProvider client={client}>
                <MobileCreateWorkLogDialog
                    open
                    onOpenChange={vi.fn()}
                    activeRole="worker"
                    user={user}
                    initialDate={fecha}
                    initialStartTime="10:00"
                />
            </QueryClientProvider>,
        );

        expect(captured.props.initialDate).toBe(fecha);
        expect(captured.props.initialStartTime).toBe('10:00');
    });
});
