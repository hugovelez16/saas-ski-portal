import { describe, it, expect, vi } from 'vitest';
import { readFileSync } from 'fs';
import path from 'path';

vi.mock('@/app/globals.css', () => ({}));
vi.mock('@/context/AuthContext', () => ({
    AuthProvider: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock('@/components/providers', () => ({
    Providers: ({ children }: { children: React.ReactNode }) => children,
}));

import { metadata, viewport } from '@/app/layout';
import manifest from '@/app/manifest';

// #768: barra de estado de iOS y color de tema alineados con la cabecera movil (slate-900)
describe('barra de estado iOS y color de tema (#768)', () => {
    // #768: con black-translucent el texto de la barra seria blanco sobre fondo claro
    it('metadata.appleWebApp.statusBarStyle es black (nunca black-translucent)', () => {
        expect(metadata.appleWebApp).toBeDefined();
        expect(typeof metadata.appleWebApp).toBe('object');
        expect((metadata.appleWebApp as { statusBarStyle?: string }).statusBarStyle).toBe('black');
    });

    // #768: color de tema de la barra de estado igual al de la cabecera movil (slate-900)
    it('viewport.themeColor es #0f172a (slate-900)', () => {
        expect(viewport.themeColor).toBe('#0f172a');
    });

    // #768: el manifiesto PWA usa el mismo color de tema que la cabecera movil
    it('manifest().theme_color es #0f172a (slate-900)', () => {
        expect(manifest().theme_color).toBe('#0f172a');
    });

    // #768: la cabecera movil debe seguir en slate-900 para coincidir con la barra de estado
    it('la cabecera movil sigue usando bg-slate-900', () => {
        const headerPath = path.join(process.cwd(), 'src/components/mobile/mobile-header.tsx');
        const source = readFileSync(headerPath, 'utf-8');
        expect(source).toContain('bg-slate-900');
    });
});
