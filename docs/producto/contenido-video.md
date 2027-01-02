# Plan de contenidos en video: Clases Vesotel

Analisis de capacidades reales del trabajador y plan editorial para TikTok, Reels (Instagram), YouTube y bloque final para escuelas en **Clases Vesotel** (`clases.vesotel.com`).

- **Publico prioritario**: trabajadores (monitores de esqui), porque pueden registrarse gratis y empezar a usar la aplicacion sin friccion.
- **Segunda fase**: bloque especifico para escuelas (responsables con rol gestor).
- **Decisiones editoriales**: idioma espanol, tono cercano para monitores (tuteo practico y transparente con los limites reales), esquema breve por pieza (titulo, gancho, guion breve sin texto literal recitado, pantalla a mostrar y llamada a la accion) y mencion explicita a la marca **Clases Vesotel**.

---

## 1. Analisis de capacidades y limites del trabajador

### 1.1 Alta gratuita y contraste de reglas

El registro publico gratuito en `clases.vesotel.com` esta operativo (`R-ACC-75` a `R-ACC-77`, `R-ACC-80`, `R-ACC-83` a `R-ACC-86`, `R-ACC-94` a `R-ACC-96`):

- **Alta con correo y contrasena**: en la pantalla publica de registro (`R-ACC-80`), el monitor introduce nombre, apellidos, correo y contrasena. El sistema envia un correo de verificacion de un solo uso valido durante 24 horas (`R-ACC-85`). Al verificarlo, ya puede iniciar sesion (`R-ACC-83`).
- **Alta con Google**: mediante el boton "Continuar con Google" (`R-ACC-80`, `R-ACC-95`), si el correo de Google esta verificado, se crea la cuenta ya verificada sin paso adicional de correo.
- **Que se crea automaticamente (`R-ACC-75` a `R-ACC-77`)**: en una sola transaccion se crea el usuario, una empresa autonoma (`is_managed = false`) llamada `"Empresa de <Nombre> <Apellido>"` (con `tax_config` vacio y tres tipos de turno activos sin pluses: `por_horas`, `por_dias` y `fijo`) y una membresia activa con rol `worker` (sin `manager`).
- **Hallazgo contrastado (no corregido en esta issue)**: en `docs/dominio/acceso.md`, la regla `R-ACC-06` conserva en su columna de codigo la nota `"objetivo (no hay cuenta gratuita)"`, aunque el alta publica gratuita (`R-ACC-75` a `R-ACC-80`) ya esta cerrada e implementada en codigo y en `clases.vesotel.com`. Se anota como hallazgo para abrir una issue aparte de actualizacion documental. Asimismo, `docs/producto/mapa-de-pantallas.md` documenta las pantallas autenticadas y no lista la pantalla publica de registro.

### 1.2 Que es gratuito y que depende de modulos de pago

- **Gratuito para el trabajador en su empresa autonoma** (`R-ACC-06`, `docs/planes-y-precios.md`): acceso completo a `/dashboard`, `/list` (incluyendo exportacion con "Export CSV"), `/calendar`, `/reports` (informe propio), `/my-rates` (tarifas, ajuste bruto o neto e impuestos propios), `/profile` (verificacion en dos pasos 2FA y enlace iCal privado), cambio entre empresas con "Cambiar de empresa" (`R-ACC-38`, `R-ACC-43`), ayuda contextual, tutorial guiado (con pasos de instalacion en iPhone desde Safari) y chat del asistente en `/help`.
- **Modulos de pago contratados por empresa** (`R-ACC-24`, `docs/planes-y-precios.md`, `docs/producto/dossier-producto.md`):
  - **Parte diario compartido** (`worker_daily_report`, pantalla `/daily-report`): 5 EUR al mes en Pista Verde; incluido en Pista Azul y Pista Roja.
  - **Informes de empresa y de empleado** (`reports`, pantalla `/manager/reports`, solo gestor): 15 EUR al mes en Pista Verde; incluido en Pista Azul y Pista Roja.
  - **Notificaciones push** (`push_notifications`): avisos automaticos de asignacion, cambio o cancelacion de turno, recordatorios 60 minutos antes del inicio y difusiones del responsable.
