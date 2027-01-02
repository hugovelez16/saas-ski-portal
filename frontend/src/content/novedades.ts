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
 * El PR `chore(release): prepara vX.Y.Z` anade aqui la entrada de la version, y la
 * comprobacion de CI (`scripts/check-novedades.mjs`) la exige en ese PR y en el PR
 * de `develop` a `main`. Sin entrada, no se publica la version.
 * Toda version lleva al menos una frase, aunque sea generica ("Mejoras internas y
 * de seguridad."): nunca se publica una version sin entrada.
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
        version: "1.7.0",
        fecha: "2027-01-02",
        puntos: [
            "La sesión se mantiene abierta mientras usas la aplicación, así no tienes que volver a entrar con frecuencia.",
            "La aplicación instalada en el iPhone se ve mejor: la barra de estado es oscura, el contenido ya no queda bajo la muesca y no se amplía sin querer al tocarla.",
            "En el móvil, el botón atrás cierra primero las hojas y los diálogos abiertos antes de salir de la pantalla.",
            "Si no hay conexión, la aplicación lo indica con un aviso «Sin conexión», y los avisos ya no tapan los botones en el móvil.",
            "Cada pantalla tiene una sola flecha de volver, arriba.",
        ],
    },
    {
        version: "1.6.1",
        fecha: "2026-12-28",
        puntos: [
            "Se quitan las transiciones entre pantallas de la aplicación móvil, que se veían entrecortadas.",
            "Los informes en PDF y la vista de impresión vuelven a mostrar la fecha de cada turno por horas.",
        ],
    },
    {
        version: "1.6.0",
        fecha: "2026-12-27",
        puntos: [
            "La aplicación móvil se siente más fluida: hay transiciones entre pantallas y los botones responden al tocarlos.",
            "Las listas recuerdan dónde estabas al volver desde un detalle y muestran un esqueleto mientras cargan.",
            "Se respeta la opción de movimiento reducido de tu dispositivo.",
            "Mejoras internas de funcionamiento.",
        ],
    },
    {
        version: "1.5.0",
        fecha: "2026-12-27",
        puntos: [
            "Novedades y la versión de la aplicación están ahora en el menú.",
            "En el móvil, los formularios y las listas se abren como hojas desde abajo y se cierran deslizando.",
            "\"Cambiar de empresa\" sustituye a \"Cambiar contexto\".",
            "El inicio de sesión es más limpio y el asistente de ayuda responde de forma más clara.",
            "Los errores se muestran en español y el desplazamiento en el móvil va mejor.",
        ],
    },
    {
        version: "1.4.0",
        fecha: "2026-12-27",
        puntos: [
            "Puedes ver las novedades de cada versión desde la aplicación.",
            "Cada plus por unidad admite su propia cantidad en los turnos.",
            "Mis tarifas avisa de los pluses sin importe y permite recalcular esos turnos.",
            "El móvil funciona mejor en horizontal, al volver atrás y con el teclado abierto.",
        ],
    },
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
    {
        version: "1.1.1",
        fecha: "2026-12-13",
        puntos: [
            "Los avisos push ya no abren una página de error.",
            "En el parte diario por monitor vuelve a verse el nombre del monitor en escritorio y el círculo con la inicial se ve más pequeño en el móvil.",
        ],
    },
    {
        version: "1.1.0",
        fecha: "2026-12-13",
        puntos: [
            "Nuevo selector de fecha en español, empezando en lunes, y selector de rango horario en los calendarios.",
            "El parte diario se ve más compacto en el móvil.",
            "Puedes elegir la cuenta de Google con la que entras, y los usuarios de Google pueden crear una contraseña.",
            "Puedes crear tu cuenta directamente desde la página principal.",
            "Mejoras en el asistente de ayuda y en el alta de turnos desde el móvil.",
        ],
    },
    {
        version: "1.0.0",
        fecha: "2026-12-10",
        puntos: [
            "Primera versión estable de la aplicación.",
            "Avisos push en el móvil.",
            "Inicio de sesión con Google y botón para mostrar u ocultar la contraseña.",
            "Asistente de ayuda dentro de la aplicación y guía para instalarla en el iPhone.",
            "Mensajes de error más claros y en español.",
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
