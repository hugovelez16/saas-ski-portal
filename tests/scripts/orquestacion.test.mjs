import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const lanzar = fileURLToPath(new URL('../../scripts/orquestacion/lanzar-issue.sh', import.meta.url));
const vigilar = fileURLToPath(new URL('../../scripts/orquestacion/vigilar-issues.sh', import.meta.url));
const promptPlantilla = fileURLToPath(new URL('../../scripts/orquestacion/prompt-agente.txt', import.meta.url));

const TIMEOUT_MS = 30000;
const IDENT = ['-c', 'user.name=Pruebas', '-c', 'user.email=pruebas@example.invalid', '-c', 'commit.gpgsign=false'];
const RAMA = 'feat/12-reservas-filtro';
const DESC = 'reservas-filtro';
const NOMBRE = '12-reservas-filtro';

// Stubs de gh y orca: registran cada llamada en $LOG (el valor de --prompt se sustituye por <prompt>)
// y leen respuestas de $FX. Las secuencias usan ficheros base.N y un contador por clave.
const CABECERA = `set -u
registrar() {
  local salida="$1" prev=""
  shift
  for a in "$@"; do
    if [ "$prev" = "--prompt" ]; then
      salida="$salida <prompt>"
    else
      salida="$salida $a"
    fi
    prev="$a"
  done
  printf '%s\\n' "$salida" >> "$LOG"
}
valor_de() {
  local buscado="$1"; shift
  local prev=""
  for a in "$@"; do
    if [ "$prev" = "$buscado" ]; then printf '%s' "$a"; return 0; fi
    prev="$a"
  done
  return 0
}
secuencia() {
  local base="$1" cnt="$2" c=0 k
  if [ -f "$cnt" ]; then c=$(cat "$cnt"); fi
  c=$((c + 1))
  printf '%s' "$c" > "$cnt"
  k=$c
  while [ "$k" -ge 1 ] && [ ! -f "$base.$k" ]; do k=$((k - 1)); done
  if [ "$k" -ge 1 ]; then cat "$base.$k"; fi
  return 0
}
`;

const STUB_GH = `#!/usr/bin/env bash
${CABECERA}registrar "gh" "$@"
if [ "$1" = "pr" ] && [ "$2" = "list" ]; then
  rama=$(valor_de --head "$@")
  san=$(printf '%s' "$rama" | tr '/' '_')
  out=$(secuencia "$FX/pr-$san" "$FX/cnt-gh-$san")
  if [ -n "$out" ]; then printf '%s\\n' "$out"; else printf '%s\\n' '[]'; fi
fi
exit 0
`;

const STUB_ORCA = `#!/usr/bin/env bash
${CABECERA}registrar "orca" "$@"
if [ "$1" = "worktree" ] && [ "$2" = "create" ]; then
  valor_de --prompt "$@" > "$FX/prompt-recibido.txt"
  if [ -f "$FX/fallo-create" ]; then echo "fallo simulado" >&2; exit 1; fi
  cat "$FX/create.json"
  exit 0
fi
if [ "$1" = "terminal" ] && [ "$2" = "list" ]; then
  cat "$FX/terminal-list.json"
  exit 0
fi
if [ "$1" = "terminal" ] && [ "$2" = "read" ]; then
  h=$(valor_de --terminal "$@")
  out=$(secuencia "$FX/tail-$h" "$FX/cnt-orca-$h")
  if [ -n "$out" ]; then printf '%s\\n' "$out"; else printf '%s\\n' '{"result":{"terminal":{"tail":[]}}}'; fi
  exit 0
fi
exit 0
`;

// Crea un repo git temporal en develop con origin bare, y stubs en el PATH. Nunca toca gh ni orca reales.
function crearEntorno() {
  const raiz = mkdtempSync(join(tmpdir(), 'orquestacion-'));
  const bin = join(raiz, 'bin');
  const fx = join(raiz, 'fx');
  const home = join(raiz, 'home');
  const e = {
    raiz,
    bin,
    fx,
    home,
    repo: join(raiz, 'repo'),
    origen: join(raiz, 'origen.git'),
    log: join(raiz, 'stubs.log'),
    ruta: join(raiz, 'worktrees', NOMBRE),
  };
  for (const d of [bin, fx, home]) mkdirSync(d);
  writeFileSync(join(bin, 'gh'), STUB_GH, { mode: 0o755 });
  writeFileSync(join(bin, 'orca'), STUB_ORCA, { mode: 0o755 });
  git(e, 'init', '-q', '-b', 'develop', e.repo);
  git(e, 'init', '-q', '--bare', e.origen);
  git(e, '-C', e.repo, 'remote', 'add', 'origin', e.origen);
  git(e, '-C', e.repo, ...IDENT, 'commit', '-q', '--allow-empty', '-m', 'init');
  git(e, '-C', e.repo, 'push', '-q', 'origin', 'develop');
  return e;
}

