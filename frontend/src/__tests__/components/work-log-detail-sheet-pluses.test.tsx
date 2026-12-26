import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { WorkLogDetailSheet } from '@/components/work-log/work-log-detail-sheet';
import { usePermissions } from '@/hooks/use-permissions';
import { formatCurrency } from '@/lib/utils';
import type { Company, WorkLog } from '@/lib/types';

// Issue #548: desglose de pluses en el detalle del turno, a partir de calculationSnapshot.display_lines.
// Solo se muestra en empresas autonomas (donde se ve el importe).

// formatCurrency usa U+00A0 antes del euro; Testing Library normaliza el DOM a espacio normal.
const money = (n: number) => formatCurrency(n);

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(),
}));

const mockedUsePermissions = vi.mocked(usePermissions);

afterEach(cleanup);

const company = {
    id: 'c-1',
    name: 'Escuela Test',
    taxConfig: {},
    worklogDefinitions: {
        particular: {
            label: 'Clase particular',
            unit: 'hours',
            fields: ['alumno'],
            options: [],
        },
    },
    createdAt: '',
    updatedAt: '',
} as unknown as Company;

const LINEAS_BASE = [
    { type: 'income', label: 'Tarifa base: 2 x 20.00€', value: 40 },
    { type: 'subtotal', label: 'Subtotal', value: 40 },
    { type: 'total', label: 'Total', value: 40 },
];

const makeLog = (over: Partial<WorkLog> = {}): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: 'u-1',
        companyId: 'c-1',
        type: 'particular',
        startDate: '2026-12-09',
        endDate: '2026-12-09',
        startTime: '09:00',
        endTime: '11:00',
        durationHours: 2,
        netAmount: 40,
        grossAmount: 40,
        extraData: {
            datos: { alumno: 'Ana Lopez' },
            opciones: { nocturnidad: true, dieta: true },
        },
        description: null,
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

const setPermissions = (opts: { isManaged: boolean; canEdit: boolean }) => {
    mockedUsePermissions.mockReturnValue({
        isManaged: opts.isManaged,
        role: 'worker',
        canEditWorkLog: vi.fn(() => opts.canEdit),
    } as unknown as ReturnType<typeof usePermissions>);
};

const renderSheet = (log: WorkLog) =>
    render(<WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} />);

describe('WorkLogDetailSheet desglose de pluses (#548)', () => {
    beforeEach(() => {
        mockedUsePermissions.mockReset();
    });

    // #548: los pluses de display_lines se muestran en una seccion "Desglose de pluses".
    it('muestra la seccion Desglose de pluses con las lineas extra del snapshot', () => {
        setPermissions({ isManaged: false, canEdit: false });
        renderSheet(
            makeLog({
                calculationSnapshot: {
                    display_lines: [
                        ...LINEAS_BASE,
                        { type: 'extra', label: 'Plus nocturnidad: 2 x 15.00€ = 30.00€', value: 30 },
                        { type: 'extra', label: 'Plus dieta: fijo 10.00€', value: 10 },
                    ],
                },
            } as Partial<WorkLog>),
        );

        expect(screen.getByText('Desglose de pluses')).toBeInTheDocument();
        expect(screen.getByText('Plus nocturnidad: 2 x 15.00€ = 30.00€')).toBeInTheDocument();
        expect(screen.getByText('Plus dieta: fijo 10.00€')).toBeInTheDocument();
    });

    // #548: snapshot antiguo con linea "Extra: dieta" (sin cantidad) se muestra con su importe.
    it('snapshot antiguo muestra la linea extra con su importe formateado', () => {
        setPermissions({ isManaged: false, canEdit: false });
        renderSheet(
            makeLog({
                calculationSnapshot: {
                    display_lines: [...LINEAS_BASE, { type: 'extra', label: 'Extra: dieta', value: 10 }],
                },
            } as Partial<WorkLog>),
        );

        expect(screen.getByText('Extra: dieta')).toBeInTheDocument();
        expect(screen.getAllByText(money(10), { normalizer: (text) => text }).length).toBeGreaterThan(0);
    });

    // #548: sin lineas extra en display_lines no aparece la seccion.
    it('sin lineas extra no muestra Desglose de pluses', () => {
        setPermissions({ isManaged: false, canEdit: false });
        renderSheet(
            makeLog({
                calculationSnapshot: { display_lines: [...LINEAS_BASE] },
            } as Partial<WorkLog>),
        );

        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.queryByText('Desglose de pluses')).not.toBeInTheDocument();
    });

    // #548: en empresa gestionada no se muestran importes, tampoco el desglose de pluses.
    it('en empresa gestionada no muestra Desglose de pluses', () => {
        setPermissions({ isManaged: true, canEdit: false });
        renderSheet(
            makeLog({
                calculationSnapshot: {
                    display_lines: [
                        ...LINEAS_BASE,
                        { type: 'extra', label: 'Plus nocturnidad: 2 x 15.00€ = 30.00€', value: 30 },
                    ],
                },
            } as Partial<WorkLog>),
        );

        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.queryByText('Desglose de pluses')).not.toBeInTheDocument();
    });
});
