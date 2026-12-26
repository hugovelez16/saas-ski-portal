// Tests del modulo de ayuda contextual por pagina (issue #181).
// Cubren normalizacion de rutas, seleccion de contenido por ruta y rol, y que
// cada page.tsx de (app) tenga entrada propia o contenido por defecto explicito.

import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import {
    HELP_ROUTES,
    getHelpContent,
    normalizeRoute,
    resolveHelpRole,
    type HelpRole,
} from '@/lib/help';

// Raiz de las paginas autenticadas de Next.js (App Router).
const APP_ROOT = path.resolve(__dirname, '../../app/(app)');

// Paginas que pueden caer al contenido por defecto (no requieren entrada propia).
const ROUTES_MAY_USE_DEFAULT = ['/force-change-password', '/reports/print'];

const ALL_ROLES: HelpRole[] = ['admin', 'manager', 'worker'];

// Emojis: cualquier caracter de la propiedad Extended_Pictographic.
const EMOJI_REGEX = /\p{Extended_Pictographic}/u;

// Recorre recursivamente `dir` y devuelve la ruta de cada `page.tsx`.
// Los grupos de Next.js `(nombre)` no forman parte de la URL y se descartan.
// Los segmentos dinamicos `[x]` se conservan como marcador.
function collectPageRoutes(dir: string, segments: string[] = []): string[] {
    const routes: string[] = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const fullPath = path.join(dir, entry.name);
        if (entry.isDirectory()) {
            const isGroup = entry.name.startsWith('(') && entry.name.endsWith(')');
            const nextSegments = isGroup ? segments : [...segments, entry.name];
            routes.push(...collectPageRoutes(fullPath, nextSegments));
        } else if (entry.isFile() && entry.name === 'page.tsx') {
            routes.push('/' + segments.join('/'));
        }
    }
    return routes.sort();
}

// Rol adecuado para una pagina segun su prefijo de URL.
function roleForRoute(route: string): HelpRole {
    if (route.startsWith('/admin')) return 'admin';
    if (route.startsWith('/manager')) return 'manager';
    return 'worker';
}

describe('normalizeRoute', () => {
    // Seccion "Ayuda por pagina": las rutas dinamicas se agrupan por plantilla.
    it('sustituye segmentos dinamicos por su marcador', () => {
        expect(normalizeRoute('/admin/companies/abc-123')).toBe('/admin/companies/[companyId]');
        expect(normalizeRoute('/admin/modules/7')).toBe('/admin/modules/[moduleId]');
        expect(normalizeRoute('/admin/users/u1')).toBe('/admin/users/[userId]');
        expect(normalizeRoute('/manager/users/u1')).toBe('/manager/users/[userId]');
    });

    // Las rutas estaticas se devuelven sin cambios.
    it('devuelve las rutas estaticas sin cambios', () => {
        expect(normalizeRoute('/dashboard')).toBe('/dashboard');
        expect(normalizeRoute('/reports/print')).toBe('/reports/print');
        expect(normalizeRoute('/admin/companies')).toBe('/admin/companies');
    });

    // Quitar la barra final no debe alterar la ruta raiz.
    it('elimina la barra final', () => {
        expect(normalizeRoute('/dashboard/')).toBe('/dashboard');
        expect(normalizeRoute('/admin/companies/abc-123/')).toBe('/admin/companies/[companyId]');
        expect(normalizeRoute('/')).toBe('/');
    });

    // La query y el hash no forman parte de la clave de ayuda.
    it('ignora query y hash', () => {
        expect(normalizeRoute('/dashboard?tab=1')).toBe('/dashboard');
        expect(normalizeRoute('/dashboard#seccion')).toBe('/dashboard');
        expect(normalizeRoute('/admin/modules/7?x=1#y')).toBe('/admin/modules/[moduleId]');
    });
});