- El cobro a particulares (B2C) esta aplazado (`R-ACC-06`, `O16`) y las suscripciones a modulos son siempre por empresa (`R-ACC-24`).

### 1.3 Pantallas y funciones reales del trabajador

Fuentes: seccion "Trabajador" de `docs/producto/mapa-de-pantallas.md` y reglas de `docs/dominio/`.

- **`/dashboard` (Menu "Inicio", pantalla "Mi panel")**: resumen mensual de actividad y de lo ganado en la empresa activa (`R-TUR-29`). Muestra ingresos, dias de actividad, actividad por tipo de turno, comparativa entre "Vista General" y "Analitica" y los ultimos turnos en "Actividad Reciente". Al pulsar un turno se abre su detalle con el desglose de pago. Permite cambiar de mes con las flechas. En movil y empresa gestionada no muestra importes.
- **`/list` (Menu "Turnos", pantalla "Mis partes de trabajo")**: lista de todos los turnos propios en la empresa activa (`R-TUR-28`) con fecha, tipo, descripcion, duracion e importe. Permite filtrar por tipo y rango de fechas, agrupar por mes o por tipo, ordenar por cabeceras (incluido importe), abrir el detalle de pago al pulsar un turno y exportar siempre con "Export CSV" eligiendo columnas. Crear, editar o eliminar turnos solo es posible en empresa autonoma (`R-ACC-71`, `R-TUR-04`).
- **`/calendar` (Menu "Calendario", pantalla "Mi calendario")**: muestra los turnos propios sobre un calendario, con colores propios para vacaciones, baja medica y asuntos propios. Pulsar un turno abre su detalle. En empresa autonoma permite crear un turno con "Add Work Log", pulsando un dia o desde el boton `+` de la barra inferior movil (`R-ACC-71`). En movil usa cuadricula compacta mensual, panel inferior con tarjetas del dia y hoja de detalle.
- **`/daily-report` (Menu "Parte Diario", en movil dentro de "Más")**: solo aparece si la empresa tiene activo el modulo `worker_daily_report` (`R-ACC-24`, `R-TUR-31`). Muestra por dia los turnos de la empresa y quien trabaja cuando, en solo lectura. Para el trabajador muestra descripcion, horas y tipo de los turnos ajenos, sin importes y sin abrir el detalle (`R-ACC-62`, `R-ACC-78`, `R-TUR-32`).
- **`/reports` (Menu "Informes Personales", pantalla "Mis informes", en movil dentro de "Más")**: gratis para todos, sin modulo. Genera un informe de los turnos propios con sus importes por mes, temporada o rango personalizado, descargable en PDF o CSV, mas "Copiar Resumen".
- **`/profile` (Enlace al nombre en escritorio, "Perfil" dentro de "Más" en movil)**: dividido en dos bloques:
  - **Mi cuenta** (afecta a todas las empresas): datos personales ("User Information"), cambio de contrasena ("Change Password", que revoca el resto de sesiones activas segun `R-ACC-82`), verificacion en dos pasos ("Two-Factor Authentication", `R-ACC-07`) y "Notificaciones" (permiso del navegador y dispositivos suscritos).
  - **En `<nombre de la empresa activa>`** (solo para la empresa activa): "Preferencias de avisos" (tipos de aviso y horas de silencio, con boton "Quitar horas de silencio" cuando hay horas guardadas), "Calendario de turnos" (enlace iCal privado por membresia con los turnos de 3 meses atras a 12 meses adelante, sin importes ni `extra_data`, `R-ACC-97` a `R-ACC-99`).
- **`/my-rates` ("Tarifas de la Empresa")**: importe por tipo de turno, ajuste bruto o neto e impuestos propios. Editable en autonoma y solo lectura en gestionada (`R-ACC-70`, `R-ACC-71`).
- **`/help` y utilidades del menu**: chat del asistente de ayuda basado en la documentacion real (la conversacion no se guarda al recargar), boton de ayuda contextual (flotante en escritorio y en la cabecera en movil), tutorial guiado (incluye guia de instalacion como PWA en iPhone desde Safari), "Cambiar de empresa" para alternar entre varias escuelas (`R-ACC-38`, `R-ACC-43`), "Soporte" e "Informacion legal".

