import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import {
    TaxOverridesFields,
    parsePercentText,
    compactTaxOverrides,
    hasInvalidTaxOverrides,
} from "@/components/admin/tax-overrides-fields";

describe("helpers de overrides", () => {
    it("parsePercentText: vacio es null, 0 es valido, acepta coma o punto y fuera de rango es NaN", () => {
        expect(parsePercentText("")).toBeNull();
        expect(parsePercentText("0")).toBe(0);
        expect(parsePercentText("6.48")).toBe(0.0648);
        expect(parsePercentText("6,48")).toBe(0.0648);
        expect(parsePercentText("6,4,8")).toBeNaN();
        expect(parsePercentText("101")).toBeNaN();
        expect(parsePercentText("-1")).toBeNaN();
        expect(parsePercentText("abc")).toBeNaN();
    });

    it("compactTaxOverrides elimina nulls pero conserva 0", () => {
        expect(compactTaxOverrides({ A: null, B: 0, C: 0.1 })).toEqual({ B: 0, C: 0.1 });
    });

    it("hasInvalidTaxOverrides detecta NaN", () => {
        expect(hasInvalidTaxOverrides({ A: NaN })).toBe(true);
        expect(hasInvalidTaxOverrides({ A: null, B: 0 })).toBe(false);
    });
});

describe("TaxOverridesFields", () => {
    it("muestra un campo por clave de empresa mas las claves extra del override", () => {
        render(
            <TaxOverridesFields
                companyTaxConfig={{ IRPF: 0.15, SS: 0.0648 }}
                value={{ IRPF: 0.1, Extra: 0.02 }}
                onChange={() => {}}
            />
        );
        expect((screen.getByLabelText(/IRPF/) as HTMLInputElement).value).toBe("10");
        expect((screen.getByLabelText(/SS/) as HTMLInputElement).value).toBe("");
        expect((screen.getByLabelText(/Extra/) as HTMLInputElement).value).toBe("2");
    });

    it("sin overrides no precarga nada", () => {
        render(<TaxOverridesFields companyTaxConfig={{ IRPF: 0.15 }} value={{}} onChange={() => {}} />);
        expect((screen.getByLabelText(/IRPF/) as HTMLInputElement).value).toBe("");
    });

    it("emite fracciones 0..1, null al vaciar y acepta 0", () => {
        const onChange = vi.fn();
        render(<TaxOverridesFields companyTaxConfig={{ IRPF: 0.15 }} value={{ IRPF: 0.1 }} onChange={onChange} />);
        const input = screen.getByLabelText(/IRPF/);

        fireEvent.change(input, { target: { value: "0" } });
        expect(onChange).toHaveBeenLastCalledWith({ IRPF: 0 });

        fireEvent.change(input, { target: { value: "7.5" } });
        expect(onChange).toHaveBeenLastCalledWith({ IRPF: 0.075 });

        fireEvent.change(input, { target: { value: "" } });
        expect(onChange).toHaveBeenLastCalledWith({ IRPF: null });
    });

    it("marca error y emite NaN con un valor fuera de rango", () => {
        const onChange = vi.fn();
        render(<TaxOverridesFields companyTaxConfig={{ IRPF: 0.15 }} value={{}} onChange={onChange} />);
        fireEvent.change(screen.getByLabelText(/IRPF/), { target: { value: "150" } });
        const last = onChange.mock.calls.at(-1)?.[0];
        expect(Number.isNaN(last.IRPF)).toBe(true);
        expect(screen.getByText(/entre 0 y 100/i)).toBeInTheDocument();
    });

    it("muestra la suma efectiva y avisa si supera el 100%", () => {
        render(
            <TaxOverridesFields
                companyTaxConfig={{ IRPF: 0.6, SS: 0.2 }}
                value={{ Extra: 0.3 }}
                onChange={() => {}}
            />
        );
        expect(screen.getByText(/110%/)).toBeInTheDocument();
        expect(screen.getByRole("alert")).toHaveTextContent(/100%/);
    });

    it("conserva impuestos propios como no editables cuando isManaged es true", () => {
        render(
            <TaxOverridesFields
                companyTaxConfig={{ IRPF: 0.15 }}
                value={{ Mutua: 0.05 }}
                onChange={() => {}}
                isManaged={true}
            />
        );
        const mutuaInput = screen.getByLabelText(/Mutua/) as HTMLInputElement;
        expect(mutuaInput.disabled).toBe(true);
        expect(screen.getByText(/no editable en modo gestionado/i)).toBeInTheDocument();
    });
});

