import { describe, it, expect, vi, beforeEach, type Mock } from 'vitest';
import api from '@/lib/api';
import {
    createWorkLog,
    createWorkLogBulk,
    previewWorkLogRecalculation,
    updateWorkLog,
    deleteWorkLog,
} from '@/lib/api/v2/work-logs';
import { fromV2WorkLog, fromV2RecalculatePreview, toV2WorkLogInput } from '@/lib/api/v2/adapters';
import type { WorkLogV2, WorkLogRecalculatePreviewV2 } from '@/lib/api/v2/types';
import type { WorkLogBulkCreate, WorkLogCreate } from '@/lib/types';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = api as unknown as { get: Mock; post: Mock; put: Mock; delete: Mock };

const extraData = {
    datos: { horas: 2 },
    opciones: { coordinacion: true },
    client: 'Cliente Demo',
    group_id: 'g-1',
};

const calculationSnapshot = {
    tarifa_base: 40,
    tramos: [{ desde: 0, hasta: 2, precio: 20 }],
};

const workLogV2: WorkLogV2 = {
    id: 'wl-1',
    user_id: 'u-1',
    company_id: 'c-1',
    type: 'particular',
    start_date: '2026-01-15',
    end_date: '2026-01-15',
    start_time: '09:00:00',
    end_time: '11:00:00',
    duration: 2,
    extra_data: extraData,
    description: 'Clase',
    net_amount: 40,
    gross_amount: 45,
    group_id: 'g-1',
    warnings: [
        { code: 'OVERLAP', message: 'Solapado', conflicting_log_ids: ['wl-0'], user_id: 'u-1' },
    ],
    calculation_snapshot: calculationSnapshot,
    created_at: '2026-01-15T08:00:00',
    updated_at: '2026-01-15T08:00:00',
};

// #758: crear, editar y previsualizar no lanzan el toast global; el dialogo muestra el error.
const SILENT = { meta: { silent: true } };

describe('API v2 work-logs client', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe('createWorkLog', () => {
        it('POSTs snake_case to /v2/work-logs and returns camelCase with extraData intact', async () => {
            const input: WorkLogCreate = {
                type: 'particular',
                companyId: 'c-1',
                userId: 'u-1',
                startDate: '2026-01-15',
                endDate: '2026-01-15',
                startTime: '09:00:00',
                endTime: '11:00:00',
                description: 'Clase',
                extraData,
            };
            mockedApi.post.mockResolvedValue({ data: workLogV2 } as any);

            const result = await createWorkLog(input);

            expect(mockedApi.post).toHaveBeenCalledWith('/v2/work-logs', {
                type: 'particular',
                company_id: 'c-1',
                user_id: 'u-1',
                start_date: '2026-01-15',
                end_date: '2026-01-15',
                start_time: '09:00:00',
                end_time: '11:00:00',
                description: 'Clase',
                extra_data: extraData,
            }, SILENT);
            expect(result.userId).toBe('u-1');
            expect(result.companyId).toBe('c-1');
            expect(result.startDate).toBe('2026-01-15');
            expect(result.netAmount).toBe(40);
            expect(result.grossAmount).toBe(45);
            expect(result.groupId).toBe('g-1');
            expect(result.extraData).toEqual(extraData);
            expect(result.calculationSnapshot).toEqual(calculationSnapshot);
            expect(result).not.toHaveProperty('extra_data');
            expect(result).not.toHaveProperty('net_amount');
        });

        it('converts warnings to camelCase (conflictingLogIds, userId)', async () => {
            mockedApi.post.mockResolvedValue({ data: workLogV2 } as any);

            const result = await createWorkLog({
                type: 'particular',
                companyId: 'c-1',
                userId: 'u-1',
                startDate: '2026-01-15',
                endDate: '2026-01-15',
            });

            expect(result.warnings).toEqual([
                { code: 'OVERLAP', message: 'Solapado', conflictingLogIds: ['wl-0'], userId: 'u-1' },
            ]);
        });
    });

    describe('createWorkLogBulk', () => {
        it('POSTs user_ids to /v2/work-logs/bulk and returns the first created log in camelCase', async () => {
            const input: WorkLogBulkCreate = {
                type: 'tutorial',
                companyId: 'c-1',
                startDate: '2026-01-15',
                endDate: '2026-01-16',
                userIds: ['u-1', 'u-2'],
                extraData,
            };
            mockedApi.post.mockResolvedValue({ data: workLogV2 } as any);

            const result = await createWorkLogBulk(input);

            expect(mockedApi.post).toHaveBeenCalledWith('/v2/work-logs/bulk', {
                type: 'tutorial',
                company_id: 'c-1',
                start_date: '2026-01-15',
                end_date: '2026-01-16',
                user_ids: ['u-1', 'u-2'],
                extra_data: extraData,
            }, SILENT);
            expect(result.id).toBe('wl-1');
            expect(result.warnings?.[0].conflictingLogIds).toEqual(['wl-0']);
        });
    });

    describe('updateWorkLog', () => {
        it('PUTs a partial snake_case body to /v2/work-logs/:id', async () => {
            mockedApi.put.mockResolvedValue({ data: { ...workLogV2, description: 'Updated' } } as any);

            const result = await updateWorkLog('wl-1', { description: 'Updated' });

            expect(mockedApi.put).toHaveBeenCalledWith('/v2/work-logs/wl-1?apply_to_group=false', {
                description: 'Updated',
            }, SILENT);
            expect(result.description).toBe('Updated');
        });

        it('adds recalculate_with_current_rates=true when requested', async () => {
            mockedApi.put.mockResolvedValue({ data: workLogV2 } as any);

            await updateWorkLog('wl-1', { startDate: '2026-02-01' }, true, { recalculateWithCurrentRates: true });

            expect(mockedApi.put).toHaveBeenCalledWith(
                '/v2/work-logs/wl-1?apply_to_group=true&recalculate_with_current_rates=true',
                { start_date: '2026-02-01' },
                SILENT
            );
        });

        it('omits recalculate_with_current_rates when the flag is false', async () => {
            mockedApi.put.mockResolvedValue({ data: workLogV2 } as any);

            await updateWorkLog('wl-1', {}, false, { recalculateWithCurrentRates: false });

            expect(mockedApi.put).toHaveBeenCalledWith('/v2/work-logs/wl-1?apply_to_group=false', {}, SILENT);
        });

        it('converts extraData in the partial body and keeps its content intact', async () => {
            mockedApi.put.mockResolvedValue({ data: workLogV2 } as any);

            await updateWorkLog('wl-1', { extraData: { datos: { horas: 3 } } });

            expect(mockedApi.put).toHaveBeenCalledWith('/v2/work-logs/wl-1?apply_to_group=false', {
                extra_data: { datos: { horas: 3 } },
            }, SILENT);
        });
    });

    describe('previewWorkLogRecalculation', () => {
        const previewV2: WorkLogRecalculatePreviewV2 = {
            work_log_id: 'wl-1',
            current_net_amount: 40,
            current_gross_amount: 45,
            current_duration: 2,
            new_net_amount: 60,
            new_gross_amount: 68,
            new_duration: 2,
            apply_to_group: true,
            group_count: 2,
            current_group_net_amount: 80,
            current_group_gross_amount: 90,
            new_group_net_amount: 120,
            new_group_gross_amount: 136,
        };

        it('POSTs to /v2/work-logs/:id/recalculate-preview with query flags and returns camelCase', async () => {
            mockedApi.post.mockResolvedValue({ data: previewV2 } as any);

            const result = await previewWorkLogRecalculation(
                'wl-1',
                { type: 'tutorial', startDate: '2026-01-15' },
                true,
                { recalculateWithCurrentRates: true }
            );

            expect(mockedApi.post).toHaveBeenCalledWith(
                '/v2/work-logs/wl-1/recalculate-preview?apply_to_group=true&recalculate_with_current_rates=true',
                { type: 'tutorial', start_date: '2026-01-15' },
                SILENT
            );
            expect(result).toEqual({
                workLogId: 'wl-1',
                currentNetAmount: 40,
                currentGrossAmount: 45,
                currentDuration: 2,
                newNetAmount: 60,
                newGrossAmount: 68,
                newDuration: 2,
                applyToGroup: true,
                groupCount: 2,
                currentGroupNetAmount: 80,
                currentGroupGrossAmount: 90,
                newGroupNetAmount: 120,
                newGroupGrossAmount: 136,
            });
        });

        it('defaults recalculate_with_current_rates to true and sends an empty body', async () => {
            mockedApi.post.mockResolvedValue({ data: previewV2 } as any);

            await previewWorkLogRecalculation('wl-1');

            expect(mockedApi.post).toHaveBeenCalledWith(
                '/v2/work-logs/wl-1/recalculate-preview?apply_to_group=false&recalculate_with_current_rates=true',
                {},
                SILENT
            );
        });
    });

    describe('deleteWorkLog', () => {
        it('DELETEs /v2/work-logs/:id', async () => {
            mockedApi.delete.mockResolvedValue({ data: { ok: true } } as any);

            await deleteWorkLog('wl-1');

            expect(mockedApi.delete).toHaveBeenCalledWith('/v2/work-logs/wl-1');
        });
    });
});

