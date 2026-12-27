// Tests del tutorial guiado de bienvenida por rol (issue #192).
// Cubren los pasos por rol, la clave de almacenamiento por usuario, el marcado
// de "visto" y el comportamiento ante un almacenamiento que lanza excepciones.
// El tutorial no se relanza automaticamente tras verse: el relanzamiento manual
// no consulta el almacenamiento (ver el test de getTutorialSteps).

import { describe, it, expect, vi, afterEach } from 'vitest';
import {
    getTutorialSteps,
    tutorialStorageKey,
    hasSeenTutorial,
    markTutorialSeen,
    shouldAutoStartTutorial,
    INSTALL_IPHONE_STEP_ID,
    shouldShowIphoneInstall,
    resolveIphoneInstallVariant,
    installGuideStorageKey,
    hasSeenInstallGuide,
    markInstallGuideSeen,
    shouldAutoStartInstallGuide,
    type HelpRole,
} from '@/lib/help';

const ROLES: HelpRole[] = ['admin', 'manager', 'worker'];
const ALL_VARIANTS: (HelpRole | null)[] = [...ROLES, null];

// Selector del boton de ayuda: el ultimo paso de cada recorrido debe apuntar a el.
const HELP_BUTTON_TARGET = '[data-tutorial="help-button"]';

// Emojis: cualquier caracter de la propiedad Extended_Pictographic.
const EMOJI_REGEX = /\p{Extended_Pictographic}/u;

// Almacenamiento falso en memoria con la forma de Storage que usa el modulo.
function createFakeStorage(): Storage & { store: Map<string, string> } {
    const store = new Map<string, string>();
    return {
        store,
        get length() {
            return store.size;
        },
        clear: () => store.clear(),
        key: (index: number) => Array.from(store.keys())[index] ?? null,
        getItem: (key: string) => (store.has(key) ? store.get(key)! : null),
        setItem: (key: string, value: string) => {
            store.set(key, String(value));
        },
        removeItem: (key: string) => {
            store.delete(key);
        },
    };
}

// Almacenamiento que lanza en cualquier acceso (modo privado, cuota, etc.).
function createThrowingStorage(): Pick<Storage, 'getItem' | 'setItem'> {
    const fail = () => {
        throw new Error('storage no disponible');
    };
    return { getItem: fail, setItem: fail };
}

afterEach(() => {
    vi.unstubAllGlobals();
});

describe('tutorialStorageKey', () => {
    // Seccion "Tutorial de bienvenida": el estado de visto es por usuario.
    it('genera una clave con el prefijo tutorial-seen y el id de usuario', () => {
        const userId = crypto.randomUUID();
        expect(tutorialStorageKey(userId)).toBe(`tutorial-seen:${userId}`);
    });

    it('usa una clave distinta para cada usuario', () => {
        const userA = crypto.randomUUID();
        const userB = crypto.randomUUID();
        expect(tutorialStorageKey(userA)).not.toBe(tutorialStorageKey(userB));
    });
});

describe('hasSeenTutorial y markTutorialSeen', () => {
    // Un usuario que nunca ha visto el tutorial debe verlo.
    it('devuelve false la primera vez y true tras markTutorialSeen', () => {
        const storage = createFakeStorage();
        const userId = crypto.randomUUID();

        expect(hasSeenTutorial(userId, storage)).toBe(false);

        markTutorialSeen(userId, storage);

        expect(hasSeenTutorial(userId, storage)).toBe(true);
    });

    // markTutorialSeen escribe el valor "1" bajo la clave del usuario.
    it('guarda el valor "1" bajo la clave del usuario', () => {
        const storage = createFakeStorage();
        const userId = crypto.randomUUID();

        markTutorialSeen(userId, storage);

        expect(storage.store.get(tutorialStorageKey(userId))).toBe('1');
    });

    // Marcar el tutorial de un usuario no debe afectar a otro usuario.
    it('no altera el estado de otro usuario', () => {
        const storage = createFakeStorage();
        const userA = crypto.randomUUID();
        const userB = crypto.randomUUID();

        markTutorialSeen(userA, storage);

        expect(hasSeenTutorial(userA, storage)).toBe(true);
        expect(hasSeenTutorial(userB, storage)).toBe(false);
    });

    // Cualquier valor distinto de "1" no cuenta como visto.
    it('no considera visto un valor distinto de "1"', () => {
        const storage = createFakeStorage();
        const userId = crypto.randomUUID();
        storage.setItem(tutorialStorageKey(userId), '0');

        expect(hasSeenTutorial(userId, storage)).toBe(false);
    });

    // Usa window.localStorage cuando no se pasa almacenamiento explicito.
    it('usa window.localStorage por defecto', () => {
        const storage = createFakeStorage();
        vi.stubGlobal('window', { localStorage: storage });
        const userId = crypto.randomUUID();

        expect(hasSeenTutorial(userId)).toBe(false);

        markTutorialSeen(userId);

        expect(storage.store.get(tutorialStorageKey(userId))).toBe('1');
        expect(hasSeenTutorial(userId)).toBe(true);
    });
});

