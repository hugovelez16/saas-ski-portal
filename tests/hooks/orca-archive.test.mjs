import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import {
  chmodSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

// Issue #487: bin/orca-archive libera el stack del worktree sin llamar a
// `docker compose` y sin depender de ficheros del worktree. Los tests usan un
// docker falso al principio del PATH; nunca tocan el daemon real.

const RAIZ = fileURLToPath(new URL('../../', import.meta.url));
const ORCA_ARCHIVE = join(RAIZ, 'bin/orca-archive');
const PROJECT_NAME = join(RAIZ, 'bin/project-name.sh');
const ORCA_SETUP = join(RAIZ, 'bin/orca-setup');

// Docker falso: estado en un JSON, registra cada llamada en un log.
// modo 'podman' acepta rm --depend; modo 'docker' lo rechaza.
// Un contenedor con dependeDe no puede borrarse sin --depend mientras
// el contenedor que depende de el exista (como un enlace real).
const FAKE_DOCKER = `#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const args = process.argv.slice(2);
const statePath = process.env.FAKE_DOCKER_STATE;
const logPath = process.env.FAKE_DOCKER_LOG;
fs.appendFileSync(logPath, JSON.stringify(args) + '\\n');

const st = JSON.parse(fs.readFileSync(statePath, 'utf8'));
const guardar = () => fs.writeFileSync(statePath, JSON.stringify(st));
const fail = (msg) => { process.stderr.write(msg + '\\n'); process.exit(1); };
const PREFIJO = 'label=com.docker.compose.project=';

function valorFiltro() {
  const i = args.indexOf('--filter');
  if (i < 0 || !args[i + 1].startsWith(PREFIJO)) fail('filtro no soportado');
  return args[i + 1].slice(PREFIJO.length);
}

const orden = args[0];
const sub = args[1];

if (orden === 'compose') fail('compose no debe llamarse desde orca-archive');

if (orden === 'ps') {
  if (st.psFalla) fail('Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?');
  const p = valorFiltro();
  st.contenedores.filter((c) => c.project === p).forEach((c) => console.log(c.id));
  process.exit(0);
}

if (orden === 'volume' && sub === 'ls') {
  const p = valorFiltro();
  st.volumenes.filter((v) => v.project === p).forEach((v) => console.log(v.name));
  process.exit(0);
}

if (orden === 'network' && sub === 'ls') {
  const p = valorFiltro();
  st.redes.filter((n) => n.project === p).forEach((n) => console.log(n.name));
  process.exit(0);
}

if (orden === 'rm') {
  if (sub === '--help') {
    console.log(st.modo === 'podman'
      ? 'Usage: podman rm [options] CONTAINER...\\n  -f, --force  Force removal\\n  --depend     Remove dependent containers too'
      : 'Usage:  docker rm [OPTIONS] CONTAINER [CONTAINER...]\\n  -f, --force    Force the removal of a running container\\n  -v, --volumes  Remove anonymous volumes');
    process.exit(0);
  }
  const depend = args.includes('--depend');
  if (depend && st.modo === 'docker') fail('unknown flag: --depend');
  const ids = args.slice(1).filter((a) => !a.startsWith('-'));
  for (const id of ids) {
    const c = st.contenedores.find((x) => x.id === id);
    if (!c) fail('Error response from daemon: No such container: ' + id);
    if (depend) {
      const borrar = new Set([id]);
      let cambio = true;
      while (cambio) {
        cambio = false;
        for (const x of st.contenedores) {
          if (!borrar.has(x.id) && x.dependeDe.some((d) => borrar.has(d))) {
            borrar.add(x.id);
            cambio = true;
          }
        }
      }
      st.contenedores = st.contenedores.filter((x) => !borrar.has(x.id));
    } else {
      const dependiente = st.contenedores.find((x) => x.dependeDe.includes(id));
      if (dependiente) fail('conflict: unable to remove container ' + id + ': container is linked by ' + dependiente.id);
      st.contenedores = st.contenedores.filter((x) => x.id !== id);
    }
    guardar();
  }
  process.exit(0);
}

if (orden === 'volume' && sub === 'rm') {
  const n = args[args.length - 1];
  if (st.volumenesNoBorrables.includes(n)) fail('Error response from daemon: remove ' + n + ': volume is in use');
  const i = st.volumenes.findIndex((v) => v.name === n);
  if (i < 0) fail('Error: No such volume: ' + n);
  st.volumenes.splice(i, 1);
  guardar();
  process.exit(0);
}

if (orden === 'network' && sub === 'rm') {
  const n = args[args.length - 1];
  const i = st.redes.findIndex((x) => x.name === n);
  if (i < 0) fail('Error response from daemon: network ' + n + ' not found');
  st.redes.splice(i, 1);
  guardar();
  process.exit(0);
}

fail('comando no soportado por el docker falso: ' + args.join(' '));
`;

function entorno(estado = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'orca-archive-test-'));
  const bin = join(dir, 'bin');
  mkdirSync(bin);
  writeFileSync(join(bin, 'docker'), FAKE_DOCKER);
  chmodSync(join(bin, 'docker'), 0o755);
  const statePath = join(dir, 'estado.json');
  const logPath = join(dir, 'llamadas.log');
  writeFileSync(statePath, JSON.stringify({
    modo: 'podman',
    psFalla: false,
    volumenesNoBorrables: [],
    contenedores: [],
    volumenes: [],
    redes: [],
    ...estado,
  }));
  writeFileSync(logPath, '');
  const env = {
    ...process.env,
    PATH: `${bin}:${process.env.PATH}`,
    FAKE_DOCKER_STATE: statePath,
    FAKE_DOCKER_LOG: logPath,
  };
  delete env.ORCA_WORKTREE_PATH;
  return {
    dir,
    env,
    statePath,
    logPath,
    cleanup: () => rmSync(dir, { recursive: true, force: true }),
  };
}