function conEntorno(fn) {
  const e = crearEntorno();
  try {
    return fn(e);
  } finally {
    rmSync(e.raiz, { recursive: true, force: true });
  }
}

function git(e, ...args) {
  const r = spawnSync('git', args, {
    encoding: 'utf8',
    env: { PATH: process.env.PATH, HOME: e.home },
    timeout: TIMEOUT_MS,
  });
  if (r.status !== 0) throw new Error(`git ${args.join(' ')}: ${r.stderr}`);
  return r;
}

function entornoScript(e, extra = {}) {
  return {
    PATH: `${e.bin}:${process.env.PATH}`,
    HOME: e.home,
    REPO: e.repo,
    ORCA: join(e.bin, 'orca'),
    LOG: e.log,
    FX: e.fx,
    ESPERA_SEG: '0',
    INTENTOS: '2',
    ...extra,
  };
}

function leerLog(e) {
  return existsSync(e.log) ? readFileSync(e.log, 'utf8').split('\n').filter(Boolean) : [];
}

function pantalla(lineas) {
  return JSON.stringify({ result: { terminal: { tail: lineas } } });
}

function prJson(numero, estado, checks = []) {
  return JSON.stringify([{ number: numero, state: estado, statusCheckRollup: checks }]);
}

// Escribe una secuencia de respuestas: base.1, base.2, ... (la última se repite).
function ponerSecuencia(fx, base, valores) {
  valores.forEach((v, i) => writeFileSync(join(fx, `${base}.${i + 1}`), v));
}

const sanear = (rama) => rama.replaceAll('/', '_');

// Fixtures por defecto del camino feliz de lanzar: setup, agente vivo y worktree creado.
function prepararLanzar(e, { pantallaLive = pantalla(['> /issue-work 12. Lee AGENTS.md y sigue el flujo.']), fallo = false } = {}) {
  writeFileSync(
    join(e.fx, 'terminal-list.json'),
    JSON.stringify({
      result: {
        terminals: [
          { handle: 'term_setup', title: 'Setup', connected: true },
          { handle: 'term_live', title: 'Issue 12', agentIdentity: 'claude', connected: true },
        ],
      },
    }),
  );
  writeFileSync(
    join(e.fx, 'create.json'),
    JSON.stringify({ result: { worktree: { path: e.ruta }, launch: { outcome: { handle: 'term_old' } } } }),
  );
  ponerSecuencia(e.fx, 'tail-term_live', [pantallaLive]);
  if (fallo) writeFileSync(join(e.fx, 'fallo-create'), '');
}

function lanzarIssue(e, args) {
  return spawnSync('bash', [lanzar, ...args], {
    encoding: 'utf8',
    env: entornoScript(e),
    timeout: TIMEOUT_MS,
  });
}

function vigilarIssues(e, { activos, maxCiclos, stallMin = '15', archivo = join(e.raiz, 'activos.txt') }) {
  writeFileSync(archivo, activos);
  return spawnSync('bash', [vigilar], {
    encoding: 'utf8',
    env: entornoScript(e, {
      ACTIVE_FILE: archivo,
      INTERVALO: '0',
      MAX_CICLOS: maxCiclos,
      STALL_MIN: stallMin,
    }),
    timeout: TIMEOUT_MS,
  });
}

function lineasDe(salida, rama) {
  return salida.split('\n').filter((l) => l.startsWith(`${rama}: `));
}

// Ejecuta solo la función formatear_estado tras hacer source del script (sin lanzar el bucle).
function formatear(json) {
  return spawnSync('bash', ['-c', 'source "$1"; formatear_estado', 'bash', vigilar], {
    input: json,
    encoding: 'utf8',
    env: { PATH: process.env.PATH, MAX_CICLOS: '1' },
    timeout: TIMEOUT_MS,
  });
}

const normaliza = (s) => s.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

// ---------------------------------------------------------------------------
// Contrato 1: lanzar-issue.sh
// ---------------------------------------------------------------------------

