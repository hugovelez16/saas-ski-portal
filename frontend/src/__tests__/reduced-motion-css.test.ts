import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Issue #645: movimiento reducido y respuesta al toque. Test estatico: lee globals.css
// y comprueba las reglas declaradas. No renderiza nada.

const GLOBALS_CSS = path.resolve(process.cwd(), 'src/app/globals.css');
const MEDIA_REDUCE = '@media (prefers-reduced-motion: reduce)';

function stripComments(css: string): string {
    return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

// Devuelve el contenido entre llaves del bloque cuya cabecera empieza en `start`.
// Soporta anidamiento (la cabecera @media contiene reglas dentro).
function blockAt(css: string, start: number): string {
    const open = css.indexOf('{', start);
    let depth = 0;
    for (let i = open; i < css.length; i++) {
        if (css[i] === '{') depth++;
        else if (css[i] === '}') {
            depth--;
            if (depth === 0) return css.slice(open + 1, i);
        }
    }
    throw new Error('Bloque sin cerrar en globals.css');
}

const css = stripComments(fs.readFileSync(GLOBALS_CSS, 'utf8'));
const reduceStart = css.indexOf(MEDIA_REDUCE);

describe('globals.css: movimiento reducido (#645)', () => {
    // Criterio #645: con prefers-reduced-motion: reduce no hay desplazamiento ni escala.
    it('declara el bloque @media (prefers-reduced-motion: reduce)', () => {
        expect(reduceStart).toBeGreaterThan(-1);
    });

    it('anula .animate-in y las variables de entrada y salida de tailwindcss-animate', () => {
        const block = blockAt(css, reduceStart);
        expect(block).toContain('.animate-in');
        expect(block).toContain('--tw-enter-translate-x');
        expect(block).toContain('--tw-exit-translate-x');
    });

    it('sustituye la transicion de ruta por fundido (nav-fade) en mobile-content', () => {
        const block = blockAt(css, reduceStart);
        expect(block).toContain('nav-fade');
        expect(block).toContain('::view-transition-old(mobile-content)');
    });

    // Criterio #645: el feedback al toque no escala cuando el usuario pide menos movimiento.
    it('la regla de reduced-motion anula la escala de .tap-feedback:active', () => {
        const block = blockAt(css, reduceStart);
        expect(block).toMatch(/\.tap-feedback:active\s*\{[^}]*transform:\s*none/);
    });

    // La regla de reduced-motion debe ir despues de las que anula para ganar en cascada.
    it('va despues de la definicion de .tap-feedback:active', () => {
        const tapActiveIndex = css.indexOf('.tap-feedback:active');
        expect(tapActiveIndex).toBeGreaterThan(-1);
        expect(tapActiveIndex).toBeLessThan(reduceStart);
    });
});

describe('globals.css: .tap-feedback (#645)', () => {
    // Criterio #645: respuesta visual inmediata al pulsar, sin retardo de doble toque.
    it('.tap-feedback usa touch-action: manipulation', () => {
        const match = css.match(/\.tap-feedback\s*\{/);
        expect(match).not.toBeNull();
        expect(blockAt(css, match!.index!)).toMatch(/touch-action:\s*manipulation/);
    });

    it('.tap-feedback:active escala a 0.97', () => {
        const match = css.match(/\.tap-feedback:active\s*\{/);
        expect(match).not.toBeNull();
        expect(blockAt(css, match!.index!)).toMatch(/transform:\s*scale\(0\.97\)/);
    });
});
