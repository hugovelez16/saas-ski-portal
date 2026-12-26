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

    // R-TAR-17: un plus (option) se pinta como switch con su nombre, en cadenas (formato antiguo)
    it('con options en cadenas pinta un switch por plus', () => {
        renderForm({ clase: { ...hours, options: ['Nocturnidad', 'Festivo'] } });

        expect(screen.getByRole('switch', { name: 'Nocturnidad' })).toBeInTheDocument();
        expect(screen.getByRole('switch', { name: 'Festivo' })).toBeInTheDocument();
    });

    // R-TAR-17: un plus en objeto {name, per_unit} se pinta igual que una cadena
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
