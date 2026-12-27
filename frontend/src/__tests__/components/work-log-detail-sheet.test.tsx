import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { WorkLogDetailSheet } from '@/components/work-log/work-log-detail-sheet';
import { usePermissions } from '@/hooks/use-permissions';
import { formatCurrency } from '@/lib/utils';
import type { Company, WorkLog } from '@/lib/types';

// formatCurrency usa U+00A0 antes del euro; Testing Library normaliza el DOM a espacio normal.
const money = (n: number) => formatCurrency(n).replace(/ /g, ' ');

// Issue #302: hoja inferior de detalle de turno (importe solo en autonoma; editar/eliminar con permiso).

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
            fields: ['alumno', 'nivel'],
            options: [
                { name: 'coordinacion', per_unit: false },
                { name: 'nocturno', per_unit: false },
            ],
        },
    },
    createdAt: '',
    updatedAt: '',
} as unknown as Company;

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
        netAmount: 45.5,
        grossAmount: 60,
        extraData: {
            datos: { alumno: 'Ana Lopez', nivel: 'Avanzado' },
            opciones: { coordinacion: true, nocturno: false },
        },
        description: 'Grupo infantil',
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

describe('WorkLogDetailSheet', () => {
    beforeEach(() => {
        mockedUsePermissions.mockReset();
    });

    // Issue #302, contrato WorkLogDetailSheet: autonomo con permiso ve importe y botones.
    it('en autonoma con permiso muestra importe, datos, opciones activas y botones', () => {
        setPermissions({ isManaged: false, canEdit: true });
        const log = makeLog();
        const onEdit = vi.fn();
        const onDelete = vi.fn();
        render(
            <WorkLogDetailSheet
                log={log}
                open
                onOpenChange={vi.fn()}
                company={company}
                onEdit={onEdit}
                onDelete={onDelete}
            />,
        );

        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.getByText('09:00 - 11:00', { exact: false })).toBeInTheDocument();
        expect(screen.getByText('Grupo infantil')).toBeInTheDocument();
        expect(screen.getByText('Ana Lopez')).toBeInTheDocument();
        expect(screen.getByText('Avanzado')).toBeInTheDocument();
        expect(screen.getByText(/coordinacion/i)).toBeInTheDocument();
        expect(screen.queryByText(/nocturno/i)).toBeNull();
        expect(screen.getAllByText(money(45.5)).length).toBeGreaterThan(0);

        const editButton = screen.getByRole('button', { name: 'Editar' });
        const deleteButton = screen.getByRole('button', { name: 'Eliminar' });
        expect(editButton).toHaveClass('min-h-11');
        expect(deleteButton).toHaveClass('min-h-11');
    });

    // Issue #302, contrato WorkLogDetailSheet: los botones llaman a onEdit / onDelete con el turno.
    it('pulsar Editar y Eliminar llama a onEdit y onDelete con el turno', () => {
        setPermissions({ isManaged: false, canEdit: true });
        const log = makeLog();
        const onEdit = vi.fn();
        const onDelete = vi.fn();
        render(
            <WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} onEdit={onEdit} onDelete={onDelete} />,
        );

        fireEvent.click(screen.getByRole('button', { name: 'Editar' }));
        expect(onEdit).toHaveBeenCalledWith(log);
        fireEvent.click(screen.getByRole('button', { name: 'Eliminar' }));
        expect(onDelete).toHaveBeenCalledWith(log);
    });

    // Issue #302, contrato WorkLogDetailSheet: en gestionada el importe no se muestra.
    // Sin permiso de edicion tampoco hay botones, aunque se pasen los callbacks.
    it('en gestionada sin permiso no muestra importe ni botones', () => {
        setPermissions({ isManaged: true, canEdit: false });
        const log = makeLog();
        const { container } = render(
            <WorkLogDetailSheet
                log={log}
                open
                onOpenChange={vi.fn()}
                company={company}
                onEdit={vi.fn()}
                onDelete={vi.fn()}
            />,
        );

        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.queryByText(money(45.5))).toBeNull();
        expect(document.body.textContent).not.toContain('€');
        expect(container.textContent).not.toContain('€');
        expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Eliminar' })).toBeNull();
    });

    // Issue #302, contrato WorkLogDetailSheet: los botones exigen callbacks Y permiso.
    it('sin onEdit / onDelete no muestra botones aunque haya permiso', () => {
        setPermissions({ isManaged: false, canEdit: true });
        render(<WorkLogDetailSheet log={makeLog()} open onOpenChange={vi.fn()} company={company} />);

        expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Eliminar' })).toBeNull();
    });

    // Issue #302, contrato WorkLogDetailSheet: con permiso denegado en autonoma no hay botones.
    it('en autonoma sin permiso de edicion no muestra botones', () => {
        setPermissions({ isManaged: false, canEdit: false });
        render(
            <WorkLogDetailSheet log={makeLog()} open onOpenChange={vi.fn()} company={company} onEdit={vi.fn()} onDelete={vi.fn()} />,
        );

        expect(screen.getAllByText(money(45.5)).length).toBeGreaterThan(0);
        expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Eliminar' })).toBeNull();
    });

    // Issue #302, contrato WorkLogDetailSheet: hoja inferior (side bottom).
    it('se presenta como hoja inferior', () => {
        setPermissions({ isManaged: false, canEdit: false });
        render(<WorkLogDetailSheet log={makeLog()} open onOpenChange={vi.fn()} company={company} />);

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('bottom-0');
    });

    // Issue #302, contrato WorkLogDetailSheet: sin turno no se renderiza nada.
    it('con log null no renderiza contenido', () => {
        setPermissions({ isManaged: false, canEdit: true });
        render(<WorkLogDetailSheet log={null} open onOpenChange={vi.fn()} company={company} />);

        expect(screen.queryByRole('dialog')).toBeNull();
        expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
    });

    // Issue #302, contrato WorkLogDetailSheet: con open=false no se renderiza el contenido.
    it('con open false no renderiza el contenido del turno', () => {
        setPermissions({ isManaged: false, canEdit: true });
        render(<WorkLogDetailSheet log={makeLog()} open={false} onOpenChange={vi.fn()} company={company} />);

        expect(screen.queryByText('Grupo infantil')).toBeNull();
        expect(screen.queryByText('Clase particular')).toBeNull();
    });

    // Issue #554: el aviso de plus sin importe se guarda en calculationSnapshot.missing_extras
    // y se muestra por cada plus afectado en el detalle del turno.
    it('muestra un aviso por cada plus en calculationSnapshot.missing_extras', () => {
        setPermissions({ isManaged: false, canEdit: false });
        const log = makeLog({
            calculationSnapshot: { missing_extras: ['Idioma', 'Nocturnidad'] },
        });
        render(<WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} />);

        expect(
            screen.getByText('El plus Idioma no tiene importe en la tarifa y no se ha sumado al turno'),
        ).toBeInTheDocument();
        expect(
            screen.getByText('El plus Nocturnidad no tiene importe en la tarifa y no se ha sumado al turno'),
        ).toBeInTheDocument();
    });

    // Issue #554: un turno con un solo plus afectado muestra solo su aviso.
    it('con un unico plus afectado muestra el aviso de ese plus', () => {
        setPermissions({ isManaged: false, canEdit: false });
        const log = makeLog({ calculationSnapshot: { missing_extras: ['Idioma'] } });
        render(<WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} />);

        expect(
            screen.getByText('El plus Idioma no tiene importe en la tarifa y no se ha sumado al turno'),
        ).toBeInTheDocument();
        expect(screen.getAllByText(/no tiene importe en la tarifa/)).toHaveLength(1);
    });

    // Issue #554: sin missing_extras en el snapshot no hay aviso.
    it('sin missing_extras en el snapshot no muestra el aviso', () => {
        setPermissions({ isManaged: false, canEdit: false });
        const log = makeLog({ calculationSnapshot: { rate_applied: 27 } });
        render(<WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} />);

        expect(screen.queryByText(/no tiene importe en la tarifa/)).toBeNull();
        expect(screen.queryByText(/no se ha sumado al turno/)).toBeNull();
    });

    // Issue #554: missing_extras vacio no genera aviso.
    it('con missing_extras vacio no muestra el aviso', () => {
        setPermissions({ isManaged: false, canEdit: false });
        const log = makeLog({ calculationSnapshot: { missing_extras: [] } });
        render(<WorkLogDetailSheet log={log} open onOpenChange={vi.fn()} company={company} />);

        expect(screen.queryByText(/no se ha sumado al turno/)).toBeNull();
    });
});