// ADR-0002, issue #696: camino feliz en orden exacto (label, worktree, espera al agente, comentario)
test('lanzar: camino feliz crea el worktree, espera al agente y comenta', () =>
  conEntorno((e) => {
    prepararLanzar(e);
    const r = lanzarIssue(e, ['12', 'feat', DESC, 'sonnet']);
    assert.equal(r.status, 0, r.stderr);
    assert.match(r.stdout, /OK/);
    assert.match(r.stdout, /term_live/);
    assert.deepEqual(leerLog(e), [
      'gh issue edit 12 --add-label listo',
      `orca worktree create --repo path:${e.repo} --name ${NOMBRE} --no-parent --base-branch origin/develop --branch ${RAMA} --issue 12 --agent claude --model sonnet --effort medium --setup run --prompt <prompt> --json`,
      `orca terminal list --worktree path:${e.ruta} --json`,
      'orca terminal read --terminal term_live --screen --json',
      'gh issue edit 12 --remove-label listo',
      `gh issue comment 12 --body En curso. Rama ${RAMA}, worktree ${e.ruta}.`,
    ]);
  }));

// ADR-0002, issue #696: el prompt enviado es la plantilla con __N__ sustituido por el número de issue
test('lanzar: el prompt enviado es prompt-agente.txt con el numero de issue', () =>
  conEntorno((e) => {
    prepararLanzar(e);
    const r = lanzarIssue(e, ['12', 'feat', DESC, 'sonnet']);
    assert.equal(r.status, 0, r.stderr);
    const plantilla = readFileSync(promptPlantilla, 'utf8');
    const enviado = readFileSync(join(e.fx, 'prompt-recibido.txt'), 'utf8').replace(/\n+$/, '');
    assert.ok(enviado.startsWith('/issue-work 12.'), enviado.slice(0, 80));
    assert.ok(!enviado.includes('__N__'));
    assert.equal(enviado, plantilla.replaceAll('__N__', '12').replace(/\n+$/, ''));
    // Frases que la plantilla debe conservar; se comparan sin tildes para no depender de la acentuación del fichero.
    const sinTildes = normaliza(enviado);
    for (const frase of ['ADR-0002', 'revisores APTO', 'lo mas conservador']) {
      assert.ok(sinTildes.includes(normaliza(frase)), `falta "${frase}" en el prompt`);
    }
  }));

// issue #735: la plantilla lleva las reglas de uso de recursos y sigue siendo una sola linea
test('lanzar: el prompt incluye las reglas de uso de recursos', () => {
  const plantilla = readFileSync(promptPlantilla, 'utf8').replace(/\n+$/, '');
  assert.ok(!plantilla.includes('\n'), 'el prompt debe ser una sola linea');
  for (const frase of [
    'solo los tests de los ficheros que tocas',
    'nunca dos suites o un build a la vez',
    'nice -n 10',
    'next build solo si un criterio de aceptacion lo exige',
    'docker compose -f docker-compose.dev.yml down',
    'no repitas una suite sin haber cambiado codigo',
  ]) {
    assert.ok(plantilla.includes(frase), `falta "${frase}" en el prompt`);
  }
});

// ADR-0002, issue #696: si el agente no muestra "issue-work <n>" en pantalla, falla sin cerrar la issue
test('lanzar: sin "issue-work <n>" en pantalla tras INTENTOS, falla sin comentar', () =>
  conEntorno((e) => {
    prepararLanzar(e, { pantallaLive: pantalla(['> bash']) });
    const r = lanzarIssue(e, ['12', 'feat', DESC, 'sonnet']);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /\[ERROR\]/);
    const L = leerLog(e);
    assert.ok(!L.some((l) => l.includes('--remove-label')), 'no debe quitar la label listo');
    assert.ok(!L.some((l) => l.startsWith('gh issue comment')), 'no debe comentar');
  }));

// ADR-0002, issue #696: si falla la creación del worktree no se comenta nada
test('lanzar: fallo de orca worktree create falla sin comentar', () =>
  conEntorno((e) => {
    prepararLanzar(e, { fallo: true });
    const r = lanzarIssue(e, ['12', 'feat', DESC, 'sonnet']);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /\[ERROR\]/);
    assert.ok(!leerLog(e).some((l) => l.startsWith('gh issue comment')), 'no debe comentar');
  }));

