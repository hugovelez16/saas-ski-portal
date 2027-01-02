import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Issue #742: bloquear el zoom automatico de iOS al enfocar campos. Test estatico:
// lee globals.css y comprueba las reglas declaradas. No renderiza nada.

const GLOBALS_CSS = path.resolve(process.cwd(), 'src/app/globals.css');

function stripComments(css: string): string {
    return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

// Devuelve el contenido entre llaves del bloque cuya cabecera empieza en `start`.
// Soporta anidamiento (la cabecera @layer o @media contiene reglas dentro).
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

// Rangos [inicio, fin) de todos los bloques @layer, para saber si una regla esta dentro de alguno.
function layerRanges(css: string): Array<[number, number]> {
    const ranges: Array<[number, number]> = [];
    const re = /@layer\b/g;
    let match: RegExpExecArray | null;
    while ((match = re.exec(css)) !== null) {
        const open = css.indexOf('{', match.index);
        const body = blockAt(css, match.index);
        ranges.push([open, open + body.length + 2]);
    }
    return ranges;
}

const css = stripComments(fs.readFileSync(GLOBALS_CSS, 'utf8'));

// Cabeceras de reglas cuyo selector es exactamente `html` (no `html:has(...)`).
function htmlBlocks(source: string): string[] {
    const re = /(?:^|[\s},])html\s*\{/g;
    const blocks: string[] = [];
    let match: RegExpExecArray | null;
    while ((match = re.exec(source)) !== null) {
        blocks.push(blockAt(source, match.index));
    }
    return blocks;
}

describe('globals.css: zoom en iOS (#742)', () => {
    // Issue #742, criterio html: el bloque html evita el retardo de toque y el ajuste automatico de texto.
    it('un bloque html declara touch-action: manipulation, text-size-adjust y -webkit-text-size-adjust en 100%', () => {
        const blocks = htmlBlocks(css);
        expect(blocks.length).toBeGreaterThan(0);
        const matching = blocks.some(
            (block) =>
                /touch-action:\s*manipulation/.test(block) &&
                /(?:^|[\s;])text-size-adjust:\s*100%/.test(block) &&
                /-webkit-text-size-adjust:\s*100%/.test(block),
        );
        expect(matching).toBe(true);
    });

    // Issue #742, criterio html: ningun bloque html fija font-size, para no anular el escalado de texto del sistema.
    it('ningun bloque html fija font-size', () => {
        for (const block of htmlBlocks(css)) {
            expect(block).not.toMatch(/font-size\s*:/);
        }
    });

    // Issue #742, criterio de capas: la regla va fuera de @layer; dentro de una capa, las utilidades text-sm de Tailwind v4 la ganan.
    it('fija font-size: max(16px, 1em) en input:not(.text-2xl), select y textarea fuera de cualquier @layer', () => {
        const ranges = layerRanges(css);
        const ruleRe = /([^{}]*)\{([^{}]*)\}/g;
        let found = false;
        let match: RegExpExecArray | null;
        while ((match = ruleRe.exec(css)) !== null) {
            const selector = match[1];
            const declarations = match[2];
            const selectsAll =
                selector.includes('input:not(.text-2xl)') &&
                /(^|[\s,])select(?=[\s,]|$)/.test(selector) &&
                /(^|[\s,])textarea(?=[\s,]|$)/.test(selector);
            if (!selectsAll) continue;
            if (!/font-size:\s*max\(\s*16px\s*,\s*1em\s*\)/.test(declarations)) continue;
            const position = match.index + match[0].indexOf('{');
            const insideLayer = ranges.some(([start, end]) => position > start && position < end);
            if (!insideLayer) {
                found = true;
                break;
            }
        }
        expect(found).toBe(true);
    });
});
