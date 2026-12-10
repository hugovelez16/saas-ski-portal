import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import HelpPage from '@/app/(app)/help/page';

vi.mock('@/components/help/assistant-chat', () => ({
    AssistantChat: () => <div data-testid="assistant-chat" />,
}));

describe('HelpPage (#254)', () => {
    // #254: la pagina /help muestra el encabezado del asistente y el chat
    it('renderiza el encabezado Asistente de ayuda y el AssistantChat', () => {
        render(<HelpPage />);

        expect(screen.getByRole('heading', { name: 'Asistente de ayuda' })).toBeInTheDocument();
        expect(screen.getByTestId('assistant-chat')).toBeInTheDocument();
    });
});
