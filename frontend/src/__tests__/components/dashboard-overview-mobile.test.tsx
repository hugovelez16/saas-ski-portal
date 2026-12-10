import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach, type Mock } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { OverviewV3 } from '@/components/dashboard/overview-v2';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { usePermissions } from '@/hooks/use-permissions';
import type { Company, WorkLog, WorkLogSummary, WorkLogTotals } from '@/lib/types';
import { formatCurrency } from '@/lib/utils';

// formatCurrency usa U+00A0 antes del euro; la comparacion normaliza los espacios.
const money = (n: number) => formatCurrency(n);
const normalizeSpaces = (text: string) => text.replace(/\s/g, ' ');

// Issue #302: dashboard del worker en movil (tarjetas de turno, metricas sin importes en gestionada)
// frente al dashboard de escritorio (tabla y actividad reciente).
// Issue #339: en movil las metricas salen del resumen del servidor (prop summary), no de sumar workLogs.
// Reglas: R-TUR-25 (toda suma la calcula el backend), R-TUR-29 (bruto y neto visibles) y R-TAR-30.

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

/** Resumen del mes de NOW (GET /work-logs/summary). Campos no indicados valen 0. */
const makeSummary = (totals: Partial<WorkLogTotals> = {}): WorkLogSummary => ({
    startDate: '2026-12-01',
    endDate: '2026-12-31',
    totals: {
        logsCount: 0,
        totalHours: 0,
        totalDays: 0,
        fixedCount: 0,
        totalNet: 0,
        totalGross: 0,
        uniqueDays: 0,
        activeUsers: 1,
        ...totals,
    },
    byType: [],
    byDay: [],
    byUser: [],
});

const setPermissions = (isManaged: boolean) => {
    mockedUsePermissions.mockReturnValue({
        isManaged,
        role: 'worker',
        canEditWorkLog: vi.fn(() => true),
    } as unknown as ReturnType<typeof usePermissions>);
};

const renderOverview = (
    logs: WorkLog[],
    options: { summary?: WorkLogSummary; onViewLog?: Mock<(log: WorkLog) => void> } = {},
) => {
    const onViewLog = options.onViewLog ?? vi.fn<(log: WorkLog) => void>();
    render(
        <OverviewV3
            workLogs={logs}
            companies={[company]}
            activeCompanyId="c-1"
            onAddRecord={vi.fn()}
            onNavigate={vi.fn()}
            selectedDate={NOW}
            onViewLog={onViewLog}
            summary={options.summary}
        />,
    );
    return { onViewLog };
};

