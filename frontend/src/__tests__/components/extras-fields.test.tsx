import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ExtrasFields } from "@/components/rates/extras-fields";
import { buildExtrasFormValues, buildRateEntry } from "@/lib/utils/rate-form";

// R-TAR-17: un plus es una option del tipo de turno con modo de calculo per_unit (fijo o por unidad).
// El importe va en extras de la tarifa del miembro; la pantalla del miembro solo edita el importe
// y muestra, como texto, el modo de calculo.
// R-TAR-18: solo se editan los pluses que declara el tipo de turno.
// R-ACC-70 / R-ACC-71: sin permiso de edicion de tarifa, los controles quedan deshabilitados.
describe("ExtrasFields (R-TAR-17, R-TAR-18, R-ACC-70)", () => {
    it("no muestra nada si el tipo no tiene options", () => {
        const { container } = render(
            <ExtrasFields idPrefix="a" options={[]} value={{}} onChange={vi.fn()} />
        );
        expect(container).toBeEmptyDOMElement();
    });

    it("no muestra nada si options es null o undefined", () => {
        const { container, rerender } = render(
            <ExtrasFields idPrefix="a" options={null} value={{}} onChange={vi.fn()} />
        );
        expect(container).toBeEmptyDOMElement();
        rerender(<ExtrasFields idPrefix="a" options={undefined} value={{}} onChange={vi.fn()} />);
        expect(container).toBeEmptyDOMElement();
    });

    // R-TAR-17: options son objetos {name, per_unit}
    it("muestra una fila por plus con su importe", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[
                    { name: "festivo", per_unit: false },
                    { name: "nocturno", per_unit: true },
                ]}
                value={{ festivo: { value: 12.5 }, nocturno: { value: 0 } }}
                onChange={vi.fn()}
            />
        );
        expect((screen.getByLabelText("festivo (€)") as HTMLInputElement).value).toBe("12.5");
        expect(screen.getByLabelText("nocturno (€)")).toBeInTheDocument();
    });

    // R-TAR-17, R-TAR-19: el modo de calculo se muestra como texto junto a cada plus, sin switch
    it("muestra el modo de calculo como texto y no pinta ningun switch", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[
                    { name: "festivo", per_unit: true },
                    { name: "nocturno", per_unit: false },
                ]}
                value={{ festivo: { value: 5 }, nocturno: { value: 3 } }}
                onChange={vi.fn()}
            />
        );
        expect(screen.getByText("Por hora")).toBeInTheDocument();
        expect(screen.getByText("Fijo por turno")).toBeInTheDocument();
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    });

    // R-TAR-17: el texto depende de la unidad del tipo (days -> "Por día")
    it("muestra Por día para un plus por unidad de un tipo en dias", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                unit="days"
                options={[{ name: "festivo", per_unit: true }]}
                value={{ festivo: { value: 5 } }}
                onChange={vi.fn()}
            />
        );
        expect(screen.getByText("Por día")).toBeInTheDocument();
    });

    // R-TAR-17: al editar el importe se emite solo { value }, sin per_unit
    it("emite el importe editado sin per_unit y conserva los demas pluses", () => {
        const onChange = vi.fn();
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[{ name: "festivo", per_unit: true }, "nocturno"]}
                value={{ festivo: { value: 1 }, nocturno: { value: 2 } }}
                onChange={onChange}
            />
        );
        fireEvent.change(screen.getByLabelText("festivo (€)"), { target: { value: "7" } });
        expect(onChange).toHaveBeenLastCalledWith({ festivo: { value: 7 }, nocturno: { value: 2 } });
        expect(onChange.mock.lastCall?.[0].festivo).not.toHaveProperty("per_unit");
    });

    // R-TAR-17: el modo de calculo no se puede cambiar desde la pantalla del miembro
    it("no permite cambiar el modo de calculo desde el miembro", () => {
        const onChange = vi.fn();
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[{ name: "festivo", per_unit: false }]}
                value={{ festivo: { value: 1 } }}
                onChange={onChange}
            />
        );
        expect(screen.queryByRole("switch", { name: "festivo por unidad" })).not.toBeInTheDocument();
        expect(screen.getByText("Fijo por turno")).toBeInTheDocument();
        expect(onChange).not.toHaveBeenCalled();
    });

    // R-ACC-70: en solo lectura el importe queda deshabilitado y el modo sigue visible como texto
    it("en solo lectura deshabilita el importe y muestra el modo de calculo", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[{ name: "festivo", per_unit: true }]}
                value={{ festivo: { value: 3 } }}
                onChange={vi.fn()}
                disabled
            />
        );
        expect(screen.getByLabelText("festivo (€)")).toBeDisabled();
        expect(screen.getByText("Por hora")).toBeInTheDocument();
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    });

    // Issue #538: el nombre del plus largo sin espacios no debe desbordar la fila en 390px
    it("el label del plus puede encogerse y partir palabras largas", () => {
        render(
            <ExtrasFields
                idPrefix="a"
                unit="hours"
                options={[{ name: "festivo", per_unit: true }]}
                value={{ festivo: { value: 3 } }}
                onChange={vi.fn()}
            />
        );
        const label = screen.getByText("festivo (€)");
        expect(label).toHaveClass("min-w-24");
        expect(label).toHaveClass("flex-1");
        expect(label).toHaveClass("[overflow-wrap:anywhere]");
    });
});