// Validación de entrada: cada caso debe fallar antes de llamar a gh u orca
const invalidos = [
  { nombre: 'tres argumentos', args: ['12', 'feat', DESC] },
  { nombre: 'cinco argumentos', args: ['12', 'feat', DESC, 'sonnet', 'extra'] },
  { nombre: 'numero no numerico', args: ['doce', 'feat', DESC, 'sonnet'] },
  { nombre: 'numero con letras', args: ['12a', 'feat', DESC, 'sonnet'] },
  { nombre: 'tipo fuera de la lista', args: ['12', 'feature', DESC, 'sonnet'] },
  { nombre: 'descripcion con mayusculas', args: ['12', 'feat', 'Reservas-Filtro', 'sonnet'] },
  { nombre: 'descripcion con guion bajo', args: ['12', 'feat', 'reservas_filtro', 'sonnet'] },
  { nombre: 'descripcion con guion final', args: ['12', 'feat', 'reservas-', 'sonnet'] },
  { nombre: 'modelo fuera de sonnet|opus', args: ['12', 'feat', DESC, 'haiku'] },
  { nombre: 'checkout en rama distinta de develop', args: ['12', 'feat', DESC, 'sonnet'], rama: 'feat/otra' },
];

for (const caso of invalidos) {
  // ADR-0002, issue #696: la validación ocurre antes de llamar a gh u orca
  test(`lanzar: rechaza ${caso.nombre} sin llamar a gh ni orca`, () =>
    conEntorno((e) => {
      if (caso.rama) git(e, '-C', e.repo, 'checkout', '-q', '-b', caso.rama);
      const r = lanzarIssue(e, caso.args);
      assert.notEqual(r.status, 0);
      assert.match(r.stderr, /\[ERROR\]/);
      assert.deepEqual(leerLog(e), []);
    }));
}

// ---------------------------------------------------------------------------
// Contrato 2: vigilar-issues.sh
// ---------------------------------------------------------------------------

// ADR-0002, issue #696: un fichero de activos inexistente es un error explícito
test('vigilar: ACTIVE_FILE inexistente falla con [ERROR]', () =>
  conEntorno((e) => {
    const r = spawnSync('bash', [vigilar], {
      encoding: 'utf8',
      env: entornoScript(e, { ACTIVE_FILE: join(e.raiz, 'no-existe.txt'), INTERVALO: '0', MAX_CICLOS: '1' }),
      timeout: TIMEOUT_MS,
    });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr + r.stdout, /\[ERROR\]/);
  }));

// ADR-0002, issue #696: las líneas vacías y los comentarios del fichero de activos se ignoran
test('vigilar: ignora lineas vacias y comentarios de ACTIVE_FILE', () =>
  conEntorno((e) => {
    ponerSecuencia(e.fx, `pr-${sanear(RAMA)}`, ['[]']);
    const r = vigilarIssues(e, { activos: `# cabecera de prueba\n\n${RAMA} term_a\n   \n`, maxCiclos: '1' });
    assert.equal(r.status, 0, r.stderr);
    const L = leerLog(e);
    assert.equal(L.filter((l) => l.includes('pr list')).length, 1);
    assert.ok(L.every((l) => !l.includes('cabecera')), 'no debe tratar el comentario como rama');
    assert.ok(L.filter((l) => l.includes('pr list')).every((l) => l.includes(`--head ${RAMA}`)));
  }));

// ADR-0002, issue #696: el estado del PR se emite solo cuando cambia (ausencia y luego PR abierto)
test('vigilar: emite el estado del PR solo cuando cambia', () =>
  conEntorno((e) => {
    ponerSecuencia(e.fx, `pr-${sanear(RAMA)}`, [
      '[]',
      '[]',
      prJson(5, 'OPEN', [{ conclusion: null, state: 'PENDING' }]),
    ]);
    const r = vigilarIssues(e, { activos: `${RAMA} term_a\n`, maxCiclos: '3' });
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(lineasDe(r.stdout, RAMA), [
      `${RAMA}: sin PR`,
      `${RAMA}: PR #5 OPEN pend=1 fail=0`,
    ]);
    const llamadas = leerLog(e).filter((l) => l.startsWith('gh pr list'));
    assert.equal(llamadas.length, 3);
    assert.ok(llamadas.every((l) => l.includes('--state all') && l.includes('--json number,state,statusCheckRollup')));
  }));

