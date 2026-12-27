import { describe, it, expect, vi } from 'vitest';
import { existsSync } from 'fs';
import path from 'path';
import type { Metadata } from 'next';

vi.mock('@/app/globals.css', () => ({}));
vi.mock('@/context/AuthContext', () => ({
    AuthProvider: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock('@/components/providers', () => ({
    Providers: ({ children }: { children: React.ReactNode }) => children,
}));

import { metadata } from '@/app/layout';
import manifest from '@/app/manifest';

type IconsObject = Exclude<NonNullable<Metadata['icons']>, Array<unknown> | URL | string>;

function getIconsObject(icons: Metadata['icons']): IconsObject {
    if (icons !== null && typeof icons === 'object' && !Array.isArray(icons) && !(icons instanceof URL)) {
        return icons;
    }
    throw new Error('Se esperaba que metadata.icons fuera un objeto');
}

describe('metadata de la raiz y manifiesto PWA (#332)', () => {
    it('metadata.icons.icon apunta a /logo.webp', () => {
        const icons = getIconsObject(metadata.icons);
        expect(icons.icon).toBe('/logo.webp');
    });

    it('metadata.icons.apple mantiene /apple-icon.png', () => {
        const icons = getIconsObject(metadata.icons);
        expect(icons.apple).toBe('/apple-icon.png');
    });

    it('manifest().icons mantiene los iconos PWA sin cambios', () => {
        const m = manifest();
        expect(m.icons).toEqual([
            {
                src: '/icon-192.png',
                sizes: '192x192',
                type: 'image/png',
            },
            {
                src: '/icon-512.png',
                sizes: '512x512',
                type: 'image/png',
                purpose: 'any',
            },
            {
                src: '/icon-512-maskable.png',
                sizes: '512x512',
                type: 'image/png',
                purpose: 'maskable',
            },
        ]);
    });

    // #560: el nombre visible de la marca es Vesotel Jornadas; short_name se mantiene en Vesotel
    it('metadata.title y manifest().name usan Vesotel Jornadas', () => {
        expect(metadata.title).toBe('Vesotel Jornadas');
        expect(manifest().name).toBe('Vesotel Jornadas');
    });

    it('manifest().short_name sigue siendo Vesotel', () => {
        expect(manifest().short_name).toBe('Vesotel');
    });

    it('frontend/public/logo.webp existe en disco', () => {
        expect(existsSync(path.join(process.cwd(), 'public/logo.webp'))).toBe(true);
    });
});