describe('resolveHelpRole', () => {
    // activeRole manager/worker tiene prioridad sobre los flags de admin.
    it('usa activeRole manager o worker cuando existe', () => {
        expect(resolveHelpRole({ activeRole: 'manager' })).toBe('manager');
        expect(resolveHelpRole({ activeRole: 'worker' })).toBe('worker');
        expect(resolveHelpRole({ activeRole: 'worker', isPlatformAdmin: true })).toBe('worker');
        expect(resolveHelpRole({ activeRole: 'manager', role: 'admin' })).toBe('manager');
    });

    // Sin activeRole, el administrador de plataforma o role "admin" resuelven a admin.
    it('resuelve admin sin activeRole si es administrador de plataforma o role admin', () => {
        expect(resolveHelpRole({ isPlatformAdmin: true })).toBe('admin');
        expect(resolveHelpRole({ role: 'admin' })).toBe('admin');
        expect(resolveHelpRole({ activeRole: null, role: 'admin' })).toBe('admin');
    });

    // Cualquier otro caso no tiene rol de ayuda.
    it('devuelve null cuando no hay rol aplicable', () => {
        expect(resolveHelpRole(null)).toBeNull();
        expect(resolveHelpRole(undefined)).toBeNull();
        expect(resolveHelpRole({})).toBeNull();
        expect(resolveHelpRole({ role: 'worker' })).toBeNull();
        expect(resolveHelpRole({ role: 'manager' })).toBeNull();
        expect(resolveHelpRole({ activeRole: null, isPlatformAdmin: false, role: 'manager' })).toBeNull();
    });
});

describe('getHelpContent seleccion por rol', () => {
    // #496 D: /reports es el informe propio ("Mis informes") y su contenido es igual para todos los roles.
    it('/reports devuelve el mismo contenido de informe propio para admin, manager y worker', () => {
        const contents = ALL_ROLES.map((role) => getHelpContent('/reports', role));

        for (const content of contents) {
            expect(content.isDefault).toBe(false);
            expect(content.title).toBe('Mis informes');
        }

        const distinctContents = new Set(contents.map((c) => JSON.stringify(c)));
        expect(distinctContents.size).toBe(1);
    });

    // #496 D: el informe propio no describe seleccion de empleado ni de tipo de informe.
    it('/reports no describe seleccion de empleado ni de tipo de informe', () => {
        const content = getHelpContent('/reports', 'worker');
        const text = [content.summary ?? '', ...content.actions, ...(content.notes ?? [])].join(' ');

        expect(text).not.toMatch(/Tipo de Informe|Empleado/);
    });

    // /profile cambia de contenido segun el rol.
    it.each(['/profile'])('%s devuelve acciones distintas para admin, manager y worker', (route) => {
        const contents = ALL_ROLES.map((role) => getHelpContent(route, role));

        for (const content of contents) {
            expect(content.isDefault).toBe(false);
            expect(content.title.trim()).not.toBe('');
            expect(content.actions.length).toBeGreaterThan(0);
        }

        const distinctActions = new Set(contents.map((c) => JSON.stringify(c.actions)));
        expect(distinctActions.size).toBe(3);
    });
});

describe('getHelpContent rutas desconocidas e id dinamico', () => {
    // Una ruta sin entrada devuelve el contenido por defecto explicito.
    it('devuelve el contenido por defecto para una ruta desconocida', () => {
        const content = getHelpContent('/ruta-que-no-existe', 'worker');

        expect(content.isDefault).toBe(true);
        expect(content.title.trim()).not.toBe('');
        expect(content.actions.length).toBeGreaterThan(0);
    });

    // Un id concreto debe resolver la entrada de su plantilla, no el defecto.
    it('resuelve la entrada de la plantilla para una ruta con id dinamico', () => {
        const concrete = getHelpContent('/admin/companies/abc-123', 'admin');
        const template = getHelpContent('/admin/companies/[companyId]', 'admin');

        expect(concrete.isDefault).toBe(false);
        expect(concrete).toEqual(template);
    });
});