### 1.4 Como se calcula lo ganado

Fuentes: `docs/dominio/turno.md` y `docs/dominio/tarifa.md`.

- **Tres unidades por tipo de turno (`R-TAR-02`, `R-TAR-11`)**: por horas (`duracion x base_rate`), por dias (`dias x base_rate`, exigiendo fecha de inicio y fin segun `R-TUR-12`) o fijo (`base_rate`).
- **Pluses (`extras`, `R-TAR-17`, `R-TAR-18`)**: cada opcion activada en el turno suma el importe del miembro, fijo o multiplicado por la duracion segun el modo del plus en el tipo de turno (`per_unit`).
- **Bruto o neto por miembro (`is_gross`, `R-TAR-05`)**: cada miembro tiene un unico ajuste para todos sus tipos. Con tarifa bruta: `neto = bruto x (1 - S)`, donde `S` es la suma de tasas efectivas (`R-TAR-12`). Con tarifa neta: `bruto = neto / (1 - S)` si `S < 1` (`R-TAR-13`). Si no hay impuestos (`tax_config` vacio en el alta publica, `R-ACC-76`), bruto y neto salen iguales (`R-TAR-10`). La suma maxima de impuestos efectiva es del 100 % (`R-TAR-16`).
- **Calculo en servidor e instantanea historica**: los importes se calculan siempre en servidor con decimales exactos y redondeo a 2 decimales (`R-TUR-17`, `R-TAR-14`), nunca con importe manual (`R-TUR-18`, `R-TAR-21`). Cada turno guarda `gross_amount`, `net_amount` y `calculation_snapshot` (`R-TUR-16`, `R-TAR-15`): editar solo la descripcion conserva el importe; cambiar tipo, fechas u horas recalcula usando el snapshot del turno; pasar a la tarifa vigente requiere la accion explicita de recalcular con aviso previo (`R-TUR-19` a `R-TUR-21`).
- **Totales de periodo, solapes y medianoche**: los agregados del panel los calcula el servidor agrupando por trabajador y conjunto efectivo de impuestos (`R-TUR-25`, `R-TAR-30`). Los turnos solapados estan permitidos con aviso (`R-TUR-23`) y los que cruzan medianoche ajustan la fecha de fin al dia siguiente.

### 1.5 Diferencias entre empresa autonoma y empresa gestionada

Fuentes: `docs/producto/mapa-de-pantallas.md`, `R-ACC-70`, `R-ACC-71`, `R-ACC-74`, `R-TUR-04`, `R-TAR-08`.

| Capacidad del trabajador | Empresa autonoma (`is_managed = false`) | Empresa gestionada (`is_managed = true`) |
|---|---|---|
| Crear, editar y borrar turnos propios (`/list`, `/calendar`) | Si | No (los gestiona el equipo gestor) |
| Ver turnos propios y detalle con desglose de pago | Si (`/dashboard`, `/list`, `/calendar`) | Si en `/list` y `/calendar` (en movil `/dashboard` oculta importes) |
| Exportar turnos propios a CSV (`/list`) | Si ("Export CSV") | Si ("Export CSV") |
| Editar tarifa, bruto o neto e impuestos propios (`/my-rates`) | Si (incluidos impuestos con nombre propio) | No (insignia "Modo Gestionado", solo lectura) |
| Enlace iCal privado y preferencias de avisos (`/profile`) | Si | Si |
| Parte diario (`/daily-report`) | Si la empresa tiene el modulo activo | Si la empresa tiene el modulo activo |
| Informe propio (`/reports`) | Si (gratis) | Si (gratis) |

### 1.6 Que NO puede hacer un trabajador

Lista explicita de limites reales con su fuente:

