import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import { getUserRates } from '@/lib/api/settings';

vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);
// Tipo del mock sin la firma sobrecargada de axios, para poder resolver por URL.
const mockedGet = mockedApi.get as unknown as ReturnType<typeof vi.fn>;

// URLs pedidas por GET, sin depender de si se pasa configuracion (p. ej. `meta.silent`).
const requestedUrls = () => mockedGet.mock.calls.map((call) => call[0]);

// Respuesta v2 (snake_case) de GET /v2/companies/{id}/members/me (R-ACC-106).
const memberMeV2 = (companyId: string, userId: string, ratesConfig: Record<string, unknown>) => ({
    user_id: userId,
    company_id: companyId,
    role: 'worker',
    is_active: true,
    sort_order: 0,
    rates_config: ratesConfig,
    is_gross: true,
    settings: {},
    joined_at: '2026-01-10T09:00:00Z',
    updated_at: '2026-01-11T09:00:00Z',
    user: {
        id: userId,
        email: 'trabajador@example.test',
        first_name: 'Trabajador',
        last_name: 'Prueba',
        is_active: true,
    },
});

const httpError = (status: number) => Object.assign(new Error(`HTTP ${status}`), { response: { status } });

let userId: string;
let companyA: string;
let companyB: string;

// Resuelve GET segun la URL: /v2/me siempre responde al usuario; el resto sale de `routes`.
const mockGetRoutes = (routes: Record<string, () => unknown>) => {
    mockedGet.mockImplementation(async (url: string) => {
        if (url === '/v2/me') {
            return {
                data: {
                    id: userId,
                    email: 'trabajador@example.test',
                    first_name: 'Trabajador',
                    last_name: 'Prueba',
                    is_active: true,
                },
            };
        }
        const route = routes[url];
        if (!route) throw httpError(404);
        return route();
    });
};

beforeEach(() => {
    vi.clearAllMocks();
    userId = crypto.randomUUID();
    companyA = crypto.randomUUID();
    companyB = crypto.randomUUID();
});

describe('getUserRates (R-ACC-106: el worker lee su propia membresia)', () => {
    it('con companyId pide GET /v2/companies/{id}/members/me y devuelve la membresia en camelCase', async () => {
        // R-ACC-106: la lectura de tarifas propias usa el endpoint de membresia propia.
        const ratesConfig = { particular: { base_rate: 25, tax_overrides: {} }, plus_noche: { base_rate: 10, tax_overrides: {} } };
        mockGetRoutes({
            [`/v2/companies/${companyA}/members/me`]: () => ({ data: memberMeV2(companyA, userId, ratesConfig) }),
        });

        const result = await getUserRates(companyA);

        expect(requestedUrls()).toContain(`/v2/companies/${companyA}/members/me`);
        expect(result).toHaveLength(1);
        expect(result[0]).toMatchObject({
            userId,
            companyId: companyA,
            isGross: true,
            settings: {},
            ratesConfig,
        });
        expect(result[0]).not.toHaveProperty('user_id');
        expect(result[0]).not.toHaveProperty('rates_config');
    });

    it('sin companyId lista las empresas en /v2/me/companies y pide members/me de cada una', async () => {
        // R-ACC-106: sin empresa activa se obtienen las membresias propias de todas las empresas del usuario.
        const ratesA = { particular: { base_rate: 25, tax_overrides: {} } };
        const ratesB = { particular: { base_rate: 30, tax_overrides: {} } };
        mockGetRoutes({
            '/v2/me/companies': () => ({
                data: [
                    { id: companyA, name: 'Escuela A', role: 'worker' },
                    { id: companyB, name: 'Escuela B', role: 'worker' },
                ],
            }),
            [`/v2/companies/${companyA}/members/me`]: () => ({ data: memberMeV2(companyA, userId, ratesA) }),
            [`/v2/companies/${companyB}/members/me`]: () => ({ data: memberMeV2(companyB, userId, ratesB) }),
        });

        const result = await getUserRates();

        expect(requestedUrls()).toEqual(
            expect.arrayContaining([
                '/v2/me/companies',
                `/v2/companies/${companyA}/members/me`,
                `/v2/companies/${companyB}/members/me`,
            ])
        );
        expect(result.map((m) => m.companyId).sort()).toEqual([companyA, companyB].sort());
        expect(result.find((m) => m.companyId === companyB)?.ratesConfig).toEqual(ratesB);
    });

    it('sin companyId omite la empresa que responde 403 sin romper el resto', async () => {
        // R-ACC-33: una empresa ajena o sin acceso responde 403 y no debe tumbar la lectura de las demas.
        const ratesA = { particular: { base_rate: 25, tax_overrides: {} } };
        mockGetRoutes({
            '/v2/me/companies': () => ({
                data: [
                    { id: companyA, name: 'Escuela A', role: 'worker' },
                    { id: companyB, name: 'Escuela B', role: 'worker' },
                ],
            }),
            [`/v2/companies/${companyA}/members/me`]: () => ({ data: memberMeV2(companyA, userId, ratesA) }),
            [`/v2/companies/${companyB}/members/me`]: () => {
                throw httpError(403);
            },
        });

        const result = await getUserRates();

        expect(result).toHaveLength(1);
        expect(result[0].companyId).toBe(companyA);
        expect(result[0].ratesConfig).toEqual(ratesA);
    });

    it('si /members/me falla con error del servidor devuelve [] sin lanzar', async () => {
        // R-ACC-106: un fallo de lectura no debe propagar excepcion a la pantalla de tarifas.
        mockGetRoutes({
            [`/v2/companies/${companyA}/members/me`]: () => {
                throw httpError(500);
            },
        });

        await expect(getUserRates(companyA)).resolves.toEqual([]);
    });

    it('tras guardar y recargar devuelve ratesConfig con tarifa base y plus ya guardados, no vacio', async () => {
        // R-ACC-106 y R-TAR-05: al recargar, la membresia propia conserva base_rate 25 y el plus 10.
        const savedRates = {
            particular: { base_rate: 25, tax_overrides: {} },
            plus_noche: { base_rate: 10, tax_overrides: {} },
        };
        mockGetRoutes({
            [`/v2/companies/${companyA}/members/me`]: () => ({ data: memberMeV2(companyA, userId, savedRates) }),
        });

        const result = await getUserRates(companyA);

        expect(result).toHaveLength(1);
        const rates = result[0].ratesConfig as Record<string, { base_rate: number }>;
        expect(rates).not.toEqual({});
        expect(rates.particular.base_rate).toBe(25);
        expect(rates.plus_noche.base_rate).toBe(10);
    });
});
