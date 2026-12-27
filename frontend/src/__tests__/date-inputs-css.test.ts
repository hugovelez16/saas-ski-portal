import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

// Test estatico: lee los ficheros fuente y comprueba las reglas de estilo de los
// inputs de fecha/hora en Safari de iPhone (issue #615). No renderiza componentes.

const FRONTEND_ROOT = process.cwd();
const GLOBALS_CSS = path.resolve(FRONTEND_ROOT, 'src/app/globals.css');
const LIST_PAGE = path.resolve(FRONTEND_ROOT, 'src/app/(app)/list/page.tsx');

interface CssRule {
    selectors: string[];
    body: string;
}

// Extrae reglas de primer nivel (sin anidamiento) de un CSS plano.
function parseCssRules(css: string): CssRule[] {
    const withoutComments = css.replace(/\/\*[\s\S]*?\*\//g, '');
    const rules: CssRule[] = [];
    const re = /([^{}]+)\{([^{}]*)\}/g;
    let match: RegExpExecArray | null;
    while ((match = re.exec(withoutComments)) !== null) {
        rules.push({
            selectors: match[1].split(',').map((s) => s.trim()),
            body: match[2],
        });
    }
    return rules;
}

// Acepta comillas simples o dobles en el atributo type.
function normalizeQuotes(selector: string): string {
    return selector.replace(/'/g, '"');
}

function hasDeclaration(body: string, property: string, value: string): boolean {
    const re = new RegExp(`(^|;|\\s)${property}\\s*:\\s*${value}\\s*(;|$)`, 'i');
    return re.test(body);
}

describe('estilos de inputs de fecha en globals.css (#615)', () => {
    const css = fs.readFileSync(GLOBALS_CSS, 'utf8');
    const rules = parseCssRules(css);

    const REQUIRED_SELECTORS = [
        'input[type="date"]',
        'input[type="time"]',
        'input[type="datetime-local"]',
        'input[type="month"]',
    ];

    it('define una regla comun para date, time, datetime-local y month', () => {
        // Regla de Safari de iPhone: los cuatro inputs comparten el mismo bloque.
        const commonRule = rules.find((rule) => {
            const normalized = rule.selectors.map(normalizeQuotes);
            return REQUIRED_SELECTORS.every((sel) => normalized.includes(sel));
        });
        expect(commonRule, 'falta una regla con los cuatro selectores de input de fecha').toBeDefined();
    });

    it('la regla comun declara appearance none, align-items center y display flex', () => {
        const commonRule = rules.find((rule) => {
            const normalized = rule.selectors.map(normalizeQuotes);
            return REQUIRED_SELECTORS.every((sel) => normalized.includes(sel));
        });
        expect(commonRule).toBeDefined();
        const body = commonRule!.body;
        const hasAppearance =
            hasDeclaration(body, 'appearance', 'none') ||
            hasDeclaration(body, '-webkit-appearance', 'none');
        expect(hasAppearance, 'la regla comun debe declarar appearance: none').toBe(true);
        expect(hasDeclaration(body, 'align-items', 'center')).toBe(true);
        expect(hasDeclaration(body, 'display', 'flex')).toBe(true);
    });

    it('define ::-webkit-date-and-time-value con text-align left', () => {
        // Sin esto, Safari de iPhone centra el valor de la fecha dentro del input.
        const valueRule = rules.find((rule) =>
            rule.selectors.some((sel) => sel.includes('::-webkit-date-and-time-value')),
        );
        expect(valueRule, 'falta la regla ::-webkit-date-and-time-value').toBeDefined();
        expect(hasDeclaration(valueRule!.body, 'text-align', 'left')).toBe(true);
    });
});

describe('filtro movil de fechas en list/page.tsx (#615)', () => {
    const source = fs.readFileSync(LIST_PAGE, 'utf8');

    // Bloque de texto que cubre el atributo y su className del input "Desde".
    const desdeStart = source.indexOf('aria-label="Desde"');
    const hastaStart = source.indexOf('aria-label="Hasta"');

    // Tras aria-label="Hasta" hasta el cierre "/>" del input.
    const hastaEnd = hastaStart >= 0 ? source.indexOf('/>', hastaStart) : -1;

    const desdeBlock =
        desdeStart >= 0 && hastaStart > desdeStart ? source.slice(desdeStart, hastaStart) : '';
    const hastaBlock = hastaStart >= 0 && hastaEnd > hastaStart ? source.slice(hastaStart, hastaEnd) : '';

    function classNameOf(block: string): string {
        const m = block.match(/className="([^"]*)"/);
        return m ? m[1] : '';
    }

    it('conserva aria-label="Desde" y aria-label="Hasta"', () => {
        expect(source).toContain('aria-label="Desde"');
        expect(source).toContain('aria-label="Hasta"');
    });

    it('conserva la llamada a updateMobileDate(', () => {
        expect(source).toContain('updateMobileDate(');
    });

    it('los inputs type="date" del filtro movil no llevan appearance-none ni block', () => {
        expect(desdeBlock, 'no se encuentra el bloque del input Desde').not.toBe('');
        expect(hastaBlock, 'no se encuentra el bloque del input Hasta').not.toBe('');

        for (const [label, block] of [
            ['Desde', desdeBlock],
            ['Hasta', hastaBlock],
        ] as const) {
            const tokens = classNameOf(block).split(/\s+/).filter(Boolean);
            expect(tokens, `input ${label} no debe llevar appearance-none`).not.toContain('appearance-none');
            expect(tokens, `input ${label} no debe llevar block`).not.toContain('block');
        }
    });

    it('los inputs del filtro movil siguen con min-h-11', () => {
        for (const [label, block] of [
            ['Desde', desdeBlock],
            ['Hasta', hastaBlock],
        ] as const) {
            const tokens = classNameOf(block).split(/\s+/).filter(Boolean);
            expect(tokens, `input ${label} debe conservar min-h-11`).toContain('min-h-11');
        }
    });
});