describe('shouldAutoStartTutorial', () => {
    // El arranque automatico solo ocurre si el usuario aun no lo ha visto.
    it('es true la primera vez y false tras marcarlo como visto', () => {
        const storage = createFakeStorage();
        const userId = crypto.randomUUID();

        expect(shouldAutoStartTutorial(userId, storage)).toBe(true);

        markTutorialSeen(userId, storage);

        expect(shouldAutoStartTutorial(userId, storage)).toBe(false);
    });

    // Un usuario distinto que no lo ha visto sigue teniendo arranque automatico.
    it('sigue siendo true para otro usuario que no lo ha visto', () => {
        const storage = createFakeStorage();
        const userA = crypto.randomUUID();
        const userB = crypto.randomUUID();

        markTutorialSeen(userA, storage);

        expect(shouldAutoStartTutorial(userB, storage)).toBe(true);
    });
});

describe('almacenamiento que lanza excepciones', () => {
    // Seccion "Tutorial de bienvenida": ante fallo de almacenamiento no se
    // molesta al usuario (hasSeen devuelve true).
    it('hasSeenTutorial devuelve true si getItem lanza', () => {
        const userId = crypto.randomUUID();
        expect(hasSeenTutorial(userId, createThrowingStorage())).toBe(true);
    });

    // Con hasSeen true, shouldAutoStart no arranca el tutorial.
    it('shouldAutoStartTutorial devuelve false si getItem lanza', () => {
        const userId = crypto.randomUUID();
        expect(shouldAutoStartTutorial(userId, createThrowingStorage())).toBe(false);
    });

    // markTutorialSeen traga la excepcion y no interrumpe la interfaz.
    it('markTutorialSeen no lanza si setItem lanza', () => {
        const userId = crypto.randomUUID();
        expect(() => markTutorialSeen(userId, createThrowingStorage())).not.toThrow();
    });

    // Si no existe window.localStorage (entorno sin almacenamiento) tampoco se
    // molesta al usuario.
    it('hasSeenTutorial devuelve true si no hay almacenamiento disponible', () => {
        vi.stubGlobal('window', undefined);
        const userId = crypto.randomUUID();
        expect(hasSeenTutorial(userId)).toBe(true);
    });
});

describe('relanzar el tutorial manualmente', () => {
    // Relanzar el tutorial a mano no depende del estado de "visto":
    // getTutorialSteps recibe solo el rol y no consulta el almacenamiento.
    it('getTutorialSteps no consulta el almacenamiento', () => {
        const fake = createFakeStorage();
        const getItemSpy = vi.spyOn(fake, 'getItem');
        vi.stubGlobal('window', { localStorage: fake });
        vi.stubGlobal('localStorage', fake);

        const userId = crypto.randomUUID();
        markTutorialSeen(userId, fake);
        expect(hasSeenTutorial(userId, fake)).toBe(true);
        getItemSpy.mockClear();

        for (const role of ALL_VARIANTS) {
            expect(getTutorialSteps(role).length).toBeGreaterThan(0);
        }

        expect(getItemSpy).not.toHaveBeenCalled();
    });
});