- **No crea, edita ni borra turnos en empresa gestionada** (`R-ACC-70`, `R-TUR-04`, `/list`, `/calendar`, `/dashboard`).
- **No edita tarifas, bruto o neto ni impuestos en empresa gestionada** (`R-ACC-70`, `R-ACC-74`, `R-TAR-08`, `/my-rates`).
- **No ve importes en el panel movil en empresa gestionada**: en movil `/dashboard` los oculta y debe consultarlos en `/list` (`docs/producto/mapa-de-pantallas.md`).
- **No ve ni modifica turnos ajenos** (`R-TUR-05`, `R-TUR-28`), salvo en `/daily-report` cuando la empresa tiene el modulo activo, donde solo ve descripcion, horas y tipo en solo lectura, sin importes ni detalle (`R-ACC-62`, `R-ACC-78`, `R-TUR-32`).
- **No ve tarifas de otros miembros ni empresas de otro usuario** (`R-ACC-58`, `R-ACC-59`).
- **No accede a funciones ni pantallas de gestor** (`/manager/dashboard`, `/manager/calendar`, `/manager/shifts`, `/manager/users`, `/manager/billing`, `/manager/reports`, `/manager/notifications`, `/manager/settings`; `R-ACC-23`, `R-TAR-25`): no invita trabajadores, no gestiona plantilla ni crea o modifica tipos de turno de la empresa, salvo el unico miembro activo de una empresa autonoma, que los edita desde `/my-rates` (`R-ACC-72`, `R-ACC-76`, `R-ACC-77`).
- **No puede introducir un importe manual en un turno** (`R-TUR-17`, `R-TUR-18`, `R-TAR-21`), ni crear turnos de un tipo sin tarifa configurada (`R-TUR-14`).
- **No accede a `/daily-report` sin modulo activo en la empresa, ni a los informes de empresa o de empleado de `/manager/reports`** (`R-ACC-24`, `R-ACC-06`).
- **No tiene arrastrar y soltar en el calendario, unidad de turno "libre", flujo de aceptacion o aprobacion de turnos, cierre de periodo ni cantidad editable por plus** (`R-TUR-22`, `R-TUR-33`, `R-TUR-34`, `R-TAR-20`, `docs/producto/dossier-producto.md`).
- **No funciona sin conexion**: el service worker solo gestiona notificaciones Web Push, sin cache offline; en iPhone los avisos push requieren instalar la PWA desde Safari (`docs/producto/dossier-producto.md`).
- **No opera si su empresa esta suspendida o su membresia esta desactivada** (`R-ACC-18`, `R-ACC-19`, `R-TUR-09`).
- **No gestiona reservas de alumnos, cobros a clientes ni facturacion fiscal externa** (`docs/producto/resumen-producto.md`, `docs/producto/dossier-producto.md`).

---

## 2. Plan de contenidos para trabajadores (prioridad)

Todas las piezas usan tono cercano para monitores, nombran **Clases Vesotel** y presentan el guion en esquema breve (sin texto literal).

### 2.1 Videos verticales cortos (TikTok y Reels)

#### Pieza 1: Registrar un turno en segundos desde el movil

- **Titulo**: Apunta tus clases de esqui en 15 segundos desde el movil
- **Gancho**: Sigues apuntando tus horas de pista en notas del movil o en un Excel que luego no cuadra?
- **Guion breve**:
  1. Mostrar el alta gratuita en `clases.vesotel.com` (correo o Google) y la creacion automatica de tu empresa autonoma.
  2. Ensenar como fijar tu precio por hora o por dia una sola vez en "Tarifas de la Empresa" (`/my-rates`).
  3. Tocar el boton `+` de la barra inferior movil, elegir tipo, fecha y horas, y guardar.
  4. Mostrar que el importe bruto y neto aparece calculado al instante en el servidor.
- **Pantalla a mostrar**: `/my-rates`, `/calendar` y `/list` (en vista movil).
- **Llamada a la accion**: Empieza gratis en `clases.vesotel.com` y registra tu primer turno hoy mismo.

#### Pieza 2: Cuanto llevo ganado este mes

