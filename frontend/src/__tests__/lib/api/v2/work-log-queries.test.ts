import { describe, it, expect, vi, beforeEach } from 'vitest';

// Mock the api module
vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

import api from '@/lib/api';
import {
    getWorkLogs,
    getWorkLogsPage,
    getAllWorkLogs,
    getWorkLogSummary,
    getWorkLogReport,
    getAllWorkLogReport,
    getBillingSummary,
} from '@/lib/api/v2/work-log-queries';

const mockedApi = vi.mocked(api);

/** Filas en forma snake_case, tal como llegan de /v2/work-logs. */
const rowsOf = (from: number, count: number) =>
    Array.from({ length: count }, (_, i) => ({
        id: `wl-${from + i}`, user_id: 'u-1', company_id: 'c-1', type: 'particular',
        start_date: '2026-01-05', end_date: '2026-01-05', extra_data: { datos: { horas: 2 } },
        net_amount: 10, gross_amount: 12,
    }));

const snakeSummary = {
    start_date: '2026-01-01',
    end_date: '2026-01-31',
    // Issue #339: totales de dias trabajados y turnos fijos; desglose por tipo con unidad
    totals: { logs_count: 2, total_hours: 4, total_days: 1, fixed_count: 0, total_net: 80, total_gross: 100, unique_days: 1, active_users: 1 },
    by_type: [{ type: 'particular', unit: 'hours', logs_count: 2, hours: 4, net: 80, gross: 100 }],
    by_day: [{ date: '2026-01-05', logs_count: 2, hours: 4, net: 80, gross: 100 }],
    by_user: [{ user_id: 'u-1', first_name: 'Ana', last_name: 'Lopez', email: 'ana@example.com', logs_count: 2, hours: 4, net: 80, gross: 100, unique_days: 1 }],
};

const camelSummary = {
    startDate: '2026-01-01',
    endDate: '2026-01-31',
    totals: { logsCount: 2, totalHours: 4, totalDays: 1, fixedCount: 0, totalNet: 80, totalGross: 100, uniqueDays: 1, activeUsers: 1 },
    byType: [{ type: 'particular', unit: 'hours', logsCount: 2, hours: 4, net: 80, gross: 100 }],
    byDay: [{ date: '2026-01-05', logsCount: 2, hours: 4, net: 80, gross: 100 }],
    byUser: [{ userId: 'u-1', firstName: 'Ana', lastName: 'Lopez', email: 'ana@example.com', logsCount: 2, hours: 4, net: 80, gross: 100, uniqueDays: 1 }],
};