describe('getTutorialSteps', () => {
    // Cada variante de rol (y la de null) ofrece un recorrido de 4 a 6 pasos.
    it.each(ALL_VARIANTS)('devuelve entre 4 y 6 pasos para el rol %s', (role) => {
        const steps = getTutorialSteps(role);
        expect(steps.length).toBeGreaterThanOrEqual(4);
        expect(steps.length).toBeLessThanOrEqual(6);
    });

    // Los ids de paso deben ser unicos dentro de cada recorrido.
    it.each(ALL_VARIANTS)('los ids de paso son unicos para el rol %s', (role) => {
        const ids = getTutorialSteps(role).map((step) => step.id);
        expect(new Set(ids).size).toBe(ids.length);
    });

    // Cada paso tiene id, titulo y descripcion no vacios, y target string o null.
    it.each(ALL_VARIANTS)('cada paso tiene campos completos para el rol %s', (role) => {
        for (const step of getTutorialSteps(role)) {
            expect(step.id.trim().length).toBeGreaterThan(0);
            expect(step.title.trim().length).toBeGreaterThan(0);
            expect(step.description.trim().length).toBeGreaterThan(0);
            expect(step.target === null || typeof step.target === 'string').toBe(true);
        }
    });

    // El ultimo paso apunta al boton de ayuda para cerrar el recorrido.
    it.each(ALL_VARIANTS)('el ultimo paso apunta al boton de ayuda para el rol %s', (role) => {
        const steps = getTutorialSteps(role);
        expect(steps[steps.length - 1].target).toBe(HELP_BUTTON_TARGET);
    });

    // Los textos no deben contener emojis.
    it.each(ALL_VARIANTS)('los textos no contienen emojis para el rol %s', (role) => {
        for (const step of getTutorialSteps(role)) {
            expect(EMOJI_REGEX.test(step.title)).toBe(false);
            expect(EMOJI_REGEX.test(step.description)).toBe(false);
        }
    });

    // Las variantes por rol deben diferir en sus pasos (ids o textos).
    it('las variantes admin, manager y worker difieren en ids y textos', () => {
        const signature = (role: HelpRole) =>
            JSON.stringify(
                getTutorialSteps(role).map((step) => [step.id, step.title, step.description]),
            );

        const admin = signature('admin');
        const manager = signature('manager');
        const worker = signature('worker');

        expect(admin).not.toBe(manager);
        expect(admin).not.toBe(worker);
        expect(manager).not.toBe(worker);
    });

    // Sin rol (null) se usa la variante worker.
    it('role null devuelve la variante worker', () => {
        expect(getTutorialSteps(null)).toEqual(getTutorialSteps('worker'));
    });
});

describe('paso del asistente en el tutorial (#310)', () => {
    // Cada recorrido incluye un paso "assistant" que apunta al boton de ayuda y
    // presenta el asistente de ayuda.
    it.each(ALL_VARIANTS)('incluye el paso assistant apuntando al boton de ayuda para el rol %s', (role) => {
        const step = getTutorialSteps(role).find((s) => s.id === 'assistant');
        expect(step).toBeDefined();
        expect(step!.target).toBe(HELP_BUTTON_TARGET);
    });

    // El paso del asistente tiene titulo no vacio y describe el asistente.
    it.each(ALL_VARIANTS)('el paso assistant tiene titulo y descripcion que mencionan el asistente para el rol %s', (role) => {
        const step = getTutorialSteps(role).find((s) => s.id === 'assistant');
        expect(step).toBeDefined();
        expect(step!.title.trim().length).toBeGreaterThan(0);
        expect(step!.description).toMatch(/asistente/i);
    });

    // El ultimo paso de cada recorrido sigue apuntando al boton de ayuda.
    it.each(ALL_VARIANTS)('el ultimo paso sigue apuntando al boton de ayuda con el paso assistant para el rol %s', (role) => {
        const steps = getTutorialSteps(role);
        expect(steps.some((s) => s.id === 'assistant')).toBe(true);
        expect(steps[steps.length - 1].target).toBe(HELP_BUTTON_TARGET);
    });
});

// Issue #327: en el shell movil el tutorial describe la barra inferior y la hoja "Más"
// en lugar del menu lateral y del contexto de cabecera.
const BOTTOM_NAV_TARGET = '[data-tutorial="bottom-nav"]';
const MORE_TARGET = '[data-tutorial="more"]';
const MENU_TARGET = '[data-tutorial="menu"]';
const CONTEXT_TARGET = '[data-tutorial="context"]';
const SIDE_PANEL_WORDS = /lateral|sidebar|panel/i;

