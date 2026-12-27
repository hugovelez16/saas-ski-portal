import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { WorkLogForm } from '@/components/work-log/work-log-form';

// Issue #548: cantidad por plus por unidad en el formulario de turno.
// El turno guarda extraData.cantidades = { [plus]: numero } solo para pluses por unidad activados.
// Sin valor guardado el input muestra la duracion calculada (defaultPlusQuantity).

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: 'c-1', isPlatformAdmin: false } }),
}));

const COMPANY_ID = 'c-1';
const TYPE_KEY = 'viaje';

const viajePorUnidad = {
    label: 'Viaje de grupo',
    unit: 'days',
    options: [
        { name: 'nocturnidad', per_unit: true },
        { name: 'dieta', per_unit: false },
    ],
    is_active: true,
};

const FECHAS = { startDate: '2026-01-10', endDate: '2026-01-12' };

// Wrapper con estado real para que las actualizaciones del formulario se reflejen en el DOM
// y en el estado observable (latest.current).
const renderHarness = (
    worklogDefinitions: Record<string, any>,
    initialFormData: Record<string, any>,
) => {
    const latest: { current: any } = { current: null };
    const setLogType = vi.fn();
    const defs = worklogDefinitions;

    function Harness() {
        const [formData, setFormData] = React.useState<any>(initialFormData);
        latest.current = formData;
        return (
            <WorkLogForm
                formData={formData}
                setFormData={setFormData}
                logType={TYPE_KEY}
                setLogType={setLogType}
                companies={[{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions: defs }]}
                hideCompanySelector
            />
        );
    }

    render(<Harness />);
    return { latest, setLogType };
};

const baseFormData = (opciones: Record<string, boolean>, cantidades?: Record<string, number>) => ({
    companyId: COMPANY_ID,
    ...FECHAS,
    extraData: {
        datos: {},
        opciones,
        ...(cantidades ? { cantidades } : {}),
    },
});

describe('WorkLogForm cantidad por plus por unidad (#548)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // #548: plus por unidad activado muestra su cantidad prellenada con la duracion (3 dias).
    it('plus por unidad activado muestra input de cantidad con la duracion', () => {
        renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: true }),
        );

        const input = screen.getByLabelText('Cantidad de nocturnidad');
        expect(input).toHaveAttribute('type', 'number');
        expect(input).toHaveValue(3);
    });

    // #548: un plus fijo (per_unit false) nunca tiene input de cantidad.
    it('plus fijo no muestra input de cantidad aunque este activado', () => {
        renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: true }),
        );

        expect(screen.queryByLabelText('Cantidad de dieta')).not.toBeInTheDocument();
    });

    // #548: un plus por unidad no activado no muestra input, pero si lo muestra cuando el otro plus por unidad si lo esta.
    it('plus por unidad no activado no muestra su input de cantidad', () => {
        renderHarness(
            {
                [TYPE_KEY]: {
                    ...viajePorUnidad,
                    options: [
                        { name: 'nocturnidad', per_unit: true },
                        { name: 'transporte', per_unit: true },
                    ],
                },
            },
            baseFormData({ nocturnidad: true, transporte: false }),
        );

        // Control positivo: el plus activado si tiene input.
        expect(screen.getByLabelText('Cantidad de nocturnidad')).toHaveValue(3);
        expect(screen.queryByLabelText('Cantidad de transporte')).not.toBeInTheDocument();
    });

    // #548: escribir una cantidad la guarda como numero en extraData.cantidades.
    it('escribir 2 guarda extraData.cantidades.nocturnidad como numero 2', () => {
        const { latest } = renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: false }),
        );

        const input = screen.getByLabelText('Cantidad de nocturnidad');
        fireEvent.change(input, { target: { value: '2' } });

        expect(latest.current.extraData.cantidades.nocturnidad).toBe(2);
        expect(typeof latest.current.extraData.cantidades.nocturnidad).toBe('number');
        expect(screen.getByLabelText('Cantidad de nocturnidad')).toHaveValue(2);
    });

    // #548: vaciar el input elimina la clave y vuelve a mostrar la duracion.
    it('vaciar el input elimina la clave de extraData.cantidades y muestra la duracion', () => {
        const { latest } = renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: false }, { nocturnidad: 2 }),
        );

        const input = screen.getByLabelText('Cantidad de nocturnidad');
        fireEvent.change(input, { target: { value: '' } });

        expect(latest.current.extraData.cantidades ?? {}).not.toHaveProperty('nocturnidad');
        expect(screen.getByLabelText('Cantidad de nocturnidad')).toHaveValue(3);
    });

    // #548: en edicion, la cantidad guardada en el turno se muestra en lugar de la duracion.
    it('con cantidad guardada en el turno muestra ese valor y no la duracion', () => {
        renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: false }, { nocturnidad: 2 }),
        );

        expect(screen.getByLabelText('Cantidad de nocturnidad')).toHaveValue(2);
    });

    // #548: desactivar el switch del plus elimina su cantidad de extraData.cantidades.
    it('desactivar el switch del plus elimina cantidades.nocturnidad', () => {
        const { latest } = renderHarness(
            { [TYPE_KEY]: viajePorUnidad },
            baseFormData({ nocturnidad: true, dieta: false }, { nocturnidad: 2 }),
        );

        fireEvent.click(screen.getByRole('switch', { name: 'nocturnidad' }));

        expect(latest.current.extraData.opciones.nocturnidad).toBe(false);
        expect(latest.current.extraData.cantidades ?? {}).not.toHaveProperty('nocturnidad');
    });
});