describe("buildExtrasFormValues (R-TAR-17)", () => {
    const defs = { particular: { options: [{ name: "festivo", per_unit: false }] }, tutorial: { options: [] }, otro: {} };

    // R-TAR-17: el formulario solo lleva el importe; el modo viene del tipo y no se copia
    it("carga los importes guardados sin per_unit y pone 0 en los que faltan", () => {
        const result = buildExtrasFormValues(defs, {
            particular: { base_rate: 10, extras: { festivo: { value: 5, per_unit: true } } },
        });
        expect(result).toEqual({ particular: { festivo: { value: 5 } } });
        expect(buildExtrasFormValues(defs, {})).toEqual({
            particular: { festivo: { value: 0 } },
        });
    });

    // R-TAR-17: options como objetos {name, per_unit} dan el formulario de cada tipo de turno
    it("acepta options como objetos {name, per_unit}", () => {
        const result = buildExtrasFormValues(
            {
                a: { options: [{ name: "festivo", per_unit: true }] },
                b: { options: [{ name: "nocturno", per_unit: false }] },
            },
            {},
        );
        expect(result).toEqual({
            a: { festivo: { value: 0 } },
            b: { nocturno: { value: 0 } },
        });
    });
});

describe("buildRateEntry (R-TAR-17)", () => {
    // R-TAR-17: los extras previos se conservan, sin per_unit (datos antiguos)
    it("conserva los extras existentes aunque el formulario no los toque, sin per_unit", () => {
        const existing = {
            base_rate: 10,
            tax_overrides: {},
            extras: { festivo: { value: 5, per_unit: true }, antiguo: { value: 2, per_unit: false } },
        };
        const entry = buildRateEntry({
            existingEntry: existing,
            baseRate: 11,
            taxOverrides: {},
            formExtras: buildExtrasFormValues({ particular: { options: [{ name: "festivo", per_unit: false }] } }, { particular: existing }).particular,
        });
        expect(entry.base_rate).toBe(11);
        expect(entry.extras).toEqual({ festivo: { value: 5 }, antiguo: { value: 2 } });
    });

    // R-TAR-17: si el tipo ya no declara options, los extras se conservan igual
    it("conserva los extras si el tipo ya no declara options", () => {
        const entry = buildRateEntry({
            existingEntry: { base_rate: 1, extras: { festivo: { value: 5, per_unit: false } } },
            baseRate: 1,
            taxOverrides: {},
            formExtras: undefined,
        });
        expect(entry.extras).toEqual({ festivo: { value: 5 } });
    });

    // R-TAR-17: un importe editado se escribe como { value }; un plus a cero nuevo no se escribe
    it("envia el valor editado sin per_unit y omite los plus a cero que no existian", () => {
        const entry = buildRateEntry({
            existingEntry: undefined,
            baseRate: 0,
            taxOverrides: {},
            formExtras: {
                festivo: { value: 8.5 },
                nocturno: { value: 0 },
            },
        });
        expect(entry.extras).toEqual({ festivo: { value: 8.5 } });
    });

    // R-TAR-17: poner a cero un plus que ya existia si se escribe
    it("permite poner a cero un plus que ya existia", () => {
        const entry = buildRateEntry({
            existingEntry: { extras: { festivo: { value: 5, per_unit: false } } },
            baseRate: 0,
            taxOverrides: {},
            formExtras: { festivo: { value: 0 } },
        });
        expect(entry.extras).toEqual({ festivo: { value: 0 } });
    });
});
