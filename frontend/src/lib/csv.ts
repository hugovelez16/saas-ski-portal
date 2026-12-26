/** Inicios que una hoja de calculo interpreta como formula. */
const FORMULA_START = /^[=+\-@\t\r]/;

/**
 * Antepone ' a los textos que una hoja de calculo ejecutaria como formula. Solo actua sobre
 * cadenas: los numeros se devuelven sin cambios. No aplicar a numeros ya formateados.
 */
export function sanitizeCsvText<T>(value: T): T | string {
    return typeof value === "string" && FORMULA_START.test(value) ? `'${value}` : value;
}

/** Numero con coma decimal (formato espanol). Los CSV usan ";" como separador de campos. */
export function toDecimalComma(value: number, digits = 2): string {
    return value.toFixed(digits).replace(".", ",");
}
