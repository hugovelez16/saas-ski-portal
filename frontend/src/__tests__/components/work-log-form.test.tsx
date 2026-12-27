import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { WorkLogForm } from '@/components/work-log/work-log-form';

// Issue #338: el formulario de turno no ofrece tipo, fechas ni horas si la empresa no tiene
// tipos de turno activos. R-EMP-41: un tipo desactivado deja de salir al crear turnos.

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({ user: { id: 'u-1', activeCompanyId: 'c-1', isPlatformAdmin: false } }),
}));

const COMPANY_ID = 'c-1';

const hours = { label: 'Clase particular', unit: 'hours', options: [], is_active: true };
const days = { label: 'Viaje de grupo', unit: 'days', options: [], is_active: true };
const fixed = { label: 'Jornada completa', unit: 'fixed', options: [], is_active: true };
const inactive = { label: 'Tipo antiguo', unit: 'hours', options: [], is_active: false };

const renderForm = (
    worklogDefinitions: Record<string, any> | undefined | null,
    opciones: Record<string, boolean> = {},
) => {
    const setLogType = vi.fn();
    const setFormData = vi.fn();
    const companies = [{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions }];
    // El tipo seleccionado es la primera clave (lo que haria el efecto del formulario).
    const selectedType = Object.keys(worklogDefinitions ?? {})[0] ?? '';
    render(
        <WorkLogForm
            formData={{ companyId: COMPANY_ID, extraData: { datos: {}, opciones } }}
            setFormData={setFormData}
            logType={selectedType}
            setLogType={setLogType}
            companies={companies}
            hideCompanySelector
        />,
    );
    return { setLogType, setFormData };
};

describe('WorkLogForm sin tipos de turno activos (#338)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // #338: sin definiciones no se muestra ningun tipo ni campos de fecha u hora
    it('sin definiciones muestra el aviso y no ofrece tipo, fechas ni horas', () => {
        const { setLogType } = renderForm(undefined);

        expect(screen.getByText('Tu empresa aún no tiene tipos de turno')).toBeInTheDocument();
        expect(screen.queryByRole('radio')).not.toBeInTheDocument();
        expect(screen.queryByText('Tipo')).not.toBeInTheDocument();
        expect(screen.queryByText('Fecha')).not.toBeInTheDocument();
        expect(screen.queryByText('Rango de fechas')).not.toBeInTheDocument();
        expect(screen.queryByLabelText('Hora de inicio')).not.toBeInTheDocument();
        expect(screen.queryByLabelText('Hora de fin')).not.toBeInTheDocument();
        // #338: no se fuerza el tipo "particular" como fallback
        expect(setLogType).not.toHaveBeenCalledWith('particular');
    });

    // R-EMP-41: si todas las definiciones estan desactivadas, el resultado es igual que sin tipos
    it('con todas las definiciones inactivas muestra el aviso y no ofrece tipo ni horas', () => {
        const { setLogType } = renderForm({ antiguo: inactive });

        expect(screen.getByText('Tu empresa aún no tiene tipos de turno')).toBeInTheDocument();
        expect(screen.queryByRole('radio')).not.toBeInTheDocument();
        expect(screen.queryByLabelText('Hora de inicio')).not.toBeInTheDocument();
        expect(setLogType).not.toHaveBeenCalledWith('particular');
    });

    // R-EMP-41: solo tipos de unidad days -> rango de fechas
    it('con solo tipos de unidad days muestra el rango de fechas', () => {
        renderForm({ viaje: days });

        expect(screen.getByText('Rango de fechas')).toBeInTheDocument();
        expect(screen.queryByText('Tu empresa aún no tiene tipos de turno')).not.toBeInTheDocument();
    });

    // R-EMP-41: solo tipos de unidad fixed -> fecha sin horas
    it('con solo tipos de unidad fixed muestra la fecha y no pide hora de inicio', () => {
        renderForm({ jornada: fixed });

        expect(screen.getByText('Fecha')).toBeInTheDocument();
        expect(screen.queryByLabelText('Hora de inicio')).not.toBeInTheDocument();
        expect(screen.queryByLabelText('Hora de fin')).not.toBeInTheDocument();
    });

    // R-EMP-41: una mezcla solo ofrece los tipos activos
    it('con mezcla de activos e inactivos ofrece solo los activos', () => {
        renderForm({ clase: hours, antiguo: inactive });

        expect(screen.getByRole('radio', { name: 'Clase particular' })).toBeInTheDocument();
        expect(screen.queryByRole('radio', { name: 'Tipo antiguo' })).not.toBeInTheDocument();
        expect(screen.getAllByRole('radio')).toHaveLength(1);
    });

    // R-TAR-17: un plus (option) se pinta como switch con su nombre
    it('con options en objeto {name, per_unit} pinta un switch por plus', () => {
        renderForm({
            clase: {
                ...hours,
                options: [
                    { name: 'Nocturnidad', per_unit: false },
                    { name: 'Festivo', per_unit: false },
                ],
            },
        });

        expect(screen.getByRole('switch', { name: 'Nocturnidad' })).toBeInTheDocument();
        expect(screen.getByRole('switch', { name: 'Festivo' })).toBeInTheDocument();
    });

    // R-TAR-17: un plus en objeto {name, per_unit} se pinta como switch con su nombre
    it('con options en objetos pinta un switch por plus con su nombre', () => {
        renderForm({
            clase: {
                ...hours,
                options: [
                    { name: 'Nocturnidad', per_unit: true },
                    { name: 'Festivo', per_unit: false },
                ],
            },
        });

        expect(screen.getByRole('switch', { name: 'Nocturnidad' })).toBeInTheDocument();
        expect(screen.getByRole('switch', { name: 'Festivo' })).toBeInTheDocument();
    });

    // R-TAR-17: el turno guarda el plus marcado en extraData.opciones con su nombre
    it('al activar un plus guarda extraData.opciones[name] = true', () => {
        const { setFormData } = renderForm({
            clase: { ...hours, options: [{ name: 'Nocturnidad', per_unit: true }] },
        });

        // El formulario ya llama a setFormData al montar: solo interesa la llamada del plus.
        setFormData.mockClear();
        fireEvent.click(screen.getByRole('switch', { name: 'Nocturnidad' }));

        expect(setFormData).toHaveBeenCalledTimes(1);
        const updater = setFormData.mock.calls[0][0];
        const next = updater({ extraData: { datos: {}, opciones: {} } });
        expect(next.extraData.opciones).toEqual({ Nocturnidad: true });
    });

    // R-TAR-17: un plus ya marcado en el formulario aparece activado
    it('refleja en el switch el valor guardado en extraData.opciones', () => {
        renderForm({ clase: { ...hours, options: [{ name: 'Nocturnidad', per_unit: true }] } }, { Nocturnidad: true });

        expect(screen.getByRole('switch', { name: 'Nocturnidad' })).toBeChecked();
    });

    // Regresion: con un tipo de unidad hours activo el formulario se comporta como antes
    it('con un tipo hours activo muestra tipo, fecha y horas', () => {
        renderForm({ clase: hours });

        expect(screen.getByRole('radio', { name: 'Clase particular' })).toBeInTheDocument();
        expect(screen.getByText('Fecha')).toBeInTheDocument();
        expect(screen.getByLabelText('Hora de inicio')).toBeInTheDocument();
        expect(screen.getByLabelText('Hora de fin')).toBeInTheDocument();
        expect(screen.queryByText('Tu empresa aún no tiene tipos de turno')).not.toBeInTheDocument();
    });
});

