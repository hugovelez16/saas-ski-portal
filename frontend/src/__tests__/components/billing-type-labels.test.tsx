import { describe, it, expect, vi } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { BillingTable } from "@/components/manager/billing-table";
import { BillingBreakdownDialog } from "@/components/manager/billing-breakdown-dialog";
import type { DynamicBillingRow } from "@/lib/types";

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

// Definicion sin label: nunca se muestra la clave
const defs = { clases_surf: { unit: "hours" } } as unknown as Record<string, { unit: string; label: string }>;

const row: DynamicBillingRow = {
    userId: "u-1",
    userName: "Ana",
    userEmail: "ana@test.com",
    isActive: true,
    byType: {
        clases_surf: { typeKey: "clases_surf", label: "", unit: "hours", quantity: 2, netAmount: 10, grossAmount: 12 },
    },
    totalNet: 10,
    totalGross: 12,
    logsCount: 1,
};

describe("Facturacion: nombre de los tipos de turno", () => {
    it("la cabecera de la tabla no muestra la clave", () => {
        render(<BillingTable data={[row]} worklogDefs={defs} />);

        expect(screen.getByText("Clases surf")).toBeInTheDocument();
        expect(screen.queryByText("clases_surf")).toBeNull();
    });

    it("el desglose no muestra la clave", () => {
        render(<BillingBreakdownDialog open onOpenChange={vi.fn()} row={row} worklogDefs={defs} />);

        expect(screen.getByText("Clases surf")).toBeInTheDocument();
        expect(screen.queryByText("clases_surf")).toBeNull();
    });
});