function orcaArchive(e, { args = [], cwd, extraEnv = {} } = {}) {
  return spawnSync('bash', [ORCA_ARCHIVE, ...args], {
    cwd: cwd ?? e.dir,
    env: { ...e.env, ...extraEnv },
    encoding: 'utf8',
  });
}

function nombreProyecto(ruta) {
  return spawnSync('bash', ['-c', 'source "$1" && project_name "$2"', 'bash', PROJECT_NAME, ruta], {
    encoding: 'utf8',
  });
}

function llamadas(e) {
  return readFileSync(e.logPath, 'utf8')
    .split('\n')
    .filter(Boolean)
    .map((l) => JSON.parse(l));
}

function estado(e) {
  return JSON.parse(readFileSync(e.statePath, 'utf8'));
}

const salida = (r) => r.stdout + r.stderr;

// Contrato: "ski_" + basename normalizado (no [a-zA-Z0-9] -> "_", minusculas).

test('project_name convierte la ruta en ski_<basename> en minusculas', () => {
  const r = nombreProyecto('/x/487-Orca-archive');
  assert.equal(r.status, 0, salida(r));
  assert.equal(r.stdout.trim(), 'ski_487_orca_archive');
});

test('project_name sustituye por guion bajo los caracteres no alfanumericos', () => {
  const r = nombreProyecto('/x/mi.proyecto v2-beta');
  assert.equal(r.status, 0, salida(r));
  assert.equal(r.stdout.trim(), 'ski_mi_proyecto_v2_beta');
});

test('orca-setup usa project_name para fijar COMPOSE_PROJECT_NAME', () => {
  const texto = readFileSync(ORCA_SETUP, 'utf8');
  assert.match(texto, /project_name/);
});

// Caso (1): solo se borra el proyecto pedido; ski_a no es prefijo de ski_a_b.
test('solo borra contenedores, volumenes y redes del proyecto pedido', (t) => {
  const e = entorno({
    contenedores: [
      { id: 'c1', project: 'ski_a', dependeDe: [] },
      { id: 'c2', project: 'ski_a_b', dependeDe: [] },
    ],
    volumenes: [
      { name: 'va', project: 'ski_a' },
      { name: 'vab', project: 'ski_a_b' },
    ],
    redes: [
      { name: 'na', project: 'ski_a' },
      { name: 'nab', project: 'ski_a_b' },
    ],
  });
  t.after(e.cleanup);
  const r = orcaArchive(e, { args: ['/x/a'] });
  assert.equal(r.status, 0, salida(r));
  const s = estado(e);
  assert.deepEqual(s.contenedores.map((c) => c.id), ['c2']);
  assert.deepEqual(s.volumenes.map((v) => v.name), ['vab']);
  assert.deepEqual(s.redes.map((n) => n.name), ['nab']);
  const log = llamadas(e).map((a) => a.join(' '));
  assert.ok(log.includes('ps -aq --filter label=com.docker.compose.project=ski_a'));
  assert.ok(log.includes('volume ls -q --filter label=com.docker.compose.project=ski_a'));
  assert.ok(log.includes('network ls -q --filter label=com.docker.compose.project=ski_a'));
});

