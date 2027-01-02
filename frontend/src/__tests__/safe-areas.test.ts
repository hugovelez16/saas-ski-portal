import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Issue #762: safe areas y overscroll fuera del shell movil. Test estatico: lee los
// ficheros fuente y comprueba las clases y reglas declaradas. No renderiza nada.

const SRC = path.resolve(process.cwd(), 'src');

function read(rel: string): string {
    return fs.readFileSync(path.join(SRC, rel), 'utf8');
}

function stripComments(css: string): string {
    return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

// Devuelve la etiqueta de apertura que contiene `marker`, desde el marcador hasta el primer '>'.
function openingTag(src: string, marker: string): string {
    const start = src.indexOf(marker);
    if (start === -1) return '';
    return src.slice(start, src.indexOf('>', start));
}

const GLOBALS_CSS = stripComments(read('app/globals.css'));
const AUTH_SHELL = read('components/auth/auth-shell.tsx');
const APP_SPLASH = read('components/app-splash.tsx');
const AUTH_CONTENT = openingTag(AUTH_SHELL, 'data-testid="auth-content"');

const SAFE_TOP_PAD = 'pt-[calc(2rem+env(safe-area-inset-top))]';
const SAFE_BOTTOM_PAD = 'pb-[calc(2rem+env(safe-area-inset-bottom))]';

// Criterio #762: tirar hacia abajo no recarga la pagina en Chrome Android.
describe('globals.css: overscroll (#762)', () => {
    it('html, body declaran overscroll-behavior-y: none', () => {
        const match = GLOBALS_CSS.match(/html\s*,\s*body\s*\{([^}]*)\}/);
        expect(match).not.toBeNull();
        expect(match![1]).toMatch(/overscroll-behavior-y:\s*none/);
    });
});

// Criterio #762: el contenido del shell de autenticacion queda bajo la muesca y la barra
// de inicio. El padding vertical original (py-8) se sustituye por el de safe area.
describe('auth-shell: auth-content con safe area (#762)', () => {
    it('auth-content existe y usa padding superior con safe-area-inset-top', () => {
        expect(AUTH_CONTENT).toContain('data-testid="auth-content"');
        expect(AUTH_CONTENT).toContain(SAFE_TOP_PAD);
    });

    it('auth-content usa padding inferior con safe-area-inset-bottom', () => {
        expect(AUTH_CONTENT).toContain(SAFE_BOTTOM_PAD);
    });

    it('auth-content ya no usa py-8', () => {
        expect(AUTH_CONTENT).not.toMatch(/\bpy-8\b/);
    });
});

// Criterio #762: AppSplash acepta className opcional; sin ella no cambia (se usa dentro del shell movil).
describe('AppSplash: prop className opcional (#762)', () => {
    it('acepta la prop className opcional', () => {
        expect(APP_SPLASH).toMatch(/className\?:\s*string/);
        expect(APP_SPLASH).toMatch(/export function AppSplash\(\s*\{\s*className\s*\}/);
    });

    it('el div raiz recibe la prop className ademas de sus clases base', () => {
        const rootTag = APP_SPLASH.match(/<div[^>]*>/)?.[0] ?? '';
        expect(rootTag).toContain('flex h-dvh items-center justify-center bg-slate-50');
        expect(rootTag).toMatch(/\{\s*cn\([^)]*,\s*className\s*\)\s*\}|\$\{className\}/);
    });
});

// Criterio #762: cada pagina de autenticacion usa el shell y este aplica las clases de safe area.
describe('paginas de autenticacion con AuthShell (#762)', () => {
    const PAGES = [
        { name: 'login', file: 'app/(auth)/login/page.tsx' },
        { name: 'register', file: 'app/(auth)/register/page.tsx' },
        { name: 'forgot-password', file: 'app/(auth)/forgot-password/page.tsx' },
        { name: 'reset-password', file: 'app/(auth)/reset-password/page.tsx' },
        { name: 'verify-email', file: 'app/(auth)/verify-email/page.tsx' },
        { name: 'invitations/accept', file: 'app/invitations/accept/page.tsx' },
    ];

    for (const page of PAGES) {
        it(`${page.name} usa <AuthShell, que aplica las clases de safe area`, () => {
            expect(read(page.file)).toMatch(/<AuthShell\b/);
        });
    }
});

// Criterio #762: la pantalla de arranque /home pasa las clases de safe area a AppSplash.
describe('home: AppSplash con safe area (#762)', () => {
    it('pasa pt y pb de safe-area-inset a AppSplash', () => {
        const home = read('app/home/page.tsx');
        const match = home.match(/<AppSplash[^>]*className=\{?"([^"}]*)"/);
        expect(match).not.toBeNull();
        expect(match![1]).toContain('pt-[env(safe-area-inset-top)]');
        expect(match![1]).toContain('pb-[env(safe-area-inset-bottom)]');
    });
});

// Criterio #762: el layout legal respeta la muesca en el header y la barra de inicio en el footer.
describe('(legal) layout: safe area en header y footer (#762)', () => {
    const LEGAL_LAYOUT = read('app/(legal)/layout.tsx');

    it('el header conserva pt-[env(safe-area-inset-top)]', () => {
        expect(openingTag(LEGAL_LAYOUT, '<header')).toContain('pt-[env(safe-area-inset-top)]');
    });

    it('el footer usa pt-4 y pb-[calc(1rem+env(safe-area-inset-bottom))] sin py-4', () => {
        const footer = openingTag(LEGAL_LAYOUT, '<footer');
        expect(footer).toContain('pt-4');
        expect(footer).toContain('pb-[calc(1rem+env(safe-area-inset-bottom))]');
        expect(footer).not.toMatch(/\bpy-4\b/);
    });
});
