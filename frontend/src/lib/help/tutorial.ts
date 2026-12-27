import type { PushEnvironment } from "@/lib/push-platform";
import type { HelpRole } from "./content";

export type InstallPromptEnv = Pick<PushEnvironment, "platform" | "installed">;
export type IphoneInstallVariant = "ios-safari" | "ios-other-browser";

export const INSTALL_IPHONE_STEP_ID = "install-iphone";

export interface TutorialStep {
    id: string;
    title: string;
    description: string;
    /** Selector CSS del elemento a resaltar; null para un paso centrado. */
    target: string | null;
}

const MENU = '[data-tutorial="menu"]';
const CONTEXT = '[data-tutorial="context"]';
const CONTENT = '[data-tutorial="content"]';
const HELP_BUTTON = '[data-tutorial="help-button"]';

const ASSISTANT_STEP: TutorialStep = {
    id: "assistant",
    title: "Pregunta al asistente",
    description:
        "Abre este botón y pulsa «Preguntar al asistente» para chatear con el asistente de ayuda sobre cómo usar la aplicación.",
    target: HELP_BUTTON,
};

const HELP_STEP: TutorialStep = {
    id: "help",
    title: "Ayuda en cualquier momento",
    description:
        "Este botón abre la ayuda de la página en la que estás. Desde ahí puedes volver a ver este tutorial cuando quieras.",
    target: HELP_BUTTON,
};

const STEPS: Record<HelpRole, TutorialStep[]> = {
    admin: [
        {
            id: "welcome",
            title: "Te damos la bienvenida",
            description:
                "Como administrador de la plataforma gestionas empresas, usuarios, módulos y auditoría. Te mostramos lo esencial en unos pasos.",
            target: null,
        },
        {
            id: "menu",
            title: "Menú de administración",
            description:
                "Desde el menú lateral accedes a la gestión de empresas, usuarios, módulos y al registro de auditoría.",
            target: MENU,
        },
        {
            id: "context",
            title: "Tu perfil y contexto",
            description:
                "Aquí ves tu usuario y puedes cambiar de contexto para actuar como responsable o trabajador de una empresa.",
            target: CONTEXT,
        },
        {
            id: "content",
            title: "Gestión de empresas",
            description:
                "En la página de inicio administras las empresas de la plataforma: crearlas, editarlas y revisar su estado.",
            target: CONTENT,
        },
        ASSISTANT_STEP,
        HELP_STEP,
    ],
    manager: [
        {
            id: "welcome",
            title: "Te damos la bienvenida",
            description:
                "Como responsable gestionas tu empresa: dashboard, calendario, turnos, usuarios y facturación. Te mostramos lo esencial.",
            target: null,
        },
        {
            id: "menu",
            title: "Menú de la empresa",
            description:
                "El menú lateral reúne el dashboard, el calendario, los turnos, los usuarios y la facturación de tu empresa.",
            target: MENU,
        },
        {
            id: "context",
            title: "Empresa activa",
            description:
                "Aquí ves tu usuario y la empresa en la que trabajas. Con «Cambiar contexto», en el menú lateral, cambias de empresa o de rol, creas un trabajo propio o renombras el activo si es un trabajo propio.",
            target: CONTEXT,
        },
        {
            id: "content",
            title: "Dashboard del responsable",
            description:
                "En el dashboard consultas la actividad de tu equipo y accedes rápido a las tareas habituales.",
            target: CONTENT,
        },
        ASSISTANT_STEP,
        HELP_STEP,
    ],
    worker: [
        {
            id: "welcome",
            title: "Te damos la bienvenida",
            description:
                "Como trabajador registras tu jornada y consultas tu actividad. Te mostramos lo esencial en unos pasos.",
            target: null,
        },
        {
            id: "menu",
            title: "Tu menú",
            description:
                "Desde el menú lateral accedes a \"Inicio\", a tus registros de jornada (Turnos) y al calendario.",
            target: MENU,
        },
        {
            id: "context",
            title: "Empresa activa",
            description:
                "Aquí ves tu usuario y la empresa en la que trabajas. Con «Cambiar contexto», en el menú lateral, cambias de empresa, creas un trabajo propio o renombras el activo si es un trabajo propio.",
            target: CONTEXT,
        },
        {
            id: "content",
            title: "Tu inicio",
            description:
                "En Inicio ves un resumen de tu actividad y puedes añadir un nuevo registro de jornada.",
            target: CONTENT,
        },
        ASSISTANT_STEP,
        HELP_STEP,
    ],
};

const MOBILE_NAV_STEPS: Record<HelpRole, TutorialStep> = {
    admin: {
        id: "nav",
        title: "Barra inferior",
        description:
            "Desde la barra inferior accedes a empresas, usuarios, módulos y auditoría. Lo que no cabe en la barra está en Más.",
        target: '[data-tutorial="bottom-nav"]',
    },
    manager: {
        id: "nav",
        title: "Barra inferior",
        description:
            "Desde la barra inferior accedes a las secciones principales de tu empresa: dashboard, calendario, turnos, usuarios y facturación. Lo que no cabe en la barra está en Más.",
        target: '[data-tutorial="bottom-nav"]',
    },
    worker: {
        id: "nav",
        title: "Barra inferior",
        description:
            "Desde la barra inferior accedes a \"Inicio\", a tus registros de jornada (Turnos) y al calendario. Lo que no cabe en la barra está en Más.",
        target: '[data-tutorial="bottom-nav"]',
    },
};

const MOBILE_MORE_STEP: TutorialStep = {
    id: "more",
    title: "Menú Más",
    description:
        "Pulsa Más para abrir tu perfil, la ayuda, el soporte y cerrar sesión.",
    target: '[data-tutorial="more"]',
};

