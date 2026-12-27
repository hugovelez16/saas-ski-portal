# Datos de prueba para la empresa Demo

Script idempotente (`backend/scripts/seed_demo_data.py`) para poblar la empresa normal `Demo` (creada por `backend/seed.py`, R-ACC-69) con monitores, tarifas y turnos realistas sin entrar en empresas reales.

No se ejecuta automaticamente al arrancar el contenedor ni forma parte de `./bin/seed`: se lanza a mano cuando se necesita.

## Que crea en la empresa Demo

- Tipos de turno en `worklog_definitions` (mantiene los existentes y anade los que falten):
  - `particular` (`hours`), `colectiva` (`hours`), `jornada` (`days`, con extra `dieta`) y `guardia` (`fixed`).
- 12 monitores (usuarios `user` activos y verificados, membresia `worker` activa):
  - Correos bajo dominio `@example.com` (admitido por `validate_allowed_email_domain`, R-ACC-69), sin envio de correo de bienvenida.
  - Contrasenas generadas al ejecutar mediante `secrets.token_urlsafe(32)`.
  - Bruto/neto (`is_gross`) alternado entre monitores y `rates_config` completo para los cuatro tipos de turno.
- Turnos repartidos en dos meses naturales (el mes anterior y el actual respecto a la fecha de ejecucion):
  - Turnos en las tres unidades (`hours`, `days` y `fixed`).
  - Turnos solapados para el mismo monitor (R-TUR-23).
  - Al menos un turno por mes que cruza medianoche (`22:00` a `02:00`, con ajuste automatico de `end_date` al dia siguiente).
  - Importes, duracion y `calculation_snapshot` calculados siempre con `CreateWorkLogUseCase`.

## Protecciones

- **Solo empresa Demo**: consulta unicamente la empresa con `name = "Demo"` y no modifica ninguna otra empresa. Si `Demo` no existe, falla con codigo de salida `1`.
- **Bloqueo en produccion**: si `ENVIRONMENT` es `production` o `prod` (sin distinguir mayusculas), el script se niega a ejecutarse y termina con codigo distinto de `0`.
- **Idempotencia**: volver a ejecutarlo no duplica usuarios, membresias ni turnos ya existentes.
- **Modo simulacion (`--dry-run`)**: cuenta los tipos de turno, usuarios, membresias y turnos que crearia sin escribir en la base de datos.

## Ejecucion en local (desarrollo)

Requisitos: el stack de desarrollo levantado y con migraciones y sembrado inicial aplicados (`./bin/dev`, `./bin/migrate`, `./bin/seed`).

1. Comprobar en modo simulacion:

   ```bash
   docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data --dry-run
   ```

2. Aplicar los datos de prueba en `Demo`:

   ```bash
   docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data
   ```

## Ejecucion en preproduccion

En el entorno de preproduccion (stack con `docker-compose.prod.yml` donde `ENVIRONMENT` no sea `production` ni `prod`, y con `seed.py` ya ejecutado previamente):

1. Simular primero para comprobar el resumen sin escribir:

   ```bash
   docker compose -f docker-compose.prod.yml exec backend python3 -m scripts.seed_demo_data --dry-run
   ```

2. Ejecutar el sembrado sobre la empresa `Demo`:

   ```bash
   docker compose -f docker-compose.prod.yml exec backend python3 -m scripts.seed_demo_data
   ```

En produccion real (`ENVIRONMENT=production` o `prod`) el comando aborta antes de modificar datos.

## Empresa gestionada de prueba

Script idempotente (`backend/scripts/seed_managed_company.py`) para probar "Mi escuela" con una empresa gestionada. No depende de la empresa `Demo` y, como el anterior, solo se lanza a mano.

### Que crea

- La empresa `Escuela Gestionada de Prueba` con `is_managed = true` (R-EMP-03: al ser una operacion de sistema, se fija al crearla y no por la API), impuesto `IRPF` del 15 %, los tipos de turno `particular`, `colectiva`, `jornada` y `guardia` y los modulos que se dan de alta por defecto.
- Un gestor (`manager`) y tres monitores (`worker`) activos y verificados:
  - `gestor.gestionada@example.com`
  - `monitor.uno.gestionada@example.com`
  - `monitor.dos.gestionada@example.com`
  - `monitor.tres.gestionada@example.com`
- Turnos de los tres monitores en el mes de la fecha de ejecucion (dias 1 a 28), en las tres unidades, calculados con `CreateWorkLogUseCase`.

### Contrasenas

Se generan al ejecutar y se imprimen **una sola vez** por la salida estandar. Guardalas en un gestor de contrasenas y no las copies al repositorio, a tickets ni a logs. Las ejecuciones posteriores no las muestran ni las cambian. Los correos `@example.com` no reciben correo, asi que no sirve el restablecimiento por correo: si se pierden, hay que recrear la base.

### Protecciones

- Se niega a ejecutarse si `ENVIRONMENT` o `DEPLOY_ENV` es `production` o `prod` (sin distinguir mayusculas). Si el contenedor de backend no recibe ninguna de las dos, no hay bloqueo: comprueba en que entorno estas antes de lanzarlo.
- Si la empresa `Escuela Gestionada de Prueba` ya existe y no es gestionada, o hay varias con ese nombre, falla sin escribir nada.
- Si ya existe un usuario con uno de los cuatro correos que no sea miembro de esa empresa (por ejemplo, un alta publica previa), falla sin escribir nada.
- Un monitor desactivado o sin tarifas no recibe turnos (aviso `[WARNING]`).
- No modifica otras empresas ni los usuarios, membresias o turnos que ya existan.
- Volver a ejecutarlo no duplica datos. En un mes distinto anade los turnos de ese mes.
- `--dry-run` cuenta lo que crearia sin escribir.

### Ejecucion en local

Con el stack levantado y las migraciones y el sembrado inicial aplicados (`./bin/dev`, `./bin/migrate`, `./bin/seed`):

```bash
docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_managed_company --dry-run
docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_managed_company
```

### Ejecucion en preproduccion

Desde el host del entorno, contra el contenedor de backend en marcha, cuando la imagen desplegada ya incluya el script:

```bash
docker compose -f docker-compose.prod.yml exec backend python3 -m scripts.seed_managed_company --dry-run
docker compose -f docker-compose.prod.yml exec backend python3 -m scripts.seed_managed_company
```

### Tras recrear la base

Aplica las migraciones y el sembrado inicial y vuelve a ejecutar el script. Las contrasenas seran nuevas.
