#!/usr/bin/env node
// Comprueba que frontend/src/content/novedades.ts tiene entrada para una version.
// Uso: node scripts/check-novedades.mjs [--version X.Y.Z] [--fichero <ruta>]
// Sin --version usa la version de package.json de la raiz.
// Codigo 0 si existe la entrada; codigo 1 si falta, o si no se puede leer el fichero o la version.

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join, resolve } from 'node:path';

const RAIZ = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const FICHERO_POR_DEFECTO = join(RAIZ, 'frontend', 'src', 'content', 'novedades.ts');

function error(mensaje) {
  process.stderr.write(`${mensaje}\n`);
  process.exit(1);
}

function leerArgumentos(argv) {
  const opciones = {};
  for (let i = 0; i < argv.length; i += 1) {
    const clave = argv[i];
    if (clave !== '--version' && clave !== '--fichero') {
      error(`[ERROR] Argumento desconocido: ${clave}`);
    }
    const valor = argv[i + 1];
    if (valor === undefined || valor.startsWith('--')) {
      error(`[ERROR] Falta el valor de ${clave}.`);
    }
    opciones[clave.slice(2)] = valor;
    i += 1;
  }
  return opciones;
}

function versionPorDefecto() {
  try {
    const pkg = JSON.parse(readFileSync(join(RAIZ, 'package.json'), 'utf8'));
    return pkg.version;
  } catch (e) {
    error(`[ERROR] No se pudo leer la version de package.json: ${e.message}`);
  }
}

const opciones = leerArgumentos(process.argv.slice(2));
const version = opciones.version ?? versionPorDefecto();
if (!version) {
  error('[ERROR] No hay version que comprobar.');
}
const ruta = opciones.fichero ?? FICHERO_POR_DEFECTO;

let contenido;
try {
  contenido = readFileSync(ruta, 'utf8');
} catch (e) {
  error(`[ERROR] No se pudo leer ${ruta}: ${e.message}`);
}

const escapada = version.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const patron = new RegExp(`version:\\s*"${escapada}"`);

if (!patron.test(contenido)) {
  error(
    `[ERROR] Falta la entrada de la version ${version} en frontend/src/content/novedades.ts. ` +
      'Anadela en el PR chore(release) (docs/flujo/git.md).',
  );
}

process.stdout.write(`OK novedades: entrada de la version ${version} presente\n`);
process.exit(0);
