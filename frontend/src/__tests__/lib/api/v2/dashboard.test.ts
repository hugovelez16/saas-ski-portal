import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import { getCompanyDashboardSummary } from '@/lib/api/v2/dashboard';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

const v2Response = {
    company_id: 'c-1',
    company_name: 'Escuela Norte',
    start_date: '2026-09-01',
    end_date: '2026-09-30',
    period_metrics: {
        total_hours: 10,
        total_net: 200,
        total_gross: 250,
        unique_days: 2,
        total_logs: 5,
        active_members_count: 2,
    },
    today_metrics: {
        today_hours: 4,
        today_logs_count: 2,
        today_active_members_count: 1,
        today_active_members: [
            { user_id: 'u-1', first_name: 'Ana', last_name: 'Lopez', email: 'ana@b.c', role: 'manager', hours: 4, logs_count: 2 },
        ],
    },
    type_breakdown: [
        { type: 'particular', label: 'Particular', unit: 'h', hours: 10, net: 200, gross: 250, count: 5 },
    ],
    daily_breakdown: [
        { date: '2026-09-01', day_of_week: 1, day_name: 'Martes', hours: 6, net: 120, gross: 150, count: 3 },
    ],
    workers_summary: [
        {
            user_id: 'u-1',
            first_name: 'Ana',
            last_name: 'Lopez',
            email: 'ana@b.c',
            role: 'manager',
            sort_order: 2,
            is_active: false,
            total_hours: 10,
            total_net: 200,
            total_gross: 250,
            unique_days: 2,
            logs_count: 5,
            types_breakdown: { particular: 10 },
        },
    ],
};

describe('getCompanyDashboardSummary (v2)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('llama a /v2/companies/{id}/dashboard-summary con start_date y end_date cuando vienen', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: v2Response });

        await getCompanyDashboardSummary('c-1', { startDate: '2026-09-01', endDate: '2026-09-30' });

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/companies/c-1/dashboard-summary', {
            params: { start_date: '2026-09-01', end_date: '2026-09-30' },
        });
    });

    it('no envia start_date ni end_date cuando no vienen', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: v2Response });

        await getCompanyDashboardSummary('c-1');

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/companies/c-1/dashboard-summary', { params: {} });
    });

    it('envia solo el extremo de rango que viene', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: v2Response });

        await getCompanyDashboardSummary('c-1', { endDate: '2026-09-30' });

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/companies/c-1/dashboard-summary', {
            params: { end_date: '2026-09-30' },
        });
    });

    it('adapta la respuesta completa de snake_case a camelCase', async () => {
        (mockedApi.get as any).mockResolvedValue({ data: v2Response });

        const result = await getCompanyDashboardSummary('c-1', { startDate: '2026-09-01', endDate: '2026-09-30' });

        expect(result).toEqual({
            companyId: 'c-1',
            companyName: 'Escuela Norte',
            startDate: '2026-09-01',
            endDate: '2026-09-30',
            periodMetrics: {
                totalHours: 10,
                totalNet: 200,
                totalGross: 250,
                uniqueDays: 2,
                totalLogs: 5,
                activeMembersCount: 2,
            },
            todayMetrics: {
                todayHours: 4,
                todayLogsCount: 2,
                todayActiveMembersCount: 1,
                todayActiveMembers: [
                    { userId: 'u-1', firstName: 'Ana', lastName: 'Lopez', email: 'ana@b.c', role: 'manager', hours: 4, logsCount: 2 },
                ],
            },
            typeBreakdown: [
                { type: 'particular', label: 'Particular', unit: 'h', hours: 10, net: 200, gross: 250, count: 5 },
            ],
            dailyBreakdown: [
                { date: '2026-09-01', dayOfWeek: 1, dayName: 'Martes', hours: 6, net: 120, gross: 150, count: 3 },
            ],
            workersSummary: [
                {
                    userId: 'u-1',
                    firstName: 'Ana',
                    lastName: 'Lopez',
                    email: 'ana@b.c',
                    role: 'manager',
                    sortOrder: 2,
                    isActive: false,
                    totalHours: 10,
                    totalNet: 200,
                    totalGross: 250,
                    uniqueDays: 2,
                    logsCount: 5,
                    typesBreakdown: { particular: 10 },
                },
            ],
        });
    });
});