describe('tutorial en modo movil (#327)', () => {
    // Issue #327: el texto del tutorial movil no menciona el menu lateral ni paneles laterales.
    it.each(ALL_VARIANTS)('ningun titulo ni descripcion menciona menu lateral, sidebar o panel para el rol %s', (role) => {
        for (const step of getTutorialSteps(role, true)) {
            expect(step.title).not.toMatch(SIDE_PANEL_WORDS);
            expect(step.description).not.toMatch(SIDE_PANEL_WORDS);
        }
    });

    // Issue #327: la barra inferior y la hoja "Más" tienen su propio paso con target exacto.
    it.each(ALL_VARIANTS)('incluye pasos con target bottom-nav y more para el rol %s', (role) => {
        const targets = getTutorialSteps(role, true).map((step) => step.target);
        expect(targets).toContain(BOTTOM_NAV_TARGET);
        expect(targets).toContain(MORE_TARGET);
    });

    // Issue #327: el shell movil no tiene menu lateral ni bloque de contexto en cabecera.
    it.each(ALL_VARIANTS)('no incluye targets menu ni context para el rol %s', (role) => {
        const targets = getTutorialSteps(role, true).map((step) => step.target);
        expect(targets).not.toContain(MENU_TARGET);
        expect(targets).not.toContain(CONTEXT_TARGET);
    });

    // Issue #327: los ids de los pasos siguen siendo unicos en modo movil.
    it.each(ALL_VARIANTS)('los ids de los pasos son unicos en modo movil para el rol %s', (role) => {
        const ids = getTutorialSteps(role, true).map((step) => step.id);
        expect(new Set(ids).size).toBe(ids.length);
    });

    // Issue #327: el ultimo paso apunta al boton de ayuda; el primero es centrado.
    it.each(ALL_VARIANTS)('el ultimo paso apunta al boton de ayuda y el primero no tiene target para el rol %s', (role) => {
        const steps = getTutorialSteps(role, true);
        expect(steps[steps.length - 1].target).toBe(HELP_BUTTON_TARGET);
        expect(steps[0].target).toBeNull();
    });

    // Issue #327: sin emojis en modo movil.
    it.each(ALL_VARIANTS)('no contiene emojis en modo movil para el rol %s', (role) => {
        for (const step of getTutorialSteps(role, true)) {
            expect(EMOJI_REGEX.test(step.title)).toBe(false);
            expect(EMOJI_REGEX.test(step.description)).toBe(false);
        }
    });

    // Issue #327: alguna descripcion menciona la hoja "Más" por su nombre.
    it.each(ALL_VARIANTS)('alguna descripcion menciona la hoja Más para el rol %s', (role) => {
        const descriptions = getTutorialSteps(role, true).map((step) => step.description);
        expect(descriptions.some((description) => /Más/.test(description))).toBe(true);
    });
});

// Issue #642: el tutorial usa "Cambiar de empresa" y "empresa propia" en lugar de "Cambiar contexto" y "trabajo propio".
describe('textos del tutorial tras renombrar el cambio de contexto (#642)', () => {
    // Issue #642: el paso context del administrador tiene el titulo y la descripcion nuevos.
    it('el paso context del admin se titula Tu perfil y empresa y describe Cambiar de empresa', () => {
        const step = getTutorialSteps('admin', false).find((s) => s.id === 'context');
        expect(step).toBeDefined();
        expect(step!.title).toBe('Tu perfil y empresa');
        expect(step!.description).toBe(
            'Aquí ves tu usuario. Con «Cambiar de empresa» puedes actuar como responsable o trabajador de una empresa.',
        );
    });

    // Issue #642: el paso context de responsable y trabajador usa el nombre nuevo y "empresa propia".
    it.each(['worker', 'manager'] as const)('el paso context de escritorio (%s) usa Cambiar de empresa y empresa propia', (role) => {
        const step = getTutorialSteps(role, false).find((s) => s.id === 'context');
        expect(step).toBeDefined();
        expect(step!.description).toContain('«Cambiar de empresa»');
        expect(step!.description).toContain('empresa propia');
        expect(step!.description).not.toContain('Cambiar contexto');
        expect(step!.description).not.toContain('trabajo propio');
    });

    // Issue #642: el paso more movil de responsable y trabajador usa el nombre nuevo y "empresa propia".
    it.each(['worker', 'manager'] as const)('el paso more movil (%s) usa Cambiar de empresa y empresa propia', (role) => {
        const step = getTutorialSteps(role, true).find((s) => s.id === 'more');
        expect(step).toBeDefined();
        expect(step!.description).toContain('«Cambiar de empresa»');
        expect(step!.description).toContain('empresa propia');
        expect(step!.description).not.toContain('Cambiar contexto');
        expect(step!.description).not.toContain('trabajo propio');
    });

    // Issue #642: ningun paso del tutorial conserva los textos antiguos.
    it.each(ALL_VARIANTS)('ningun paso menciona los textos antiguos en escritorio ni movil para el rol %s', (role) => {
        for (const mobile of [false, true]) {
            for (const step of getTutorialSteps(role, mobile)) {
                expect(step.description, `paso ${step.id}`).not.toContain('Cambiar contexto');
                expect(step.description, `paso ${step.id}`).not.toContain('trabajo propio');
            }
        }
    });
});

