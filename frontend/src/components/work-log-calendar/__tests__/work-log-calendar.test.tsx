// Issue #247: render minimo del calendario en jsdom.
// Limitacion: jsdom no calcula layout real, asi que solo se comprueba el titulo y el clic sobre el evento.
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { WorkLogCalendarInner } from '../work-log-calendar';
import { workLogToEvent, type CalendarLog } from '../work-log-events';

const pad = (n: number) => String(n).padStart(2, '0');
const todayLocal = (): string => {
    const now = new Date();
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

const makeLog = (id: string, description: string): CalendarLog => ({
    id,
    userId: 'user-1',
    companyId: 'company-1',
    type: 'Turno',
    date: todayLocal(),
    startDate: null,
    endDate: null,
    startTime: null,
    endTime: null,
    description,
    notes: null,
});

describe('WorkLogCalendarInner', () => {
    it('muestra los titulos de los eventos y llama a onEventClick con el log original', async () => {
        const logA = makeLog('log-a', 'Clase de esqui');
        const logB = makeLog('log-b', 'Guardia de pista');
        const onEventClick = vi.fn();

        render(
            <WorkLogCalendarInner
                events={[workLogToEvent(logA), workLogToEvent(logB)]}
                onEventClick={onEventClick}
            />,
        );

        const title = await screen.findByText('Clase de esqui');
        expect(screen.getByText('Guardia de pista')).toBeInTheDocument();

        fireEvent.click(title);

        expect(onEventClick).toHaveBeenCalledTimes(1);
        expect(onEventClick.mock.calls[0][0]).toBe(logA);
    });
});