// Caso (2): carpeta inexistente, sin compose ni .env; borra igual y no usa compose.
test('con carpeta inexistente y sin compose ni .env borra igual sin llamar a docker compose', (t) => {
  const e = entorno({
    contenedores: [{ id: 'c1', project: 'ski_487_sin_compose', dependeDe: [] }],
    volumenes: [{ name: 'v1', project: 'ski_487_sin_compose' }],
  });
  t.after(e.cleanup);
  const ruta = join(e.dir, 'no-existe', '487-sin-compose');
  const r = orcaArchive(e, { args: [ruta] });
  assert.equal(r.status, 0, salida(r));
  assert.equal(estado(e).contenedores.length, 0);
  assert.equal(estado(e).volumenes.length, 0);
  assert.ok(!llamadas(e).some((a) => a[0] === 'compose'));
});

// Caso (3) podman: usa rm --depend. Al borrar db se va tambien app; el rm
// posterior de app falla por id ya borrado y no debe ser error.
test('en modo podman usa --depend y tolera un rm sobre un id ya borrado', (t) => {
  const e = entorno({
    modo: 'podman',
    contenedores: [
      { id: 'db', project: 'ski_p', dependeDe: [] },
      { id: 'app', project: 'ski_p', dependeDe: ['db'] },
    ],
  });
  t.after(e.cleanup);
  const r = orcaArchive(e, { args: ['/x/p'] });
  assert.equal(r.status, 0, salida(r));
  assert.equal(estado(e).contenedores.length, 0);
  const rms = llamadas(e).filter((a) => a[0] === 'rm' && a[1] !== '--help');
  assert.ok(rms.length > 0);
  assert.ok(rms.every((a) => a.includes('--depend')));
});

// Caso (3) docker: no usa --depend y borra todo, aunque app (dependiente) se
// liste despues de db y db solo se deje borrar tras borrar app.
test('en modo docker no usa --depend y borra contenedores dependientes en cualquier orden', (t) => {
  const e = entorno({
    modo: 'docker',
    contenedores: [
      { id: 'web', project: 'ski_d', dependeDe: [] },
      { id: 'worker', project: 'ski_d', dependeDe: ['web'] },
    ],
    volumenes: [{ name: 'vd', project: 'ski_d' }],
    redes: [{ name: 'nd', project: 'ski_d' }],
  });
  t.after(e.cleanup);
  const r = orcaArchive(e, { args: ['/x/d'] });
  assert.equal(r.status, 0, salida(r));
  const s = estado(e);
  assert.equal(s.contenedores.length, 0);
  assert.equal(s.volumenes.length, 0);
  assert.equal(s.redes.length, 0);
  const llamadasLog = llamadas(e);
  assert.ok(llamadasLog.some((a) => a[0] === 'rm' && a[1] === '--help'));
  assert.ok(!llamadasLog.some((a) => a[0] === 'rm' && a.includes('--depend')));
  assert.ok(!llamadasLog.some((a) => a[0] === 'compose'));
});

// Caso (4): volumen no borrable -> salida distinta de cero y WARNING con el nombre.
test('si un volumen no se puede borrar sale con error y avisa con [WARNING] nombrandolo', (t) => {
  const e = entorno({
    modo: 'podman',
    volumenes: [{ name: 'pg_data', project: 'ski_v' }],
    volumenesNoBorrables: ['pg_data'],
  });
  t.after(e.cleanup);
  const r = orcaArchive(e, { args: ['/x/v'] });
  assert.notEqual(r.status, 0);
  assert.match(salida(r), /\[WARNING\][^\n]*pg_data/);
});

