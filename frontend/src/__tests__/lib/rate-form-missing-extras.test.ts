import { describe, it, expect } from "vitest";
import { findExtrasWithoutAmount } from "@/lib/utils/rate-form";

// Issue #563 (R-TAR-17): un plus sin importe (0, vacio o ausente) se avisa en el formulario de tarifas.

describe("findExtrasWithoutAmount: pluses sin importe (#563)", () => {
    // Issue #563: todos los pluses con importe > 0 -> ninguno pendiente
    it("devuelve lista vacia cuando todos los pluses tienen importe", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };
        const extras = { tarde: { Nocturnidad: { value: 12 } } };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual([]);
    });

    // Issue #563 (R-TAR-17): importe 0 cuenta como sin importe
    it("incluye un plus con valor 0", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };
        const extras = { tarde: { Nocturnidad: { value: 0 } } };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: campo vacio mientras se edita (value "") cuenta como sin importe
    it("incluye un plus con valor vacio", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };
        const extras = { tarde: { Nocturnidad: { value: "" as const } } };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: NaN (entrada invalida) cuenta como sin importe
    it("incluye un plus con valor NaN", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };
        const extras = { tarde: { Nocturnidad: { value: Number.NaN } } };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: plus ausente en extras del formulario -> sin importe
    it("incluye un plus ausente en extras", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };

        expect(findExtrasWithoutAmount(definitions, {})).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: extras indefinido (formulario sin valores) -> todos los pluses pendientes
    it("con extras indefinido lista todos los pluses", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: false }] },
        };

        expect(findExtrasWithoutAmount(definitions, undefined)).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: definiciones nulas o indefinidas no producen avisos
    it("sin definiciones devuelve lista vacia", () => {
        expect(findExtrasWithoutAmount(null, {})).toEqual([]);
        expect(findExtrasWithoutAmount(undefined, {})).toEqual([]);
    });

    // Issue #563: tipo sin opciones no tiene pluses que avisar
    it("ignora tipos sin opciones", () => {
        const definitions = {
            manana: { label: "Manana" },
            tarde: { label: "Tarde", options: [] },
        };

        expect(findExtrasWithoutAmount(definitions, {})).toEqual([]);
    });

    // Issue #563: opciones como objetos {name, per_unit}; los extras sin importe se detectan por name
    it("acepta opciones como objetos {name, per_unit}", () => {
        const definitions = {
            tarde: {
                label: "Tarde",
                options: [
                    { name: "Nocturnidad", per_unit: false },
                    { name: "Festivo", per_unit: false },
                ],
            },
        };
        const extras = { tarde: { Nocturnidad: { value: 10 } } };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual(["Tarde: Festivo"]);
    });

    // Issue #563: opciones en formato objeto con per_unit tambien cuentan
    it("acepta opciones objeto con per_unit", () => {
        const definitions = {
            tarde: { label: "Tarde", options: [{ name: "Nocturnidad", per_unit: true }] },
        };

        expect(findExtrasWithoutAmount(definitions, {})).toEqual(["Tarde: Nocturnidad"]);
    });

    // Issue #563: sin label se usa la clave del tipo de turno
    it("usa la clave del tipo cuando no hay label", () => {
        const definitions = {
            tarde: { options: [{ name: "Nocturnidad", per_unit: false }] },
        };

        expect(findExtrasWithoutAmount(definitions, {})).toEqual(["tarde: Nocturnidad"]);
    });

    // Issue #563: varios tipos, el orden es el de las definiciones y sus opciones
    it("devuelve los pendientes de varios tipos en el orden de las definiciones", () => {
        const definitions = {
            manana: { label: "Manana", options: [{ name: "A", per_unit: false }] },
            tarde: {
                label: "Tarde",
                options: [
                    { name: "B", per_unit: false },
                    { name: "C", per_unit: false },
                ],
            },
        };
        const extras = {
            manana: {},
            tarde: { B: { value: 5 }, C: { value: 0 } },
        };

        expect(findExtrasWithoutAmount(definitions, extras)).toEqual(["Manana: A", "Tarde: C"]);
    });
});
