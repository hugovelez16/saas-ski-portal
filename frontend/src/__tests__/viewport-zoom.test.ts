import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Issue #645: la app movil no admite pellizco para ampliar. Test estatico sobre layout.tsx.

const LAYOUT = path.resolve(process.cwd(), 'src/app/layout.tsx');

describe('layout.tsx: viewport sin zoom (#645)', () => {
    const source = fs.readFileSync(LAYOUT, 'utf8');
    const viewportIndex = source.indexOf('export const viewport');
    const viewportSource = viewportIndex === -1 ? '' : source.slice(viewportIndex);

    it('exporta la constante viewport', () => {
        expect(viewportIndex).toBeGreaterThan(-1);
    });

    // Criterio #645: maximumScale 1 evita el zoom al tocar campos en iOS.
    it('fija maximumScale en 1 dentro de viewport', () => {
        expect(viewportSource).toMatch(/maximumScale:\s*1\b/);
    });

    // Criterio #645: userScalable false impide el pellizco para ampliar.
    it('fija userScalable en false dentro de viewport', () => {
        expect(viewportSource).toMatch(/userScalable:\s*false\b/);
    });
});