// ADR-0002, issue #696: un PR MERGED o CLOSED se emite una vez y la rama deja de consultarse
for (const estado of ['MERGED', 'CLOSED']) {
  test(`vigilar: PR ${estado} se emite una vez y deja de consultar gh y orca`, () =>
    conEntorno((e) => {
      ponerSecuencia(e.fx, `pr-${sanear(RAMA)}`, [prJson(5, estado)]);
      ponerSecuencia(e.fx, 'tail-term_a', [pantalla(['> trabajo'])]);
      const r = vigilarIssues(e, { activos: `${RAMA} term_a\n`, maxCiclos: '3' });
      assert.equal(r.status, 0, r.stderr);
      assert.deepEqual(lineasDe(r.stdout, RAMA), [`${RAMA}: PR #5 ${estado} pend=0 fail=0`]);
      const L = leerLog(e);
      assert.equal(L.filter((l) => l.startsWith('gh pr list')).length, 1);
      assert.ok(L.filter((l) => l.includes('terminal read --terminal term_a')).length <= 1);
    }));
}

// ADR-0002, issue #696: una pregunta del agente ("Ask ·") se emite una vez mientras no cambie
test('vigilar: pregunta del agente se emite una vez mientras no cambie', () =>
  conEntorno((e) => {
    const ask = (p) => pantalla(['linea normal', `Ask · ${p}`]);
    ponerSecuencia(e.fx, 'tail-term_a', [ask('Seguir con la migracion?'), ask('Seguir con la migracion?'), ask('Borrar la cache?')]);
    const r = vigilarIssues(e, { activos: `${RAMA} term_a\n`, maxCiclos: '3' });
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(lineasDe(r.stdout, RAMA).filter((l) => l.includes('AGENTE')), [
      `${RAMA}: AGENTE ESPERA RESPUESTA -> Ask · Seguir con la migracion?`,
      `${RAMA}: AGENTE ESPERA RESPUESTA -> Ask · Borrar la cache?`,
    ]);
  }));

// ADR-0002, issue #696: pantalla idéntica durante al menos STALL_MIN minutos avisa una sola vez
test('vigilar: pantalla sin avance avisa una sola vez (STALL_MIN=0)', () =>
  conEntorno((e) => {
    ponerSecuencia(e.fx, 'tail-term_a', [pantalla(['Trabajando en la migracion'])]);
    const r = vigilarIssues(e, { activos: `${RAMA} term_a\n`, maxCiclos: '3', stallMin: '0' });
    assert.equal(r.status, 0, r.stderr);
    const avisos = lineasDe(r.stdout, RAMA).filter((l) => l.includes('SIN AVANCE'));
    assert.equal(avisos.length, 1);
    assert.match(avisos[0], /^feat\/12-reservas-filtro: SIN AVANCE hace \d+ min/);
  }));

// ADR-0002, issue #696: con STALL_MIN por defecto (15) una pantalla repetida no dispara el aviso
test('vigilar: no avisa de falta de avance antes de STALL_MIN', () =>
  conEntorno((e) => {
    ponerSecuencia(e.fx, 'tail-term_a', [pantalla(['Trabajando en la migracion'])]);
    const r = vigilarIssues(e, { activos: `${RAMA} term_a\n`, maxCiclos: '3' });
    assert.equal(r.status, 0, r.stderr);
    assert.ok(!lineasDe(r.stdout, RAMA).some((l) => l.includes('SIN AVANCE')));
  }));

// ADR-0002, issue #696: formato del estado del PR a partir del JSON de gh
test('formatear_estado: lista vacia de PR da "sin PR"', () => {
  const r = formatear('[]');
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), 'sin PR');
});

// ADR-0002, issue #696: cuenta pendientes (vacío/PENDING/EXPECTED) y fallos (FAILURE/ERROR/CANCELLED/TIMED_OUT)
test('formatear_estado: cuenta pendientes y fallos usando conclusion o state', () => {
  const checks = [
    { conclusion: 'SUCCESS' },
    { conclusion: null, state: 'PENDING' },
    { state: 'FAILURE' },
    { conclusion: null, state: 'EXPECTED' },
    { conclusion: 'TIMED_OUT' },
    { conclusion: 'CANCELLED' },
    { conclusion: 'ERROR' },
  ];
  const r = formatear(prJson(7, 'OPEN', checks));
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), 'PR #7 OPEN pend=2 fail=4');
});

// ADR-0002, issue #696: todos los checks en verde no cuentan como pendientes ni fallos
test('formatear_estado: checks en verde dan pend=0 fail=0', () => {
  const r = formatear(prJson(8, 'OPEN', [{ conclusion: 'SUCCESS' }, { state: 'SUCCESS' }]));
  assert.equal(r.status, 0, r.stderr);
  assert.equal(r.stdout.trim(), 'PR #8 OPEN pend=0 fail=0');
});
