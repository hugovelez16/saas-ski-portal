import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import {
    getAuditLogs,
    getAuditActions,
    getAuditPurgePreview,
    purgeAuditLogs,
} from '@/lib/api/v2/audit-logs';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

const wireItem = {
    id: 'log-1',
    action: 'company.update',
    created_at: '2026-03-10T10:00:00Z',
    actor_user_id: 'a-1',
    actor_email: 'admin@vesotel.com',
    company_id: 'c-1',
    target_user_id: null,
    target_email: null,
    old_value: { is_active: true },
    new_value: { is_active: false },
    reason: 'Impago',
    extra_data: { source_ip_kind: 'panel' },
};

describe('Audit logs API Client (v2)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('getAuditLogs envia los filtros en snake_case contra /v2/admin/audit-logs', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { total: 0, items: [] } });

        await getAuditLogs({
            companyId: 'c-1',
            actorUserId: 'a-1',
            targetUserId: 't-1',
            action: 'company.update',
            from: '2026-01-01T00:00:00.000Z',
            to: '2026-01-31T23:59:59.999Z',
            limit: 20,
            offset: 40,
        });

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs', {
            params: {
                company_id: 'c-1',
                actor_user_id: 'a-1',
                target_user_id: 't-1',
                action: 'company.update',
                from: '2026-01-01T00:00:00.000Z',
                to: '2026-01-31T23:59:59.999Z',
                limit: 20,
                offset: 40,
            },
        });
    });

    it('getAuditLogs omite los filtros vacios o no informados', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { total: 1, items: [] } });

        const result = await getAuditLogs({ companyId: '', actorUserId: undefined, action: '', limit: 50 });

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs', { params: { limit: 50 } });
        expect(result.total).toBe(1);
    });

    it('getAuditLogs sin parametros no envia query', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { total: 0, items: [] } });

        await getAuditLogs();

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs', { params: {} });
    });

    it('getAuditLogs conserva offset 0 (no es un valor vacio)', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { total: 0, items: [] } });

        await getAuditLogs({ offset: 0 });

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs', { params: { offset: 0 } });
    });

    it('getAuditLogs convierte los campos de primer nivel de snake_case a camelCase', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { total: 1, items: [wireItem] } });

        const result = await getAuditLogs();

        expect(result).toEqual({
            total: 1,
            items: [
                {
                    id: 'log-1',
                    action: 'company.update',
                    createdAt: '2026-03-10T10:00:00Z',
                    actorUserId: 'a-1',
                    actorEmail: 'admin@vesotel.com',
                    companyId: 'c-1',
                    targetUserId: null,
                    targetEmail: null,
                    oldValue: { is_active: true },
                    newValue: { is_active: false },
                    reason: 'Impago',
                    extraData: { source_ip_kind: 'panel' },
                },
            ],
        });
    });

    it('getAuditLogs convierte target_email en targetEmail cuando tiene valor', async () => {
        (mockedApi.get as any).mockResolvedValue({
            data: {
                total: 1,
                items: [{ ...wireItem, target_user_id: 't-1', target_email: 'monitor@example.com' }],
            },
        });

        const result = await getAuditLogs();

        expect(result.items[0].targetUserId).toBe('t-1');
        expect(result.items[0].targetEmail).toBe('monitor@example.com');
    });

    it('getAuditActions hace GET /v2/admin/audit-logs/actions y devuelve la lista', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: ['company.update', 'user.reset_2fa'] });

        const result = await getAuditActions();

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs/actions');
        expect(result).toEqual(['company.update', 'user.reset_2fa']);
    });

    it('getAuditPurgePreview hace GET /v2/admin/audit-logs/purge-preview con before', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: { before: '2026-01-01T00:00:00Z', count: 12 } });

        const result = await getAuditPurgePreview('2026-01-01T00:00:00Z');

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/audit-logs/purge-preview', {
            params: { before: '2026-01-01T00:00:00Z' },
        });
        expect(result).toEqual({ before: '2026-01-01T00:00:00Z', count: 12 });
    });

    it('purgeAuditLogs hace POST /v2/admin/audit-logs/purge con before y reason y mapea la respuesta', async () => {
        (mockedApi.post as any).mockResolvedValue({
            data: { before: '2026-01-01T00:00:00Z', deleted_count: 12, audit_log_id: 'log-99' },
        });

        const result = await purgeAuditLogs({ before: '2026-01-01T00:00:00Z', reason: 'Limpieza' });

        expect(mockedApi.post).toHaveBeenCalledWith('/v2/admin/audit-logs/purge', {
            before: '2026-01-01T00:00:00Z',
            reason: 'Limpieza',
        });
        expect(result).toEqual({
            before: '2026-01-01T00:00:00Z',
            deletedCount: 12,
            auditLogId: 'log-99',
        });
    });
});
