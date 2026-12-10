import { describe, it, expect } from 'vitest';
import { readFileSync } from 'fs';
import path from 'path';

// Issue #368: el contenedor de tarjetas de /profile debe usar una columna explicita
// (grid-cols-1 = minmax(0,1fr)). Con `grid` a secas la columna es auto (min-width:auto)
// y un userAgent largo de un dispositivo suscrito ensancha la pagina a 390 px.
// La ruta es relativa a process.cwd(), que es frontend/.

const source = readFileSync(path.join(process.cwd(), 'src/app/(app)/profile/page.tsx'), 'utf8');

describe('pagina de perfil: contenedor de tarjetas (#368)', () => {
    it('el contenedor de tarjetas usa grid grid-cols-1 gap-6', () => {
        expect(source).toContain('<div className="grid grid-cols-1 gap-6">');
    });

    it('ya no queda el contenedor de tarjetas con grid gap-6 sin columna definida', () => {
        expect(source).not.toContain('<div className="grid gap-6">');
    });
});
