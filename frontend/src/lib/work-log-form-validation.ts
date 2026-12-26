/**
 * Validacion de obligatorios del formulario de turno (#561). Funcion pura: no toca el DOM ni el estado.
 * Segun la unidad del tipo: `days` pide rango (startDate y endDate), `fixed` solo fecha y
 * el resto fecha y horas de inicio y fin. En el manager, ademas, exige al menos un usuario.
 */

export type WorkLogFormErrorField = 'users' | 'date' | 'range' | 'startTime' | 'endTime';

export type WorkLogFormErrors = Partial<Record<WorkLogFormErrorField, string>>;

export interface WorkLogFormValidationInput {
    unit?: string | null;
    date?: string | null;
    startDate?: string | null;
    endDate?: string | null;
    startTime?: string | null;
    endTime?: string | null;
    /** Solo en el manager: nº de usuarios seleccionados. Sin valor no se valida el bloque de usuarios. */
    userCount?: number;
}

export function validateWorkLogForm(input: WorkLogFormValidationInput): WorkLogFormErrors {
    const errors: WorkLogFormErrors = {};

    if (input.userCount !== undefined && input.userCount === 0) {
        errors.users = 'Selecciona al menos un usuario.';
    }

    if (input.unit === 'days') {
        if (!input.startDate || !input.endDate) {
            errors.range = 'Selecciona el rango de fechas.';
        }
        return errors;
    }

    if (!input.date) {
        errors.date = 'La fecha es obligatoria.';
    }

    if (input.unit === 'fixed') {
        return errors;
    }

    if (!input.startTime) {
        errors.startTime = 'La hora de inicio es obligatoria.';
    }
    if (!input.endTime) {
        errors.endTime = 'La hora de fin es obligatoria.';
    }

    return errors;
}