- **Titulo**: Mira cuanto llevas ganado este mes en bruto y neto sin hacer cuentas
- **Gancho**: Sabes cuanto llevas facturado esta temporada despues de quitar retenciones, sin abrir una calculadora?
- **Guion breve**:
  1. Abrir el resumen mensual del monitor con total ganado, dias de actividad y desglose por tipo de turno.
  2. Cambiar entre "Vista General" y "Analitica" y saltar de mes con las flechas.
  3. Abrir un turno en "Actividad Reciente" para mostrar el desglose exacto de tarifa, pluses e impuestos.
  4. Recordar que si te suben la tarifa mas adelante, tus turnos antiguos conservan su calculo historico.
- **Pantalla a mostrar**: `/dashboard` y `/list`.
- **Llamada a la accion**: Crea tu cuenta gratuita en **Clases Vesotel** (`clases.vesotel.com`) y ten tus cuentas claras cada dia.

#### Pieza 3: Calendario de temporada con vacaciones, bajas y sincronizacion iCal

- **Titulo**: Toda tu temporada en un calendario (y en el calendario de tu movil)
- **Gancho**: Quieres ver tus clases, vacaciones y bajas de un vistazo sin duplicar eventos a mano?
- **Guion breve**:
  1. Mostrar la vista mensual con los turnos y los colores diferenciados para vacaciones, baja medica y asuntos propios.
  2. Pulsar un dia o un turno para abrir la hoja de detalle en movil.
  3. Pasar al bloque de "Calendario de turnos" en tu perfil para copiar el enlace iCal privado (sin importes, con tus turnos de 3 meses atras a 12 adelante) y suscribirte desde el calendario del movil.
- **Pantalla a mostrar**: `/calendar` y `/profile`.
- **Llamada a la accion**: Prueba gratis **Clases Vesotel** en `clases.vesotel.com` y lleva tu cuadrante en el bolsillo.

#### Pieza 4: Exportar tus turnos a CSV gratis

- **Titulo**: Descarga todos tus turnos en CSV en dos toques
- **Gancho**: Te pide la gestoria o tu escuela el resumen del mes y pierdes la tarde copiando datos?
- **Guion breve**:
  1. Entrar en "Mis partes de trabajo" y filtrar por rango de fechas o tipo de turno (y ordenar por fecha o importe).
  2. Pulsar "Export CSV", marcar solo las columnas que necesitas y descargar el archivo.
  3. Destacar que "Export CSV" esta disponible siempre, tanto en cuenta autonoma gratuita como en escuela gestionada.
- **Pantalla a mostrar**: `/list`.
- **Llamada a la accion**: Registrate gratis en `clases.vesotel.com` y olvidate de pasar horas a mano.

#### Pieza 5: Descargar tu informe en PDF o CSV

- **Titulo**: Tu informe mensual o de temporada en PDF listo para enviar
- **Gancho**: Necesitas un PDF limpio con tus horas e importes de toda la temporada?
- **Guion breve**:
  1. Entrar en "Mis informes" desde el menu y elegir periodo: "Mes", "Temporada" o rango personalizado.
  2. Mostrar los botones "Descargar PDF", "Descargar CSV" y "Copiar Resumen".
  3. Aclaracion transparente en pantalla: "Mis informes" es gratis para todos, tanto por tu cuenta como en una escuela; tambien puedes usar "Export CSV" en tus partes de trabajo.
- **Pantalla a mostrar**: `/reports` y `/list`.
- **Llamada a la accion**: Entra en `clases.vesotel.com` y conoce como **Clases Vesotel** ordena tu temporada.

#### Pieza 6: Varias escuelas en una cuenta y avisos en el movil

- **Titulo**: Trabajas en mas de una escuela? Cambia de empresa en un toque
- **Gancho**: Si das clase en dos sitios distintos, no necesitas dos cuentas ni dos aplicaciones.
- **Guion breve**:
  1. Abrir "Cambiar de empresa" en el menu para pasar de una escuela a otra sin cerrar sesion, manteniendo tarifas y datos separados.
  2. Mostrar la guia rapida de instalacion en iPhone desde Safari en el tutorial para recibir avisos push.
  3. Ensenar las "Preferencias de avisos" y las horas de silencio (con opcion de "Quitar horas de silencio") para descansar sin notificaciones por la noche.
