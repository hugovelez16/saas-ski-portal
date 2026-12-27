import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, within, act } from '@testing-library/react';
import { Home, Calendar, Clock, Users } from 'lucide-react';
import { BottomNav } from '@/components/mobile/bottom-nav';
import { usePermissions } from '@/hooks/use-permissions';
import { usePathname } from 'next/navigation';

// Issue #301: barra de navegacion inferior del shell movil.

vi.mock('next/navigation', () => ({
    usePathname: vi.fn(() => '/'),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(),
}));

// Issue #338: el alta exige tambien que la empresa tenga tipos de turno activos.
const setPermissions = (canCreateWorkLog: boolean, hasActiveWorkLogTypes = true) => {
    vi.mocked(usePermissions).mockReturnValue({
        canCreateWorkLog,
        hasActiveWorkLogTypes,
    } as unknown as ReturnType<typeof usePermissions>);
};

const items = [
    { href: '/dashboard', label: 'Inicio', icon: Home },
    { href: '/calendar', label: 'Calendario', icon: Calendar },
    { href: '/work-logs', label: 'Partes', icon: Clock },
    { href: '/users', label: 'Usuarios', icon: Users },
];

const renderNav = (overrides: Partial<React.ComponentProps<typeof BottomNav>> = {}) => {
    const onOpenMore = vi.fn();
    const onCreate = vi.fn();
    const utils = render(
        <BottomNav items={items} onCreate={onCreate} onOpenMore={onOpenMore} {...overrides} />,
    );
    return { ...utils, onOpenMore, onCreate };
};

// Etiqueta accesible de cada elemento interactivo, en orden de aparicion en el DOM.
const interactiveLabels = (nav: HTMLElement) =>
    Array.from(nav.querySelectorAll('a, button')).map(
        (el) => el.getAttribute('aria-label') ?? el.textContent?.trim() ?? '',
    );

