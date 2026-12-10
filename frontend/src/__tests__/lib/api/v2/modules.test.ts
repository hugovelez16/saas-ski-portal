import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import {
    createSubscription,
    getModule,
    getSubscriptions,
    updateSubscription,
} from '@/lib/api/v2/modules';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

const moduleV2 = {
    id: 'm-1',
    code_name: 'reservas',
    name: 'Reservas',
    description: null,
    is_active: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-02T00:00:00Z',
};

describe('Modules API v2 Client', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('getSubscriptions should GET /v2/modules/subscriptions with mapped snake_case parameters', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: [] });
        await getSubscriptions({ moduleId: 'm-1' });
        expect(mockedApi.get).toHaveBeenCalledWith('/v2/modules/subscriptions', { params: { module_id: 'm-1' } });
    });

    it('getSubscriptions should GET /v2/modules/subscriptions without arguments', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: [] });
        await getSubscriptions();
        expect(mockedApi.get).toHaveBeenCalledWith('/v2/modules/subscriptions', { params: {} });
    });

    it('getSubscriptions should return camelCase subscriptions with embedded module and company', async () => {
        (mockedApi.get as any).mockResolvedValue({
            data: [
                {
                    id: 's-1',
                    module_id: 'm-1',
                    company_id: 'c-1',
                    status: 'active',
                    expires_at: null,
                    notes: 'nota',
                    created_at: '2026-01-01T00:00:00Z',
                    updated_at: '2026-01-02T00:00:00Z',
                    module: moduleV2,
                    company: { id: 'c-1', name: 'Escuela', is_active: true },
                },
            ],
        });
        const [sub] = await getSubscriptions();
        expect(sub).toEqual({
            id: 's-1',
            moduleId: 'm-1',
            companyId: 'c-1',
            status: 'active',
            expiresAt: null,
            notes: 'nota',
            createdAt: '2026-01-01T00:00:00Z',
            updatedAt: '2026-01-02T00:00:00Z',
            module: {
                id: 'm-1',
                codeName: 'reservas',
                name: 'Reservas',
                description: null,
                isActive: true,
                createdAt: '2026-01-01T00:00:00Z',
                updatedAt: '2026-01-02T00:00:00Z',
            },
            company: { id: 'c-1', name: 'Escuela', isActive: true },
        });
    });

    it('getModule should GET /v2/admin/modules/:id and return camelCase', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: moduleV2 });
        const res = await getModule('m-1');
        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/modules/m-1');
        expect(res.name).toBe('Reservas');
        expect(res.codeName).toBe('reservas');
        expect(res.isActive).toBe(true);
    });

    it('createSubscription should POST snake_case body and return camelCase', async () => {
        (mockedApi.post as any).mockResolvedValue({
            data: {
                id: 's-2',
                module_id: 'm-1',
                company_id: 'c-1',
                status: 'trial',
                expires_at: '2027-01-01T00:00:00Z',
                notes: null,
                created_at: '2026-01-01T00:00:00Z',
                updated_at: '2026-01-01T00:00:00Z',
                module: null,
                company: null,
            },
        });
        const res = await createSubscription({
            moduleId: 'm-1',
            companyId: 'c-1',
            status: 'trial',
            expiresAt: '2027-01-01T00:00:00Z',
        });
        expect(mockedApi.post).toHaveBeenCalledWith('/v2/admin/modules/subscriptions', {
            module_id: 'm-1',
            company_id: 'c-1',
            status: 'trial',
            expires_at: '2027-01-01T00:00:00Z',
        });
        expect(res.moduleId).toBe('m-1');
        expect(res.companyId).toBe('c-1');
        expect(res.expiresAt).toBe('2027-01-01T00:00:00Z');
        expect(res.module).toBeNull();
        expect(res.company).toBeNull();
    });

    it('updateSubscription should PUT /v2/admin/modules/subscriptions/:id with snake_case body', async () => {
        (mockedApi.put as any).mockResolvedValue({ data: {} });
        await updateSubscription('sub-1', { status: 'cancelled' });
        expect(mockedApi.put).toHaveBeenCalledWith('/v2/admin/modules/subscriptions/sub-1', { status: 'cancelled' });
    });

    it('updateSubscription should send expiresAt null as expires_at null', async () => {
        (mockedApi.put as any).mockResolvedValue({ data: {} });
        await updateSubscription('sub-1', { expiresAt: null });
        expect(mockedApi.put).toHaveBeenCalledWith('/v2/admin/modules/subscriptions/sub-1', { expires_at: null });
        const body = (mockedApi.put as any).mock.calls[0][1];
        expect(body).toHaveProperty('expires_at', null);
    });
});