// Issue #554: aviso en el formulario de turno cuando un plus marcado no tiene importe en la tarifa
// del miembro (rates_config del miembro, por tipo: { base_rate, extras: { [plus]: { value } } }).
const AVISO_PLUS_SIN_IMPORTE = 'este plus no tiene importe en tu tarifa';

const clasePlusIdioma = {
    label: 'Clase particular',
    unit: 'hours',
    options: [{ name: 'Idioma', per_unit: false }],
    is_active: true,
};

const renderFormConTarifa = (
    opciones: Record<string, boolean>,
    ratesConfig?: Record<string, any> | null,
) => {
    const setLogType = vi.fn();
    const setFormData = vi.fn();
    const companies = [{ id: COMPANY_ID, name: 'Escuela Norte', worklogDefinitions: { particular: clasePlusIdioma } }];
    render(
        <WorkLogForm
            formData={{ companyId: COMPANY_ID, extraData: { datos: {}, opciones } }}
            setFormData={setFormData}
            logType="particular"
            setLogType={setLogType}
            companies={companies}
            hideCompanySelector
            ratesConfig={ratesConfig}
        />,
    );
    return { setLogType, setFormData };
};

describe('WorkLogForm aviso de plus sin importe en la tarifa (#554)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #554: plus marcado y sin importe en la tarifa del tipo -> aviso visible.
    it('plus marcado sin importe en extras muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true }, { particular: { base_rate: 20, extras: {} } });

        expect(screen.getByText(AVISO_PLUS_SIN_IMPORTE)).toBeInTheDocument();
    });

    // Issue #554: plus marcado sin entrada alguna para el tipo en rates_config -> aviso visible.
    it('plus marcado sin tarifa para el tipo muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true }, { otro: { base_rate: 20, extras: {} } });

        expect(screen.getByText(AVISO_PLUS_SIN_IMPORTE)).toBeInTheDocument();
    });

    // Issue #554: plus marcado con importe numerico en la tarifa -> sin aviso.
    it('plus marcado con importe en la tarifa no muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true }, { particular: { base_rate: 20, extras: { Idioma: { value: 5 } } } });

        expect(screen.queryByText(AVISO_PLUS_SIN_IMPORTE)).not.toBeInTheDocument();
    });

    // Issue #554: importe 0 es un importe valido (numero), no hay aviso.
    it('plus marcado con importe 0 no muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true }, { particular: { base_rate: 20, extras: { Idioma: { value: 0 } } } });

        expect(screen.queryByText(AVISO_PLUS_SIN_IMPORTE)).not.toBeInTheDocument();
    });

    // Issue #554: plus sin marcar no genera aviso aunque no tenga importe.
    it('plus no marcado sin importe no muestra el aviso', () => {
        renderFormConTarifa({ Idioma: false }, { particular: { base_rate: 20, extras: {} } });

        expect(screen.queryByText(AVISO_PLUS_SIN_IMPORTE)).not.toBeInTheDocument();
    });

    // Issue #554: sin prop ratesConfig (la tarifa no se conoce) no se avisa.
    it('sin prop ratesConfig no muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true });

        expect(screen.queryByText(AVISO_PLUS_SIN_IMPORTE)).not.toBeInTheDocument();
    });

    // Issue #554: ratesConfig null se trata como ausente, igual que undefined.
    it('con ratesConfig null no muestra el aviso', () => {
        renderFormConTarifa({ Idioma: true }, null);

        expect(screen.queryByText(AVISO_PLUS_SIN_IMPORTE)).not.toBeInTheDocument();
    });
});
