"use client";

// Leyenda del cuadrante: un chip por monitor con el mismo color que sus eventos (issue #247).
import type { WorkLogEventColor } from "@/components/work-log-calendar";

export interface LegendMember {
    id: string;
    name: string;
    color: WorkLogEventColor;
}

export function MemberLegend({ members }: { members: LegendMember[] }) {
    if (members.length === 0) return null;
    return (
        // Las clases work-log-calendar y fc dan acceso a las variables de color de los eventos.
        <div className="work-log-calendar">
            <div className="fc flex flex-wrap items-center gap-2" aria-label="Leyenda de monitores">
                {members.map((m) => (
                    <span
                        key={m.id}
                        className={`fc-event fc-event-${m.color} !static inline-block rounded-md px-2 py-0.5 text-xs font-medium`}
                    >
                        {m.name}
                    </span>
                ))}
            </div>
        </div>
    );
}
