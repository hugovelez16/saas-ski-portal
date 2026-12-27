import React from 'react';
import fs from 'node:fs';
import path from 'node:path';
import { render, screen, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { AuthShell } from '@/components/auth/auth-shell';
import { useVisualViewport } from '@/hooks/use-visual-viewport';

// Issue #565: shell de autenticacion movil. El teclado virtual no debe dejar
// campos fuera de pantalla y el logo se reduce cuando el teclado esta abierto.

const viewportMock = vi.hoisted(() => ({ keyboardOpen: false }));

vi.mock('@/hooks/use-visual-viewport', async (importActual) => {
    const actual = await importActual<typeof import('@/hooks/use-visual-viewport')>();
    return {
        ...actual,
        useVisualViewport: vi.fn(() => ({
            height: null,
            offsetTop: 0,
            keyboardOpen: viewportMock.keyboardOpen,
        })),
    };
});

beforeEach(() => {
    viewportMock.keyboardOpen = false;
    vi.mocked(useVisualViewport).mockImplementation(() => ({
        height: null,
        offsetTop: 0,
        keyboardOpen: viewportMock.keyboardOpen,
    }));
});

describe('AuthShell', () => {
    it('renderiza titulo, children y footer dentro de la Card', () => {
        render(
            <AuthShell title="Iniciar sesion" footer={<span>Pie de prueba</span>}>
                <p>Contenido del formulario</p>
            </AuthShell>,
        );

        expect(screen.getByText('Iniciar sesion')).toBeInTheDocument();
        expect(screen.getByText('Contenido del formulario')).toBeInTheDocument();
        expect(screen.getByText('Pie de prueba')).toBeInTheDocument();
        expect(screen.getByTestId('auth-card')).toContainElement(screen.getByText('Contenido del formulario'));
    });

    it('muestra el logo con alt "Logo de Vesotel"', () => {
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);
        expect(screen.getByAltText('Logo de Vesotel')).toBeInTheDocument();
    });

    it('el contenedor raiz usa min-h-dvh e items-start, sin items-center ni min-h-screen', () => {
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);
        const root = screen.getByTestId('auth-shell');

        expect(root).toHaveClass('min-h-dvh');
        expect(root).toHaveClass('items-start');
        expect(root).not.toHaveClass('items-center');
        expect(root).not.toHaveClass('min-h-screen');
    });

    it('el fondo es fixed con h-lvh y usa /login-bg.png', () => {
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);
        const background = screen.getByTestId('auth-background');

        expect(background).toHaveClass('fixed');
        expect(background).toHaveClass('h-lvh');
        expect(background.style.backgroundImage).toContain('/login-bg.png');
    });

    it('la Card no tiene backdrop-blur-sm a secas (solo md:backdrop-blur-sm)', () => {
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);
        const card = screen.getByTestId('auth-card');

        expect(card.classList.contains('backdrop-blur-sm')).toBe(false);
        expect(card).toHaveClass('md:backdrop-blur-sm');
    });

    it('el logo usa h-20 sin teclado abierto', () => {
        viewportMock.keyboardOpen = false;
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);

        expect(screen.getByAltText('Logo de Vesotel')).toHaveClass('h-20');
        expect(screen.getByAltText('Logo de Vesotel')).not.toHaveClass('h-10');
    });

    it('el logo usa h-10 con el teclado abierto', () => {
        viewportMock.keyboardOpen = true;
        render(<AuthShell title="Titulo"><p>x</p></AuthShell>);

        expect(screen.getByAltText('Logo de Vesotel')).toHaveClass('h-10');
        expect(screen.getByAltText('Logo de Vesotel')).not.toHaveClass('h-20');
    });

    it('con el teclado abierto y un input enfocado, llama scrollIntoView({ block: "nearest" }) en ese input', () => {
        viewportMock.keyboardOpen = true;
        render(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        const input = screen.getByLabelText('Correo') as HTMLInputElement;
        // jsdom no implementa scrollIntoView: se define el mock sobre el propio nodo.
        const scrollSpy = vi.fn();
        input.scrollIntoView = scrollSpy;

        act(() => {
            input.focus();
        });

        expect(scrollSpy).toHaveBeenCalledWith({ block: 'nearest' });
    });

    it('scrollIntoView se llama al abrirse el teclado con el input ya enfocado', () => {
        viewportMock.keyboardOpen = false;
        const { rerender } = render(
            <AuthShell title="Titulo">
                <input aria-label="Contrasena" />
            </AuthShell>,
        );

        const input = screen.getByLabelText('Contrasena') as HTMLInputElement;
        const scrollSpy = vi.fn();
        input.scrollIntoView = scrollSpy;
        act(() => {
            input.focus();
        });

        viewportMock.keyboardOpen = true;
        vi.mocked(useVisualViewport).mockImplementation(() => ({
            height: null,
            offsetTop: 0,
            keyboardOpen: true,
        }));
        rerender(
            <AuthShell title="Titulo">
                <input aria-label="Contrasena" />
            </AuthShell>,
        );

        expect(scrollSpy).toHaveBeenCalledWith({ block: 'nearest' });
    });
});

describe('paginas de (auth) usan AuthShell', () => {
    // Issue #565: ninguna pagina de autenticacion puede usar min-h-screen (rompe con el teclado).
    const authDir = path.resolve(process.cwd(), 'src/app/(auth)');
    const pages = ['login', 'register', 'forgot-password', 'reset-password', 'verify-email'];

    for (const page of pages) {
        it(`${page}/page.tsx importa AuthShell y no contiene min-h-screen`, () => {
            const source = fs.readFileSync(`${authDir}/${page}/page.tsx`, 'utf-8');

            expect(source).toMatch(/AuthShell/);
            expect(source).not.toContain('min-h-screen');
        });
    }

    // Issue #573: la pagina de aceptacion de invitaciones usa el mismo AuthShell que (auth).
    it('invitations/accept/page.tsx importa AuthShell y no contiene min-h-screen', () => {
        const source = fs.readFileSync(
            path.resolve(process.cwd(), 'src/app/invitations/accept/page.tsx'),
            'utf-8',
        );

        expect(source).toMatch(/AuthShell/);
        expect(source).not.toContain('min-h-screen');
    });
});