// Issue #559: el boton flotante de ayuda desaparece en movil; la ayuda vive en la cabecera
// y las filas Asistente y Cambiar contexto ya no estan en la hoja "Más" (#557).
describe('tutorial movil tras mover la ayuda a la cabecera (#559)', () => {
    // Issue #559: el paso del asistente movil apunta al boton "?" de la cabecera, sin target propio.
    it.each(ALL_VARIANTS)('el paso assistant movil apunta al boton de ayuda para el rol %s', (role) => {
        const step = getTutorialSteps(role, true).find((s) => s.id === 'assistant');
        expect(step).toBeDefined();
        expect(step!.target).toBe(HELP_BUTTON_TARGET);
    });

    // Issue #559: el paso del asistente movil indica el icono de asistente de la cabecera o el boton "?".
    it.each(ALL_VARIANTS)('el paso assistant movil describe el icono de cabecera y el boton de ayuda para el rol %s', (role) => {
        const step = getTutorialSteps(role, true).find((s) => s.id === 'assistant');
        expect(step).toBeDefined();
        expect(step!.description).toMatch(/icono de asistente de la cabecera/);
        expect(step!.description).toMatch(/botón «\?»/);
        expect(step!.description).toContain('«Preguntar al asistente»');
        expect(step!.description).not.toMatch(/Más/);
    });

    // Issue #559: el paso del menu "Más" no promete una fila de cambio de empresa ni el asistente.
    // Issue #642: el cambio de empresa se nombra "Cambiar de empresa" y solo se remite al perfil ("En tu perfil").
    it.each(ALL_VARIANTS)('el paso Más movil no promete cambio de empresa en la hoja ni menciona el asistente para el rol %s', (role) => {
        const step = getTutorialSteps(role, true).find((s) => s.id === 'more');
        expect(step).toBeDefined();
        if (role === 'admin') {
            expect(step!.description).not.toMatch(/cambiar de (contexto|empresa)/i);
        } else {
            expect(step!.description).toMatch(/En tu perfil, «Cambiar de empresa»/);
        }
        expect(step!.description).not.toMatch(/asistente/i);
    });

    // Issue #559: en movil ningun paso menciona el boton flotante de ayuda.
    it.each(ALL_VARIANTS)('ningun paso movil menciona boton flotante para el rol %s', (role) => {
        for (const step of getTutorialSteps(role, true)) {
            expect(step.description).not.toMatch(/flotante/i);
            expect(step.title).not.toMatch(/flotante/i);
        }
    });

    // Issue #559: escritorio conserva su paso del asistente con target del boton de ayuda.
    it.each(ALL_VARIANTS)('escritorio mantiene el paso assistant con boton de ayuda para el rol %s', (role) => {
        const step = getTutorialSteps(role, false).find((s) => s.id === 'assistant');
        expect(step).toBeDefined();
        expect(step!.target).toBe(HELP_BUTTON_TARGET);
    });
});

describe('tutorial en modo escritorio sin cambios (#327)', () => {
    // Issue #327: con mobile=false el recorrido conserva el menu lateral y el contexto.
    it.each(ALL_VARIANTS)('con mobile=false incluye targets menu y context para el rol %s', (role) => {
        const targets = getTutorialSteps(role, false).map((step) => step.target);
        expect(targets).toContain(MENU_TARGET);
        expect(targets).toContain(CONTEXT_TARGET);
    });
});

