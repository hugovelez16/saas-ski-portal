import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Issue #760: sin seleccion de texto en la interfaz movil. Test estatico: lee globals.css
// y comprueba las reglas declaradas dentro de @media (pointer: coarse). No renderiza nada.

const GLOBALS_CSS = path.resolve(process.cwd(), 'src/app/globals.css');
const MEDIA_COARSE = '@media (pointer: coarse)';

function stripComments(css: string): string {
    return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

// Devuelve los indices de apertura y cierre del bloque cuya cabecera empieza en `start`.
function blockSpan(css: string, start: number): { open: number; close: number } {
    const open = css.indexOf('{', start);
    let depth = 0;
    for (let i = open; i < css.length; i++) {
        if (css[i] === '{') depth++;
        else if (css[i] === '}') {
            depth--;
            if (depth === 0) return { open, close: i };
        }
    }
    throw new Error('Bloque sin cerrar en globals.css');
}

// Contenido entre llaves del bloque cuya cabecera empieza en `start`.
function blockAt(css: string, start: number): string {
    const { open, close } = blockSpan(css, start);
    return css.slice(open + 1, close);
}

// Reglas planas (selector + declaraciones) de un texto sin anidamiento de @media.
interface Rule {
    selectors: string[];
    declarations: string;
}

function rulesIn(css: string): Rule[] {
    const rules: Rule[] = [];
    const re = /([^{}]+)\{([^{}]*)\}/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(css)) !== null) {
        const selectors = m[1]
            .split(',')
            .map((s) => s.trim())
            .filter((s) => s.length > 0);
        rules.push({ selectors, declarations: m[2] });
    }
    return rules;
}

// CSS sin ningun bloque @media (incluidos los anidados): solo lo que es global.
function withoutMediaBlocks(css: string): string {
    let out = css;
    let start = out.indexOf('@media');
    while (start > -1) {
        out = out.slice(0, start) + out.slice(blockSpan(out, start).close + 1);
        start = out.indexOf('@media');
    }
    return out;
}

const css = stripComments(fs.readFileSync(GLOBALS_CSS, 'utf8'));
const coarseStart = css.indexOf(MEDIA_COARSE);
const coarseBlock = coarseStart > -1 ? blockAt(css, coarseStart) : '';
const cssWithoutCoarse =
    coarseStart > -1
        ? css.slice(0, coarseStart) + css.slice(blockSpan(css, coarseStart).close + 1)
        : css;

describe('globals.css: seleccion de texto en movil (#760)', () => {
    // Criterio #760: el bloque solo aplica a dispositivos de puntero grueso (tactil).
    it('declara el bloque @media (pointer: coarse)', () => {
        expect(coarseStart).toBeGreaterThan(-1);
    });

    // Criterio #760: el cuerpo no se puede seleccionar ni mostrar menu contextual al mantener pulsado.
    it('body no permite seleccion ni menu de contexto dentro del bloque coarse', () => {
        const bodyRule = rulesIn(coarseBlock).find((r) => r.selectors.includes('body'));
        expect(bodyRule).toBeDefined();
        expect(bodyRule!.declarations).toMatch(/-webkit-touch-callout:\s*none/);
        expect(bodyRule!.declarations).toMatch(/-webkit-user-select:\s*none/);
        expect(bodyRule!.declarations).toMatch(/(?<![-\w])user-select:\s*none/);
    });

    // Criterio #760: los campos de texto y las zonas marcadas con data-selectable siguen siendo seleccionables.
    it('input, textarea, [contenteditable] y [data-selectable] declaran user-select text dentro del bloque coarse', () => {
        const rules = rulesIn(coarseBlock);
        const selectableRule = rules.find(
            (r) =>
                r.selectors.includes('input') &&
                r.selectors.includes('textarea') &&
                r.selectors.includes('[contenteditable]') &&
                r.selectors.includes('[data-selectable]'),
        );
        expect(selectableRule).toBeDefined();
        expect(selectableRule!.declarations).toMatch(/-webkit-user-select:\s*text/);
        expect(selectableRule!.declarations).toMatch(/(?<![-\w])user-select:\s*text/);
    });

    // Criterio #760: los descendientes de una zona data-selectable tambien son seleccionables.
    it('[data-selectable] * declara user-select text dentro del bloque coarse', () => {
        const descendantRule = rulesIn(coarseBlock).find((r) => r.selectors.includes('[data-selectable] *'));
        expect(descendantRule).toBeDefined();
        expect(descendantRule!.declarations).toMatch(/-webkit-user-select:\s*text/);
        expect(descendantRule!.declarations).toMatch(/(?<![-\w])user-select:\s*text/);
    });

    // Criterio #760: el resaltado azul al tocar se quita en todos los dispositivos, fuera de @media.
    it('-webkit-tap-highlight-color: transparent es global (fuera de cualquier @media)', () => {
        expect(withoutMediaBlocks(css)).toMatch(/-webkit-tap-highlight-color:\s*transparent/);
    });

    // Criterio #760: en escritorio (puntero fino) el body sigue seleccionable.
    it('fuera del bloque coarse, body no declara user-select none', () => {
        const bodyNone = rulesIn(cssWithoutCoarse).some(
            (r) => r.selectors.includes('body') && /(?<![-\w])user-select:\s*none/.test(r.declarations),
        );
        expect(bodyNone).toBe(false);
    });
});
