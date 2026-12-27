import React from 'react';
import fs from 'node:fs';
import path from 'node:path';
import { render, screen, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { AuthShell } from '@/components/auth/auth-shell';
import { useVisualViewport } from '@/hooks/use-visual-viewport';

// Issue #565: shell de autenticacion movil. El teclado virtual no debe dejar
// campos fuera de pantalla y el logo se reduce cuando el teclado esta abierto.
// Issue #631: el shell es el contenedor con scroll propio (fixed, h-dvh) y se
// ajusta al viewport visual cuando el teclado esta abierto.

const viewportMock = vi.hoisted(() => ({
    keyboardOpen: false,
    height: null as number | null,
    offsetTop: 0,
}));

vi.mock('@/hooks/use-visual-viewport', async (importActual) => {
    const actual = await importActual<typeof import('@/hooks/use-visual-viewport')>();
    return {
        ...actual,
        useVisualViewport: vi.fn(() => ({
            height: viewportMock.height,
            offsetTop: viewportMock.offsetTop,
            keyboardOpen: viewportMock.keyboardOpen,
        })),
    };
});

type ViewportState = { keyboardOpen: boolean; height: number | null; offsetTop: number };

function setViewport(state: Partial<ViewportState>) {
    Object.assign(viewportMock, state);
}

function resetViewport() {
    setViewport({ keyboardOpen: false, height: null, offsetTop: 0 });
    vi.mocked(useVisualViewport).mockImplementation(() => ({
        height: viewportMock.height,
        offsetTop: viewportMock.offsetTop,
        keyboardOpen: viewportMock.keyboardOpen,
    }));
}

function shell(children: React.ReactNode = <p>x</p>) {
    return <AuthShell title="Titulo">{children}</AuthShell>;
}

let scrollToSpy: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
    resetViewport();
    // jsdom no implementa window.scrollTo: se mockea para contar las llamadas.
    scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
});