describe('paso de instalacion en iPhone (#363)', () => {
    const IOS_SAFARI_UNINSTALLED = { platform: 'ios-safari' as const, installed: false };
    const IOS_OTHER_UNINSTALLED = { platform: 'ios-other-browser' as const, installed: false };
    const IOS_SAFARI_INSTALLED = { platform: 'ios-safari' as const, installed: true };
    const IOS_OTHER_INSTALLED = { platform: 'ios-other-browser' as const, installed: true };
    const ANDROID = { platform: 'android' as const, installed: false };
    const DESKTOP = { platform: 'desktop' as const, installed: false };

    it('shouldShowIphoneInstall devuelve true solo para iOS sin instalar', () => {
        expect(shouldShowIphoneInstall(IOS_SAFARI_UNINSTALLED)).toBe(true);
        expect(shouldShowIphoneInstall(IOS_OTHER_UNINSTALLED)).toBe(true);
        expect(shouldShowIphoneInstall(IOS_SAFARI_INSTALLED)).toBe(false);
        expect(shouldShowIphoneInstall(IOS_OTHER_INSTALLED)).toBe(false);
        expect(shouldShowIphoneInstall(ANDROID)).toBe(false);
        expect(shouldShowIphoneInstall(DESKTOP)).toBe(false);
        expect(shouldShowIphoneInstall(null)).toBe(false);
        expect(shouldShowIphoneInstall(undefined)).toBe(false);
    });

    it('resolveIphoneInstallVariant devuelve la variante exacta o null', () => {
        expect(resolveIphoneInstallVariant(IOS_SAFARI_UNINSTALLED)).toBe('ios-safari');
        expect(resolveIphoneInstallVariant(IOS_OTHER_UNINSTALLED)).toBe('ios-other-browser');
        expect(resolveIphoneInstallVariant(IOS_SAFARI_INSTALLED)).toBeNull();
        expect(resolveIphoneInstallVariant(IOS_OTHER_INSTALLED)).toBeNull();
        expect(resolveIphoneInstallVariant(ANDROID)).toBeNull();
        expect(resolveIphoneInstallVariant(DESKTOP)).toBeNull();
        expect(resolveIphoneInstallVariant(null)).toBeNull();
    });

    it.each(ALL_VARIANTS)(
        'en ios-safari no instalado incluye el paso install-iphone antes del paso final para el rol %s',
        (role) => {
            for (const mobile of [true, false]) {
                const steps = getTutorialSteps(role, mobile, IOS_SAFARI_UNINSTALLED);
                const installIndex = steps.findIndex((s) => s.id === INSTALL_IPHONE_STEP_ID);

                expect(installIndex).toBeGreaterThan(0);
                expect(installIndex).toBe(steps.length - 2);
                expect(steps[steps.length - 1].target).toBe(HELP_BUTTON_TARGET);

                const installStep = steps[installIndex];
                expect(installStep.target).toBeNull();
                expect(installStep.description).toMatch(/Compartir/);
                expect(installStep.description).toMatch(/Safari/);
                expect(installStep.description).toMatch(/Añadir a pantalla de inicio/);
                expect(installStep.description).toMatch(/icono nuevo/);
                expect(installStep.description).toMatch(/acceso rápido/i);
                expect(installStep.description).toMatch(/app real/i);
                expect(EMOJI_REGEX.test(installStep.title)).toBe(false);
                expect(EMOJI_REGEX.test(installStep.description)).toBe(false);
                if (mobile) {
                    expect(installStep.title).not.toMatch(SIDE_PANEL_WORDS);
                    expect(installStep.description).not.toMatch(SIDE_PANEL_WORDS);
                }
                expect(new Set(steps.map((s) => s.id)).size).toBe(steps.length);
            }
        },
    );

    it.each(ALL_VARIANTS)(
        'en ios-other-browser no instalado indica abrir la pagina en Safari para el rol %s',
        (role) => {
            const steps = getTutorialSteps(role, true, IOS_OTHER_UNINSTALLED);
            const installStep = steps.find((s) => s.id === INSTALL_IPHONE_STEP_ID);

            expect(installStep).toBeDefined();
            expect(installStep!.target).toBeNull();
            expect(installStep!.title).toMatch(/Safari/);
            expect(installStep!.description).toMatch(/Safari/);
            expect(EMOJI_REGEX.test(installStep!.title)).toBe(false);
            expect(EMOJI_REGEX.test(installStep!.description)).toBe(false);
            expect(installStep!.title).not.toMatch(SIDE_PANEL_WORDS);
            expect(installStep!.description).not.toMatch(SIDE_PANEL_WORDS);
        },
    );

    it.each([
        ['ios-safari instalado', IOS_SAFARI_INSTALLED],
        ['ios-other-browser instalado', IOS_OTHER_INSTALLED],
        ['android', ANDROID],
        ['desktop', DESKTOP],
    ])('no incluye el paso de instalacion en %s', (_label, env) => {
        for (const role of ALL_VARIANTS) {
            const steps = getTutorialSteps(role, true, env);
            expect(steps.some((s) => s.id === INSTALL_IPHONE_STEP_ID)).toBe(false);
        }
    });
});

