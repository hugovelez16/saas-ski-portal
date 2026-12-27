import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('../../scripts/check-novedades.mjs', import.meta.url));
let dir;

before(() => {
  dir = mkdtempSync(join(tmpdir(), 'novedades-'));
});

after(() => {
  rmSync(dir, { recursive: true, force: true });
});

// Escribe un novedades.ts minimo con las versiones indicadas y devuelve su ruta.
function fichero(nombre, versiones) {
  const ruta = join(dir, nombre);
  const entradas = versiones.map((v) => `  { version: "${v}", titulo: "Novedades", puntos: [] },`).join('\n');
  writeFileSync(ruta, `export const NOVEDADES = [\n${entradas}\n];\n`, 'utf8');
  return ruta;
}

function ejecutar(args) {
  return spawnSync(process.execPath, [script, ...args], { encoding: 'utf8' });
}

// R-RELEASE-NOVEDADES (#694): cada release debe tener entrada en novedades.ts
test('exit 0 cuando la version tiene entrada', () => {
  const novedades = fichero('con-entrada.ts', ['1.5.0', '1.6.0']);
  const r = ejecutar(['--version', '1.6.0', '--fichero', novedades]);
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /^OK novedades/m);
});

// R-RELEASE-NOVEDADES (#694): sin entrada, falla con mensaje en espanol
test('exit 1 y mensaje en stderr cuando falta la entrada', () => {
  const novedades = fichero('sin-entrada.ts', ['1.5.0']);
  const r = ejecutar(['--version', '1.6.0', '--fichero', novedades]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /Falta la entrada/);
  assert.match(r.stderr, /1\.6\.0/);
  assert.match(r.stderr, /chore\(release\)/);
});

// R-RELEASE-NOVEDADES (#694): la comparacion exige comilla de cierre (sin prefijos)
test('1.5.1 no casa con una entrada 1.5.10', () => {
  const novedades = fichero('prefijo-largo.ts', ['1.5.10']);
  const r = ejecutar(['--version', '1.5.1', '--fichero', novedades]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /Falta la entrada/);
});

// R-RELEASE-NOVEDADES (#694): 1.5.10 no debe casar con una entrada 1.5.1
test('1.5.10 no casa con una entrada 1.5.1', () => {
  const novedades = fichero('prefijo-corto.ts', ['1.5.1']);
  const r = ejecutar(['--version', '1.5.10', '--fichero', novedades]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /Falta la entrada/);
});

// R-RELEASE-NOVEDADES (#694): una preversion no cuenta como la version final
test('1.5.1 no casa con una entrada 1.5.1-dev', () => {
  const novedades = fichero('preversion.ts', ['1.5.1-dev']);
  const r = ejecutar(['--version', '1.5.1', '--fichero', novedades]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /Falta la entrada/);
});

// R-RELEASE-NOVEDADES (#694): fichero inexistente es un error, no un OK
test('exit 1 con [ERROR] cuando el fichero de novedades no existe', () => {
  const r = ejecutar(['--version', '1.6.0', '--fichero', join(dir, 'no-existe.ts')]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /\[ERROR\]/);
});

// R-RELEASE-NOVEDADES (#694): sin version no se puede comprobar nada
test('exit 1 con [ERROR] cuando --version no tiene valor', () => {
  const novedades = fichero('sin-version.ts', ['1.6.0']);
  const r = ejecutar(['--version', '--fichero', novedades]);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /\[ERROR\]/);
});