describe('BottomNav (#301)', () => {
    beforeEach(() => {
        vi.mocked(usePathname).mockReturnValue('/');
        setPermissions(true);
    });

    it('muestra el boton "+" cuando hay onCreate y permiso de crear parte, sin navegar', () => {
        // #301, #360: el alta de registro es accion primaria del shell movil sin cambio de ruta
        setPermissions(true);
        const { onCreate } = renderNav();

        const addButton = screen.getByRole('button', { name: 'Añadir registro' });
        expect(addButton).toBeInTheDocument();
        expect(addButton).not.toHaveAttribute('href');
        expect(screen.queryByRole('link', { name: 'Añadir registro' })).not.toBeInTheDocument();

        fireEvent.click(addButton);
        expect(onCreate).toHaveBeenCalledTimes(1);
    });

    it('oculta el boton "+" si el usuario no tiene permiso canCreateWorkLog', () => {
        // #301: sin permiso de alta no se ofrece la accion, aunque haya onCreate
        setPermissions(false);
        renderNav();

        expect(screen.queryByRole('button', { name: 'Añadir registro' })).not.toBeInTheDocument();
    });

    it('oculta el boton "+" si la empresa no tiene tipos de turno activos, aunque haya permiso', () => {
        // Issue #338: sin tipos activos no hay alta posible desde la barra
        setPermissions(true, false);
        renderNav();

        expect(screen.queryByRole('button', { name: 'Añadir registro' })).not.toBeInTheDocument();
        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        expect(interactiveLabels(nav)).toEqual(['Inicio', 'Calendario', 'Partes', 'Usuarios', 'Más']);
    });

    it('oculta el boton "+" si no se pasa onCreate, aunque haya permiso', () => {
        // #301: sin accion de alta no hay boton que mostrar
        setPermissions(true);
        renderNav({ onCreate: undefined });

        expect(screen.queryByRole('button', { name: 'Añadir registro' })).not.toBeInTheDocument();
    });

    it('marca como activa la pestana cuyo href coincide exactamente con la ruta', () => {
        // #301: pestana activa por ruta exacta
        vi.mocked(usePathname).mockReturnValue('/calendar');
        renderNav();

        const active = screen.getByRole('link', { name: 'Calendario' });
        expect(active).toHaveAttribute('aria-current', 'page');
        // Issue #317, identidad visual: pestana activa en slate, sin indigo
        expect(active).toHaveClass('bg-slate-100', 'text-slate-900');
        expect(active.className).not.toContain('indigo');
    });

    it('la pestana inactiva usa text-slate-500', () => {
        // Issue #317, identidad visual: pestana inactiva en slate-500
        vi.mocked(usePathname).mockReturnValue('/calendar');
        renderNav();

        expect(screen.getByRole('link', { name: 'Inicio' })).toHaveClass('text-slate-500');
        expect(screen.getByRole('link', { name: 'Partes' })).toHaveClass('text-slate-500');
    });

    it('marca como activa la pestana cuando la ruta es una subruta de su href', () => {
        // #301: pestana activa por subruta (href + "/")
        vi.mocked(usePathname).mockReturnValue('/work-logs/42/edit');
        renderNav();

        const active = screen.getByRole('link', { name: 'Partes' });
        expect(active).toHaveAttribute('aria-current', 'page');
        // Issue #317, identidad visual: pestana activa en slate, sin indigo
        expect(active).toHaveClass('bg-slate-100', 'text-slate-900');
        expect(active.className).not.toContain('indigo');
    });

    it('no marca aria-current en las pestanas no activas', () => {
        // #301: solo una pestana puede estar activa a la vez
        vi.mocked(usePathname).mockReturnValue('/calendar');
        renderNav();

        expect(screen.getByRole('link', { name: 'Inicio' })).not.toHaveAttribute('aria-current');
        expect(screen.getByRole('link', { name: 'Partes' })).not.toHaveAttribute('aria-current');
        expect(screen.getByRole('link', { name: 'Usuarios' })).not.toHaveAttribute('aria-current');
    });

    it('no activa una pestana por prefijo de texto sin separador de ruta', () => {
        // #301: "/users" no debe activarse con "/usersx"
        vi.mocked(usePathname).mockReturnValue('/usersx');
        renderNav();

        expect(screen.getByRole('link', { name: 'Usuarios' })).not.toHaveAttribute('aria-current');
    });

    it('ordena los elementos: dos primeros items, "+", resto de items y "Mas" al final', () => {
        // #301: el "+" va en el centro de la barra, entre el segundo y el tercer item
        setPermissions(true);
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });

        expect(interactiveLabels(nav)).toEqual([
            'Inicio',
            'Calendario',
            'Añadir registro',
            'Partes',
            'Usuarios',
            'Más',
        ]);
    });

    it('no incluye el "+" en el orden cuando no hay permiso', () => {
        // #301: sin permiso la barra solo muestra items y "Mas"
        setPermissions(false);
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        expect(interactiveLabels(nav)).toEqual(['Inicio', 'Calendario', 'Partes', 'Usuarios', 'Más']);
    });

    it('cada pestana tiene objetivo tactil min-h-16 (64 px)', () => {
        // Issue #317, identidad visual: pestanas de 64 px de alto; el "+" conserva su tamano propio
        setPermissions(true);
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        const tabs = within(nav)
            .getAllByRole('link')
            .concat(within(nav).getAllByRole('button'))
            .filter((el) => el.getAttribute('aria-label') !== 'Añadir registro');

        expect(tabs.length).toBeGreaterThan(0);
        tabs.forEach((el) => expect(el).toHaveClass('min-h-16'));
    });

    it('los iconos de las pestanas son h-6 w-6 y las etiquetas text-xs', () => {
        // Issue #317, identidad visual: iconos 24 px y etiquetas en text-xs
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        const inicio = within(nav).getByRole('link', { name: 'Inicio' });
        expect(inicio.querySelector('svg')).toHaveClass('h-6', 'w-6');
        expect(inicio.querySelector('span')).toHaveClass('text-xs');
        expect(within(nav).getByRole('button', { name: 'Más' }).querySelector('svg')).toHaveClass('h-6', 'w-6');
    });

    it('el boton "+" es un circulo slate de h-14 w-14 con texto claro', () => {
        // Issue #317, identidad visual: accion primaria en slate-900, sin el color indigo
        setPermissions(true);
        renderNav();

        const addButton = screen.getByRole('button', { name: 'Añadir registro' });
        expect(addButton).toHaveClass('bg-slate-900', 'text-slate-50', 'h-14', 'w-14');
        expect(addButton).not.toHaveClass('bg-indigo-700');
    });

    it('ninguna clase del nav contiene indigo', () => {
        // Issue #317, identidad visual: la barra inferior no usa la paleta indigo
        setPermissions(true);
        vi.mocked(usePathname).mockReturnValue('/calendar');
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        const classNames = [nav, ...Array.from(nav.querySelectorAll('*'))].map((el) => el.getAttribute('class') ?? '');
        classNames.forEach((cls) => expect(cls).not.toContain('indigo'));
    });

    it('el nav va fijo en la parte inferior, con fondo blanco y respeta el safe-area', () => {
        // #301: barra fija abajo con margen para la muesca de iPhone
        // Issue #317, identidad visual: fondo blanco y padding inferior env(safe-area-inset-bottom)
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        expect(nav.classList.contains('fixed')).toBe(true);
        expect(nav.classList.contains('bottom-0')).toBe(true);
        expect(nav.classList.contains('bg-white')).toBe(true);
        expect(nav.classList.contains('pb-[env(safe-area-inset-bottom)]')).toBe(true);
    });

    it('el boton "Más" llama a onOpenMore al hacer clic', () => {
        // #301: "Mas" abre el menu secundario del shell
        const { onOpenMore } = renderNav();

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));

        expect(onOpenMore).toHaveBeenCalledTimes(1);
    });
});

