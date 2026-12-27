import { describe, it, expect } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { ListSkeleton, CardSkeleton } from './skeletons';

// Issue #645: esqueletos de carga accesibles (role status, aria-busy) para listas y tarjetas.

describe('ListSkeleton (#645)', () => {
    // Criterio #645: el esqueleto anuncia que la zona esta cargando.
    it('se anuncia como status ocupado (aria-busy)', () => {
        render(<ListSkeleton rows={2} />);
        const region = screen.getByRole('status');
        expect(region).toHaveAttribute('aria-busy', 'true');
        expect(region).toHaveAttribute('aria-label', 'Cargando');
    });

    it('renderiza tantas filas como indica rows', () => {
        render(<ListSkeleton rows={3} />);
        const region = screen.getByRole('status');
        expect(within(region).getAllByTestId('skeleton-row')).toHaveLength(3);
    });

    it('usa 5 filas por defecto', () => {
        render(<ListSkeleton />);
        expect(screen.getAllByTestId('skeleton-row')).toHaveLength(5);
    });

    it('con rows 0 no renderiza filas', () => {
        render(<ListSkeleton rows={0} />);
        expect(screen.queryAllByTestId('skeleton-row')).toHaveLength(0);
        expect(screen.getByRole('status')).toBeInTheDocument();
    });
});

describe('CardSkeleton (#645)', () => {
    it('renderiza el contenedor card-skeleton como status ocupado', () => {
        render(<CardSkeleton />);
        const card = screen.getByTestId('card-skeleton');
        expect(card).toHaveAttribute('role', 'status');
        expect(card).toHaveAttribute('aria-busy', 'true');
    });
});