/** Valor de una metrica: el elemento que sigue a la etiqueta. */
const valueOf = (label: string): string => {
    const labelEl = screen.getByText(label);
    return normalizeSpaces(labelEl.nextElementSibling?.textContent ?? '');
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

        // Issue #339: "Clases este mes" sale de summary.totals.logsCount, no de contar workLogs.
        it('Clases este mes usa summary.totals.logsCount aunque workLogs tenga menos turnos', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(true);
            renderOverview([makeLog({ startDate: '2026-12-09' }), makeLog({ startDate: '2026-12-02' })], {
                summary: makeSummary({ logsCount: 9, totalHours: 18 }),
            });

            expect(valueOf('Clases este mes')).toBe('9');
        });

        // Issue #339: sin resumen (carga pendiente) el contador del mes queda a 0 y no cuenta workLogs.
        it('sin summary Clases este mes vale 0 aunque haya turnos en workLogs', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(true);
            renderOverview([makeLog({ startDate: '2026-12-02' }), makeLog({ startDate: '2026-12-03' })]);

            expect(valueOf('Clases este mes')).toBe('0');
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
                    summary={makeSummary({ logsCount: 7, totalHours: 7, totalNet: 70, totalGross: 70, uniqueDays: 7 })}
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

        // Issue #339: "Horas del mes" sale de summary.totals.totalHours aunque workLogs este vacio.
        it('Horas del mes usa summary.totals.totalHours con workLogs vacio', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([], { summary: makeSummary({ totalHours: 7.5, logsCount: 3 }) });

            expect(valueOf('Horas del mes')).toBe('7.5 h');
        });

        // Issue #339: "Turnos del mes" sale de summary.totals.logsCount, no de contar workLogs.
        it('Turnos del mes usa summary.totals.logsCount aunque workLogs tenga menos turnos', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([makeLog({ startDate: '2026-12-02' })], {
                summary: makeSummary({ logsCount: 6, totalHours: 12, uniqueDays: 4 }),
            });

            expect(valueOf('Turnos del mes')).toBe('6');
        });

        // Issue #317, #339: "Ingresos del mes" muestra el neto del resumen (110), no la suma de workLogs (70).
        it('Ingresos del mes muestra formatCurrency del neto del resumen', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 7 }, (_, i) =>
                makeLog({ startDate: `2026-12-0${i + 1}`, netAmount: 10, grossAmount: 10 }),
            );
            renderOverview(logs, { summary: makeSummary({ totalNet: 110, totalGross: 130 }) });

            expect(valueOf('Ingresos del mes')).toBe(normalizeSpaces(money(110)));
        });

        // Issue #339: con workLogs que suman 70 y resumen neto 0 la tarjeta muestra 0 (no hay suma en cliente).
        it('Ingresos del mes no suma workLogs en cliente', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 7 }, (_, i) =>
                makeLog({ startDate: `2026-12-0${i + 1}`, netAmount: 10, grossAmount: 10 }),
            );
            renderOverview(logs, { summary: makeSummary({ totalNet: 0 }) });

            expect(valueOf('Ingresos del mes')).toBe(normalizeSpaces(money(0)));
            expect(valueOf('Ingresos del mes')).not.toBe(normalizeSpaces(money(70)));
        });

        // Issue #339: el bruto se muestra debajo del neto con la etiqueta "Bruto".
        it('muestra el bruto del resumen debajo del neto con la etiqueta "Bruto"', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([makeLog({ startDate: '2026-12-02' })], {
                summary: makeSummary({ totalNet: 110, totalGross: 130 }),
            });

            expect(screen.getByText('Bruto')).toBeInTheDocument();
            expect(normalizeSpaces(screen.getByText('Bruto').nextElementSibling?.textContent ?? '')).toBe(
                normalizeSpaces(money(130)),
            );
        });

        // Issue #339: "Días de actividad" sale de summary.totals.uniqueDays aunque workLogs este vacio.
        it('Días de actividad usa summary.totals.uniqueDays', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([], { summary: makeSummary({ uniqueDays: 3, logsCount: 4 }) });

            expect(valueOf('Días de actividad')).toBe('3');
        });

        // Issue #339: la tarjeta "Días trabajados" aparece solo si totalDays > 0.
        it('muestra la tarjeta "Días trabajados" con totalDays cuando es mayor que 0', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([], { summary: makeSummary({ totalDays: 3, uniqueDays: 2, logsCount: 3 }) });

            expect(screen.getByText('Días trabajados')).toBeInTheDocument();
            expect(valueOf('Días trabajados')).toBe('3');
        });

        // Issue #339: con totalDays 0 no hay tarjeta "Días trabajados".
        it('no muestra la tarjeta "Días trabajados" si totalDays es 0', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([makeLog({ startDate: '2026-12-02' })], {
                summary: makeSummary({ totalDays: 0, logsCount: 1, uniqueDays: 1 }),
            });

            expect(screen.queryByText('Días trabajados')).toBeNull();
        });

        // Issue #339: sin resumen las metricas valen 0 aunque workLogs tenga turnos del mes.
        it('sin summary las metricas valen 0 y no se calculan desde workLogs', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            const logs = Array.from({ length: 7 }, (_, i) =>
                makeLog({ startDate: `2026-12-0${i + 1}`, netAmount: 10, grossAmount: 10 }),
            );
            renderOverview(logs);

            expect(valueOf('Turnos del mes')).toBe('0');
            expect(valueOf('Días de actividad')).toBe('0');
            expect(valueOf('Ingresos del mes')).toBe(normalizeSpaces(money(0)));
            expect(screen.queryByText('Días trabajados')).toBeNull();
        });

        // Issue #317, identidad visual: las tarjetas de metricas usan bg-white, sin tintes indigo/sky/amber/emerald.
        it('las tarjetas de metricas autonomas son bg-white sin tintes de color', () => {
            mockedUseMobileLayout.mockReturnValue(true);
            setPermissions(false);
            renderOverview([makeLog({ startDate: '2026-12-02' })], {
                summary: makeSummary({ totalDays: 2, logsCount: 1, uniqueDays: 1, totalNet: 40, totalGross: 40, totalHours: 2 }),
            });

            ['Horas del mes', 'Turnos del mes', 'Ingresos del mes', 'Días de actividad', 'Días trabajados'].forEach((label) => {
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
            const { onViewLog } = renderOverview(logs, { summary: makeSummary({ logsCount: 3 }) });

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