- **Pantalla a mostrar**: `/dashboard` y `/profile`.
- **Llamada a la accion**: Crea tu cuenta en **Clases Vesotel** (`clases.vesotel.com`) y centraliza tu temporada.

#### Pieza 7: Empresa autonoma frente a escuela gestionada

- **Titulo**: Trabajas por tu cuenta o en una escuela? Asi cambia lo que ves en Clases Vesotel
- **Gancho**: Por que a veces puedes editar tus turnos y tarifas y en otra empresa solo consultarlos?
- **Guion breve**:
  1. Explicar en 2 bloques rapidos: en tu empresa autonoma gratuita creas, editas y borras turnos y fijas tus tarifas e impuestos.
  2. En una escuela gestionada ves tus turnos e importes en "Mis partes de trabajo" y exportas a CSV, pero los turnos y tarifas los gestiona la escuela (veras "Modo Gestionado" en `/my-rates`).
  3. Si la escuela tiene cuadrante compartido, puedes consultar quien trabaja cada dia sin ver importes ajenos.
- **Pantalla a mostrar**: `/calendar`, `/list`, `/my-rates`, `/profile` y `/daily-report`.
- **Llamada a la accion**: Empieza gratis con tu cuenta autonoma en `clases.vesotel.com`.

### 2.2 Episodio tipo show para YouTube (recorrido completo del trabajador)

- **Titulo**: Como controlar tus clases de esqui, tarifas e ingresos toda la temporada con Clases Vesotel (guia completa para monitores)
- **Gancho**: Si terminas cada mes sin saber exactamente cuantas horas diste, cuanto te retienen o que te falta por cobrar, en este recorrido te enseno paso a paso que hace **Clases Vesotel** gratis para ti y tambien lo que no hace.
- **Guion breve (por bloques)**:
  1. **El problema en pista**: turnos repartidos en chats, notas sueltas y hojas de calculo que se rompen al cambiar una tarifa.
  2. **Alta gratuita sin friccion**: registro en `clases.vesotel.com` con correo o Google; que crea automaticamente (empresa autonoma propia con tipos por horas, por dias y fijo).
  3. **Configuracion inicial en minutos**: revisar "Mi cuenta" en `/profile` (2FA opcional) y fijar precios por tipo de turno, bruto o neto e impuestos propios en "Tarifas de la Empresa" (`/my-rates`).
  4. **Dia a dia en movil y ordenador**: crear turnos en calendario o lista, vacaciones y bajas por colores, avisos de solape sin bloqueo, cruces de medianoche y enlace iCal privado para el calendario del telefono.
  5. **Lo ganado y la exportacion**: lectura del panel mensual, desglose por turno, por que los turnos antiguos mantienen su snapshot historico si cambias tarifas y descarga en CSV con "Export CSV".
  6. **Escuelas y trabajo en equipo**: cambiar entre empresa autonoma y escuela gestionada, consulta del cuadrante diario sin importes (si la escuela tiene el modulo), tu informe propio en PDF (gratis), avisos push con horas de silencio y chat del asistente de ayuda.
  7. **Lo que Clases Vesotel NO hace (transparencia total)**: no gestiona reservas de alumnos ni cobros a clientes, no funciona sin conexion, no admite importes manuales escritos a dedo, no deja editar turnos ni tarifas cuando estas en una escuela gestionada, y no tiene arrastrar y soltar ni flujos de aprobacion de turnos.
  8. **Cierre**: resumen de por que empezar gratis hoy como monitor y como sugerirlo a tu escuela si trabaja con cuadrantes compartidos.
- **Pantalla a mostrar**: `/my-rates`, `/profile`, `/calendar`, `/list`, `/dashboard`, `/daily-report`, `/reports` y `/help`.
- **Llamada a la accion**: Crea tu cuenta gratuita en `clases.vesotel.com`, instala el acceso directo en tu movil y deja tus turnos al dia desde hoy.

---

