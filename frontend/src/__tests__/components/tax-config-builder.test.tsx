import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import {
    TaxConfigBuilder,
    validateTaxRows,
    taxRowsToConfig,
    taxConfigToRows,
} from "@/components/admin/tax-config-builder";

describe("validateTaxRows", () => {
    it("acepta el valor 0 y el valor 100", () => {
        const { errors } = validateTaxRows([
            { key: "A", value: "0" },
            { key: "B", value: "100" },
        ]);
        expect(errors).toEqual({});
    });

    it("rechaza nombre vacio, solo espacios y de mas de 50 caracteres", () => {
        const { errors } = validateTaxRows([
            { key: "", value: "1" },
            { key: "   ", value: "1" },
            { key: "x".repeat(51), value: "1" },
        ]);
        expect(errors[0]?.key).toBeDefined();
        expect(errors[1]?.key).toBeDefined();
        expect(errors[2]?.key).toBeDefined();
    });

    it("rechaza duplicados tras trim", () => {
        const { errors } = validateTaxRows([
            { key: "IRPF", value: "1" },
            { key: "IRPF ", value: "2" },
        ]);
        expect(errors[0]).toBeUndefined();
        expect(errors[1]?.key).toMatch(/duplicado/i);
    });

    it("rechaza valor vacio, NaN y fuera de rango", () => {
        const { errors } = validateTaxRows([
            { key: "A", value: "" },
            { key: "B", value: "abc" },
            { key: "C", value: "-1" },
            { key: "D", value: "100.5" },
        ]);
        expect(errors[0]?.value).toBeDefined();
        expect(errors[1]?.value).toBeDefined();
        expect(errors[2]?.value).toBeDefined();
        expect(errors[3]?.value).toBeDefined();
    });

    it("rechaza mas de 20 entradas", () => {
        const rows = Array.from({ length: 21 }, (_, i) => ({ key: `T${i}`, value: "1" }));
        expect(validateTaxRows(rows).global).toBeDefined();
    });

    it("acepta suma exacta de 100% y rechaza si supera 100%", () => {
        expect(
            validateTaxRows([
                { key: "IRPF", value: "70" },
                { key: "SS", value: "30" },
            ]).global
        ).toBeUndefined();

        expect(
            validateTaxRows([
                { key: "IRPF", value: "60" },
                { key: "SS", value: "50" },
            ]).global
        ).toMatch(/100%/);
    });
});

describe("conversion de escala", () => {
    it("pasa de 0..1 a 0..100 y vuelta sin ruido de coma flotante", () => {
        expect(taxConfigToRows({ SS: 0.0648, Cero: 0 })).toEqual([
            { key: "SS", value: "6.48" },
            { key: "Cero", value: "0" },
        ]);
        expect(taxRowsToConfig([{ key: " SS ", value: "6.48" }, { key: "Cero", value: "0" }])).toEqual({
            SS: 0.0648,
            Cero: 0,
        });
    });
});

describe("TaxConfigBuilder", () => {
    it("no precarga valores y guarda {} cuando se quitan todas las filas", () => {
        // Issue #547: Guardar exige un cambio; quitar el unico impuesto deja la configuracion vacia
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={onSave} />);
        fireEvent.click(screen.getByRole("button", { name: /Quitar impuesto IRPF/i }));
        expect(screen.queryByLabelText(/Nombre del impuesto/i)).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).toHaveBeenCalledWith({});
    });

    it("anade una fila vacia, valida y no guarda hasta ser correcta", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{}} onSave={onSave} />);
        fireEvent.click(screen.getByRole("button", { name: /Añadir impuesto/i }));
        const name = screen.getByLabelText(/Nombre del impuesto/i) as HTMLInputElement;
        const value = screen.getByLabelText(/Valor/i) as HTMLInputElement;
        expect(name.value).toBe("");
        expect(value.value).toBe("");

        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).not.toHaveBeenCalled();
        expect(screen.getByText(/nombre no puede estar vacío/i)).toBeInTheDocument();

        fireEvent.change(name, { target: { value: "IRPF" } });
        fireEvent.change(value, { target: { value: "0" } });
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).toHaveBeenCalledWith({ IRPF: 0 });
    });

    it("permite renombrar y quitar", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{ IRPF: 0.15, SS: 0.0648 }} onSave={onSave} />);
        const names = screen.getAllByLabelText(/Nombre del impuesto/i);
        fireEvent.change(names[0], { target: { value: "Retencion" } });
        fireEvent.click(screen.getByRole("button", { name: /Quitar impuesto SS/i }));
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).toHaveBeenCalledWith({ Retencion: 0.15 });
    });

    it("bloquea el guardado con nombres duplicados", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{ A: 0.1, B: 0.2 }} onSave={onSave} />);
        const names = screen.getAllByLabelText(/Nombre del impuesto/i);
        fireEvent.change(names[1], { target: { value: "A" } });
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).not.toHaveBeenCalled();
        expect(screen.getByText(/duplicado/i)).toBeInTheDocument();
    });

    it("muestra la suma de porcentajes y avisa y bloquea si supera el 100%", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{ IRPF: 0.6, SS: 0.5 }} onSave={onSave} />);
        expect(screen.getByText(/110%/)).toBeInTheDocument();
        expect(screen.getByRole("alert")).toHaveTextContent(/100%/);
        // Issue #547: Guardar exige un cambio previo; se renombra sin tocar la suma
        fireEvent.change(screen.getAllByLabelText(/Nombre del impuesto/i)[0], { target: { value: "IRPF2" } });
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).not.toHaveBeenCalled();
    });

    it("muestra la suma y permite guardar cuando suma exactamente 100%", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{ IRPF: 0.7, SS: 0.3 }} onSave={onSave} />);
        expect(screen.getByText(/100%/)).toBeInTheDocument();
        expect(screen.queryByRole("alert")).not.toBeInTheDocument();
        // Issue #547: Guardar exige un cambio previo; se renombra SS sin alterar los porcentajes
        fireEvent.change(screen.getAllByLabelText(/Nombre del impuesto/i)[1], { target: { value: "Seguridad" } });
        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).toHaveBeenCalledWith({ IRPF: 0.7, Seguridad: 0.3 });
    });

    it("acepta coma decimal en los porcentajes y calcula correctamente la fraccion 0..1", () => {
        const onSave = vi.fn();
        render(<TaxConfigBuilder initialValue={{}} onSave={onSave} />);
        fireEvent.click(screen.getByRole("button", { name: /Añadir impuesto/i }));
        const name = screen.getByLabelText(/Nombre del impuesto/i) as HTMLInputElement;
        const value = screen.getByLabelText(/Valor/i) as HTMLInputElement;

        fireEvent.change(name, { target: { value: "SS" } });
        fireEvent.change(value, { target: { value: "6,48" } });
        expect(screen.getByText(/6\.48%/)).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: /Guardar/i }));
        expect(onSave).toHaveBeenCalledWith({ SS: 0.0648 });
    });
});