type ViewportListener = (event?: unknown) => void;

interface FakeVisualViewport {
    height: number;
    offsetTop: number;
    addEventListener: ReturnType<typeof vi.fn>;
    removeEventListener: ReturnType<typeof vi.fn>;
    emit: (type: 'resize' | 'scroll') => void;
}

const createFakeVisualViewport = (height: number, offsetTop = 0): FakeVisualViewport => {
    const listeners = new Map<string, Set<ViewportListener>>();
    return {
        height,
        offsetTop,
        addEventListener: vi.fn((type: string, listener: ViewportListener) => {
            if (!listeners.has(type)) listeners.set(type, new Set());
            listeners.get(type)!.add(listener);
        }),
        removeEventListener: vi.fn((type: string, listener: ViewportListener) => {
            listeners.get(type)?.delete(listener);
        }),
        emit: (type) => {
            listeners.get(type)?.forEach((listener) => listener({ type }));
        },
    };
};

describe('BottomNav con teclado virtual (#337)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;

    beforeEach(() => {
        vi.mocked(usePathname).mockReturnValue('/');
        setPermissions(true);
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 800 });
        vv = createFakeVisualViewport(800, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
    });

    afterEach(() => {
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    it('al abrirse el teclado se oculta sin perder su posicion fija inferior', () => {
        renderNav();

        act(() => {
            vv.height = 450;
            vv.emit('resize');
        });

        const nav = document.querySelector('nav[aria-label="Navegación principal"]');
        expect(nav).not.toBeNull();
        expect(nav).toHaveClass('fixed', 'bottom-0', 'hidden', 'pointer-events-none');
        expect(nav).toHaveAttribute('aria-hidden', 'true');
        expect(nav).toHaveAttribute('data-keyboard-open', 'true');
    });

    it('al cerrarse el teclado vuelve a mostrarse', () => {
        renderNav();

        act(() => {
            vv.height = 450;
            vv.emit('resize');
        });

        act(() => {
            vv.height = 800;
            vv.emit('resize');
        });

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        expect(nav).not.toHaveClass('hidden', 'pointer-events-none');
        expect(nav).not.toHaveAttribute('aria-hidden');
    });

    it('en PWA iOS se oculta aunque innerHeight se encoja junto con visualViewport', () => {
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 844 });
        vv.height = 844;
        renderNav();

        act(() => {
            Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 480 });
            vv.height = 480;
            vv.emit('resize');
        });

        const nav = document.querySelector('nav[aria-label="Navegación principal"]');
        expect(nav).toHaveClass('hidden', 'pointer-events-none');
        expect(nav).toHaveAttribute('aria-hidden', 'true');
        expect(nav).toHaveAttribute('data-keyboard-open', 'true');

        act(() => {
            Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 844 });
            vv.height = 844;
            vv.emit('resize');
        });

        expect(nav).not.toHaveClass('hidden', 'pointer-events-none');
        expect(nav).not.toHaveAttribute('aria-hidden');
    });
});

describe('BottomNav en horizontal de telefono (#562)', () => {
    beforeEach(() => {
        vi.mocked(usePathname).mockReturnValue('/');
        setPermissions(true);
    });

    it('los enlaces de la barra usan barra compacta en horizontal (min-h-12 y fila)', () => {
        // #562: en horizontal la barra inferior se compacta; los enlaces pasan a 48 px y a icono y texto en linea
        renderNav();

        const nav = screen.getByRole('navigation', { name: 'Navegación principal' });
        const links = within(nav).getAllByRole('link');
        expect(links.length).toBeGreaterThan(0);
        links.forEach((link) => expect(link).toHaveClass('landscape:min-h-12', 'landscape:flex-row'));
    });

    it('el boton "Más" usa la misma barra compacta en horizontal', () => {
        // #562: "Más" comparte la clase de pestana y debe compactarse igual que los enlaces
        renderNav();

        const more = within(screen.getByRole('navigation', { name: 'Navegación principal' })).getByRole('button', { name: 'Más' });
        expect(more).toHaveClass('landscape:min-h-12', 'landscape:flex-row');
    });

    it('el boton "Añadir registro" se reduce a 44 px en horizontal y pierde el desplazamiento vertical', () => {
        // #562: el "+" de 56 px no cabe en 390 px de alto; en horizontal pasa a 44 px sin margen negativo
        setPermissions(true);
        renderNav();

        const addButton = screen.getByRole('button', { name: 'Añadir registro' });
        expect(addButton).toHaveClass('landscape:mt-0', 'landscape:h-11', 'landscape:w-11');
    });
});
