import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ExtrasFields } from "@/components/rates/extras-fields";
import { buildExtrasFormValues, buildRateEntry } from "@/lib/utils/rate-form";

// R-TAR-17: un plus es una option del tipo con importe fijo o por unidad (per_unit).
// R-TAR-18: solo se editan los pluses que declara el tipo de turno.
// R-ACC-70 / R-ACC-71: sin permiso de edicion de tarifa, los controles quedan deshabilitados.
describe("ExtrasFields (R-TAR-17, R-TAR-18, R-ACC-70)", () => {
    it("no muestra nada si el tipo no tiene options", () => {
        const { container } = render(
            <ExtrasFields idPrefix="a" options={[]} value={{}} onChange={vi.fn()} />
        );
        expect(container).toBeEmptyDOMElement();
    });

    it("muestra una fila por option con su valor", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                options={["festivo", "nocturno"]}
                value={{ festivo: { value: 12.5, per_unit: false }, nocturno: { value: 0, per_unit: true } }}
                onChange={vi.fn()}
            />
        );
        expect((screen.getByLabelText("festivo (€)") as HTMLInputElement).value).toBe("12.5");
        expect(screen.getByLabelText("nocturno (€)")).toBeInTheDocument();
    });

    it("emite el cambio de importe y de per_unit", () => {
        const onChange = vi.fn();
        render(
            <ExtrasFields
                idPrefix="a"
                options={["festivo"]}
                value={{ festivo: { value: 1, per_unit: false } }}
                onChange={onChange}
            />
        );
        fireEvent.change(screen.getByLabelText("festivo (€)"), { target: { value: "7" } });
        expect(onChange).toHaveBeenLastCalledWith({ festivo: { value: 7, per_unit: false } });
        fireEvent.click(screen.getByRole("switch", { name: "festivo por unidad" }));
        expect(onChange).toHaveBeenLastCalledWith({ festivo: { value: 1, per_unit: true } });
    });

    it("en solo lectura deshabilita los controles", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                options={["festivo"]}
                value={{ festivo: { value: 3, per_unit: false } }}
                onChange={vi.fn()}
                disabled
            />
        );
        expect(screen.getByLabelText("festivo (€)")).toBeDisabled();
        expect(screen.getByRole("switch", { name: "festivo por unidad" })).toBeDisabled();
    });
});

describe("buildExtrasFormValues", () => {
    const defs = { particular: { options: ["festivo"] }, tutorial: { options: [] }, otro: {} };

    it("carga los extras guardados y pone 0 en los que faltan", () => {
        const result = buildExtrasFormValues(defs, {
            particular: { base_rate: 10, extras: { festivo: { value: 5, per_unit: true } } },
        });
        expect(result).toEqual({ particular: { festivo: { value: 5, per_unit: true } } });
        expect(buildExtrasFormValues(defs, {})).toEqual({
            particular: { festivo: { value: 0, per_unit: false } },
        });
    });
});

describe("buildRateEntry", () => {
    it("conserva los extras existentes aunque el formulario no los toque", () => {
        const existing = {
            base_rate: 10,
            tax_overrides: {},
            extras: { festivo: { value: 5, per_unit: true }, antiguo: { value: 2, per_unit: false } },
        };
        const entry = buildRateEntry({
            existingEntry: existing,
            baseRate: 11,
            taxOverrides: {},
            formExtras: buildExtrasFormValues({ particular: { options: ["festivo"] } }, { particular: existing }).particular,
        });
        expect(entry.base_rate).toBe(11);
        expect(entry.extras).toEqual(existing.extras);
    });

    it("conserva los extras si el tipo ya no declara options", () => {
        const entry = buildRateEntry({
            existingEntry: { base_rate: 1, extras: { festivo: { value: 5, per_unit: false } } },
            baseRate: 1,
            taxOverrides: {},
            formExtras: undefined,
        });
        expect(entry.extras).toEqual({ festivo: { value: 5, per_unit: false } });
    });

    it("envia el valor editado y omite los plus a cero que no existian", () => {
        const entry = buildRateEntry({
            existingEntry: undefined,
            baseRate: 0,
            taxOverrides: {},
            formExtras: {
                festivo: { value: 8.5, per_unit: true },
                nocturno: { value: 0, per_unit: false },
            },
        });
        expect(entry.extras).toEqual({ festivo: { value: 8.5, per_unit: true } });
    });

    it("permite poner a cero un plus que ya existia", () => {
        const entry = buildRateEntry({
            existingEntry: { extras: { festivo: { value: 5, per_unit: false } } },
            baseRate: 0,
            taxOverrides: {},
            formExtras: { festivo: { value: 0, per_unit: false } },
        });
        expect(entry.extras).toEqual({ festivo: { value: 0, per_unit: false } });
    });
});
