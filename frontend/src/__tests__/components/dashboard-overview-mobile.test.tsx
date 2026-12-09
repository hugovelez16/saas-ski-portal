import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { OverviewV3 } from '@/components/dashboard/overview-v2';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { usePermissions } from '@/hooks/use-permissions';
import type { Company, WorkLog } from '@/lib/types';
import { formatCurrency } from '@/lib/utils';

// formatCurrency usa U+00A0 antes del euro; la comparacion normaliza los espacios.
const money = (n: number) => formatCurrency(n);

// Issue #302: dashboard del worker en movil (tarjetas de turno, metricas sin importes en gestionada)
// frente al dashboard de escritorio (tabla y actividad reciente).

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(),
}));

vi.mock('recharts', () => {
    const Passthrough = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
    const Empty = () => null;
    return {
        AreaChart: Passthrough,
        Area: Empty,
        XAxis: Empty,
        Tooltip: Empty,
        ResponsiveContainer: Passthrough,
        PieChart: Passthrough,
        Pie: Empty,
        Cell: Empty,
    };
});

const mockedUseMobileLayout = vi.mocked(useMobileLayout);
const mockedUsePermissions = vi.mocked(usePermissions);

const NOW = new Date(2026, 11, 9, 10, 0); // miercoles 9 dic 2026, 10:00 local

