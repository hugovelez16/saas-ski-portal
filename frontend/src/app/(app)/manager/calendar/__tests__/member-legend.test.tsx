// Issue #336: leyenda de monitores del calendario del manager (chips de filtro, plegado a partir de 12).
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within } from '@testing-library/react';
import { MemberLegend, type LegendMember } from '../member-legend';

afterEach(() => {
    cleanup();
});

const threeMembers: LegendMember[] = [
    { id: 'm1', name: 'Ana García López', color: 'sky' },
    { id: 'm2', name: 'Luis Pérez', color: 'emerald' },
    { id: 'm3', name: 'Marta', color: 'rose' },
];

const FIRST_NAMES = [
    'Ana', 'Bruno', 'Carla', 'Diego', 'Elena', 'Fermin', 'Gema',
    'Hugo', 'Irene', 'Javier', 'Lucia', 'Mario', 'Nora',
];

const thirteenMembers: LegendMember[] = FIRST_NAMES.map((name, i) => ({
    id: `m${i + 1}`,
    name,
    color: 'sky',
}));

describe('MemberLegend: color', () => {
    // #336 criterio 1: cada chip lleva una muestra con la clase fc-event-<color> de su monitor
    it('pinta la muestra de cada monitor con la clase fc-event-<color> de su color', () => {
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={vi.fn()} />);

        const chipAna = screen.getByTitle('Ana García López');
        const chipLuis = screen.getByTitle('Luis Pérez');
        const chipMarta = screen.getByTitle('Marta');

        expect(within(chipAna).getByTestId('legend-swatch')).toHaveClass('fc-event-sky');
        expect(within(chipLuis).getByTestId('legend-swatch')).toHaveClass('fc-event-emerald');
        expect(within(chipMarta).getByTestId('legend-swatch')).toHaveClass('fc-event-rose');
    });
});

describe('MemberLegend: etiqueta abreviada y title', () => {
    // #336 criterio 1: texto "Nombre A." (nombre e inicial del apellido) y title con el nombre completo
    it('muestra nombre e inicial del apellido y deja el nombre completo en title', () => {
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={vi.fn()} />);

        const chip = screen.getByRole('button', { name: 'Ana G.' });
        expect(chip).toHaveAttribute('title', 'Ana García López');
    });

    // #336 criterio 1: con una sola palabra se muestra tal cual
    it('muestra un nombre de una sola palabra sin abreviar', () => {
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={vi.fn()} />);

        const chip = screen.getByRole('button', { name: 'Marta' });
        expect(chip).toHaveAttribute('title', 'Marta');
    });

    // #336 criterio 1: el segundo apellido no altera la abreviatura
    it('usa la inicial del primer apellido cuando hay varios apellidos', () => {
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={vi.fn()} />);

        expect(screen.queryByRole('button', { name: /López/ })).toBeNull();
        expect(screen.getByRole('button', { name: 'Luis P.' })).toHaveAttribute('title', 'Luis Pérez');
    });
});

