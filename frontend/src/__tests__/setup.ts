import '@testing-library/jest-dom/vitest';
import { configure } from '@testing-library/react';
import { vi } from 'vitest';

// #647: plazo de las esperas por condicion (findBy*, waitFor). El valor por defecto de 1 s no basta
// para montar el calendario o un dialogo con la CPU cargada; una espera por condicion no penaliza
// a los tests que pasan, solo da margen a los que tardan.
configure({ asyncUtilTimeout: 10000 });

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