afterEach(() => {
    scrollToSpy.mockRestore();
    document.documentElement.style.overflow = '';
    document.body.style.overflow = '';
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

    // #631 R1: contenedor fixed con scroll propio, sin min-h-dvh.
    it('el contenedor raiz es fixed con scroll propio (inset-x-0, top-0, h-dvh, overflow-y-auto, overscroll-contain)', () => {
        render(shell());
        const root = screen.getByTestId('auth-shell');

        expect(root).toHaveClass('fixed');
        expect(root).toHaveClass('inset-x-0');
        expect(root).toHaveClass('top-0');
        expect(root).toHaveClass('h-dvh');
        expect(root).toHaveClass('overflow-y-auto');
        expect(root).toHaveClass('overscroll-contain');
    });

    // #631 R1: el contenedor raiz ya no usa min-h-dvh, min-h-screen ni items-center.
    it('el contenedor raiz no usa min-h-dvh, min-h-screen ni items-center', () => {
        render(shell());
        const root = screen.getByTestId('auth-shell');

        expect(root).not.toHaveClass('min-h-dvh');
        expect(root).not.toHaveClass('min-h-screen');
        expect(root).not.toHaveClass('items-center');
    });

    // #631 R1: un unico hijo auth-content que centra el contenido.
    it('el contenedor raiz tiene un unico hijo auth-content con flex, items-start, justify-center y min-h-full sin teclado', () => {
        render(shell());
        const root = screen.getByTestId('auth-shell');

        expect(root.children).toHaveLength(1);
        const content = screen.getByTestId('auth-content');
        expect(root.children[0]).toBe(content);
        expect(content).toHaveClass('flex');
        expect(content).toHaveClass('items-start');
        expect(content).toHaveClass('justify-center');
        expect(content).toHaveClass('min-h-full');
    });

    // #631 R2: el fondo es fixed h-lvh y queda fuera del contenedor con scroll.
    it('el fondo es fixed con h-lvh, usa /login-bg.png y no esta dentro de auth-shell', () => {
        render(shell());
        const background = screen.getByTestId('auth-background');
        const root = screen.getByTestId('auth-shell');

        expect(background).toHaveClass('fixed');
        expect(background).toHaveClass('h-lvh');
        expect(background.style.backgroundImage).toContain('/login-bg.png');
        expect(root.contains(background)).toBe(false);
    });

    it('la Card no tiene backdrop-blur-sm a secas (solo md:backdrop-blur-sm)', () => {
        render(shell());
        const card = screen.getByTestId('auth-card');

        expect(card.classList.contains('backdrop-blur-sm')).toBe(false);
        expect(card).toHaveClass('md:backdrop-blur-sm');
    });

    it('el logo usa h-20 sin teclado abierto', () => {
        setViewport({ keyboardOpen: false });
        render(shell());

        expect(screen.getByAltText('Logo de Vesotel')).toHaveClass('h-20');
        expect(screen.getByAltText('Logo de Vesotel')).not.toHaveClass('h-10');
    });

    it('el logo usa h-10 con el teclado abierto', () => {
        setViewport({ keyboardOpen: true });
        render(shell());

        expect(screen.getByAltText('Logo de Vesotel')).toHaveClass('h-10');
        expect(screen.getByAltText('Logo de Vesotel')).not.toHaveClass('h-20');
    });

    // #631 R3: con teclado abierto el shell ocupa el viewport visual (height y top).
    it('con el teclado abierto fija style height y top al viewport visual', () => {
        setViewport({ keyboardOpen: true, height: 420, offsetTop: 30 });
        render(shell());
        const root = screen.getByTestId('auth-shell');

        expect(root.style.height).toBe('420px');
        expect(root.style.top).toBe('30px');
    });

    // #631 R3: con teclado cerrado no se fijan height ni top, aunque height no sea null.
    it('con el teclado cerrado no fija height ni top aunque height no sea null', () => {
        setViewport({ keyboardOpen: false, height: 700, offsetTop: 30 });
        render(shell());
        const root = screen.getByTestId('auth-shell');

        expect(root.style.height).toBe('');
        expect(root.style.top).toBe('');
    });

    // #631 R3: al cerrarse el teclado desaparecen los estilos de height y top.
    it('al cerrarse el teclado desaparecen los estilos height y top', () => {
        setViewport({ keyboardOpen: true, height: 420, offsetTop: 30 });
        const { rerender } = render(shell());
        const root = screen.getByTestId('auth-shell');
        expect(root.style.height).toBe('420px');

        setViewport({ keyboardOpen: false, height: 844, offsetTop: 0 });
        rerender(shell());

        expect(root.style.height).toBe('');
        expect(root.style.top).toBe('');
    });

    // #631 R4: con teclado abierto el contenido siempre es mayor que el shell.
    it('con el teclado abierto auth-content tiene min-h-[calc(100%+1px)]', () => {
        setViewport({ keyboardOpen: true, height: 420, offsetTop: 0 });
        render(shell());

        expect(screen.getByTestId('auth-content')).toHaveClass('min-h-[calc(100%+1px)]');
    });

    it('sin teclado abierto auth-content no tiene min-h-[calc(100%+1px)]', () => {
        setViewport({ keyboardOpen: false });
        render(shell());

        expect(screen.getByTestId('auth-content')).not.toHaveClass('min-h-[calc(100%+1px)]');
    });

    // #631 R5: el documento no se desplaza mientras el shell esta montado.
    it('bloquea overflow de html y body mientras esta montado y lo restaura al desmontar', () => {
        document.documentElement.style.overflow = 'auto';
        document.body.style.overflow = 'scroll';

        const { unmount } = render(shell());

        expect(document.documentElement.style.overflow).toBe('hidden');
        expect(document.body.style.overflow).toBe('hidden');

        unmount();

        expect(document.documentElement.style.overflow).toBe('auto');
        expect(document.body.style.overflow).toBe('scroll');
    });

    // #631 R6: window.scrollTo(0, 0) al abrirse el teclado.
    it('llama window.scrollTo(0, 0) al abrirse el teclado', () => {
        setViewport({ keyboardOpen: false });
        const { rerender } = render(shell());
        scrollToSpy.mockClear();

        setViewport({ keyboardOpen: true, height: 420 });
        rerender(shell());

        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
    });

    // #631 R6: window.scrollTo(0, 0) al cerrarse el teclado.
    it('llama window.scrollTo(0, 0) al cerrarse el teclado', () => {
        setViewport({ keyboardOpen: true, height: 420 });
        const { rerender } = render(shell());
        scrollToSpy.mockClear();

        setViewport({ keyboardOpen: false, height: 844 });
        rerender(shell());

        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
    });

    // #631 R6: montar con teclado cerrado no llama window.scrollTo.
    it('no llama window.scrollTo al montar con el teclado cerrado', () => {
        setViewport({ keyboardOpen: false });
        render(shell());

        expect(scrollToSpy).not.toHaveBeenCalled();
    });

    // #631 R6: un cambio de offsetTop con teclado abierto no vuelve a llamar window.scrollTo.
    it('no vuelve a llamar window.scrollTo cuando solo cambia offsetTop', () => {
        setViewport({ keyboardOpen: true, height: 420, offsetTop: 0 });
        const { rerender } = render(shell());
        scrollToSpy.mockClear();

        setViewport({ keyboardOpen: true, height: 420, offsetTop: 30 });
        rerender(shell());

        expect(scrollToSpy).not.toHaveBeenCalled();
    });

    // Issue #565: con el teclado abierto y el input enfocado se llama scrollIntoView.
    it('con el teclado abierto y un input enfocado, llama scrollIntoView({ block: "nearest" }) en ese input', () => {
        setViewport({ keyboardOpen: true });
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
        setViewport({ keyboardOpen: false });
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

        setViewport({ keyboardOpen: true });
        rerender(
            <AuthShell title="Titulo">
                <input aria-label="Contrasena" />
            </AuthShell>,
        );

        expect(scrollSpy).toHaveBeenCalledWith({ block: 'nearest' });
    });

    // #631 R7: al cambiar el foco con teclado abierto se llama scrollIntoView en el nuevo campo.
    it('con el teclado abierto, al cambiar el foco (focusin) llama scrollIntoView en el nuevo campo', () => {
        setViewport({ keyboardOpen: true, height: 420 });
        render(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
                <input aria-label="Contrasena" />
            </AuthShell>,
        );

        const correo = screen.getByLabelText('Correo') as HTMLInputElement;
        const contrasena = screen.getByLabelText('Contrasena') as HTMLInputElement;
        const correoSpy = vi.fn();
        const contrasenaSpy = vi.fn();
        correo.scrollIntoView = correoSpy;
        contrasena.scrollIntoView = contrasenaSpy;

        act(() => {
            correo.focus();
        });
        expect(correoSpy).toHaveBeenCalledWith({ block: 'nearest' });

        act(() => {
            contrasena.focus();
        });
        expect(contrasenaSpy).toHaveBeenCalledWith({ block: 'nearest' });
    });

    // #631 R7: si height disminuye con el teclado abierto se vuelve a llamar scrollIntoView.
    it('con el teclado abierto, si height disminuye se vuelve a llamar scrollIntoView del campo enfocado', () => {
        setViewport({ keyboardOpen: true, height: 500 });
        const { rerender } = render(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        const input = screen.getByLabelText('Correo') as HTMLInputElement;
        const scrollSpy = vi.fn();
        input.scrollIntoView = scrollSpy;
        act(() => {
            input.focus();
        });
        scrollSpy.mockClear();

        setViewport({ keyboardOpen: true, height: 420 });
        rerender(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        expect(scrollSpy).toHaveBeenCalledWith({ block: 'nearest' });
    });

    // #631 R7: si height aumenta (el teclado se cierra parcialmente) no se llama scrollIntoView.
    it('con el teclado abierto, si height aumenta no se llama scrollIntoView', () => {
        setViewport({ keyboardOpen: true, height: 420 });
        const { rerender } = render(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        const input = screen.getByLabelText('Correo') as HTMLInputElement;
        const scrollSpy = vi.fn();
        input.scrollIntoView = scrollSpy;
        act(() => {
            input.focus();
        });
        scrollSpy.mockClear();

        setViewport({ keyboardOpen: true, height: 500 });
        rerender(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        expect(scrollSpy).not.toHaveBeenCalled();
    });

    // #631 R7: un cambio solo de offsetTop no llama scrollIntoView.
    it('con el teclado abierto, si solo cambia offsetTop no se llama scrollIntoView', () => {
        setViewport({ keyboardOpen: true, height: 420, offsetTop: 0 });
        const { rerender } = render(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        const input = screen.getByLabelText('Correo') as HTMLInputElement;
        const scrollSpy = vi.fn();
        input.scrollIntoView = scrollSpy;
        act(() => {
            input.focus();
        });
        scrollSpy.mockClear();

        setViewport({ keyboardOpen: true, height: 420, offsetTop: 30 });
        rerender(
            <AuthShell title="Titulo">
                <input aria-label="Correo" />
            </AuthShell>,
        );

        expect(scrollSpy).not.toHaveBeenCalled();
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
