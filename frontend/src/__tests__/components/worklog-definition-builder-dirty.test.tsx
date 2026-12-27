import { describe, it, expect, vi, afterEach } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { WorklogDefinitionBuilder } from '@/components/admin/worklog-definition-builder';
import { UnsavedChangesGuard } from '@/components/unsaved-changes-guard';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

// Issue #547, contrato 3: boton "Guardar Tipos de Turno" deshabilitado sin cambios, habilitado con cambios,
// deshabilitado mientras `saving` y tras guardar (el padre actualiza initialValue). Aviso al salir.

afterEach(() => {
    cleanup();
});

const inicial = {
    clase: { label: 'Clase', unit: 'days', options: [], is_active: true },
};

function botonGuardar() {
    return screen.getByRole('button', { name: /guardar tipos de turno/i });
}

describe('WorklogDefinitionBuilder: boton Guardar Tipos de Turno segun cambios', () => {
    it('deshabilitado al abrir con definiciones guardadas y sin cambios', () => {
        // Issue #547, contrato 3: sin cambios no se puede guardar
        render(<WorklogDefinitionBuilder initialValue={inicial} onSave={vi.fn()} />);
        expect(botonGuardar()).toBeDisabled();
    });

    it('se habilita al cambiar la etiqueta de un tipo existente', () => {
        // Issue #547, contrato 3: editar una etiqueta es un cambio del usuario
        render(<WorklogDefinitionBuilder initialValue={inicial} onSave={vi.fn()} />);
        fireEvent.change(screen.getByDisplayValue('Clase'), { target: { value: 'Clase Privada' } });
        expect(botonGuardar()).toBeEnabled();
    });

    it('permanece deshabilitado mientras saving es true, aunque haya cambios', () => {
        // Issue #547, contrato 3: prop opcional saving bloquea el guardado en curso
        render(<WorklogDefinitionBuilder initialValue={inicial} onSave={vi.fn()} saving />);
        fireEvent.change(screen.getByDisplayValue('Clase'), { target: { value: 'Clase Privada' } });
        expect(botonGuardar()).toBeDisabled();
    });

    it('vuelve a deshabilitarse cuando el padre entrega lo guardado', () => {
        // Issue #547, contrato 3: tras guardar con exito el padre actualiza initialValue
        const onSave = vi.fn();
        const { rerender } = render(<WorklogDefinitionBuilder initialValue={inicial} onSave={onSave} />);
        fireEvent.change(screen.getByDisplayValue('Clase'), { target: { value: 'Clase Privada' } });
        fireEvent.click(botonGuardar());
        expect(onSave).toHaveBeenCalledTimes(1);

        rerender(
            <WorklogDefinitionBuilder
                initialValue={{ clase: { ...inicial.clase, label: 'Clase Privada' } }}
                onSave={onSave}
            />,
        );
        expect(botonGuardar()).toBeDisabled();
    });

    it('con cambios sin guardar cancela beforeunload y sin cambios no', () => {
        // Issue #547, contrato 3: aviso al salir solo con cambios sin guardar
        render(
            <>
                <UnsavedChangesGuard />
                <WorklogDefinitionBuilder initialValue={inicial} onSave={vi.fn()} />
            </>,
        );

        const sinCambios = new Event('beforeunload', { cancelable: true });
        act(() => {
            window.dispatchEvent(sinCambios);
        });
        expect(sinCambios.defaultPrevented).toBe(false);

        fireEvent.change(screen.getByDisplayValue('Clase'), { target: { value: 'Clase Privada' } });
        const conCambios = new Event('beforeunload', { cancelable: true });
        act(() => {
            window.dispatchEvent(conCambios);
        });
        expect(conCambios.defaultPrevented).toBe(true);
    });
});
