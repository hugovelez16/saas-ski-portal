/**
 * Novedades de cada version, escritas para el usuario final (issue #537).
 *
 * Reglas de redaccion:
 * - De 1 a 5 frases cortas y sin tecnicismos por version.
 * - Solo cambios que el usuario nota. Lo interno se agrupa en una frase generica
 *   ("Mejoras de seguridad", "Mejoras de rendimiento") o no aparece.
 * - El detalle tecnico vive en CHANGELOG.md y en las releases de GitHub.
 *
 * Este fichero lo prepara la release (ADR-0001): los PR de cada issue no lo tocan.
 * El orden del array no importa: `ordenarNovedades` los ordena por version.
 */
export type Novedad = {
    /** Version publicada, sin prefijo "v" (por ejemplo "1.3.0"). */
    version: string;
    /** Fecha de publicacion en formato ISO (AAAA-MM-DD). */
    fecha: string;
    /** De 1 a 5 frases amigables. */
    puntos: string[];
};

export const NOVEDADES: Novedad[] = [
    {
        version: "1.3.1",
        fecha: "2026-12-26",
        puntos: ["Tus tarifas ya no vuelven a cero al recargar la página."],
    },
    {
        version: "1.3.0",
        fecha: "2026-12-26",
        puntos: [
            "Puedes crear hasta 5 trabajos con tu cuenta gratuita.",
            "Tus informes personales son gratis y solo incluyen tus turnos.",
            "Los tipos de turno, los pluses y tus tarifas están ahora en Mis tarifas.",
            "Textos en español y con tildes en más pantallas.",
            "Mejoras de seguridad y de funcionamiento del servidor.",
        ],
    },
    {
        version: "1.2.0",
        fecha: "2026-12-25",
        puntos: [
            "Puedes pedir ayuda por WhatsApp desde el panel de ayuda y el menú Más.",
            "Puedes editar el importe de tus pluses desde la aplicación.",
            "Las horas de tus turnos se ven bien al importar el calendario.",
            "Mejoras de seguridad.",
        ],
    },
];

/** Numeros de una version ("1.3.0-dev.2" -> [1, 3, 0]). Los trozos no numericos valen 0. */
function numerosDeVersion(version: string): number[] {
    return version
        .replace(/^v/, "")
        .split("-")[0]
        .split(".")
        .map((trozo) => {
            const numero = Number.parseInt(trozo, 10);
            return Number.isNaN(numero) ? 0 : numero;
        });
}

/** Compara dos versiones: negativo si `a` es anterior a `b`, positivo si es posterior. */
export function compararVersiones(a: string, b: string): number {
    const na = numerosDeVersion(a);
    const nb = numerosDeVersion(b);
    const largo = Math.max(na.length, nb.length);
    for (let i = 0; i < largo; i += 1) {
        const diferencia = (na[i] ?? 0) - (nb[i] ?? 0);
        if (diferencia !== 0) return diferencia;
    }
    return 0;
}

/** Devuelve una copia con las novedades de la version mas reciente a la mas antigua. */
export function ordenarNovedades(novedades: readonly Novedad[]): Novedad[] {
    return [...novedades].sort((a, b) => compararVersiones(b.version, a.version));
}
