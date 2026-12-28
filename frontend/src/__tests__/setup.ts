import '@testing-library/jest-dom/vitest';
import { configure } from '@testing-library/react';

// #647: plazo de las esperas por condicion (findBy*, waitFor). El valor por defecto de 1 s no basta
// para montar el calendario o un dialogo con la CPU cargada; una espera por condicion no penaliza
// a los tests que pasan, solo da margen a los que tardan.
configure({ asyncUtilTimeout: 10000 });