// Caso (5): motor caido (docker ps falla) -> salida distinta de cero y WARNING.
test('si docker ps falla sale con error y avisa con [WARNING]', (t) => {
  const e = entorno({ modo: 'podman', psFalla: true });
  t.after(e.cleanup);
  const r = orcaArchive(e, { args: ['/x/caido'] });
  assert.notEqual(r.status, 0);
  assert.match(salida(r), /\[WARNING\]/);
});

// Caso (6): ejecutar dos veces seguidas; ambas terminan con codigo 0.
test('ejecutar dos veces seguidas termina con codigo 0 en ambas', (t) => {
  const e = entorno({
    modo: 'podman',
    contenedores: [{ id: 'c1', project: 'ski_r', dependeDe: [] }],
    volumenes: [{ name: 'v1', project: 'ski_r' }],
    redes: [{ name: 'n1', project: 'ski_r' }],
  });
  t.after(e.cleanup);
  const primera = orcaArchive(e, { args: ['/x/r'] });
  assert.equal(primera.status, 0, salida(primera));
  const consultas = () => llamadas(e).filter(
    (a) => a.join(' ') === 'ps -aq --filter label=com.docker.compose.project=ski_r',
  ).length;
  const trasPrimera = consultas();
  const segunda = orcaArchive(e, { args: ['/x/r'] });
  assert.equal(segunda.status, 0, salida(segunda));
  // Cada ejecucion consulta el proyecto (no se queda en un no-op silencioso).
  assert.ok(trasPrimera > 0);
  assert.ok(consultas() > trasPrimera);
  assert.equal(estado(e).contenedores.length, 0);
});

// Caso (7): ruta via ORCA_WORKTREE_PATH cuando no hay argumento.
test('sin argumento usa ORCA_WORKTREE_PATH para calcular el proyecto', (t) => {
  const e = entorno({
    modo: 'podman',
    contenedores: [{ id: 'e1', project: 'ski_487_env_path', dependeDe: [] }],
  });
  t.after(e.cleanup);
  const r = orcaArchive(e, { extraEnv: { ORCA_WORKTREE_PATH: '/x/487-env-path' } });
  assert.equal(r.status, 0, salida(r));
  assert.equal(estado(e).contenedores.length, 0);
  const log = llamadas(e).map((a) => a.join(' '));
  assert.ok(log.includes('ps -aq --filter label=com.docker.compose.project=ski_487_env_path'));
});

// Caso (7b): el argumento $1 tiene prioridad sobre ORCA_WORKTREE_PATH.
test('el argumento de ruta tiene prioridad sobre ORCA_WORKTREE_PATH', (t) => {
  const e = entorno({ modo: 'podman' });
  t.after(e.cleanup);
  const r = orcaArchive(e, {
    args: ['/x/otra'],
    extraEnv: { ORCA_WORKTREE_PATH: '/x/487-env-path' },
  });
  assert.equal(r.status, 0, salida(r));
  const log = llamadas(e).map((a) => a.join(' '));
  assert.ok(log.includes('ps -aq --filter label=com.docker.compose.project=ski_otra'));
  assert.ok(!log.some((l) => l.includes('ski_487_env_path')));
});

test('una ruta relativa "." se resuelve antes de calcular el proyecto', (t) => {
  const e = entorno({ modo: 'podman' });
  t.after(e.cleanup);
  const cwd = join(e.dir, '487-punto');
  mkdirSync(cwd);
  const r = orcaArchive(e, { args: ['.'], cwd });
  assert.equal(r.status, 0, salida(r));
  const log = llamadas(e).map((a) => a.join(' '));
  assert.ok(log.includes('ps -aq --filter label=com.docker.compose.project=ski_487_punto'));
});

// Caso (7c): sin argumento ni ORCA_WORKTREE_PATH se usa el directorio actual.
test('sin argumento ni ORCA_WORKTREE_PATH usa el directorio actual', (t) => {
  const e = entorno({ modo: 'podman' });
  t.after(e.cleanup);
  const cwd = join(e.dir, '487-pwd');
  mkdirSync(cwd);
  const r = orcaArchive(e, { cwd });
  assert.equal(r.status, 0, salida(r));
  const log = llamadas(e).map((a) => a.join(' '));
  assert.ok(log.includes('ps -aq --filter label=com.docker.compose.project=ski_487_pwd'));
});
