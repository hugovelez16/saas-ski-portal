import { configDefaults, defineConfig } from 'vitest/config';
import path from 'path';

export default defineConfig({
    test: {
        globals: true,
        // #647: los tests de jsdom con calendario, dialogos y formularios tardan de 1 a 3 s en reposo;
        // con la CPU cargada superaban los 5 s por defecto y fallaban de forma intermitente.
        testTimeout: 20000,
        environment: 'jsdom',
        setupFiles: ['./src/__tests__/setup.ts'],
        include: ['src/**/*.{test,spec}.{ts,tsx}'],
        exclude: [...configDefaults.exclude, 'e2e/**'],
        passWithNoTests: true,
        // #673: el contenedor de desarrollo define estas variables; los tests no deben depender del entorno.
        env: {
            NEXT_PUBLIC_DEV_LOGIN_BYPASS: 'false',
            NEXT_PUBLIC_API_URL: '',
        },
        coverage: {
            reporter: ['text', 'html'],
            include: ['src/lib/**'],
        },
    },
    resolve: {
        alias: {
            '@': path.resolve(__dirname, './src'),
        },
    },
});
