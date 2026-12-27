import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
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

// Issue #532: la cabecera muestra "Volver" solo si recibe backHref.
const navMocks = vi.hoisted(() => ({
    back: vi.fn(),
    replace: vi.fn(),
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ back: navMocks.back, replace: navMocks.replace }),
}));

describe('MobileHeader: boton Volver (#532)', () => {
    afterEach(() => {
        delete (window as unknown as { navigation?: unknown }).navigation;
        delete (window.history as unknown as { length?: number }).length;
    });

    // Issue #532: con backHref el boton Volver aparece dentro del <header>.
    it('con backHref muestra el boton Volver dentro del elemento header', () => {
        render(<MobileHeader title="Perfil" backHref="/dashboard" />);

        const volver = screen.getByRole('button', { name: 'Volver' });
        expect(volver.closest('header')).not.toBeNull();
    });

    // Issue #532: sin backHref no se pinta el boton Volver.
    it('sin backHref no muestra el boton Volver', () => {
        render(<MobileHeader title="Inicio" />);

        expect(screen.queryByRole('button', { name: 'Volver' })).not.toBeInTheDocument();
    });

    // Issue #532: sin historial propio, Volver sustituye por backHref.
    it('sin historial propio pulsar Volver sustituye por backHref', () => {
        Object.defineProperty(window.history, 'length', { value: 1, configurable: true });
        render(<MobileHeader title="Perfil" backHref="/dashboard" />);

        fireEvent.click(screen.getByRole('button', { name: 'Volver' }));

        expect(navMocks.replace).toHaveBeenCalledWith('/dashboard');
        expect(navMocks.back).not.toHaveBeenCalled();
    });
});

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