## 3. Bloque final para empresas (segunda fase)

Seccion dirigida a responsables de escuelas de esqui (rol gestor).

**Aviso de estado actual en plataforma (`docs/producto/dossier-producto.md`, seccion 14)**: hoy en dia el alta comercial autonoma de escuelas con prueba gratuita de 14 dias, la activacion o cambio de plan por parte del responsable y el cobro automatico por tarjeta, Bizum o domiciliacion SEPA no estan implementados dentro del portal (los planes y meses activos los configura administracion y la facturacion se gestiona de forma asistida con Odoo). Hasta que esa fase este implementada, las piezas de empresas deben invitar a solicitar la prueba gratuita de 14 dias por contacto con el equipo de **Clases Vesotel**, sin mostrar ni prometer contratacion autoservicio en la aplicacion.

### Pieza E1: Cuadrante diario por monitor y control de turnos

- **Titulo**: Organiza a todo tu equipo en un cuadrante horario sin que se pisen las clases
- **Gancho**: Cuanto tiempo pierdes cada manana cuadrando monitores por telefono o en una pizarra?
- **Guion breve**:
  1. Mostrar el calendario del equipo en vista Dia (parte diario por monitor con eje horario, colores por persona, subfilas cuando hay solapes y franja "Todo el dia").
  2. Pulsar un hueco horario para asignar un turno a uno o varios monitores en lote.
  3. Mostrar la tabla de turnos del gestor para filtrar por fecha, persona o tipo y corregir rapido, y ensenar como el monitor ve solo el cuadrante sin importes en su vista compartida.
- **Pantalla a mostrar**: `/manager/calendar`, `/manager/shifts` y `/daily-report`.
- **Llamada a la accion**: Solicita la prueba gratuita de 14 dias para tu escuela en `clases.vesotel.com`.

### Pieza E2: Plantilla, tarifas por monitor y avisos al equipo

- **Titulo**: Invita a tus monitores, fija sus tarifas y avisales de cambios al instante
- **Gancho**: Cada temporada vuelves a configurar hojas distintas para cada monitor y perseguir confirmaciones por chat?
- **Guion breve**:
  1. Enviar una invitacion por correo desde usuarios de la empresa y ordenar la plantilla.
  2. Abrir la ficha de un monitor para fijar tarifas por tipo de turno, bruto o neto e impuestos en modo gestionado.
  3. Definir tipos de turno y pluses en los ajustes de la escuela y enviar un aviso push al equipo ante un cambio de ultima hora.
- **Pantalla a mostrar**: `/manager/users`, `/manager/users/[userId]`, `/manager/settings` y `/manager/notifications`.
- **Llamada a la accion**: Pide una demostracion y prueba gratuita de 14 dias para tu escuela en `clases.vesotel.com`.

### Pieza E3: Liquidacion, facturacion y planes pensados para la nieve

- **Titulo**: Paga solo los meses que abre tu escuela y liquida a tu equipo sin errores
- **Gancho**: Por que pagar todo el ano por un software de gestion si tu estacion abre solo unos meses?
- **Guion breve**:
  1. Mostrar el panel de la escuela (horas, liquidacion, coste y "Resumen de Plantilla"), la tabla de facturacion mensual exportable a CSV y los informes de empresa y de empleado en PDF y CSV (modulo de informes).
  2. Resumir el modelo comercial (`docs/planes-y-precios.md`, temporada 2026-2027, importes sin IVA): Pista Verde (129 EUR al mes, hasta 10 monitores), Pista Azul (249 EUR al mes, hasta 25 monitores, cuadrante e informes incluidos), Pista Roja (399 EUR al mes, hasta 50 monitores y responsables ilimitados) y Pista Negra (mas de 50 monitores, a consultar).
  3. Explicar los diferenciales: sin permanencia, recuento por pico simultaneo, mantenimiento reducido en meses inactivos (15, 20 o 30 EUR) conservando datos y precio garantizado la temporada siguiente, y puesta en marcha opcional de 150 EUR.
