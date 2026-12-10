import { describe, it, expect } from 'vitest';
import { readFileSync, readdirSync, statSync } from 'fs';
import path from 'path';

// Issue #317, identidad visual movil: reglas comprobadas sobre el codigo fuente.
// Las rutas son relativas a process.cwd(), que es frontend/.

const root = process.cwd();
const read = (rel: string) => readFileSync(path.join(root, rel), 'utf8');

// Lista todos los ficheros bajo un directorio (recursivo), con ruta relativa a frontend/.
const listFiles = (relDir: string): string[] =>
    readdirSync(path.join(root, relDir)).flatMap((name) => {
        const rel = path.join(relDir, name);
        return statSync(path.join(root, rel)).isDirectory() ? listFiles(rel) : [rel];
    });

describe('reglas de identidad visual movil (#317)', () => {
    // Issue #317: el viewport usa viewportFit cover para respetar las areas seguras (safe-area).
    it('src/app/layout.tsx declara viewportFit "cover"', () => {
        expect(read('src/app/layout.tsx')).toContain('viewportFit: "cover"');
    });

    // Issue #317, identidad visual: los componentes movil no usan la paleta indigo.
    it('ningun fichero de src/components/mobile/ contiene indigo', () => {
        const files = listFiles('src/components/mobile');
        expect(files.length).toBeGreaterThan(0);
        files.forEach((f) => expect(read(f), f).not.toContain('indigo'));
    });

    // Issue #317, identidad visual: las tarjetas y dialogos de turnos no usan la paleta indigo.
    it('ningun fichero de src/components/work-log/ contiene indigo', () => {
        const files = listFiles('src/components/work-log');
        expect(files.length).toBeGreaterThan(0);
        files.forEach((f) => expect(read(f), f).not.toContain('indigo'));
    });

    // Issue #317, safe-area: el layout de la app no reserva un padding inferior fijo; lo gestiona la barra.
    it('src/app/(app)/layout.tsx no usa pb-[calc(4rem+env(safe-area-inset-bottom))]', () => {
        expect(read('src/app/(app)/layout.tsx')).not.toContain('pb-[calc(4rem+env(safe-area-inset-bottom))]');
    });

    // Issue #317, safe-area: toast y boton de ayuda no calculan su posicion con el 4rem fijo de la barra.
    it('toast.tsx no usa calc(4rem+env(safe-area-inset-bottom)', () => {
        expect(read('src/components/ui/toast.tsx')).not.toContain('calc(4rem+env(safe-area-inset-bottom)');
    });

    it('help-button.tsx no usa calc(4rem+env(safe-area-inset-bottom)', () => {
        expect(read('src/components/help/help-button.tsx')).not.toContain('calc(4rem+env(safe-area-inset-bottom)');
    });
});
