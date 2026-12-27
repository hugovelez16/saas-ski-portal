import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import { getDailyReport } from '@/lib/api/v2/daily-report';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

describe('getDailyReport (v2)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('llama a /v2/companies/{id}/daily-report con el parametro date y adapta a camelCase', async () => {
        (mockedApi.get as any).mockResolvedValue({
            data: {
                company_id: 'c-1',
                date: '2026-10-25',
                members: [{ user_id: 'u-1', first_name: 'Ana', last_name: 'Lopez', role: 'manager', is_active: true, sort_order: 2 }],
                work_types: {},
                logs: [],
            },
        });

        const result = await getDailyReport('c-1', '2026-10-25');

        expect(mockedApi.get).toHaveBeenCalledWith('/v2/companies/c-1/daily-report', {
            params: { date: '2026-10-25' },
        });
        expect(result).toEqual({
            companyId: 'c-1',
            date: '2026-10-25',
            members: [{ userId: 'u-1', firstName: 'Ana', lastName: 'Lopez', role: 'manager', isActive: true, sortOrder: 2 }],
            workTypes: {},
            logs: [],
        });
    });

    it('parte diario del worker: logs sin netAmount ni grossAmount y work_types con sus claves intactas', async () => {
        (mockedApi.get as any).mockResolvedValue({
            data: {
                company_id: 'c-1',
                date: '2026-10-25',
                members: [{ user_id: 'u-1', first_name: 'Ana', last_name: 'Lopez', role: 'worker', is_active: true, sort_order: 0 }],
                work_types: {
                    particular_hours: { label: 'Particular', unit: 'hours', is_active: true, options: [{ name: 'a', per_unit: false }] },
                },
                logs: [
                    {
                        id: 'l-1',
                        user_id: 'u-1',
                        company_id: 'c-1',
                        type: 'particular_hours',
                        start_date: '2026-10-25',
                        end_date: '2026-10-25',
                        start_time: '09:00',
                        end_time: '13:00',
                        duration: 4,
                        description: null,
                    },
                ],
            },
        });

        const result = await getDailyReport('c-1', '2026-10-25');
        const log = result.logs[0];

        expect('netAmount' in log).toBe(false);
        expect('grossAmount' in log).toBe(false);
        expect(log).toEqual({
            id: 'l-1',
            userId: 'u-1',
            companyId: 'c-1',
            type: 'particular_hours',
            startDate: '2026-10-25',
            endDate: '2026-10-25',
            startTime: '09:00',
            endTime: '13:00',
            duration: 4,
            description: null,
        });
        expect(Object.keys(result.workTypes)).toEqual(['particular_hours']);
        expect(result.workTypes.particular_hours).toEqual({ label: 'Particular', unit: 'hours', is_active: true, options: [{ name: 'a', per_unit: false }] });
    });
});