describe('MemberLegend: filtro por monitor', () => {
    // #336 criterio 1: pulsar un chip no seleccionado llama onSelect con su id
    it('llama a onSelect con el id del monitor al pulsar un chip no seleccionado', () => {
        const onSelect = vi.fn();
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={onSelect} />);

        fireEvent.click(screen.getByRole('button', { name: 'Ana G.' }));

        expect(onSelect).toHaveBeenCalledTimes(1);
        expect(onSelect).toHaveBeenCalledWith('m1');
    });

    // #336 criterio 1: pulsar el chip ya seleccionado vuelve a "all"
    it('llama a onSelect("all") al pulsar el chip ya seleccionado', () => {
        const onSelect = vi.fn();
        render(<MemberLegend members={threeMembers} selectedId="m1" onSelect={onSelect} />);

        fireEvent.click(screen.getByRole('button', { name: 'Ana G.' }));

        expect(onSelect).toHaveBeenCalledTimes(1);
        expect(onSelect).toHaveBeenCalledWith('all');
    });

    // #336 criterio 1: aria-pressed refleja la seleccion
    it('marca aria-pressed solo en el chip seleccionado', () => {
        render(<MemberLegend members={threeMembers} selectedId="m2" onSelect={vi.fn()} />);

        expect(screen.getByRole('button', { name: 'Luis P.' })).toHaveAttribute('aria-pressed', 'true');
        expect(screen.getByRole('button', { name: 'Ana G.' })).toHaveAttribute('aria-pressed', 'false');
        expect(screen.getByRole('button', { name: 'Marta' })).toHaveAttribute('aria-pressed', 'false');
    });

    // #336 criterio 1: con "all" ningun chip aparece pulsado
    it('no marca ningun chip con aria-pressed=true cuando selectedId es all', () => {
        render(<MemberLegend members={threeMembers} selectedId="all" onSelect={vi.fn()} />);

        for (const name of ['Ana G.', 'Luis P.', 'Marta']) {
            expect(screen.getByRole('button', { name })).toHaveAttribute('aria-pressed', 'false');
        }
    });
});

describe('MemberLegend: plegado a partir de 12 monitores', () => {
    // #336 criterio 1: con 13 monitores se ven 12 chips y un boton "+1"
    it('muestra 12 chips y un boton +1 con aria-expanded=false cuando hay 13 monitores', () => {
        render(<MemberLegend members={thirteenMembers} selectedId="all" onSelect={vi.fn()} />);

        expect(screen.getAllByRole('button', { pressed: false })).toHaveLength(12);
        expect(screen.queryByRole('button', { name: 'Nora' })).toBeNull();

        const more = screen.getByRole('button', { name: '+1' });
        expect(more).toHaveAttribute('aria-expanded', 'false');
    });

    // #336 criterio 1: al pulsar +n aparecen los restantes sin duplicar los visibles
    it('al pulsar +1 muestra el monitor restante en un grupo sin duplicar los visibles', () => {
        render(<MemberLegend members={thirteenMembers} selectedId="all" onSelect={vi.fn()} />);

        fireEvent.click(screen.getByRole('button', { name: '+1' }));

        expect(screen.getByRole('button', { name: '+1' })).toHaveAttribute('aria-expanded', 'true');

        const group = screen.getByRole('group', { name: 'Mas monitores' });
        expect(within(group).getByRole('button', { name: 'Nora' })).toBeInTheDocument();

        expect(screen.getAllByRole('button', { name: 'Ana' })).toHaveLength(1);
        expect(screen.getAllByRole('button', { pressed: false })).toHaveLength(13);
    });

    // #336 criterio 1: maxVisible configurable; con 5 monitores y maxVisible 3 hay +2
    it('respeta maxVisible y muestra el numero de restantes en el boton', () => {
        const fiveMembers = thirteenMembers.slice(0, 5);
        render(
            <MemberLegend members={fiveMembers} selectedId="all" onSelect={vi.fn()} maxVisible={3} />,
        );

        expect(screen.getAllByRole('button', { pressed: false })).toHaveLength(3);
        expect(screen.getByRole('button', { name: '+2' })).toBeInTheDocument();
    });

    // #336 criterio 1: con 12 o menos monitores no hay boton de plegado
    it('no muestra boton +n cuando hay 12 monitores o menos', () => {
        render(
            <MemberLegend members={thirteenMembers.slice(0, 12)} selectedId="all" onSelect={vi.fn()} />,
        );

        expect(screen.getAllByRole('button', { pressed: false })).toHaveLength(12);
        expect(screen.queryByRole('button', { name: /^\+\d+$/ })).toBeNull();
    });
});

describe('MemberLegend: sin monitores', () => {
    // #336 criterio 1: sin miembros no renderiza nada
    it('no renderiza nada cuando members esta vacio', () => {
        const { container } = render(
            <MemberLegend members={[]} selectedId="all" onSelect={vi.fn()} />,
        );

        expect(container).toBeEmptyDOMElement();
    });
});
