import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { WorklogDefinitionBuilder } from '@/components/admin/worklog-definition-builder';

describe('WorklogDefinitionBuilder', () => {
    it('emite solo unit, options e is_active y nunca is_range ni fields al guardar', () => {
        const onSave = vi.fn();
        const initialValue = {
            clase: { label: 'Clase', unit: 'days', fields: ['legacy'], options: [], is_active: true },
        };

        render(<WorklogDefinitionBuilder initialValue={initialValue} onSave={onSave} />);
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave).toHaveBeenCalledTimes(1);
        const payload = onSave.mock.calls[0][0];
        expect(payload.clase).toEqual({
            label: 'Clase',
            unit: 'days',
            options: [],
            is_active: true,
        });
        expect(payload.clase).not.toHaveProperty('is_range');
        expect(payload.clase).not.toHaveProperty('fields');
    });

    it('descarta is_range heredado de una definicion antigua', () => {
        const onSave = vi.fn();
        const initialValue = {
            curso: { label: 'Curso', is_range: true, options: [] },
        };

        render(<WorklogDefinitionBuilder initialValue={initialValue} onSave={onSave} />);
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        const payload = onSave.mock.calls[0][0];
        expect(payload.curso).not.toHaveProperty('is_range');
        expect(payload.curso.unit).toBe('hours');
    });

    it('un tipo nuevo se guarda con unit hours, is_active true y sin is_range', () => {
        const onSave = vi.fn();

        render(<WorklogDefinitionBuilder initialValue={{}} onSave={onSave} />);
        fireEvent.click(screen.getByRole('button', { name: /añadir tipo de turno/i }));
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        const payload = onSave.mock.calls[0][0];
        const [key] = Object.keys(payload);
        expect(key).toBe('nuevo_turno_1');
        expect(payload[key].unit).toBe('hours');
        expect(payload[key].is_active).toBe(true);
        expect(payload[key]).not.toHaveProperty('is_range');
    });

    it('permite desactivar un tipo existente sin borrarlo', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{ particular: { label: 'Particular', unit: 'hours', options: [], is_active: true } }}
                usage={{ particular: { work_logs_count: 3, member_rates_count: 1 } }}
                onSave={onSave}
            />
        );

        const activeSwitch = screen.getByLabelText(/activar o desactivar particular/i);
        fireEvent.click(activeSwitch);
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        const payload = onSave.mock.calls[0][0];
        expect(payload.particular.is_active).toBe(false);
        expect(screen.getByRole('button', { name: /eliminar tipo particular/i })).toBeDisabled();
    });

    it('pide confirmacion antes de eliminar un tipo sin turnos avisando sobre tarifas asociadas', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: { label: 'Particular', unit: 'hours', options: [], is_active: true },
                    evento: { label: 'Evento', unit: 'fixed', options: [], is_active: true },
                }}
                usage={{
                    particular: { work_logs_count: 1, member_rates_count: 1 },
                    evento: { work_logs_count: 0, member_rates_count: 2 },
                }}
                onSave={onSave}
            />
        );

        fireEvent.click(screen.getByRole('button', { name: /eliminar tipo evento/i }));
        expect(screen.getByText(/tarifas asociadas/i)).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: /eliminar y limpiar tarifas/i }));
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        const payload = onSave.mock.calls[0][0];
        expect(payload).not.toHaveProperty('evento');
        expect(payload).toHaveProperty('particular');
    });

    it('mantiene la clave inmutable para tipos existentes y permite editarla solo en tipos nuevos (R-EMP-40)', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: { label: 'Particular', unit: 'hours', options: [], is_active: true },
                }}
                onSave={onSave}
            />
        );

        const existingKeyInput = screen.getByDisplayValue('particular') as HTMLInputElement;
        const existingLabelInput = screen.getByDisplayValue('Particular') as HTMLInputElement;
        expect(existingKeyInput).toBeDisabled();
        expect(existingLabelInput).not.toBeDisabled();

        fireEvent.change(existingLabelInput, { target: { value: 'Clase Privada' } });
        fireEvent.click(screen.getByRole('button', { name: /añadir tipo de turno/i }));

        const newKeyInput = screen.getByDisplayValue('nuevo_turno_2') as HTMLInputElement;
        expect(newKeyInput).not.toBeDisabled();
        fireEvent.change(newKeyInput, { target: { value: 'cursillo' } });

        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        const payload = onSave.mock.calls[0][0];
        expect(payload.particular.label).toBe('Clase Privada');
        expect(payload.cursillo).toBeDefined();
        expect(payload.nuevo_turno_2).toBeUndefined();
    });

    // R-TAR-17: cada plus muestra su nombre y un switch "por unidad" con el modo actual
    it('muestra cada plus con un switch por unidad marcado segun per_unit', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [
                            { name: 'Nocturnidad', per_unit: true },
                            { name: 'Festivo', per_unit: false },
                        ],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        expect(screen.getByRole('switch', { name: 'Nocturnidad por unidad' })).toBeChecked();
        expect(screen.getByRole('switch', { name: 'Festivo por unidad' })).not.toBeChecked();
        expect(screen.getByRole('button', { name: 'Quitar opción Nocturnidad' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Quitar opción Festivo' })).toBeInTheDocument();
    });

    // R-TAR-17: las cadenas iniciales (formato antiguo) se muestran y guardan como per_unit false
    it('convierte las cadenas iniciales a per_unit false al guardar', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{ particular: { label: 'Particular', unit: 'hours', options: ['Festivo'], is_active: true } }}
                onSave={onSave}
            />
        );

        expect(screen.getByRole('switch', { name: 'Festivo por unidad' })).not.toBeChecked();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Festivo', per_unit: false }]);
    });

    // R-TAR-17: onSave emite options como [{ name, per_unit }] tras alternar el switch
    it('emite options como objetos con per_unit al alternar el switch', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: false }],
                        is_active: true,
                    },
                }}
                onSave={onSave}
            />
        );

        fireEvent.click(screen.getByRole('switch', { name: 'Nocturnidad por unidad' }));
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: true }]);
    });

    // R-TAR-17: un plus nuevo nace con per_unit false
    it('un plus nuevo se guarda con per_unit false', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{ particular: { label: 'Particular', unit: 'hours', options: [], is_active: true } }}
                onSave={onSave}
            />
        );

        const input = screen.getByPlaceholderText('Ej: Nocturnidad');
        fireEvent.change(input, { target: { value: 'Transporte' } });
        fireEvent.keyDown(input, { key: 'Enter' });
        expect(screen.getByRole('switch', { name: 'Transporte por unidad' })).not.toBeChecked();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Transporte', per_unit: false }]);
    });

    // R-TAR-17: anadir un nombre repetido no duplica el plus ni cambia su modo
    it('anadir un nombre repetido no duplica el plus ni cambia su per_unit', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Festivo', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={onSave}
            />
        );

        const input = screen.getByPlaceholderText('Ej: Nocturnidad');
        fireEvent.change(input, { target: { value: 'Festivo' } });
        fireEvent.keyDown(input, { key: 'Enter' });
        expect(screen.getAllByRole('button', { name: 'Quitar opción Festivo' })).toHaveLength(1);
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Festivo', per_unit: true }]);
    });

    // R-TAR-17: quitar un plus lo elimina de options; los demas conservan su per_unit
    it('quitar un plus lo elimina de options y conserva el per_unit de los demas', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [
                            { name: 'Festivo', per_unit: false },
                            { name: 'Nocturnidad', per_unit: true },
                        ],
                        is_active: true,
                    },
                }}
                onSave={onSave}
            />
        );

        fireEvent.click(screen.getByRole('button', { name: 'Quitar opción Festivo' }));
        expect(screen.queryByRole('switch', { name: 'Festivo por unidad' })).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: true }]);
    });
});
