import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MobileHeader } from '@/components/mobile/mobile-header';

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: {
            id: 'u1',
            email: 'trabajador@example.test',
            role: 'user',
            firstName: 'Ana',
            isPlatformAdmin: false,
            activeRole: 'worker',
            activeCompanyId: 'c1',
        },
        loading: false,
        logout: () => undefined,
    }),
}));

vi.mock('@/components/help/help-button', () => ({
    HelpButton: () => <button type="button" data-testid="help-button">Ayuda</button>,
}));

describe('MobileHeader (#559)', () => {
    // Issue #559: la cabecera movil aloja el boton de ayuda dentro del <header>.
    it('renderiza HelpButton dentro del elemento header', () => {
        render(<MobileHeader title="Inicio" />);

        const helpButton = screen.getByTestId('help-button');
        expect(helpButton.closest('header')).not.toBeNull();
    });

    // Issue #559: el boton de ayuda aparece una sola vez en la cabecera.
    it('renderiza una unica instancia de HelpButton', () => {
        render(<MobileHeader title="Inicio" />);

        expect(screen.getAllByTestId('help-button')).toHaveLength(1);
    });
});