describe("TaxOverridesFields: anadir impuesto propio (R-TAR-08, R-ACC-74, R-TAR-16)", () => {
    // Regla: un admin puede anadir impuestos propios del usuario (issue #356).
    // Nombre: trim, no vacio, maximo 50 caracteres, no duplicado de empresa ni de value.
    // Porcentaje: 0..100 (0 valido, coma o punto), obligatorio.
    // Suma efectiva (empresa + overrides) no puede superar 100%.

    const NAME_LABEL = "Nombre del impuesto";
    const PERCENT_LABEL = "Porcentaje del impuesto (%)";
    const ADD_BUTTON = /a[nñ]adir impuesto/i;

    function renderAddable(
        overrides: {
            companyTaxConfig?: Record<string, number>;
            value?: Record<string, number | null>;
            disabled?: boolean;
        } = {}
    ) {
        const onChange = vi.fn();
        render(
            <TaxOverridesFields
                companyTaxConfig={{}}
                value={{}}
                onChange={onChange}
                allowAddCustom
                {...overrides}
            />
        );
        return { onChange };
    }

    function fillAndSubmit(name: string, percent: string) {
        fireEvent.change(screen.getByLabelText(NAME_LABEL), { target: { value: name } });
        fireEvent.change(screen.getByLabelText(PERCENT_LABEL), { target: { value: percent } });
        fireEvent.click(screen.getByRole("button", { name: ADD_BUTTON }));
    }

    // Regla: sin allowAddCustom (por defecto false) no se ofrece alta de impuestos propios.
    it("sin allowAddCustom no muestra boton ni campos para anadir impuesto", () => {
        render(<TaxOverridesFields companyTaxConfig={{ IRPF: 0.15 }} value={{}} onChange={() => {}} />);
        expect(screen.queryByRole("button", { name: ADD_BUTTON })).toBeNull();
        expect(screen.queryByLabelText(NAME_LABEL)).toBeNull();
        expect(screen.queryByLabelText(PERCENT_LABEL)).toBeNull();
    });

    // Regla: disabled bloquea el alta aunque allowAddCustom sea true.
    it("con disabled no muestra boton ni campos para anadir impuesto", () => {
        renderAddable({ companyTaxConfig: { IRPF: 0.15 }, disabled: true });
        expect(screen.queryByRole("button", { name: ADD_BUTTON })).toBeNull();
        expect(screen.queryByLabelText(NAME_LABEL)).toBeNull();
    });

    // Regla: el alta debe estar disponible aunque la empresa no tenga impuestos.
    it("con allowAddCustom muestra campos y boton aunque no haya impuestos", () => {
        renderAddable();
        expect(screen.getByLabelText(NAME_LABEL)).toBeInTheDocument();
        expect(screen.getByLabelText(PERCENT_LABEL)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: ADD_BUTTON })).toBeInTheDocument();
    });

    // Regla: alta feliz; "1,5" se convierte a fraccion 0.015 y conserva el value previo.
    it("anade el impuesto propio con coma decimal y conserva el value previo", () => {
        const { onChange } = renderAddable({ companyTaxConfig: { IRPF: 0.15 }, value: { IRPF: 0.1 } });
        fillAndSubmit("Mutua", "1,5");
        expect(onChange).toHaveBeenCalledTimes(1);
        expect(onChange).toHaveBeenCalledWith({ IRPF: 0.1, Mutua: 0.015 });
    });

    // Regla: tras anadir, los campos de alta se vacian.
    it("vacia los campos de alta tras anadir", () => {
        renderAddable();
        fillAndSubmit("Mutua", "1,5");
        expect((screen.getByLabelText(NAME_LABEL) as HTMLInputElement).value).toBe("");
        expect((screen.getByLabelText(PERCENT_LABEL) as HTMLInputElement).value).toBe("");
    });

    // Regla: el nombre se recorta antes de guardarse.
    it("recorta los espacios del nombre", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("  Mutua ", "2");
        expect(onChange).toHaveBeenCalledWith({ Mutua: 0.02 });
    });

    // Regla: porcentaje 0 es un valor valido (impuesto a 0%).
    it("acepta porcentaje 0 como valido", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("Exento", "0");
        expect(onChange).toHaveBeenCalledWith({ Exento: 0 });
    });

    // Regla: nombre de hasta 50 caracteres es valido (limite inclusivo).
    it("acepta un nombre de exactamente 50 caracteres", () => {
        const { onChange } = renderAddable();
        const name = "A".repeat(50);
        fillAndSubmit(name, "1");
        expect(onChange).toHaveBeenCalledWith({ [name]: 0.01 });
    });

    // Regla: nombre vacio o solo espacios se rechaza.
    it.each([["   "], [""]])("rechaza el nombre vacio o de espacios (%j)", (name) => {
        const { onChange } = renderAddable();
        fillAndSubmit(name, "5");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: nombre duplicado de una clave de empresa (comparado tras trim).
    it("rechaza un nombre duplicado de un impuesto de la empresa", () => {
        const { onChange } = renderAddable({ companyTaxConfig: { IRPF: 0.15 } });
        fillAndSubmit(" IRPF ", "5");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: nombre duplicado de una clave ya presente en value (impuesto propio existente).
    it("rechaza un nombre duplicado de un override existente", () => {
        const { onChange } = renderAddable({ value: { Extra: 0.02 } });
        fillAndSubmit("Extra ", "5");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: porcentaje obligatorio.
    it("rechaza porcentaje vacio", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("Mutua", "");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: porcentaje debe ser numerico.
    it("rechaza porcentaje no numerico", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("Mutua", "abc");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: porcentaje en rango 0..100.
    it("rechaza porcentaje fuera de 0..100", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("Mutua", "101");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: nombre maximo 50 caracteres.
    it("rechaza un nombre de mas de 50 caracteres", () => {
        const { onChange } = renderAddable();
        fillAndSubmit("A".repeat(51), "1");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    // Regla: la suma efectiva (empresa + overrides) no puede superar 100%.
    it("rechaza el alta si la suma efectiva supera 100%", () => {
        const { onChange } = renderAddable({ companyTaxConfig: { IRPF: 0.9 } });
        fillAndSubmit("Mutua", "20");
        expect(onChange).not.toHaveBeenCalled();
        expect(screen.getByRole("alert")).toHaveTextContent(/100%/);
    });
});
