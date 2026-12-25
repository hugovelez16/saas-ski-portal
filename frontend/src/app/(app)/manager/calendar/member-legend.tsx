"use client";

// Leyenda del cuadrante: un chip de filtro por monitor con el mismo color que sus eventos (issues #247, #336).
import { useState } from "react";
import type { WorkLogEventColor } from "@/components/work-log-calendar";

export interface LegendMember {
    id: string;
    name: string;
    color: WorkLogEventColor;
}

export interface MemberLegendProps {
    members: LegendMember[];
    /** Id del monitor filtrado, o "all" para ver todos. */
    selectedId: string;
    /** Pulsar un chip no seleccionado llama con su id; pulsar el seleccionado llama con "all". */
    onSelect: (id: string) => void;
    /** Numero maximo de chips visibles antes de plegar el resto en un boton "+n". */
    maxVisible?: number;
}

/** "Ana Garcia Lopez" -> "Ana G."; un solo nombre se muestra tal cual. */
function abbreviateName(name: string): string {
    const parts = name.trim().split(/\s+/);
    if (parts.length < 2) return name.trim();
    const initial = Array.from(parts[1])[0] ?? "";
    return `${parts[0]} ${initial}.`;
}

function LegendChip({
    member,
    pressed,
    onToggle,
}: {
    member: LegendMember;
    pressed: boolean;
    onToggle: (id: string) => void;
}) {
    return (
        <button
            type="button"
            aria-pressed={pressed}
            title={member.name}
            data-sensitive
            onClick={() => onToggle(member.id)}
            className="work-log-legend-chip inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border border-slate-200 bg-white px-2 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
        >
            <span
                data-testid="legend-swatch"
                aria-hidden="true"
                className={`work-log-legend-swatch fc-event-${member.color}`}
            />
            <span>{abbreviateName(member.name)}</span>
        </button>
    );
}

export function MemberLegend({ members, selectedId, onSelect, maxVisible = 12 }: MemberLegendProps) {
    const [expanded, setExpanded] = useState(false);

    if (members.length === 0) return null;

    const visible = members.slice(0, maxVisible);
    const hidden = members.slice(maxVisible);

    const handleToggle = (id: string) => {
        onSelect(id === selectedId ? "all" : id);
    };

    return (
        // Las clases work-log-calendar y fc dan acceso a las variables de color de los eventos.
        <div className="work-log-calendar work-log-calendar-legend">
            <div className="fc work-log-legend" role="group" aria-label="Leyenda de monitores">
                <div className="flex flex-wrap items-center gap-2">
                    {visible.map((m) => (
                        <LegendChip
                            key={m.id}
                            member={m}
                            pressed={selectedId === m.id}
                            onToggle={handleToggle}
                        />
                    ))}
                    {hidden.length > 0 ? (
                        <button
                            type="button"
                            aria-expanded={expanded}
                            onClick={() => setExpanded((value) => !value)}
                            className="work-log-legend-chip inline-flex items-center whitespace-nowrap rounded-md border border-slate-200 bg-white px-2 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                        >
                            {`+${hidden.length}`}
                        </button>
                    ) : null}
                </div>
                {expanded && hidden.length > 0 ? (
                    <div role="group" aria-label="Mas monitores" className="mt-2 flex flex-wrap items-center gap-2">
                        {hidden.map((m) => (
                            <LegendChip
                                key={m.id}
                                member={m}
                                pressed={selectedId === m.id}
                                onToggle={handleToggle}
                            />
                        ))}
                    </div>
                ) : null}
            </div>
        </div>
    );
}
