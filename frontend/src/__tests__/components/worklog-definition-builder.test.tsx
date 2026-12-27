import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, within } from '@testing-library/react';
import { WorklogDefinitionBuilder } from '@/components/admin/worklog-definition-builder';

// R-TAR-17: grupo de dos botones (Fijo por turno / opcion por unidad) de cada plus
function modeGroup(plusName: string) {
    return within(screen.getByRole('group', { name: `Modo de cálculo de ${plusName}` }));
}

// Issue #547: Guardar exige un cambio del usuario. Anadir un tipo ensucia el formulario sin alterar lo que cada test comprueba.
function ensuciarAnadiendoTipo() {
    fireEvent.click(screen.getByRole('button', { name: /añadir tipo de turno/i }));
}

describe('WorklogDefinitionBuilder', () => {
    it('emite solo unit, options e is_active y nunca is_range ni fields al guardar', () => {
        const onSave = vi.fn();
        const initialValue = {
            clase: { label: 'Clase', unit: 'days', fields: ['legacy'], options: [], is_active: true },
        };

        render(<WorklogDefinitionBuilder initialValue={initialValue} onSave={onSave} />);
        ensuciarAnadiendoTipo();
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
        ensuciarAnadiendoTipo();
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

    // R-TAR-17: cada plus muestra su nombre y un grupo de modo con el valor actual marcado
    it('muestra cada plus con su grupo de modo marcado segun per_unit', () => {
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

        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'true');
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'false');
        expect(modeGroup('Festivo').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'true');
        expect(modeGroup('Festivo').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'false');
        expect(screen.getByRole('button', { name: 'Quitar opción Nocturnidad' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Quitar opción Festivo' })).toBeInTheDocument();
    });

    // R-TAR-17: las dos opciones de modo son visibles a la vez; ya no hay switch por plus
    it('muestra las dos opciones de modo visibles a la vez y ningun switch por plus', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const group = modeGroup('Nocturnidad');
        expect(group.getByRole('button', { name: 'Fijo por turno' })).toBeVisible();
        expect(group.getByRole('button', { name: 'Por hora' })).toBeVisible();
        expect(screen.queryByRole('switch', { name: 'Nocturnidad por unidad' })).not.toBeInTheDocument();
    });

    // R-TAR-17: las options iniciales con per_unit false se muestran y guardan como fijo por turno
    it('conserva per_unit false de las options iniciales al guardar', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{ particular: { label: 'Particular', unit: 'hours', options: [{ name: 'Festivo', per_unit: false }], is_active: true } }}
                onSave={onSave}
            />
        );

        expect(modeGroup('Festivo').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'true');
        ensuciarAnadiendoTipo();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Festivo', per_unit: false }]);
    });

    // R-TAR-17: pulsar "Por hora" en un plus Fijo por turno lo pasa a per_unit true y se guarda
    it('pulsar la opcion por unidad cambia per_unit a true y se guarda', () => {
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

        fireEvent.click(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' }));
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'true');
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'false');
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: true }]);
    });

    // R-TAR-17: pulsar "Fijo por turno" en un plus por unidad lo pasa a per_unit false y se guarda
    it('pulsar Fijo por turno cambia per_unit a false y se guarda', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={onSave}
            />
        );

        fireEvent.click(modeGroup('Nocturnidad').getByRole('button', { name: 'Fijo por turno' }));
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'true');
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'false');
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: false }]);
    });

    // R-TAR-17: pulsar el boton ya activo no cambia el modo
    it('pulsar el boton ya activo no cambia per_unit', () => {
        const onSave = vi.fn();
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={onSave}
            />
        );

        fireEvent.click(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' }));
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'true');
        ensuciarAnadiendoTipo();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: true }]);
    });

    // R-TAR-17: la etiqueta de la opcion por unidad depende de la unidad del tipo de turno
    it.each([
        ['hours', 'Por hora'],
        ['days', 'Por día'],
        ['fixed', 'Por unidad'],
    ])('con unit %s la opcion por unidad se llama "%s"', (unit, label) => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit,
                        options: [{ name: 'Extra', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const group = modeGroup('Extra');
        expect(group.getByRole('button', { name: label })).toHaveAttribute('aria-pressed', 'true');
        expect(group.getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'false');
    });

    // R-TAR-17: los dos botones del modo ocupan al menos 44 px en movil
    it('los dos botones del modo tienen la clase min-h-11 y type button', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const group = modeGroup('Nocturnidad');
        for (const name of ['Fijo por turno', 'Por hora']) {
            const button = group.getByRole('button', { name });
            expect(button).toHaveClass('min-h-11');
            expect(button).toHaveAttribute('type', 'button');
        }
    });

    // Issue #538: en movil el nombre del plus ocupa su linea y los botones pasan debajo; desde sm, una sola fila con el nombre a la izquierda
    it('el nombre del plus ocupa linea propia en movil y comparte fila desde sm', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const name = screen.getByText('Nocturnidad', { selector: 'span' });
        for (const cls of ['basis-full', 'break-words', 'sm:basis-0', 'sm:flex-1', 'sm:min-w-32']) {
            expect(name.classList.contains(cls), `falta la clase ${cls}`).toBe(true);
        }
        expect(name.classList.contains('flex-1'), 'no debe tener flex-1 sin prefijo').toBe(false);
    });

    // Issue #538: un nombre de plus largo sin espacios no debe desbordar la tarjeta en 390px
    it('el nombre del plus puede encogerse y partir palabras largas', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const name = screen.getByText('Nocturnidad', { selector: 'span' });
        expect(name).toHaveClass('min-w-0');
        expect(name).toHaveClass('[overflow-wrap:anywhere]');
        // se conservan las clases existentes
        expect(name).toHaveClass('sm:min-w-32');
        expect(name).toHaveClass('break-words');
    });

    // Issue #538: el grupo de modo puede encogerse en movil y ocupa el resto de la fila desde sm
    it('el grupo de modo del plus tiene min-w-0, flex-1 y sm:flex-none', () => {
        render(
            <WorklogDefinitionBuilder
                initialValue={{
                    particular: {
                        label: 'Particular',
                        unit: 'hours',
                        options: [{ name: 'Nocturnidad', per_unit: true }],
                        is_active: true,
                    },
                }}
                onSave={vi.fn()}
            />
        );

        const group = screen.getByRole('group', { name: 'Modo de cálculo de Nocturnidad' });
        expect(group).toHaveClass('min-w-0');
        expect(group).toHaveClass('flex-1');
        expect(group).toHaveClass('sm:flex-none');
        // los dos botones siguen presentes dentro del grupo
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Fijo por turno' })).toBeInTheDocument();
        expect(modeGroup('Nocturnidad').getByRole('button', { name: 'Por hora' })).toBeInTheDocument();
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
        expect(modeGroup('Transporte').getByRole('button', { name: 'Fijo por turno' })).toHaveAttribute('aria-pressed', 'true');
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
        expect(modeGroup('Festivo').getByRole('button', { name: 'Por hora' })).toHaveAttribute('aria-pressed', 'true');
        ensuciarAnadiendoTipo();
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
        expect(screen.queryByRole('group', { name: 'Modo de cálculo de Festivo' })).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: /guardar tipos de turno/i }));

        expect(onSave.mock.calls[0][0].particular.options).toEqual([{ name: 'Nocturnidad', per_unit: true }]);
    });
});
