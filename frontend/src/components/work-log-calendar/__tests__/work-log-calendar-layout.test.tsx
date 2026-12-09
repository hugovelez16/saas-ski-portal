// Issue #309: contraste del boton de vista activo y altura del calendario.
// Los estilos se comprueban sobre el CSS fuente, porque jsdom no aplica hojas de estilo ni calcula layout.
// La altura se comprueba sobre el estilo inline que FullCalendar escribe en el elemento .fc.
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render } from '@testing-library/react';
import { WorkLogCalendarInner } from '../work-log-calendar';

const cssSource = readFileSync(path.resolve(__dirname, '../work-log-calendar.css'), 'utf8');

// Devuelve el cuerpo del bloque cuyo selector coincide exactamente con el indicado.
const findRuleBody = (selector: string): string | null => {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const match = cssSource.match(new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`));
    return match ? match[1] : null;
};

describe('work-log-calendar layout (#309)', () => {
    // #309 criterio (a): el boton de vista activo debe usar --primary-foreground frente a la especificidad de FullCalendar.
    it('la vista activa usa var(--primary-foreground) con el selector de especificidad suficiente', () => {
        const selector = '.work-log-calendar .fc .fc-button-primary:not(:disabled).fc-button-active';
        const body = findRuleBody(selector);

        expect(body, `falta la regla con selector ${selector}`).not.toBeNull();
        expect(body).toMatch(/color:\s*var\(--primary-foreground\)\s*;?/);
    });

    // #309 criterio (b): el contenedor debe ocupar el alto disponible.
    it('la regla .work-log-calendar define height: 100%', () => {
        const body = findRuleBody('.work-log-calendar');

        expect(body, 'falta la regla .work-log-calendar').not.toBeNull();
        expect(body).toMatch(/(^|[;\s])height:\s*100%\s*;?/);
    });

    // #309 criterio (b): FullCalendar debe recibir height="100%" en lugar de "auto".
    it('FullCalendar renderiza el elemento .fc con style.height 100%', () => {
        const { container } = render(<WorkLogCalendarInner events={[]} />);

        const root = container.querySelector('.fc') as HTMLElement | null;
        expect(root).not.toBeNull();
        expect(root!.style.height).toBe('100%');
    });
});