describe('API v2 work-logs adapters', () => {
    it('toV2WorkLogInput converts only top-level keys and keeps extraData content', () => {
        const body = toV2WorkLogInput({
            companyId: 'c-1',
            extraData: { group_id: 'g-1', datos: { hora_inicio: 9 } },
            userIds: ['u-1'],
        });

        expect(body).toEqual({
            company_id: 'c-1',
            extra_data: { group_id: 'g-1', datos: { hora_inicio: 9 } },
            user_ids: ['u-1'],
        });
    });

    it('fromV2WorkLog converts top-level keys and warnings, keeping extra_data and calculation_snapshot intact', () => {
        const log = fromV2WorkLog(workLogV2);

        expect(log.extraData).toEqual(extraData);
        expect(log.calculationSnapshot).toEqual(calculationSnapshot);
        expect(log.warnings).toEqual([
            { code: 'OVERLAP', message: 'Solapado', conflictingLogIds: ['wl-0'], userId: 'u-1' },
        ]);
    });

    it('fromV2WorkLog does not add warnings when the key is absent', () => {
        const withoutWarnings: Partial<WorkLogV2> = { ...workLogV2 };
        delete withoutWarnings.warnings;
        const log = fromV2WorkLog(withoutWarnings as WorkLogV2);

        expect(log).not.toHaveProperty('warnings');
    });

    it('fromV2RecalculatePreview converts top-level keys to camelCase', () => {
        const preview = fromV2RecalculatePreview({
            work_log_id: 'wl-1',
            current_net_amount: 1,
            current_gross_amount: 2,
            current_duration: 3,
            new_net_amount: 4,
            new_gross_amount: 5,
            new_duration: 6,
            apply_to_group: false,
            group_count: 1,
        });

        expect(preview).toEqual({
            workLogId: 'wl-1',
            currentNetAmount: 1,
            currentGrossAmount: 2,
            currentDuration: 3,
            newNetAmount: 4,
            newGrossAmount: 5,
            newDuration: 6,
            applyToGroup: false,
            groupCount: 1,
        });
    });
});