describe('Work Logs API Client (v2)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe('getWorkLogsPage', () => {
        it('should GET /v2/work-logs and return camelCase items and the total from X-Total-Count', async () => {
            (mockedApi.get as any).mockResolvedValue({
                data: rowsOf(0, 2),
                headers: { 'x-total-count': '1234' },
            });

            const result = await getWorkLogsPage({ companyId: 'c-1', limit: 50, skip: 100 });

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs', {
                params: {
                    company_id: 'c-1',
                    user_id: undefined,
                    start_date: undefined,
                    end_date: undefined,
                    limit: 50,
                    skip: 100,
                },
            });
            expect(result.items).toHaveLength(2);
            expect(result.items[0]).toEqual(expect.objectContaining({
                id: 'wl-0',
                userId: 'u-1',
                companyId: 'c-1',
                startDate: '2026-01-05',
                netAmount: 10,
                grossAmount: 12,
                extraData: { datos: { horas: 2 } },
            }));
            expect(result.items[0]).not.toHaveProperty('user_id');
            expect(result.total).toBe(1234);
        });

        it('should throw when the X-Total-Count header is missing', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: [], headers: {} });

            await expect(getWorkLogsPage({ companyId: 'c-1' })).rejects.toThrow(
                'Cabecera X-Total-Count ausente en la respuesta de /v2/work-logs'
            );
        });
    });

    describe('getAllWorkLogs', () => {
        it('should page in chunks of 500 until the total is reached', async () => {
            (mockedApi.get as any)
                .mockResolvedValueOnce({ data: rowsOf(0, 500), headers: { 'x-total-count': '1200' } })
                .mockResolvedValueOnce({ data: rowsOf(500, 500), headers: { 'x-total-count': '1200' } })
                .mockResolvedValueOnce({ data: rowsOf(1000, 200), headers: { 'x-total-count': '1200' } });

            const result = await getAllWorkLogs({ companyId: 'c-1', startDate: '2026-01-01', endDate: '2026-01-31' });

            expect(result).toHaveLength(1200);
            expect(mockedApi.get).toHaveBeenCalledTimes(3);
            expect(mockedApi.get).toHaveBeenNthCalledWith(1, '/v2/work-logs', {
                params: expect.objectContaining({ company_id: 'c-1', start_date: '2026-01-01', end_date: '2026-01-31', limit: 500, skip: 0 }),
            });
            expect(mockedApi.get).toHaveBeenNthCalledWith(2, '/v2/work-logs', {
                params: expect.objectContaining({ limit: 500, skip: 500 }),
            });
            expect(mockedApi.get).toHaveBeenNthCalledWith(3, '/v2/work-logs', {
                params: expect.objectContaining({ limit: 500, skip: 1000 }),
            });
        });

        it('should stop after one request when the total fits in one page', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: rowsOf(0, 3), headers: { 'x-total-count': '3' } });

            const result = await getAllWorkLogs({ companyId: 'c-1' });

            expect(result).toHaveLength(3);
            expect(mockedApi.get).toHaveBeenCalledTimes(1);
        });

        it('should return an empty list without extra requests when there are no rows', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: [], headers: { 'x-total-count': '0' } });

            const result = await getAllWorkLogs({ companyId: 'c-1' });

            expect(result).toEqual([]);
            expect(mockedApi.get).toHaveBeenCalledTimes(1);
        });

        it('should throw a clear error instead of truncating when total exceeds maxRows', async () => {
            (mockedApi.get as any).mockResolvedValueOnce({ data: rowsOf(0, 500), headers: { 'x-total-count': '5000' } });

            await expect(getAllWorkLogs({ companyId: 'c-1' }, { maxRows: 700 })).rejects.toThrow('maximo 700');
            expect(mockedApi.get).toHaveBeenCalledTimes(1);
        });

        it('should throw with the default maxRows of 20000 when the total is above it', async () => {
            (mockedApi.get as any).mockResolvedValueOnce({ data: rowsOf(0, 500), headers: { 'x-total-count': '20001' } });

            await expect(getAllWorkLogs({ companyId: 'c-1' })).rejects.toThrow('maximo 20000');
            expect(mockedApi.get).toHaveBeenCalledTimes(1);
        });

        it('should honour a custom pageSize', async () => {
            (mockedApi.get as any)
                .mockResolvedValueOnce({ data: rowsOf(0, 100), headers: { 'x-total-count': '150' } })
                .mockResolvedValueOnce({ data: rowsOf(100, 50), headers: { 'x-total-count': '150' } });

            const result = await getAllWorkLogs({ companyId: 'c-1' }, { pageSize: 100 });

            expect(result).toHaveLength(150);
            expect(mockedApi.get).toHaveBeenNthCalledWith(2, '/v2/work-logs', {
                params: expect.objectContaining({ limit: 100, skip: 100 }),
            });
        });
    });

    describe('getWorkLogSummary', () => {
        it('should GET /v2/work-logs/summary with snake_case params and return camelCase', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: snakeSummary });

            const result = await getWorkLogSummary({
                companyId: 'c-1',
                userId: 'u-1',
                startDate: '2026-01-01',
                endDate: '2026-01-31',
            });

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs/summary', {
                params: {
                    company_id: 'c-1',
                    user_id: 'u-1',
                    start_date: '2026-01-01',
                    end_date: '2026-01-31',
                },
            });
            expect(result).toEqual(camelSummary);
        });
    });

    describe('getWorkLogReport & getAllWorkLogReport', () => {
        it('should GET /v2/work-logs/reports with snake_case params and adapt items and summary', async () => {
            (mockedApi.get as any).mockResolvedValue({
                data: { items: rowsOf(0, 2), total: 2, summary: snakeSummary },
            });

            const result = await getWorkLogReport({
                companyId: 'c-1',
                userId: 'u-1',
                startDate: '2026-01-01',
                endDate: '2026-01-31',
                includeLogs: false,
            });

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs/reports', {
                params: {
                    company_id: 'c-1',
                    user_id: 'u-1',
                    start_date: '2026-01-01',
                    end_date: '2026-01-31',
                    skip: undefined,
                    limit: undefined,
                    include_logs: false,
                },
            });
            expect(result.items[0].userId).toBe('u-1');
            expect(result.summary).toEqual(camelSummary);
        });

        it('should page /v2/work-logs/reports in getAllWorkLogReport when total exceeds pageSize', async () => {
            (mockedApi.get as any)
                .mockResolvedValueOnce({ data: { items: rowsOf(0, 2), total: 3, summary: snakeSummary } })
                .mockResolvedValueOnce({ data: { items: rowsOf(2, 1), total: 3, summary: snakeSummary } });

            const result = await getAllWorkLogReport(
                { companyId: 'c-1', startDate: '2026-01-01', endDate: '2026-01-31' },
                { pageSize: 2 }
            );

            expect(mockedApi.get).toHaveBeenCalledTimes(2);
            expect(result.items).toHaveLength(3);
            expect(result.items[2].id).toBe('wl-2');
            expect(result.total).toBe(3);
            expect(result.summary).toEqual(camelSummary);
        });
    });

    describe('getBillingSummary', () => {
        it('should GET /v2/work-logs/billing-summary and convert each row to camelCase', async () => {
            (mockedApi.get as any).mockResolvedValue({
                data: [{ user_id: 'u-1', first_name: 'Ana', last_name: 'Lopez', email: 'ana@example.com', type: 'particular', total_hours: 4, total_net: 80, total_gross: 100, unique_days: 1, logs_count: 2, is_active: true, user_total_net: 80 }],
            });

            const result = await getBillingSummary({ companyId: 'c-1', startDate: '2026-01-01', endDate: '2026-01-31' });

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs/billing-summary', {
                params: { company_id: 'c-1', start_date: '2026-01-01', end_date: '2026-01-31' },
            });
            expect(result).toEqual([{ userId: 'u-1', firstName: 'Ana', lastName: 'Lopez', email: 'ana@example.com', type: 'particular', totalHours: 4, totalNet: 80, totalGross: 100, uniqueDays: 1, logsCount: 2, isActive: true, userTotalNet: 80 }]);
        });
    });

    describe('getWorkLogs', () => {
        it('should call /v2/work-logs with no params when none provided', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: [] });

            const result = await getWorkLogs();

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs', {
                params: {
                    company_id: undefined,
                    user_id: undefined,
                    start_date: undefined,
                    end_date: undefined,
                    limit: undefined,
                    skip: undefined,
                },
            });
            expect(result).toEqual([]);
        });

        it('should map camelCase params to snake_case and return adapted rows', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: rowsOf(0, 2) });

            const result = await getWorkLogs({
                companyId: 'comp-1',
                userId: 'user-1',
                startDate: '2026-01-01',
                endDate: '2026-01-31',
                limit: 100,
                skip: 0,
            });

            expect(mockedApi.get).toHaveBeenCalledWith('/v2/work-logs', {
                params: {
                    company_id: 'comp-1',
                    user_id: 'user-1',
                    start_date: '2026-01-01',
                    end_date: '2026-01-31',
                    limit: 100,
                    skip: 0,
                },
            });
            expect(result).toHaveLength(2);
            expect(result[0].userId).toBe('u-1');
        });
    });
});
