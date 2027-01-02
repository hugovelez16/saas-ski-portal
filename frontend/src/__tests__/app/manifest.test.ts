// #766: manifiesto PWA completo (id, orientacion, categorias, shortcuts e iconos existentes).
import { describe, it, expect } from 'vitest';
import { existsSync } from 'fs';
import path from 'path';

import manifest from '@/app/manifest';

const PUBLIC_DIR = path.join(process.cwd(), 'public');
const APP_DIR = path.join(process.cwd(), 'src/app/(app)');

function publicFileExists(src: string): boolean {
    return existsSync(path.join(PUBLIC_DIR, src));
}

describe('manifiesto PWA completo (#766)', () => {
    // #766: id estable de la aplicacion instalada
    it('m.id === "/"', () => {
        expect(manifest().id).toBe('/');
    });

    // #766: el shell movil soporta horizontal
    it('m.orientation === "any"', () => {
        expect(manifest().orientation).toBe('any');
    });

    // #766: categorias de la aplicacion
    it('m.categories === ["business", "productivity"]', () => {
        expect(manifest().categories).toEqual(['business', 'productivity']);
    });

    // #766: start_url y scope en la raiz
    it('m.start_url === "/" y m.scope === "/"', () => {
        const m = manifest();
        expect(m.start_url).toBe('/');
        expect(m.scope).toBe('/');
    });

    // #766: exactamente dos accesos directos, con nombre y url esperados
    it('m.shortcuts tiene exactamente /help "Asistente de ayuda" y /profile "Mi perfil"', () => {
        const shortcuts = manifest().shortcuts ?? [];
        expect(shortcuts).toHaveLength(2);
        expect(shortcuts.map((s) => s.url)).toEqual(['/help', '/profile']);
        expect(shortcuts[0].name).toBe('Asistente de ayuda');
        expect(shortcuts[1].name).toBe('Mi perfil');
    });

    // #766: cada acceso directo apunta a una pagina real dentro del grupo (app)
    it('cada url de shortcut tiene page.tsx en src/app/(app)<url>/page.tsx', () => {
        const shortcuts = manifest().shortcuts ?? [];
        expect(shortcuts.length).toBeGreaterThan(0);
        for (const s of shortcuts) {
            const pagePath = path.join(APP_DIR, s.url, 'page.tsx');
            expect(existsSync(pagePath), `falta ${pagePath}`).toBe(true);
        }
    });

    // #766: cada shortcut declara al menos un icono
    it('cada shortcut tiene al menos un icono', () => {
        const shortcuts = manifest().shortcuts ?? [];
        expect(shortcuts.length).toBeGreaterThan(0);
        for (const s of shortcuts) {
            expect(Array.isArray(s.icons) && s.icons.length > 0, `shortcut ${s.url} sin iconos`).toBe(true);
        }
    });

    // #766: todos los iconos del manifiesto existen en public/
    it('cada icono de m.icons existe en public/', () => {
        const icons = manifest().icons ?? [];
        expect(icons.length).toBeGreaterThan(0);
        for (const icon of icons) {
            expect(publicFileExists(icon.src), `falta public${icon.src}`).toBe(true);
        }
    });

    // #766: todos los iconos de cada shortcut existen en public/
    it('cada icono de los shortcuts existe en public/', () => {
        const shortcuts = manifest().shortcuts ?? [];
        for (const s of shortcuts) {
            for (const icon of s.icons ?? []) {
                expect(publicFileExists(icon.src), `falta public${icon.src} (shortcut ${s.url})`).toBe(true);
            }
        }
    });
});