const company = {
    id: 'c-1',
    name: 'Escuela Test',
    taxConfig: {},
    worklogDefinitions: {
        particular: { label: 'Clase particular', unit: 'hours' },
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
        netAmount: 40,
        grossAmount: 40,
        extraData: { datos: {}, opciones: {} },
        description: 'Turno base',
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

const setPermissions = (isManaged: boolean) => {
    mockedUsePermissions.mockReturnValue({
        isManaged,
        role: 'worker',
        canEditWorkLog: vi.fn(() => true),
    } as unknown as ReturnType<typeof usePermissions>);
};

const renderOverview = (logs: WorkLog[], onViewLog = vi.fn()) => {
    render(
        <OverviewV3
            workLogs={logs}
            companies={[company]}
            activeCompanyId="c-1"
            onAddRecord={vi.fn()}
            onNavigate={vi.fn()}
            selectedDate={NOW}
            onViewLog={onViewLog}
        />,
    );
    return { onViewLog };
};

describe('OverviewV3 en movil', () => {
    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(NOW);
    });

    afterEach(() => {
        cleanup();
        vi.useRealTimers();
        mockedUseMobileLayout.mockReset();
        mockedUsePermissions.mockReset();
    });

    describe('gestionada', () => {
        // Issue #302, contrato OverviewV3 movil gestionada: tarjetas de hoy, metricas sin importes.
        it('muestra turnos de hoy, metricas de semana y mes, y ningun importe ni tabla', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(true);
            const todayA = makeLog({ startDate: '2026-12-09', startTime: '09:00', endTime: '11:00', description: 'Turno hoy A' });
            const todayB = makeLog({ startDate: '2026-12-09', startTime: '16:00', endTime: '18:00', description: 'Turno hoy B' });
            const weekOther = makeLog({ startDate: '2026-12-07', startTime: '10:00', endTime: '12:00', description: 'Turno semana' });
            const { container } = render(
                <OverviewV3
                    workLogs={[todayA, todayB, weekOther]}
                    companies={[company]}
                    activeCompanyId="c-1"
                    onAddRecord={vi.fn()}
                    onNavigate={vi.fn()}
                    selectedDate={NOW}
                    onViewLog={vi.fn()}
                />,
            );

            expect(screen.getByText('Clases de hoy')).toBeInTheDocument();
            expect(screen.getByRole('button', { name: /Turno hoy A/ })).toBeInTheDocument();
            expect(screen.getByRole('button', { name: /Turno hoy B/ })).toBeInTheDocument();
            expect(screen.getByText('Horas esta semana')).toBeInTheDocument();
            expect(screen.getByText('Clases este mes')).toBeInTheDocument();

            expect(screen.queryAllByText(/€/)).toHaveLength(0);
            expect(container.textContent).not.toContain('€');
            // Issue #317: gestionada no muestra estados de cobro ni tarjetas tintadas
            expect(screen.queryByText('Cobrado')).toBeNull();
            expect(screen.queryByText('Pendiente')).toBeNull();
            ['Horas esta semana', 'Clases este mes'].forEach((label) => {
                const card = screen.getByText(label).parentElement;
                expect(card).toHaveClass('bg-white');
                expect(card!.className).not.toMatch(/indigo|sky|amber|emerald/);
            });
            expect(screen.queryByRole('table')).toBeNull();
            expect(container.querySelector('table')).toBeNull();
        });

        // Issue #302, contrato OverviewV3 movil gestionada: con un solo turno hoy el resumen dice "1 clase" en singular.
        it('con un turno hoy el resumen usa el singular "1 clase"', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(true);
            renderOverview([makeLog({ startDate: '2026-12-09', description: 'Turno unico hoy' })]);

            expect(screen.getByText(/^1 clase ·/)).toBeInTheDocument();
            expect(screen.queryByText(/^1 clases/)).toBeNull();
        });

        // Issue #302, contrato OverviewV3 movil: pulsar una tarjeta llama a onViewLog con el turno.
        it('pulsar una tarjeta de turno llama a onViewLog con el turno', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(true);
            const todayA = makeLog({ startDate: '2026-12-09', startTime: '09:00', endTime: '11:00', description: 'Turno hoy A' });
            const { onViewLog } = renderOverview([todayA]);

            fireEvent.click(screen.getByRole('button', { name: /Turno hoy A/ }));
            expect(onViewLog).toHaveBeenCalledTimes(1);
            expect(onViewLog).toHaveBeenCalledWith(expect.objectContaining({ id: todayA.id }));
        });
    });

    describe('autonoma', () => {
        // Issue #302, contrato OverviewV3 movil autonoma: 4 metricas y maximo 5 tarjetas.
        it('muestra las 4 metricas, como maximo 5 tarjetas y ninguna tabla', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 7 }, (_, i) =>
                makeLog({
                    startDate: `2026-12-0${i + 1}`,
                    startTime: '09:00',
                    endTime: '10:00',
                    netAmount: 10,
                    grossAmount: 10,
                    description: `Turno autonomo ${i + 1}`,
                }),
            );
            const { container } = render(
                <OverviewV3
                    workLogs={logs}
                    companies={[company]}
                    activeCompanyId="c-1"
                    onAddRecord={vi.fn()}
                    onNavigate={vi.fn()}
                    selectedDate={NOW}
                    onViewLog={vi.fn()}
                />,
            );

            // Issue #317: metricas del mes con etiquetas nuevas; sin "Cobrado" ni "Pendiente"
            expect(screen.getByText('Horas del mes')).toBeInTheDocument();
            expect(screen.getByText('Turnos del mes')).toBeInTheDocument();
            expect(screen.getByText('Ingresos del mes')).toBeInTheDocument();
            expect(screen.getByText('Días de actividad')).toBeInTheDocument();
            expect(screen.queryByText('Cobrado')).toBeNull();
            expect(screen.queryByText('Pendiente')).toBeNull();

            const cards = screen.getAllByRole('button', { name: /Clase particular/ });
            expect(cards).toHaveLength(5);

            expect(screen.queryByRole('table')).toBeNull();
            expect(container.querySelector('table')).toBeNull();
        });

        // Issue #317: "Ingresos del mes" muestra la suma neta de todos los turnos del mes (7 x 10 = 70).
        it('Ingresos del mes muestra formatCurrency de la suma neta del mes', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 7 }, (_, i) =>
                makeLog({ startDate: `2026-12-0${i + 1}`, netAmount: 10, grossAmount: 10 }),
            );
            renderOverview(logs);

            const value = screen.getByText('Ingresos del mes').nextElementSibling;
            expect(value).not.toBeNull();
            expect((value?.textContent ?? '').replace(/\s/g, ' ')).toBe(money(70).replace(/\s/g, ' '));
        });

        // Issue #317: "Días de actividad" cuenta dias distintos con turnos (dos turnos el mismo dia cuentan 1).
        it('Días de actividad cuenta dias distintos con turnos del mes', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([
                makeLog({ startDate: '2026-12-02', startTime: '09:00', endTime: '10:00', description: 'A' }),
                makeLog({ startDate: '2026-12-02', startTime: '11:00', endTime: '12:00', description: 'B' }),
                makeLog({ startDate: '2026-12-05', description: 'C' }),
            ]);

            expect(screen.getByText('Días de actividad').nextElementSibling?.textContent).toBe('2');
        });

        // Issue #317, identidad visual: las tarjetas de metricas usan bg-white, sin tintes indigo/sky/amber/emerald.
        it('las tarjetas de metricas autonomas son bg-white sin tintes de color', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([makeLog({ startDate: '2026-12-02' })]);

            ['Horas del mes', 'Turnos del mes', 'Ingresos del mes', 'Días de actividad'].forEach((label) => {
                const card = screen.getByText(label).parentElement;
                expect(card).not.toBeNull();
                expect(card).toHaveClass('bg-white');
                expect(card!.className).not.toMatch(/indigo|sky|amber|emerald/);
            });
        });

        // Issue #302, contrato OverviewV3 movil autonoma: la tarjeta pulsada devuelve un turno de la lista.
        it('pulsar una tarjeta autonoma llama a onViewLog con un turno de la lista', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 3 }, (_, i) =>
                makeLog({ startDate: `2026-12-0${i + 1}`, description: `Turno autonomo ${i + 1}` }),
            );
            const { onViewLog } = renderOverview(logs);

            const cards = screen.getAllByRole('button', { name: /Clase particular/ });
            fireEvent.click(cards[0]);
            expect(onViewLog).toHaveBeenCalledTimes(1);
            const received = onViewLog.mock.calls[0][0] as WorkLog;
            expect(logs.some((l) => l.id === received.id)).toBe(true);
        });
    });

    describe('escritorio', () => {
        // Issue #302, contrato OverviewV3: con movil=false se mantiene el dashboard de escritorio.
        it('con movil false muestra actividad reciente y tabla, sin clases de hoy', () => {
            mockedUseMobileLayout.mockReturnValue(false);
            setPermissions(false);
            const logs = [makeLog({ startDate: '2026-12-09', description: 'Turno escritorio' })];
            render(
                <OverviewV3
                    workLogs={logs}
                    companies={[company]}
                    activeCompanyId="c-1"
                    onAddRecord={vi.fn()}
                    onNavigate={vi.fn()}
                    selectedDate={NOW}
                    onViewLog={vi.fn()}
                />,
            );

            expect(screen.getByText('Actividad Reciente')).toBeInTheDocument();
            expect(screen.getByRole('table')).toBeInTheDocument();
            expect(screen.queryByText('Clases de hoy')).toBeNull();
        });
    });
});
