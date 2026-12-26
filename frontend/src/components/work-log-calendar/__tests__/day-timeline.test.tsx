import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, within } from "@testing-library/react";
import { CALENDAR_HOURS_KEY } from "@/lib/calendar-preferences";
import { DayTimeline, type DayTimelineLog, type DayTimelineMember } from "../day-timeline";
import { colorForMember } from "../monitor-colors";
import { formatCurrency } from "@/lib/utils";
import type { CalendarViewer } from "../work-log-visibility";

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const DAY = new Date(2026, 2, 10); // 2026-03-10 local

const members: DayTimelineMember[] = [
    { id: "u-ana", firstName: "Ana", lastName: "Lopez", relationIsActive: true },
    { id: "u-luis", firstName: "Luis", lastName: "Perez", relationIsActive: true },
    { id: "u-carlos", firstName: "Carlos", lastName: "Ruiz", relationIsActive: false },
];

const managerViewer: CalendarViewer = { userId: "u-mgr", role: "manager" };
const adminViewer: CalendarViewer = { userId: "u-pa", role: "platform_admin" };
const workerViewer: CalendarViewer = { userId: "u-ana", role: "worker" };
const noRoleViewer: CalendarViewer = { userId: "u-anon", role: null };

const makeLog = (over: Partial<DayTimelineLog> = {}): DayTimelineLog => ({
    id: "log-1",
    userId: "u-ana",
    companyId: "c-1",
    type: "particular",
    date: null,
    startDate: "2026-03-10",
    endDate: "2026-03-10",
    startTime: "09:00",
    endTime: "11:00",
    description: "Clase de esqui",
    notes: null,
    netAmount: 120,
    grossAmount: 145,
    ...over,
});