describe('cobertura de paginas', () => {
    const pageRoutes = collectPageRoutes(APP_ROOT);

    // Garantiza que el recorrido encuentra paginas y no pasa en vacio.
    it('encuentra las paginas del arbol app/(app)', () => {
        expect(pageRoutes.length).toBeGreaterThan(0);
        expect(pageRoutes).toContain('/dashboard');
        expect(pageRoutes).toContain('/admin/companies/[companyId]');
    });

    // Cada pagina tiene ayuda con contenido no vacio. Debe tener entrada propia
    // en HELP_ROUTES o devolver el contenido por defecto explicito.
    it.each(pageRoutes)('%s tiene contenido de ayuda valido', (route) => {
        const content = getHelpContent(route, roleForRoute(route));

        expect(content.title.trim()).not.toBe('');
        expect(content.actions.length).toBeGreaterThan(0);
        content.actions.forEach((action) => expect(action.trim()).not.toBe(''));

        const hasOwnEntry = HELP_ROUTES.includes(route);
        expect(hasOwnEntry || content.isDefault).toBe(true);
    });

    // Las rutas de pagina ya llegan normalizadas (los [x] se mantienen como marcador).
    it.each(pageRoutes)('%s coincide con su forma normalizada', (route) => {
        expect(normalizeRoute(route)).toBe(route);
    });

    // HELP_ROUTES incluye todas las paginas salvo las que pueden usar el defecto.
    it('HELP_ROUTES incluye todas las paginas salvo force-change-password y reports/print', () => {
        const required = pageRoutes.filter((route) => !ROUTES_MAY_USE_DEFAULT.includes(route));

        expect(required.length).toBeGreaterThan(0);
        for (const route of required) {
            expect(HELP_ROUTES).toContain(route);
        }
    });
});

describe('textos sin emojis', () => {
    // Ningun titulo ni accion de la ayuda puede contener emojis (regla de estilo del proyecto).
    it('ningun titulo ni accion contiene emojis', () => {
        const pageRoutes = collectPageRoutes(APP_ROOT);
        const routes = [...new Set([...HELP_ROUTES, ...pageRoutes, '/ruta-que-no-existe'])];

        for (const route of routes) {
            for (const role of ALL_ROLES) {
                const content = getHelpContent(route, role);
                expect(EMOJI_REGEX.test(content.title), `titulo de ${route} (${role})`).toBe(false);
                for (const action of content.actions) {
                    expect(EMOJI_REGEX.test(action), `accion de ${route} (${role}): ${action}`).toBe(false);
                }
            }
        }
    });
});

// Pares [ruta normalizada, rol] con entrada ampliada (issue #206): resumen, acciones y avisos.
// /profile tiene variante por rol, por eso se lista para los tres roles.
// #496 D: /reports es el informe propio y basta una entrada; /manager/reports es el informe de empresa.
const EXPANDED: [string, HelpRole][] = [
    ['/dashboard', 'worker'],
    ['/list', 'worker'],
    ['/calendar', 'worker'],
    ['/reports', 'worker'],
    ...ALL_ROLES.map((role): [string, HelpRole] => ['/profile', role]),
    ['/manager/reports', 'manager'],
    ['/manager/reports', 'admin'],
    // Issue #493: pagina de tarifas, para admin, manager y worker.
    ...ALL_ROLES.map((role): [string, HelpRole] => ['/my-rates', role]),
    ['/manager/dashboard', 'manager'],
    ['/manager/shifts', 'manager'],
    ['/manager/calendar', 'manager'],
    ['/daily-report', 'worker'],
    ['/manager/users', 'manager'],
    ['/manager/users/[userId]', 'manager'],
    ['/manager/settings', 'manager'],
    ['/admin/companies', 'admin'],
    ['/admin/companies/[companyId]', 'admin'],
    ['/admin/daily-reports', 'admin'],
    ['/admin/users', 'admin'],
];

// Entradas que aun no se amplian: deben seguir resolviendo sin summary ni notes.
const NOT_EXPANDED: string[] = [
    '/admin/audit-logs',
    '/admin/modules',
    '/admin/modules/[moduleId]',
    '/manager/billing',
];

