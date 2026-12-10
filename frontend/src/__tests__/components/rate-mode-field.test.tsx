import { describe, it, expect, vi } from "vitest";
import React, { useState } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { RateModeField } from "@/components/rate-mode-field";

describe("RateModeField", () => {
    it("muestra tarifa neta y boton para cambiar a bruta cuando isGross es false", () => {
        const onChange = vi.fn();
        render(<RateModeField isGross={false} onChange={onChange} />);

        expect(screen.getByText("Tarifa neta (sin deduccion)")).toBeInTheDocument();
        const button = screen.getByRole("button", { name: "Cambiar a tarifa bruta" });
        expect(button).toHaveAttribute("type", "button");
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();
        expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

        fireEvent.click(button);
        expect(onChange).toHaveBeenCalledTimes(1);
        expect(onChange).toHaveBeenCalledWith(true);
    });

    it("muestra tarifa bruta y boton para cambiar a neta cuando isGross es true", () => {
        const onChange = vi.fn();
        render(<RateModeField isGross={true} onChange={onChange} />);

        expect(screen.getByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        const button = screen.getByRole("button", { name: "Cambiar a tarifa neta" });
        expect(button).toHaveAttribute("type", "button");
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();
        expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

        fireEvent.click(button);
        expect(onChange).toHaveBeenCalledTimes(1);
        expect(onChange).toHaveBeenCalledWith(false);
    });

    it("mantiene el estado visible y deshabilita el boton cuando disabled es true", () => {
        const onChange = vi.fn();
        render(<RateModeField isGross={false} onChange={onChange} disabled />);

        expect(screen.getByText("Tarifa neta (sin deduccion)")).toBeInTheDocument();
        const button = screen.getByRole("button", { name: "Cambiar a tarifa bruta" });
        expect(button).toBeDisabled();

        fireEvent.click(button);
        expect(onChange).not.toHaveBeenCalled();
    });

    it("alterna entre neto y bruto actualizando texto fijo y accion", () => {
        function Wrapper() {
            const [isGross, setIsGross] = useState(false);
            return <RateModeField isGross={isGross} onChange={setIsGross} />;
        }

        render(<Wrapper />);

        expect(screen.getByText("Tarifa neta (sin deduccion)")).toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa bruta" }));

        expect(screen.getByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa neta" }));

        expect(screen.getByText("Tarifa neta (sin deduccion)")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cambiar a tarifa bruta" })).toBeInTheDocument();
    });
});