- **Pantalla a mostrar**: `/manager/dashboard`, `/manager/billing` y `/manager/reports`.
- **Llamada a la accion**: Solicita la prueba gratuita de 14 dias de **Clases Vesotel** en `clases.vesotel.com` (sin tarjeta para empezar).

---

## 4. Guia de produccion

### 4.1 Datos de ejemplo para las grabaciones

- **Entorno recomendado**: grabar siempre sobre entorno local o de preproduccion usando la empresa normal `Demo` poblada con `backend/scripts/seed_demo_data.py` (`docs/operaciones/datos-de-prueba.md`), o con una cuenta autonoma creada especificamente para la grabacion. Nunca grabar en produccion con datos reales.
- **Identidades ficticias**: usar nombres y correos ficticios bajo el dominio `@example.com` (por ejemplo, monitor "Laura Nieve", `laura.nieve@example.com`, escuela ficticia "Escuela Demo"). Nunca usar nombres, correos, tarifas ni turnos reales de monitores, alumnos o escuelas clientes.
- **Secretos y enlaces privados**: no mostrar contrasenas, tokens ni la URL completa del enlace iCal privado en pantalla (`R-ACC-97`, `R-ACC-100`). Si se graba la pantalla de perfil con el enlace iCal recien generado, desenfocar o recortar el token antes de exportar el video.
- **Suplantacion**: no grabar videos utilizando el modo de suplantacion del administrador de plataforma (muestra un banner fijo de solo lectura que confunde al espectador).

### 4.2 Tono, idioma y marca

- **Idioma**: espanol.
- **Tono**: cercano, practico y directo para monitores en los bloques de trabajador; claro, ordenado y sin promesas comerciales infladas en el bloque de empresas. Sin emojis ni jerga tecnica interna (no hablar de "endpoints", "snapshots JSON" ni "JWT" en los videos).
- **Marca y dominio**: nombrar siempre **Clases Vesotel** y dirigir a `clases.vesotel.com`.

### 4.3 Duracion y formato por canal

| Canal | Formato | Duracion orientativa | Reglas visuales |
|---|---|---|---|
| TikTok y Reels (Instagram) | Vertical 9:16 | 30 a 60 segundos | Gancho en los 3 primeros segundos; subtitulos grandes en zona central segura (sin tapar barra inferior ni botones del movil) |
| YouTube (formato show) | Horizontal 16:9 | 8 a 12 minutos | Capitulos marcados en descripcion; alternar cara o voz en off con captura limpia de escritorio y movil |
| Empresas (fase 2) | Vertical 9:16 u horizontal 16:9 | 45 a 60 segundos (vertical) o 3 a 5 minutos (demo) | Mostrar siempre el cuadrante diario y el resumen economico con datos de `Demo` |

### 4.4 Nota legal y de privacidad

Segun `docs/legal/README.md`, las paginas legales publicas y el encaje del alta gratuita B2C son una base pendiente de validacion por asesor o DPO. En las grabaciones:

- No mostrar campos de texto libre que contengan datos personales de terceros ni de alumnos.
- No hacer afirmaciones juridicas ni promesas de cumplimiento normativo propias; cuando corresponda, remitir unicamente a la informacion legal publicada en la aplicacion.

### 4.5 Checklist antes de publicar

- [ ] Todos los nombres, correos (`@example.com`), empresas (`Demo`) y tarifas mostrados en pantalla son ficticios.
- [ ] No aparece ninguna contrasena, token de verificacion, codigo 2FA ni enlace iCal completo en claro.
- [ ] No se prometen funciones inexistentes ni de pago como si fueran gratuitas (en especial `/manager/reports` y `/daily-report`, que requieren modulo activo de empresa, y la contratacion autoservicio de escuelas, aun no implementada en portal).
- [ ] Las pantallas grabadas coinciden con la version actual de la aplicacion y no muestran el banner de suplantacion.
- [ ] Los subtitulos son legibles en movil y no tapan botones clave de la interfaz.
- [ ] Se nombra correctamente **Clases Vesotel** y `clases.vesotel.com`.
- [ ] El titulo, la descripcion y los subtitulos estan en espanol y sin emojis.