describe('entradas ampliadas (issue #206)', () => {
    // Cada entrada ampliada tiene resumen, al menos tres acciones y al menos un aviso no vacios.
    // Los textos los escribe otra persona; estos tests fallan hasta que exista el contenido.
    it.each(EXPANDED)('%s (%s) tiene summary, acciones y notes no vacios', (route, role) => {
        const content = getHelpContent(route, role);

        expect(content.isDefault).toBe(false);

        expect(typeof content.summary).toBe('string');
        expect(content.summary!.trim()).not.toBe('');

        expect(content.actions.length).toBeGreaterThanOrEqual(3);
        content.actions.forEach((action) => expect(action.trim()).not.toBe(''));

        expect(Array.isArray(content.notes)).toBe(true);
        expect(content.notes!.length).toBeGreaterThanOrEqual(1);
        content.notes!.forEach((note) => expect(note.trim()).not.toBe(''));
    });

    // Un id concreto de una ruta dinamica resuelve al mismo contenido ampliado que su plantilla.
    it('resuelve /manager/users/u1 y /admin/companies/abc al contenido ampliado de su plantilla', () => {
        const managerConcrete = getHelpContent('/manager/users/u1', 'manager');
        const managerTemplate = getHelpContent('/manager/users/[userId]', 'manager');
        const adminConcrete = getHelpContent('/admin/companies/abc', 'admin');
        const adminTemplate = getHelpContent('/admin/companies/[companyId]', 'admin');

        expect(managerConcrete.isDefault).toBe(false);
        expect(managerConcrete.summary).toBeDefined();
        expect(managerConcrete).toEqual(managerTemplate);

        expect(adminConcrete.isDefault).toBe(false);
        expect(adminConcrete.summary).toBeDefined();
        expect(adminConcrete).toEqual(adminTemplate);
    });

    // /profile debe diferir por rol en resumen o acciones (combinados).
    // #496 D: /reports ya no varia por rol (ver test de seleccion por rol).
    it.each(['/profile'])('%s tiene variantes distintas por rol en summary o acciones', (route) => {
        const contents = ALL_ROLES.map((role) => getHelpContent(route, role));

        const distinctVariants = new Set(
            contents.map((c) => JSON.stringify({ summary: c.summary ?? null, actions: c.actions })),
        );
        expect(distinctVariants.size).toBe(3);
    });

    // Las entradas no ampliadas siguen funcionando sin summary ni notes obligatorios.
    it.each(NOT_EXPANDED)('%s resuelve sin summary ni notes obligatorios', (route) => {
        const content = getHelpContent(route, roleForRoute(route));

        expect(content.isDefault).toBe(false);
        expect(content.title.trim()).not.toBe('');
        expect(content.actions.length).toBeGreaterThan(0);
        expect(content.summary).toBeUndefined();
        expect(content.notes).toBeUndefined();
    });

    // Una ruta desconocida sigue devolviendo el contenido por defecto.
    it('una ruta desconocida sigue siendo isDefault true', () => {
        expect(getHelpContent('/ruta-que-no-existe', 'admin').isDefault).toBe(true);
        expect(getHelpContent('/ruta-que-no-existe', null).isDefault).toBe(true);
    });
});

describe('nombres de botones en la ayuda (#491)', () => {
    it('el panel de la empresa cita el boton "Planificación Diaria"', () => {
        const actions = getHelpContent('/manager/dashboard', 'manager').actions.join(' ');
        expect(actions).toContain('"Planificación Diaria"');
        expect(actions).not.toContain('Planning');
    });
});

// Issue #493: las tarifas y los tipos de turno salen de /profile; su ayuda no debe citarlas.
describe('ayuda de perfil sin tarifas (#493)', () => {
    it.each(ALL_ROLES)('/profile (%s) no describe la edicion de tarifas', (role) => {
        const content = getHelpContent('/profile', role);
        const text = [content.summary ?? '', ...content.actions, ...(content.notes ?? [])].join(' ');

        expect(text).not.toMatch(/tarifa/i);
    });
});

describe('textos ampliados sin emojis', () => {
    // Summary y notes tampoco pueden contener emojis (regla de estilo del proyecto).
    it('ningun summary ni nota contiene emojis', () => {
        for (const route of HELP_ROUTES) {
            for (const role of ALL_ROLES) {
                const content = getHelpContent(route, role);
                if (content.summary !== undefined) {
                    expect(EMOJI_REGEX.test(content.summary), `summary de ${route} (${role})`).toBe(false);
                }
                for (const note of content.notes ?? []) {
                    expect(EMOJI_REGEX.test(note), `nota de ${route} (${role}): ${note}`).toBe(false);
                }
            }
        }
    });
});