// Issue #559: en movil la ayuda vive en la cabecera (icono de asistente y boton "?").
const MOBILE_ASSISTANT_STEP: TutorialStep = {
    id: "assistant",
    title: "Pregunta al asistente",
    description:
        "Toca el icono de asistente de la cabecera o el botón «?» y pulsa «Preguntar al asistente» para chatear con el asistente de ayuda sobre cómo usar la aplicación.",
    target: HELP_BUTTON,
};

const MOBILE_MORE_CONTEXT_DESCRIPTION =
    "Pulsa Más para abrir tu perfil, la ayuda, el soporte y cerrar sesión. En tu perfil, «Cambiar contexto» te deja crear un trabajo propio y renombrar el activo si es un trabajo propio.";

const INSTALL_IPHONE_SAFARI_STEP: TutorialStep = {
    id: INSTALL_IPHONE_STEP_ID,
    title: "Instala la aplicación en tu iPhone",
    description:
        "Añádela a tu pantalla de inicio para tener acceso rápido y usarla como una app real: pulsa Compartir en Safari, elige «Añadir a pantalla de inicio» y abre la aplicación desde el icono nuevo.",
    target: null,
};

const INSTALL_IPHONE_OTHER_BROWSER_STEP: TutorialStep = {
    id: INSTALL_IPHONE_STEP_ID,
    title: "Abre esta página en Safari",
    description:
        "Para añadir la aplicación a la pantalla de inicio de tu iPhone necesitas abrirla en Safari. Copia la dirección y ábrela en Safari para instalarla con acceso rápido y apariencia de app real.",
    target: null,
};

export function resolveIphoneInstallVariant(
    env: InstallPromptEnv | null | undefined,
): IphoneInstallVariant | null {
    if (!env || env.installed) return null;
    if (env.platform === "ios-safari" || env.platform === "ios-other-browser") {
        return env.platform;
    }
    return null;
}

export function shouldShowIphoneInstall(env: InstallPromptEnv | null | undefined): boolean {
    return resolveIphoneInstallVariant(env) !== null;
}

export function getIphoneInstallStep(env?: InstallPromptEnv | null): TutorialStep | null {
    const variant = resolveIphoneInstallVariant(env);
    if (!variant) return null;
    return variant === "ios-safari"
        ? { ...INSTALL_IPHONE_SAFARI_STEP }
        : { ...INSTALL_IPHONE_OTHER_BROWSER_STEP };
}

/** Pasos del tutorial para un rol; sin rol reconocible se usa la variante worker. */
export function getTutorialSteps(
    role: HelpRole | null,
    mobile = false,
    env?: InstallPromptEnv | null,
): TutorialStep[] {
    const key = role ?? "worker";
    const desktop = STEPS[key];
    let steps: TutorialStep[];
    if (!mobile) {
        steps = desktop.map((step) => ({ ...step }));
    } else {
        const byId = (id: string) => desktop.find((step) => step.id === id)!;
        steps = [
            byId("welcome"),
            MOBILE_NAV_STEPS[key],
            key === "admin"
                ? MOBILE_MORE_STEP
                : { ...MOBILE_MORE_STEP, description: MOBILE_MORE_CONTEXT_DESCRIPTION },
            byId("content"),
            MOBILE_ASSISTANT_STEP,
            HELP_STEP,
        ].map((step) => ({ ...step }));
    }

    const installStep = getIphoneInstallStep(env);
    if (installStep) {
        steps.splice(steps.length - 1, 0, installStep);
    }
    return steps;
}

export function tutorialStorageKey(userId: string): string {
    return `tutorial-seen:${userId}`;
}

function defaultStorage(): Storage | undefined {
    if (typeof window === "undefined" || !window) return undefined;
    return window.localStorage;
}

/** true si el usuario ya vio el tutorial o si no hay almacenamiento utilizable. */
export function hasSeenTutorial(
    userId: string,
    storage?: Pick<Storage, "getItem">,
): boolean {
    try {
        const store = storage ?? defaultStorage();
        if (!store) return true;
        return store.getItem(tutorialStorageKey(userId)) === "1";
    } catch {
        return true;
    }
}

export function markTutorialSeen(
    userId: string,
    storage?: Pick<Storage, "setItem">,
): void {
    try {
        const store = storage ?? defaultStorage();
        store?.setItem(tutorialStorageKey(userId), "1");
    } catch {
        // Sin almacenamiento: no se molesta al usuario.
    }
}

export function shouldAutoStartTutorial(
    userId: string,
    storage?: Pick<Storage, "getItem">,
): boolean {
    return !hasSeenTutorial(userId, storage);
}

export function installGuideStorageKey(userId: string): string {
    return `install-guide-seen:${userId}`;
}

/** true si el usuario ya vio el aviso de instalacion o si no hay almacenamiento utilizable. */
export function hasSeenInstallGuide(
    userId: string,
    storage?: Pick<Storage, "getItem">,
): boolean {
    try {
        const store = storage ?? defaultStorage();
        if (!store) return true;
        return store.getItem(installGuideStorageKey(userId)) === "1";
    } catch {
        return true;
    }
}

export function markInstallGuideSeen(
    userId: string,
    storage?: Pick<Storage, "setItem">,
): void {
    try {
        const store = storage ?? defaultStorage();
        store?.setItem(installGuideStorageKey(userId), "1");
    } catch {
        // Sin almacenamiento: no se molesta al usuario.
    }
}

export function shouldAutoStartInstallGuide(
    userId: string,
    env: InstallPromptEnv | null | undefined,
    storage?: Pick<Storage, "getItem">,
): boolean {
    if (!shouldShowIphoneInstall(env)) return false;
    return !hasSeenInstallGuide(userId, storage);
}
