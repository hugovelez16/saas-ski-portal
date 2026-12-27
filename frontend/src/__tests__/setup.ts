import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

// Issue #645: next-view-transitions exige el contexto ViewTransitions y no se carga en Node.
// En tests se sustituye por Link de next/link y por useRouter de next/navigation, para que los mocks
// de cada test sigan aplicando a los enlaces y al router con transicion.
vi.mock('next-view-transitions', async () => {
    const navigation = await import('next/navigation');
    const nextLink = await import('next/link');
    return {
        Link: nextLink.default,
        ViewTransitions: (props: { children?: React.ReactNode }) => props.children ?? null,
        useTransitionRouter: () => navigation.useRouter(),
    };
});