describe("DayTimeline", () => {
    beforeEach(() => {
        localStorage.clear();
    });

    it("muestra una fila por cada miembro activo y excluye inactivos sin turno", () => {
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
            />,
        );

        expect(screen.getByText("Ana Lopez")).toBeInTheDocument();
        expect(screen.getByText("Luis Perez")).toBeInTheDocument();
        expect(screen.queryByText("Carlos Ruiz")).not.toBeInTheDocument();
    });

    it("incluye un miembro inactivo con insignia Inactivo si tiene turno ese dia (R-TUR-31)", () => {
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[makeLog({ id: "log-carlos", userId: "u-carlos" })]}
                viewer={managerViewer}
            />,
        );

        expect(screen.getByText("Carlos Ruiz")).toBeInTheDocument();
        expect(screen.getByText("Inactivo")).toBeInTheDocument();
    });

    it("muestra cabecera de horas por defecto de 6 a 22 y permite configurarla", () => {
        const { rerender } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
            />,
        );

        expect(screen.getByText("06:00")).toBeInTheDocument();
        expect(screen.getByText("21:00")).toBeInTheDocument();
        expect(screen.queryByText("05:00")).not.toBeInTheDocument();
        expect(screen.queryByText("22:00")).not.toBeInTheDocument();

        rerender(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                startHour={8}
                endHour={20}
            />,
        );

        expect(screen.getByText("08:00")).toBeInTheDocument();
        expect(screen.getByText("19:00")).toBeInTheDocument();
        expect(screen.queryByText("06:00")).not.toBeInTheDocument();
        expect(screen.queryByText("20:00")).not.toBeInTheDocument();
    });

    it("posiciona y dimensiona las barras por hora de inicio y fin en la jornada visible", () => {
        const log9to11 = makeLog({ id: "log-a", startTime: "09:00", endTime: "11:00" });
        const logFull = makeLog({ id: "log-b", userId: "u-luis", startTime: "06:00", endTime: "22:00", description: "Jornada completa" });

        const { container } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[log9to11, logFull]}
                viewer={managerViewer}
            />,
        );

        const barA = container.querySelector('[data-log-id="log-a"]') as HTMLElement;
        const barB = container.querySelector('[data-log-id="log-b"]') as HTMLElement;
        expect(barA).not.toBeNull();
        expect(barB).not.toBeNull();

        // 09:00 - 06:00 = 180 min / 960 min = 18.75%; 120 min / 960 min = 12.5%
        expect(barA.style.left).toBe("18.75%");
        expect(barA.style.width).toBe("12.5%");

        expect(barB.style.left).toBe("0%");
        expect(barB.style.width).toBe("100%");
    });

    it("aplica el color del monitor, trunca el texto y expone title con detalle completo", () => {
        const orderedIds = ["u-ana", "u-luis"];
        const log = makeLog({
            id: "log-color",
            userId: "u-luis",
            description: "Clase privada de tecnica avanzada",
            startTime: "10:00",
            endTime: "12:30",
            netAmount: 150,
        });

        const { container } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[log]}
                orderedMemberIds={orderedIds}
                viewer={managerViewer}
            />,
        );

        const bar = container.querySelector('[data-log-id="log-color"]') as HTMLElement;
        expect(bar).not.toBeNull();
        expect(bar.dataset.color).toBe(colorForMember("u-luis", orderedIds));
        expect(bar.textContent).toContain("Clase privada de tecnica avanzada");
        expect(bar.textContent).toContain("10:00-12:30");
        expect(bar.title).toContain("Clase privada de tecnica avanzada");
        expect(bar.title).toContain("10:00-12:30");
        expect(bar.querySelector(".truncate")).not.toBeNull();
    });

    it("usa type como etiqueta cuando description esta vacia", () => {
        const log = makeLog({ id: "log-type", description: null, type: "colectivo" });
        const { container } = render(
            <DayTimeline date={DAY} members={members} logs={[log]} viewer={managerViewer} />,
        );
        const bar = container.querySelector('[data-log-id="log-type"]') as HTMLElement;
        // #491: sin label en las definiciones se muestra la clave humanizada.
        expect(bar.textContent).toContain("Colectivo");
        expect(bar.textContent).not.toContain("colectivo");
    });

    it("apila turnos solapados en subfilas distintas y mantiene contiguos en la misma subfila (R-TUR-23)", () => {
        const logs: DayTimelineLog[] = [
            makeLog({ id: "ov-1", startTime: "09:00", endTime: "11:00", description: "Turno 1" }),
            makeLog({ id: "ov-2", startTime: "10:00", endTime: "12:00", description: "Turno 2" }),
            makeLog({ id: "ov-3", startTime: "10:30", endTime: "13:00", description: "Turno 3" }),
            makeLog({ id: "contig", startTime: "11:00", endTime: "13:00", description: "Turno contiguo" }),
        ];

        const { container } = render(
            <DayTimeline date={DAY} members={members} logs={logs} viewer={managerViewer} />,
        );

        const b1 = container.querySelector('[data-log-id="ov-1"]') as HTMLElement;
        const b2 = container.querySelector('[data-log-id="ov-2"]') as HTMLElement;
        const b3 = container.querySelector('[data-log-id="ov-3"]') as HTMLElement;
        const bContig = container.querySelector('[data-log-id="contig"]') as HTMLElement;

        expect(b1.dataset.lane).toBe("0");
        expect(b2.dataset.lane).toBe("1");
        expect(b3.dataset.lane).toBe("2");
        expect(bContig.dataset.lane).toBe("0");
        expect(b1.style.top).not.toBe(b2.style.top);
        expect(b2.style.top).not.toBe(b3.style.top);
    });

    it("recorta al dia mostrado los turnos que cruzan medianoche y los turnos con una sola hora", () => {
        const logs: DayTimelineLog[] = [
            // Empieza el dia mostrado y cruza a la madrugada siguiente (endDate al dia siguiente)
            makeLog({
                id: "cross-next-date",
                startDate: "2026-03-10",
                endDate: "2026-03-11",
                startTime: "20:00",
                endTime: "02:00",
                description: "Nocturno fin dia",
            }),
            // Empieza el dia mostrado con mismo startDate/endDate pero endTime < startTime
            makeLog({
                id: "cross-same-date",
                userId: "u-luis",
                startDate: "2026-03-10",
                endDate: "2026-03-10",
                startTime: "20:00",
                endTime: "02:00",
                description: "Nocturno mismo dia",
            }),
            // Empezo el dia anterior y acaba a las 08:00 del dia mostrado
            makeLog({
                id: "cross-prev",
                startDate: "2026-03-09",
                endDate: "2026-03-10",
                startTime: "22:00",
                endTime: "08:00",
                description: "Madrugada previa",
            }),
            // Solo endTime: empieza a las 00:00
            makeLog({
                id: "only-end",
                userId: "u-luis",
                startDate: "2026-03-10",
                endDate: "2026-03-10",
                startTime: null,
                endTime: "10:00",
                description: "Sin inicio",
            }),
            // Solo startTime: acaba a las 24:00
            makeLog({
                id: "only-start",
                startDate: "2026-03-10",
                endDate: "2026-03-10",
                startTime: "18:00",
                endTime: null,
                description: "Sin fin",
            }),
        ];

        const { container } = render(
            <DayTimeline date={DAY} members={members} logs={logs} viewer={managerViewer} />,
        );

        const crossNext = container.querySelector('[data-log-id="cross-next-date"]') as HTMLElement;
        const crossSame = container.querySelector('[data-log-id="cross-same-date"]') as HTMLElement;
        const crossPrev = container.querySelector('[data-log-id="cross-prev"]') as HTMLElement;
        const onlyEnd = container.querySelector('[data-log-id="only-end"]') as HTMLElement;
        const onlyStart = container.querySelector('[data-log-id="only-start"]') as HTMLElement;

        // En jornada 6..22 (960 min): 20:00..22:00 -> left 87.5%, width 12.5%
        expect(crossNext.style.left).toBe("87.5%");
        expect(crossNext.style.width).toBe("12.5%");
        expect(crossSame.style.left).toBe("87.5%");
        expect(crossSame.style.width).toBe("12.5%");

        // 06:00..08:00 -> left 0%, width 12.5%
        expect(crossPrev.style.left).toBe("0%");
        expect(crossPrev.style.width).toBe("12.5%");

        // 06:00..10:00 -> left 0%, width 25%
        expect(onlyEnd.style.left).toBe("0%");
        expect(onlyEnd.style.width).toBe("25%");

        // 18:00..22:00 -> left 75%, width 25%
        expect(onlyStart.style.left).toBe("75%");
        expect(onlyStart.style.width).toBe("25%");
    });

    it("muestra turnos sin horas (days / fixed) en la franja Todo el dia de su monitor", () => {
        const allDayLogs: DayTimelineLog[] = [
            makeLog({
                id: "log-days",
                type: "vacaciones",
                startDate: "2026-03-09",
                endDate: "2026-03-11",
                startTime: null,
                endTime: null,
                description: "Semana blanca",
            }),
            makeLog({
                id: "log-fixed",
                userId: "u-luis",
                type: "guardia",
                startDate: "2026-03-10",
                endDate: "2026-03-10",
                startTime: null,
                endTime: null,
                description: "Guardia fija",
            }),
        ];

        const { container } = render(
            <DayTimeline date={DAY} members={members} logs={allDayLogs} viewer={managerViewer} />,
        );

        const allDayBands = screen.getAllByTestId("day-timeline-all-day");
        expect(allDayBands).toHaveLength(2);
        expect(within(allDayBands[0]).getByText(/Semana blanca/)).toBeInTheDocument();
        expect(within(allDayBands[1]).getByText(/Guardia fija/)).toBeInTheDocument();
        expect(container.querySelector('[data-log-id="log-days"]')).not.toBeNull();
    });

    it("filtra por miembro cuando selectedMemberId tiene un id concreto", () => {
        const { rerender } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                selectedMemberId="all"
            />,
        );

        expect(screen.getByText("Ana Lopez")).toBeInTheDocument();
        expect(screen.getByText("Luis Perez")).toBeInTheDocument();

        rerender(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                selectedMemberId="u-luis"
            />,
        );

        expect(screen.queryByText("Ana Lopez")).not.toBeInTheDocument();
        expect(screen.getByText("Luis Perez")).toBeInTheDocument();
    });

    it("muestra importes a manager y platform_admin y los oculta completamente a worker y sin rol", () => {
        const log = makeLog({ id: "log-money", netAmount: 123.45, grossAmount: 150 });
        const expectedFormatted = formatCurrency(123.45);

        const { container, rerender } = render(
            <DayTimeline date={DAY} members={members} logs={[log]} viewer={managerViewer} />,
        );
        let bar = container.querySelector('[data-log-id="log-money"]') as HTMLElement;
        expect(bar.textContent).toContain(expectedFormatted);
        expect(bar.title).toContain(expectedFormatted);

        rerender(<DayTimeline date={DAY} members={members} logs={[log]} viewer={adminViewer} />);
        bar = container.querySelector('[data-log-id="log-money"]') as HTMLElement;
        expect(bar.textContent).toContain(expectedFormatted);
        expect(bar.title).toContain(expectedFormatted);

        rerender(<DayTimeline date={DAY} members={members} logs={[log]} viewer={workerViewer} />);
        bar = container.querySelector('[data-log-id="log-money"]') as HTMLElement;
        expect(bar.textContent).not.toContain("123");
        expect(bar.textContent).not.toContain("€");
        expect(bar.title).not.toContain("123");
        expect(bar.title).not.toContain("€");

        rerender(<DayTimeline date={DAY} members={members} logs={[log]} viewer={noRoleViewer} />);
        bar = container.querySelector('[data-log-id="log-money"]') as HTMLElement;
        expect(bar.textContent).not.toContain("123");
        expect(bar.textContent).not.toContain("€");
    });

    it("llama a onEventClick al pulsar una barra horaria o un turno de Todo el dia sin disparar onSlotClick", () => {
        const logTimed = makeLog({ id: "log-timed" });
        const logAllDay = makeLog({
            id: "log-allday",
            userId: "u-luis",
            startTime: null,
            endTime: null,
            description: "Dia completo",
        });
        const onEventClick = vi.fn();
        const onSlotClick = vi.fn();

        const { container } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[logTimed, logAllDay]}
                viewer={managerViewer}
                onEventClick={onEventClick}
                onSlotClick={onSlotClick}
            />,
        );

        fireEvent.click(container.querySelector('[data-log-id="log-timed"]') as HTMLElement);
        fireEvent.click(container.querySelector('[data-log-id="log-allday"]') as HTMLElement);

        expect(onEventClick).toHaveBeenCalledTimes(2);
        expect(onEventClick.mock.calls[0][0]).toBe(logTimed);
        expect(onEventClick.mock.calls[1][0]).toBe(logAllDay);
        expect(onSlotClick).not.toHaveBeenCalled();
    });

    it("llama a onSlotClick con monitor y hora al pulsar un hueco vacio", () => {
        const onSlotClick = vi.fn();
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                onSlotClick={onSlotClick}
            />,
        );

        const slot = screen.getByTestId("day-timeline-slot-u-ana-10");
        fireEvent.click(slot);

        expect(onSlotClick).toHaveBeenCalledTimes(1);
        const call = onSlotClick.mock.calls[0][0];
        expect(call.userId).toBe("u-ana");
        expect(call.allDay).toBe(false);
        expect(call.date.getFullYear()).toBe(2026);
        expect(call.date.getMonth()).toBe(2);
        expect(call.date.getDate()).toBe(10);
        expect(call.date.getHours()).toBe(10);
        expect(call.date.getMinutes()).toBe(0);
    });

    it("muestra el indicador de hora actual solo en el dia de hoy dentro de la jornada", () => {
        const nowSameDay = new Date(2026, 2, 10, 10, 30, 0);
        const { rerender } = render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                now={nowSameDay}
            />,
        );

        const indicator = screen.getByTestId("day-timeline-now-indicator");
        // 10:30 - 06:00 = 270 min / 960 min = 28.125%
        expect(indicator.style.left).toBe("28.125%");

        rerender(
            <DayTimeline
                date={new Date(2026, 2, 11)}
                members={members}
                logs={[]}
                viewer={managerViewer}
                now={nowSameDay}
            />,
        );
        expect(screen.queryByTestId("day-timeline-now-indicator")).not.toBeInTheDocument();
    });

    it("permite navegar entre dias cuando se pasa onDateChange", () => {
        const onDateChange = vi.fn();
        const today = new Date(2026, 2, 15, 12, 0, 0);
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                now={today}
                onDateChange={onDateChange}
            />,
        );

        fireEvent.click(screen.getByRole("button", { name: "Día anterior" }));
        expect(onDateChange.mock.calls[0][0].getDate()).toBe(9);

        fireEvent.click(screen.getByRole("button", { name: "Día siguiente" }));
        expect(onDateChange.mock.calls[1][0].getDate()).toBe(11);

        fireEvent.click(screen.getByRole("button", { name: "Hoy" }));
        expect(onDateChange.mock.calls[2][0].getDate()).toBe(15);
    });

    it("selector de fecha abre calendario en espanol (lunes primero) y llama a onDateChange al elegir dia (#362)", async () => {
        const onDateChange = vi.fn();
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                onDateChange={onDateChange}
            />,
        );

        fireEvent.click(screen.getByRole("button", { name: /Seleccionar fecha:/i }));
        const popover = await screen.findByTestId("calendar-date-picker-popover");
        const headers = within(popover).getAllByRole("columnheader");
        expect(headers[0]).toHaveTextContent(/^lu$/i);
        expect(headers[6]).toHaveTextContent(/^do$/i);

        fireEvent.click(within(popover).getByRole("gridcell", { name: "18" }));
        expect(onDateChange).toHaveBeenCalledTimes(1);
        expect(onDateChange.mock.calls[0][0].getDate()).toBe(18);
    });

    it("usa el rango horario global de localStorage y persiste cambios de Desde y Hasta (#362)", () => {
        localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 8, end: 18 }));
        render(
            <DayTimeline
                date={DAY}
                members={members}
                logs={[]}
                viewer={managerViewer}
                onDateChange={vi.fn()}
            />,
        );

        expect(screen.queryByTestId("day-timeline-slot-u-ana-7")).toBeNull();
        expect(screen.getByTestId("day-timeline-slot-u-ana-8")).toBeInTheDocument();
        expect(screen.getByTestId("day-timeline-slot-u-ana-17")).toBeInTheDocument();
        expect(screen.queryByTestId("day-timeline-slot-u-ana-18")).toBeNull();

        fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "9" } });
        fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "20" } });

        expect(screen.queryByTestId("day-timeline-slot-u-ana-8")).toBeNull();
        expect(screen.getByTestId("day-timeline-slot-u-ana-9")).toBeInTheDocument();
        expect(screen.getByTestId("day-timeline-slot-u-ana-19")).toBeInTheDocument();
        expect(localStorage.getItem(CALENDAR_HOURS_KEY)).toBe(JSON.stringify({ start: 9, end: 20 }));
    });

    describe("columna de monitores compacta en movil (#444)", () => {
        it("muestra en movil un boton circular por monitor con la inicial, color del monitor y oculto desde sm (#444)", () => {
            const sortedIds = members.map((m) => m.id).sort();
            render(
                <DayTimeline date={DAY} members={members} logs={[]} viewer={managerViewer} />,
            );

            const anaButton = screen.getByRole("button", { name: "Ana Lopez" });
            const luisButton = screen.getByRole("button", { name: "Luis Perez" });

            expect(anaButton.textContent).toBe("A");
            expect(luisButton.textContent).toBe("L");

            // El color y la inicial viven en el circulo (span hijo); el boton es el area tactil
            const anaCircle = anaButton.querySelector<HTMLElement>("span")!;
            const luisCircle = luisButton.querySelector<HTMLElement>("span")!;
            const anaColor = colorForMember("u-ana", sortedIds);
            const luisColor = colorForMember("u-luis", sortedIds);
            expect(anaCircle).toHaveClass(`bg-${anaColor}-500`);
            expect(luisCircle).toHaveClass(`bg-${luisColor}-500`);

            expect(anaButton).toHaveClass("sm:hidden");
            expect(anaButton).toHaveClass("h-11", "w-11", "rounded-full");
        });

        it("no muestra boton compacto para monitores inactivos sin turno (#444)", () => {
            render(
                <DayTimeline date={DAY} members={members} logs={[]} viewer={managerViewer} />,
            );

            expect(screen.queryByRole("button", { name: /Carlos Ruiz/ })).not.toBeInTheDocument();
        });

        it("al pulsar el circulo muestra el nombre completo en un popover (#444)", async () => {
            render(
                <DayTimeline date={DAY} members={members} logs={[]} viewer={managerViewer} />,
            );

            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

            fireEvent.click(screen.getByRole("button", { name: "Ana Lopez" }));

            const dialog = await screen.findByRole("dialog");
            expect(within(dialog).getByText("Ana Lopez")).toBeInTheDocument();
            expect(within(dialog).queryByText("Inactivo")).not.toBeInTheDocument();
        });

        it("el circulo de un monitor inactivo con turno indica (inactivo) en aria-label y muestra Inactivo en el popover (#444, R-TUR-31)", async () => {
            render(
                <DayTimeline
                    date={DAY}
                    members={members}
                    logs={[makeLog({ id: "log-carlos", userId: "u-carlos" })]}
                    viewer={managerViewer}
                />,
            );

            const carlosButton = screen.getByRole("button", { name: "Carlos Ruiz (inactivo)" });
            expect(carlosButton).toHaveAttribute("aria-label", "Carlos Ruiz (inactivo)");
            expect(carlosButton.textContent).toBe("C");
            expect(carlosButton.querySelector("span")).toHaveClass("opacity-60");

            fireEvent.click(carlosButton);

            const dialog = await screen.findByRole("dialog");
            expect(within(dialog).getByText("Carlos Ruiz")).toBeInTheDocument();
            expect(within(dialog).getByText("Inactivo")).toBeInTheDocument();
        });

        it("la variable --monitor-col se define solo con clases (2.75rem movil, 11rem desde sm) sin estilo en linea (#454, #444)", () => {
            const { container } = render(
                <DayTimeline date={DAY} members={members} logs={[]} viewer={managerViewer} />,
            );

            const grid = container.querySelector<HTMLElement>('[class~="sm:[--monitor-col:11rem]"]');
            expect(grid).not.toBeNull();
            // Sin estilo en linea que fije la variable: un inline la haria ganar a sm: en escritorio
            expect(grid!.style.getPropertyValue("--monitor-col")).toBe("");
            expect(grid!.getAttribute("style") ?? "").not.toMatch(/--monitor-col\s*:/);
            expect(grid!.className).toContain("[--monitor-col:2.75rem]");
            expect(grid!.className).toContain("sm:[--monitor-col:11rem]");

            // Ancho minimo de la rejilla: columna de monitor + 16 horas (06:00..21:00) x 56px
            expect(grid!.style.minWidth).toBe("calc(var(--monitor-col) + 896px)");
        });

        it("el circulo visible movil de Ana Lopez mide 32 px (h-8 w-8) y el boton conserva 44 px (h-11 w-11)", () => {
            render(<DayTimeline date={DAY} members={members} logs={[]} viewer={managerViewer} />);

            const anaButton = screen.getByRole("button", { name: "Ana Lopez" });
            expect(anaButton).toHaveClass("h-11", "w-11");
            expect(anaButton.className).not.toMatch(/\bh-8\b/);

            const circle = anaButton.querySelector<HTMLElement>("span");
            expect(circle).not.toBeNull();
            expect(circle).toHaveClass("h-8", "w-8", "rounded-full");
            expect(circle!.textContent).toBe("A");
        });

        it("la columna fija de monitor y el indicador de hora actual usan var(--monitor-col) como ancho/offset (#444)", () => {
            const { container } = render(
                <DayTimeline
                    date={DAY}
                    members={members}
                    logs={[]}
                    viewer={managerViewer}
                    now={new Date(2026, 2, 10, 10, 30, 0)}
                />,
            );

            const anaButton = screen.getByRole("button", { name: "Ana Lopez" });
            const monitorCell = anaButton.parentElement as HTMLElement;
            expect(monitorCell).toHaveClass("w-[var(--monitor-col)]");

            const indicator = screen.getByTestId("day-timeline-now-indicator");
            const indicatorWrapper = indicator.parentElement as HTMLElement;
            expect(indicatorWrapper.style.left).toBe("var(--monitor-col)");
            expect(container.querySelector('[class~="sm:[--monitor-col:11rem]"]')).not.toBeNull();
        });
    });
});