describe('registro de visto del aviso de instalacion (#363)', () => {
    it('installGuideStorageKey usa prefijo install-guide-seen y varia por usuario', () => {
        const userA = crypto.randomUUID();
        const userB = crypto.randomUUID();
        expect(installGuideStorageKey(userA)).toBe(`install-guide-seen:${userA}`);
        expect(installGuideStorageKey(userA)).not.toBe(installGuideStorageKey(userB));
    });

    it('hasSeenInstallGuide y markInstallGuideSeen persisten por usuario y valor "1"', () => {
        const storage = createFakeStorage();
        const userA = crypto.randomUUID();
        const userB = crypto.randomUUID();

        expect(hasSeenInstallGuide(userA, storage)).toBe(false);
        markInstallGuideSeen(userA, storage);

        expect(storage.store.get(installGuideStorageKey(userA))).toBe('1');
        expect(hasSeenInstallGuide(userA, storage)).toBe(true);
        expect(hasSeenInstallGuide(userB, storage)).toBe(false);

        storage.setItem(installGuideStorageKey(userB), '0');
        expect(hasSeenInstallGuide(userB, storage)).toBe(false);
    });

    it('usa window.localStorage por defecto', () => {
        const storage = createFakeStorage();
        vi.stubGlobal('window', { localStorage: storage });
        const userId = crypto.randomUUID();

        expect(hasSeenInstallGuide(userId)).toBe(false);
        markInstallGuideSeen(userId);
        expect(hasSeenInstallGuide(userId)).toBe(true);
    });

    it('no molesta al usuario si el almacenamiento falla o no existe window', () => {
        const userId = crypto.randomUUID();
        expect(hasSeenInstallGuide(userId, createThrowingStorage())).toBe(true);
        expect(
            shouldAutoStartInstallGuide(
                userId,
                { platform: 'ios-safari', installed: false },
                createThrowingStorage(),
            ),
        ).toBe(false);
        expect(() => markInstallGuideSeen(userId, createThrowingStorage())).not.toThrow();

        vi.stubGlobal('window', undefined);
        expect(hasSeenInstallGuide(userId)).toBe(true);
    });

    it('shouldAutoStartInstallGuide respeta plataforma, estado visto e independencia del tutorial', () => {
        const storage = createFakeStorage();
        const userId = crypto.randomUUID();
        const safari = { platform: 'ios-safari' as const, installed: false };
        const otherIos = { platform: 'ios-other-browser' as const, installed: false };

        markTutorialSeen(userId, storage);
        expect(shouldAutoStartInstallGuide(userId, safari, storage)).toBe(true);
        expect(shouldAutoStartInstallGuide(userId, otherIos, storage)).toBe(true);
        expect(
            shouldAutoStartInstallGuide(userId, { platform: 'ios-safari', installed: true }, storage),
        ).toBe(false);
        expect(
            shouldAutoStartInstallGuide(userId, { platform: 'android', installed: false }, storage),
        ).toBe(false);
        expect(
            shouldAutoStartInstallGuide(userId, { platform: 'desktop', installed: false }, storage),
        ).toBe(false);

        markInstallGuideSeen(userId, storage);
        expect(shouldAutoStartInstallGuide(userId, safari, storage)).toBe(false);
    });
});
