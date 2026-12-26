import { describe, it, expect, vi, beforeEach, type Mock } from 'vitest';
import api from '@/lib/api';
import { previewMissingExtras, applyMissingExtras } from '@/lib/api/v2/missing-extras';
import type { MissingExtrasRecalculation } from '@/lib/api/v2/missing-extras';

// Issue #564: recalculo de turnos con un plus marcado sin importe.
// Contrato: POST .../members/{user_id}/work-logs/recalculate-missing-extras[/preview], cuerpo snake_case, respuesta camelCase.

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = api as unknown as { get: Mock; post: Mock; put: Mock; delete: Mock };

const COMPANY_ID = 'c-1';
const USER_ID = 'u-1';
const PERIOD = { startDate: '2026-01-01', endDate: '2026-01-31' };

const BASE_URL = `/v2/companies/${COMPANY_ID}/members/${USER_ID}/work-logs/recalculate-missing-extras`;

// Respuesta del backend (snake_case) con dos turnos. Importes distintos para comprobar cada campo.
const wireResponse = {
    items: [
        {
            work_log_id: 'wl-1',
            type: 'tarde',
            start_date: '2026-01-10',
            end_date: '2026-01-10',
            extras: ['nocturnidad'],
            current_net_amount: 36,
            current_gross_amount: 40,
            new_net_amount: 50,
            new_gross_amount: 55,
        },
        {
            work_log_id: 'wl-2',
            type: 'particular',
            start_date: '2026-01-20',
            end_date: '2026-01-20',
            extras: ['coordinacion', 'nocturnidad'],
            current_net_amount: 18,
            current_gross_amount: 20,
            new_net_amount: 27,
            new_gross_amount: 30,
        },
    ],
    count: 2,
    pending_count: 1,
    current_gross_total: 60,
    new_gross_total: 85,
};

const expectedCamel: MissingExtrasRecalculation = {
    items: [
        {
            workLogId: 'wl-1',
            type: 'tarde',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            extras: ['nocturnidad'],
            currentNetAmount: 36,
            currentGrossAmount: 40,
            newNetAmount: 50,
            newGrossAmount: 55,
        },
        {
            workLogId: 'wl-2',
            type: 'particular',
            startDate: '2026-01-20',
            endDate: '2026-01-20',
            extras: ['coordinacion', 'nocturnidad'],
            currentNetAmount: 18,
            currentGrossAmount: 20,
            newNetAmount: 27,
            newGrossAmount: 30,
        },
    ],
    count: 2,
    pendingCount: 1,
    currentGrossTotal: 60,
    newGrossTotal: 85,
};

describe('API v2 missing-extras client', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe('previewMissingExtras', () => {
        // R-TAR-30 / contrato #564: vista previa por POST al endpoint /preview con fechas en snake_case
        it('POSTs the period in snake_case to the /preview endpoint', async () => {
            mockedApi.post.mockResolvedValue({ data: wireResponse } as any);

            await previewMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(mockedApi.post).toHaveBeenCalledTimes(1);
            expect(mockedApi.post).toHaveBeenCalledWith(`${BASE_URL}/preview`, {
                start_date: '2026-01-01',
                end_date: '2026-01-31',
            });
        });

        // Contrato: respuesta convertida a camelCase, sin claves snake_case
        it('returns the recalculation converted to camelCase', async () => {
            mockedApi.post.mockResolvedValue({ data: wireResponse } as any);

            const result = await previewMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(result).toEqual(expectedCamel);
            expect(result).not.toHaveProperty('pending_count');
            expect(result).not.toHaveProperty('current_gross_total');
            expect(result.items[0]).not.toHaveProperty('work_log_id');
            expect(result.items[0]).not.toHaveProperty('current_net_amount');
        });

        // R-TAR-30: no hay total neto en la respuesta
        it('does not expose a net total (R-TAR-30)', async () => {
            mockedApi.post.mockResolvedValue({ data: wireResponse } as any);

            const result = await previewMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(result).not.toHaveProperty('currentNetTotal');
            expect(result).not.toHaveProperty('newNetTotal');
        });
    });

    describe('applyMissingExtras', () => {
        // Contrato #564: aplicar por POST al endpoint base (sin /preview) con el mismo cuerpo
        it('POSTs the period in snake_case to the apply endpoint (without /preview)', async () => {
            mockedApi.post.mockResolvedValue({ data: wireResponse } as any);

            await applyMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(mockedApi.post).toHaveBeenCalledTimes(1);
            expect(mockedApi.post).toHaveBeenCalledWith(BASE_URL, {
                start_date: '2026-01-01',
                end_date: '2026-01-31',
            });
        });

        // Contrato: misma forma de respuesta que la vista previa
        it('returns the same camelCase shape as the preview', async () => {
            mockedApi.post.mockResolvedValue({ data: wireResponse } as any);

            const result = await applyMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(result).toEqual(expectedCamel);
        });

        // Contrato: count 0 se devuelve tal cual (sin items)
        it('converts an empty result with count 0', async () => {
            mockedApi.post.mockResolvedValue({
                data: {
                    items: [],
                    count: 0,
                    pending_count: 0,
                    current_gross_total: 0,
                    new_gross_total: 0,
                },
            } as any);

            const result = await applyMissingExtras(COMPANY_ID, USER_ID, PERIOD);

            expect(result).toEqual({
                items: [],
                count: 0,
                pendingCount: 0,
                currentGrossTotal: 0,
                newGrossTotal: 0,
            });
        });

        // Contrato: errores (422 fechas invalidas, 403, 404) se propagan al llamador
        it('propagates API errors to the caller', async () => {
            const error = { response: { status: 422, data: { detail: 'Rango de fechas no valido' } } };
            mockedApi.post.mockRejectedValue(error);

            await expect(applyMissingExtras(COMPANY_ID, USER_ID, PERIOD)).rejects.toBe(error);
        });
    });
});
