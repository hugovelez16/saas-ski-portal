# Registro de Cambios (CHANGELOG)

Todos los cambios notables en este proyecto se documentan en este archivo.

El formato se basa en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y se rige por las directivas de **Versionado Semantico (SemVer)**.

---

## Estandar de Versionado Semantico

El formato sigue el estandar Semantic Versioning utilizando 3 numeros separados por un punto:
`PRINCIPAL.MENOR.PARCHE` (o `MAJOR.MINOR.PATCH`)

- **MAJOR (Principal)**: Cambios incompatibles con versiones anteriores (rompe la API o modelo de datos no migrado).
- **MINOR (Menor)**: Nuevas funcionalidades compatibles con versiones anteriores.
- **PATCH (Parche)**: Correcciones de errores y bugs compatibles.
- **Desarrollo Inicial**: El desarrollo inicial utiliza una version principal `0` (ej: `0.y.z`).
- **Reinicio de contadores**: Al aumentar MINOR, PATCH se restablece a 0; al aumentar MAJOR, MINOR y PATCH se restablecen a 0.
- **Flujo de versionado (ADR-0001)**: los PR solo anaden su linea en `[Unreleased]`; la version se fija en la release (skill `release`) y cada despliegue de dev publica `X.Y.Z-dev.N`.

---

## [Unreleased]

### Anadido

- El administrador de plataforma ve en la ficha de un usuario sus sesiones (dispositivo, IP, creación, última actividad y estado) y puede cerrar una o todas las activas; cada consulta y cada cierre quedan en la auditoría (#745)
- Calendario móvil beta del trabajador en `/calendar-beta` (vistas Mes, Semana y Agenda) y botón "Hoy" en el panel (#822)

### Corregido

- Los turnos ya terminados se muestran como "Hecho" en la lista y en el panel en lugar de "En curso"; si la fecha u hora no se puede interpretar se muestra "Sin estado" (#817)

### Eliminado

- El administrador de plataforma ya no tiene el modo "ver como" gestor o trabajador: para ver la aplicación como otro usuario usa la suplantación de solo lectura. `switch-scope` responde 422 si recibe `view_as` o cualquier otro campo desconocido, y `GET /api/v2/me` deja de devolver `view_as` (#490)

### Seguridad

- Una sesión cerrada ya no se puede sustituir por otra al cambiar de empresa: `switch-scope` responde 401 si la sesión del refresh token no está activa (#745)

## [1.7.0] - 2027-01-02

### Tipo de Cambio SemVer

MINOR: sesion deslizante con rotacion del refresh token (migracion), mejoras de la aplicacion movil e instalada (PWA), endurecimiento de la API y correcciones

### Anadido

- Las pantallas de registro, recuperar contraseña, restablecer contraseña, verificación de correo e invitaciones muestran una flecha de volver arriba en la tarjeta (#757)
- Aviso "Sin conexión" en la aplicación y página `/offline` cuando la PWA instalada no tiene red; los fallos de red sin conexión muestran un mensaje específico (#764)

### Cambiado

- Cada pantalla que no es raíz muestra una sola flecha de volver, arriba, también en escritorio y tablet en horizontal; las páginas de detalle dejan de tener la suya propia (#756)
- En pantallas táctiles, mantener pulsado un botón o una tarjeta ya no selecciona texto ni abre el menú de iOS; los campos y datos copiables (emails, importes, identificadores) se siguen pudiendo seleccionar (#760)
- La sesión se renueva con el uso: cada renovación alarga 30 días la caducidad, con un máximo de 90 días por sesión; la última actividad de cada sesión es real, al iniciar sesión se cierran las sesiones del mismo dispositivo sin uso en 7 días y la limpieza solo borra sesiones revocadas o caducadas (#777)
- La aplicación instalada (PWA) declara identidad, orientación y categorías, y ofrece atajos a "Asistente de ayuda" y "Mi perfil" (#766)
- La landing muestra "Crear cuenta gratis" en la cabecera también en móvil y añade "Crear mi cuenta" en el bloque "Para los monitores" (#752)

### Corregido

- Los tests del backend en CI dejan de fallar de forma intermitente: los que confirman filas en PostgreSQL corren en serie y crean sus datos en una sola transacción (#669)
- Los errores de PostgreSQL ya no escriben en el log los valores de fila que incluye el driver (`DETAIL`, `LINE`, literales): quedan el tipo de error, el SQLSTATE, los identificadores y el `request_id` (#739)
- Documentación de producto: citas y nombres vigentes en notificaciones y vídeo, y límites de entrada en el dossier (#771)
- El botón atrás de Android y el gesto de atrás de iOS cierran primero la hoja o el diálogo abierto, en lugar de salir de la pantalla o de la aplicación (#743)
- En móvil, las pantallas de acceso, invitaciones, inicio y legales ya no dejan contenido bajo la muesca ni el borde inferior, y tirar hacia abajo ya no recarga la página (#762)
- El asistente vuelve a responder cuánto dura una invitación en las preguntas de seguimiento: el catálogo de eventos de auditoría deja de formar parte de su documentación (#790)
- La PWA instalada en iPhone usa una barra de estado oscura, sin franja blanca sobre la cabecera, y el color de tema coincide con la cabecera móvil (#768)
- Los avisos usan un solo sistema (se elimina `sonner`): quedan por encima de diálogos y hojas, se pueden tocar sin cerrarlos y en móvil salen arriba sin tapar los botones (#744)
- En iOS la aplicación ya no hace zoom al pellizcar, al tocar dos veces ni al enfocar un campo; se sigue respetando el tamaño de letra del sistema (#742)
- Los errores de base de datos ya no escriben en el log los parametros de las sentencias SQL (#732)
- La difusión del manager admite como máximo 500 destinatarios en lista y responde 422 por encima (#728)
- `/login` en desarrollo ya no muestra el aviso "Sin permiso" cuando el acceso directo automático falla, y los tests del frontend ya no dependen de las variables del contenedor de desarrollo (#673)
- Una fila bloqueada por un proceso ajeno a la API ya no detiene las peticiones sin límite: la espera se corta a los 5 s y se responde 503 con `Retry-After` (#664)
- Un surrogate Unicode suelto en cualquier texto de entrada de la API v2, incluidas claves y valores de diccionarios JSON, se rechaza con 422 en lugar de provocar un error 500 o aceptarse (#722)
- Las respuestas 422 quedan acotadas: como máximo 50 errores, sin `input` ni `ctx` cuando son grandes y con los textos truncados; el gateway admite cuerpos de 1 MB en lugar de 50 MB (#725)
- En móvil, el inicio y la vista de día del calendario del trabajador ya no desplazan la página cuando se muestra el aviso de notificaciones (#661)
- Un cuerpo JSON muy anidado responde 422, sin devolver el valor enviado ni registrarlo, en lugar de provocar un error 500 (#723)
- Una petición sin `Content-Type` JSON con un cuerpo que no es UTF-8 responde 422 en lugar de 500 (#659)
- Un nombre de empresa con un surrogate Unicode suelto se rechaza con 422 en el alta y la edición, en lugar de provocar un error 500 (#658)
- Si falla el guardado de la contraseña al restablecerla, el enlace de restablecimiento ya no queda inservible y se puede reintentar (#731)
- Los errores al guardar o recalcular un turno se muestran dentro del diálogo o hoja, sin aviso flotante duplicado (#758).
- En móvil, con el teclado abierto los avisos se ajustan al área visible y ya no quedan fuera de pantalla ni tapados (#770)

### Cambiado

- El pie del menú lateral de escritorio queda como la hoja "Más" del móvil: se quitan las filas Asistente y WhatsApp (siguen en Ayuda) e "Información legal" pasa a un enlace de texto bajo "Cerrar sesión" (#713)
- El test de idempotencia del sembrado de la empresa gestionada compara solo esa empresa, sus usuarios, membresías y turnos, para que los datos ajenos en la base compartida no lo rompan (#682)
- El test de `--dry-run` del sembrado de la empresa gestionada comprueba solo esa empresa y sus usuarios, sin contar filas de otras empresas (#715)

### Eliminado

- Diálogo de creación de turnos de administrador (`AdminCreateWorkLogDialog`) y su test, que no tenían ningún uso (#687)

## [1.6.1] - 2026-12-28

### Tipo de Cambio SemVer

PATCH: elimina las transiciones entre pantallas del movil y corrige la fecha de los turnos por horas en los informes.

### Eliminado

- Transiciones entre pantallas en movil (`next-view-transitions`), que se veian rotas en iPhone; se mantienen la respuesta al toque, los esqueletos de carga, la restauracion del scroll y el movimiento reducido (#705)

### Corregido

- Los informes PDF y de impresion muestran la fecha de los turnos por horas (usan `startDate` cuando la API no envia `date`) (#653)

## [1.6.0] - 2026-12-27

### Tipo de Cambio SemVer

MINOR: flujo de agentes con issues, worktrees y release, novedades obligatorias por release, transiciones entre pantallas y respuesta inmediata al tocar en movil, esqueletos de carga y restauracion del scroll en listas, y correccion de pruebas intermitentes del frontend; sin cambios incompatibles.

### Anadido

- Scripts y documentacion para lanzar y vigilar issues con agentes en Orca: `scripts/orquestacion/` y `docs/flujo/orquestacion.md` (#696)
- Las Novedades de cada release son obligatorias: `scripts/check-novedades.mjs` comprueba que `novedades.ts` tenga la entrada de la version, un job de CI lo exige en los PR `chore(release): prepara` y en los PR a `main`, y se anaden las entradas de 1.4.0 y 1.5.0 que faltaban (#694)
- Transiciones entre pantallas en modo movil con `next-view-transitions` (deslizar al entrar y al volver), regla global de movimiento reducido (solo fundido corto, tambien en Dialog, Sheet y tailwindcss-animate), respuesta inmediata al toque (`:active`, `touch-action: manipulation`), esqueletos de carga en listas y tarjetas y restauracion del scroll al volver a una lista (#645)

### Corregido

- Tests del frontend: los fallos intermitentes de `npm test` (selector de fecha del calendario y otros tests de jsdom) venian de superar el plazo de 5 s por defecto con la CPU cargada; el plazo de cada test pasa a 20 s y el de las esperas por condicion (`findBy*`, `waitFor`) a 10 s (#647)

## [1.5.0] - 2026-12-27

### Tipo de Cambio SemVer

MINOR: acceso a Novedades y version junto a Novedades en los menus, dialogos como hojas inferiores en movil, "Cambiar de empresa", inicio de sesion mas limpio, asistente de ayuda mas claro (respuestas sencillas, boton de WhatsApp, 504 al agotar su tiempo), errores de validacion en espanol, correcciones del scroll en movil, de la fecha al editar un turno y de pruebas intermitentes; cambio incompatible: las opciones de los tipos de turno solo admiten objetos (#484, ya migrados los datos).

### Anadido

- Script idempotente `backend/scripts/seed_managed_company.py` que crea la empresa gestionada de prueba `Escuela Gestionada de Prueba` (un gestor, tres monitores y turnos del mes en las tres unidades), con `--dry-run`, contraseñas generadas al ejecutar, bloqueo en produccion y guia en `docs/operaciones/datos-de-prueba.md` (#494)
- Acceso a "Novedades" desde el menú: fila en la hoja "Más" (móvil) y entrada en el menú lateral (escritorio y cajón móvil), con un punto de aviso hasta que el usuario abre las novedades de la versión actual (se guarda en el navegador, sin llamadas al servidor) (#614)
- Preguntas frecuentes en vocabulario de usuario como conocimiento del asistente de ayuda, y pregunta de ejemplo alineada; la imagen del backend incluye ahora también el mapa de pantallas, que no llegaba a los despliegues (#620)

### Cambiado

- "Cambiar contexto" pasa a llamarse "Cambiar de empresa", el diálogo se titula "Tus empresas" y "Nuevo trabajo" pasa a "Nueva empresa"; el tutorial, el mapa de pantallas y los mensajes hablan de empresa y empresa propia (#642)
- En móvil (menos de 640 px) los diálogos se muestran como hojas inferiores que se cierran deslizando hacia abajo; los formularios ya rellenados no se cierran al tocar fuera ni al deslizar. Las confirmaciones siguen centradas y las eliminaciones de turnos usan un diálogo propio en lugar del aviso del navegador (#644)
- El asistente de ayuda responde en lenguaje sencillo, indicando donde pulsar según el rol, el tipo de empresa y el dispositivo; el trabajador no recibe pantallas de gestor ni de administrador y, cuando no sabe, el chat ofrece escribir por WhatsApp a soporte. `POST /api/v2/assistant/ask` admite `device` y devuelve `needs_human` (#621).
- Tipos de turno: `options` solo admite objetos `{ name, per_unit }`; una cadena se rechaza con 422 y se retira la compatibilidad transitoria de #484. Los turnos con `calculation_snapshot` antiguo no cambian (#488).
- La fila de la hoja "Más" (móvil) que arranca el recorrido guiado pasa de "Ayuda" a "Tutorial", y el menú lateral (escritorio y cajón móvil) añade la entrada "Tutorial" (#625).
- La versión de la aplicación aparece junto a "Novedades" en la hoja "Más" y en el menú lateral; se quita el pie de página, que provocaba desplazamiento en pantallas que cabían justas (#643).
- Inicio de sesión más limpio: se quita "Solicitar acceso" y la frase legal duplicada, el pie queda con el enlace a la portada y una sola fila legal, y "Continuar con Google" pasa arriba como en "Crear cuenta" (#650).

### Corregido

- Los diálogos de turnos muestran los errores de validación al guardar en español, sin el texto en inglés ni el prefijo "Value error, " (#671)
- La prueba de paginación del listado de usuarios del administrador solo compara los usuarios que crea, por lo que ya no falla cuando otras pruebas confirman usuarios a la vez (#667)
- Las pruebas del scroll del chat del asistente desmontan el chat antes de restaurar las medidas simuladas y comprueban el efecto final, por lo que ya no fallan de forma intermitente (#680)
- Las pruebas del aviso de pluses sin importe de "Mis tarifas" esperan las tarifas cargadas antes de leer o editar el formulario (#578)
- El mapa de pantallas que usa el asistente de ayuda distingue móvil y escritorio en los importes de empresa gestionada y en "Exportar CSV" de "Turnos" (#637)
- Un surrogate suelto en un campo que no pasa la validación responde 422 en lugar de 500 (#639)
- Al editar un turno por horas, el campo Fecha muestra la fecha del turno en lugar de "Elige una fecha", y se puede guardar sin volver a elegirla (#651)
- El nombre y el apellido de usuario rechazan caracteres de control en el registro, el alta y edición de usuarios y el perfil propio; el alta con Google los elimina antes de guardar nombre, apellido y nombre de empresa (#585)
- El servidor ya no se queda colgado cuando dos peticiones simultáneas de alta de trabajo propio, aceptación de invitación, baja de miembro o cambio de usuario terminan sin guardar: los bloqueos de base de datos se liberan en todas las salidas (#590)
- El asistente de ayuda deja de recibir documentacion interna: lista cerrada de ficheros, del dominio solo las reglas y sin identificadores, endpoints ni codigos HTTP; las tablas se envian por fila con su encabezado y un fragmento llega a 1200 caracteres (#619)
- La suplantacion de un usuario con cambio de contrasena pendiente ya no redirige al formulario obligatorio, y los usuarios sin contrasena propia reciben en esa pantalla el enlace para crearla (#588)
- El asistente de ayuda tiene en cuenta las dos preguntas anteriores del usuario al buscar documentación, envía como máximo 4 fragmentos relevantes (ninguno si nada casa) y avisa al modelo cuando no hay documentación (#618)
- Suplantacion y PostHog: las demas pestanas abiertas dejan de grabar al iniciar una suplantacion (aviso entre pestanas y revalidacion de `/v2/me` al recuperar el foco), y una sesion suplantada no llama a `posthog.identify` ni envia eventos (#509).
- Campos de fecha y hora en Safari de iPhone: una regla comun en `globals.css` alinea el valor de los campos `date`, `time`, `datetime-local` y `month` (centrado vertical y a la izquierda, sin hueco inferior), con lo que el filtro movil de turnos ("Desde" y "Hasta") deja de verse roto (#615).
- Los errores de validación del servidor (422) se muestran en español; por ejemplo, un correo mal formado en el registro ya no enseña el texto en inglés (#582)
- Chat del asistente de ayuda: tras un error se conserva el texto y se puede reintentar; la conversacion se mantiene al navegar o recargar (se borra al cerrar sesion) y hay boton "Nueva conversación"; las respuestas largas se muestran desde su inicio; aviso de espera agotada a los 50 s (el backend corta a los 45 s por defecto) y contador de caracteres (#622)
- Pantallas de acceso en iPhone: con el teclado abierto la tarjeta se desplaza dentro de su propio contenedor (ajustado al viewport visual) y el documento queda fijo, de modo que se llega al checkbox de terminos y al boton principal sin temblores (#631).
- El test e2e del dashboard móvil del trabajador espera las etiquetas actuales de las métricas del mes y ya no busca "Cobrado" ni "Pendiente" (#595)
- El asistente responde 504 cuando agota su tiempo, de modo que la aplicación muestra "La respuesta tarda demasiado, inténtalo de nuevo." en lugar de "no disponible" (#629)
- Scroll en móvil: el contenedor de la aplicación ya no se recoloca siguiendo el viewport visual sin teclado (en "Turnos" el contenido saltaba o se movía al revés), y el documento queda fijo de modo que solo se desplaza el contenido (#649)
- Editar un turno ya no puede pisar los importes que acaba de dejar el recálculo de pluses sin importe, y la edición de grupo y el recálculo bloquean los turnos en el mismo orden para no interbloquearse (#591)
- La prueba de idempotencia del sembrado de datos de demostración mira solo la empresa Demo y deja de fallar en CI cuando otra prueba escribe en la base compartida (#676)
- Cambiar de pestaña en la ficha de empresa ("Configuración" e "Invitaciones") o plegar "Tipos de turno y pluses" en "Mis tarifas" ya no descarta los cambios sin guardar (#597)
- La pantalla de recuperación de contraseña muestra en español los errores 422 de validación en lugar de romperse (#670)

## [1.4.0] - 2026-12-27

### Tipo de Cambio SemVer

MINOR: novedades de cada version, recalculo de turnos sin plus, cantidad por plus, mejoras de la experiencia movil (horizontal, volver atras, teclado) y correcciones de avisos, pluses y ver como.

### Anadido

- Documentación de los trabajos propios: el tutorial guiado, el mapa de pantallas, el glosario y los planes explican cómo crear y renombrar un trabajo propio (máximo 5 activos) y que el informe propio es gratis (#543)
- Novedades de cada versión: al pulsar la versión al pie de la aplicación se abre "Novedades" (hoja inferior en móvil, diálogo en escritorio) con frases sencillas de las últimas versiones, tomadas de un fichero de contenido versionado sin llamadas al servidor (#537)
- Tarifas: accion para recalcular, por trabajador y rango de fechas, los turnos que quedaron sin sumar un plus porque no tenia importe, con vista previa de los importes y registro en auditoria (#564)
- Turnos: cada plus por unidad activado admite una cantidad propia (p. ej. 2 noches en un tutorial de 3 dias), prellenada con la duracion y editable en el formulario; el desglose guarda y muestra el modo, el precio unitario y la cantidad de cada plus (#548)

### Cambiado

- Avisos: el formulario de horas de silencio y la fila de interruptor de las preferencias de avisos y de los avisos de plataforma del administrador viven en un solo módulo, sin cambio de comportamiento (#525)
- Ajustes: el botón de guardar permanece deshabilitado mientras no hay cambios, y se avisa al cerrar la pestaña o navegar a otra pantalla con cambios sin guardar (#547)
- El aviso para activar los avisos de turno ocupa una sola fila compacta, con botones de 44 px, e indica que hay que activarlos también en el Perfil (#558)
- Hoja "Más" del móvil: cabe sin scroll (quita las filas Cambiar contexto, Asistente, WhatsApp e Información legal, que pasan al Perfil y al botón de ayuda) y la X de cierre de las hojas mide 44 px (#557)
- Mis tarifas: avisa de los pluses sin importe (aviso visible en la tarjeta de tarifas y en el mensaje al guardar, sin impedir guardar) y la tarjeta de tipos de turno indica dónde se fija el importe (#563)
- Mis tarifas: muestra primero las tarifas y deja los tipos de turno y pluses en un desplegable cerrado al final, abierto solo si la empresa aún no tiene tipos (#556)

### Corregido

- Test de Mis tarifas: el caso de cambio de tarifa neta a bruta espera a que el formulario cargue antes de pulsar el botón, lo que elimina el fallo intermitente en CI (#523)
- Perfil: en "ver como" (modo solo lectura) ya no se muestran el control de notificaciones del dispositivo ni las preferencias de avisos (#517)
- Panel del gestor: el botón "Añadir Registro" de la tarjeta de hoy abre el diálogo de alta de registro, igual que el de la cabecera (#516)
- Calendario del gestor: en "ver como" (modo solo lectura) ya no se muestra el botón "Añadir Registro" (#518)
- Nombre de empresa: el alta y el renombrado rechazan con 422 los caracteres de control (NUL, saltos de línea, tabulador y resto de la categoría Unicode `Cc`) (#534)
- Alta de turno: los campos obligatorios vacíos muestran su error bajo el campo y reciben el foco; la fecha de hoy viene por defecto, el tipo y las horas se sugieren a partir de los últimos turnos del usuario, y "Opciones" pasa a llamarse "Pluses" (#561)
- Tests del frontend: las pruebas de Mis tarifas esperan a que las tarifas estén cargadas en el formulario antes de leerlo o editarlo, y dejan de fallar de forma intermitente con la máquina cargada (#515)
- Pantallas de autenticación en móvil: con el teclado virtual abierto el formulario queda alineado arriba y se puede desplazar, el campo activo permanece visible, el logo se reduce y el fondo es fijo sin desenfoque (#565)
- Aceptación de invitaciones en móvil: usa el mismo contenedor que las pantallas de autenticación y se adapta al teclado virtual (#573)
- Los CSV de turnos llevan duracion, importe bruto y neto, y el de la lista muestra el nombre de la empresa (#512)
- **Ficha de usuario del administrador**: guardar la configuracion de una empresa ya no borra los pluses del miembro, la tarjeta muestra y permite editar su importe, y el boton y los titulos usan los colores de la aplicacion (#566)
- Turnos: avisa cuando se marca un plus que no tiene importe en la tarifa del miembro, en la respuesta, en el formulario y en el detalle del turno, en lugar de ignorarlo en silencio (#554)
- Los avisos de error y confirmacion se ven por encima de dialogos y hojas y se pueden cerrar con ellos abiertos (#555)
- Móvil: la ayuda pasa del botón flotante, que tapaba contenido, a la cabecera, con acceso al asistente en un toque; los ejemplos, el campo de texto y el botón Enviar del chat miden al menos 44 px (#559)
- Login, registro y recuperación de contraseña sin textos en inglés y con la marca Vesotel Jornadas, igual que la portada (#560)
- Avisos huérfanos (sin `deliver_after`): el bucle los reintenta tras 10 min, los descarta a las 24 h sin enviar y una excepción en un aviso ya no detiene el lote (#531)
- Móvil en horizontal: el teléfono mantiene el shell móvil con barra inferior compacta y botón de crear turno en lugar del diseño de escritorio (#562)
- Móvil: toda pantalla fuera de la barra inferior, los textos legales y las pantallas de acceso (incluido el código 2FA) tienen una salida visible para volver; las hojas inferiores se cierran al deslizar hacia abajo, y los diálogos de alta de usuario y de tarifas permiten llegar al botón de guardar con el teclado abierto (#532)

### Eliminado

- Frontend: se borra el componente `ReportGenerationDialog`, que no se usaba en ninguna pantalla, junto con sus dos tests del informe por mes (#571)

### Seguridad

- La API exige el cambio de contraseña obligatorio: con el cambio pendiente responde 403 a todo salvo consultar el usuario propio, cambiar la contraseña, renovar la sesión y cerrarla; la suplantación de solo lectura no se bloquea, y la pantalla de cambio se muestra aunque no se hayan cargado las empresas del usuario (#535)

## [1.3.1] - 2026-12-26

### Tipo de Cambio SemVer

PATCH: corrige que Mis tarifas volviera a 0 al recargar (#549).

### Corregido

- **Mis tarifas**: la tarifa base y los pluses guardados ya no vuelven a 0 al recargar; el miembro lee su propia membresia con el nuevo `GET /api/v2/companies/{id}/members/me` (R-ACC-106) (#549).

## [1.3.0] - 2026-12-26

### Tipo de Cambio SemVer

MINOR: trabajos propios gratis para cualquier usuario (#495), informes personales y de empresa separados (#496), avisos push y por correo de plataforma al administrador (#468-#472) y correcciones.

### Cambiado

- El informe propio (`/reports`, "Informes Personales") es gratis para todos y solo incluye los turnos propios; los informes de empresa y de empleado pasan a `/manager/reports`, con el módulo `reports` (#496)

### Añadido

- Cualquier usuario crea gratis sus propios trabajos (hasta 5 activos) con "Nuevo trabajo" en "Cambiar contexto" y cambia el nombre del trabajo activo; cada uno es una empresa autónoma en la que es el único miembro (#495)
- Aviso agrupado al PA por abuso de registro, reenvio y verificacion (correo desechable, limite por correo o token invalido repetidos): umbral por tipo en 15 minutos y cooldown de 60 minutos (#470)
- `GET /health` incluye `push_loop` (último latido del bucle de avisos y si está a tiempo) para que una sonda externa detecte si se ha parado (#472)
- Aviso push al PA por cada reporte de soporte, con correo a los PA activos que tienen activado el correo de soporte, y aviso por alta publica (registro o acceso con Google) con resumen agrupado si hay mas de 10 altas en una hora (#469)
- El administrador de plataforma configura en su perfil ("Avisos de plataforma") los avisos push y por correo de soporte, registros y alertas operativas, y sus horas de silencio (#468)
- Avisos operativos al PA por push y correo: fallo del correo de verificación, Redis caído, fallos push por empresa, cola de avisos acumulada y fallos repetidos del bucle de avisos, con espera mínima entre avisos repetidos de 30 minutos (60 por empresa) (#471)

### Cambiado

- El modo de cálculo de cada plus de un tipo de turno se elige con dos botones visibles ("Fijo por turno" y "Por hora", "Por día" o "Por unidad") en lugar de un interruptor (#501)
- Tipos de turno, pluses y tarifas propias pasan del Perfil a la pantalla "Mis tarifas" (`/my-rates`), accesible desde el menú de escritorio y la hoja "Más" del móvil; el Perfil ya no los muestra (#493)

### Corregido

- En móvil el nombre de cada plus ya no se muestra en vertical en el editor de tipos de turno, y los nombres largos se parten sin desbordar la tarjeta, también en las tarifas (#538)
- Al archivar un worktree, `bin/orca-archive` elimina los contenedores, volúmenes y redes de su proyecto aunque la carpeta o el `.env` ya no existan, y avisa con `[WARNING]` y código de error si algo no se puede borrar (#487)
- PostHog ya no captura eventos de los elementos pulsados (autocapture, rageclick, dead clicks, mapas de calor y web vitals desactivados), no graba las sesiones suplantadas ni antes de conocer la sesion, enmascara los parametros `token` y `next`, y elimina query y hash de las URL de entrada de sesion (#481).
- Entrada "Ajustes" en el menú lateral del manager y en la hoja "Más" del móvil para llegar a los ajustes de la empresa (`/manager/settings`) (#492)
- Las grabaciones de sesión de PostHog enmascaran el nombre de la empresa en las pantallas grabables (menú lateral, hoja "Más", selector de contexto, panel del manager, informes y diálogos de jornadas) (#485)
- Detener la suplantación ya no muestra el error "company_id es obligatorio para el administrador de plataforma": la vuelta a `/admin/users` recarga la página completa (#507)
- Textos en español y con tildes en las pantallas de "Mi trabajo" y "Mi escuela", tipos de turno con su nombre, roles con la misma etiqueta, e importes y fechas en formato español; los CSV de turnos, informes y facturación usan cabeceras en español (#491)
- En "ver como" del administrador de plataforma ya no aparecen los botones "Añadir Registro" del panel de manager, ni arranca solo el tutorial de bienvenida, ni se invita a activar los avisos push (#447)

## [1.2.0] - 2026-12-25

### Tipo de Cambio SemVer

MINOR: acceso a ayuda por WhatsApp, avisos al administrador de plataforma, edicion de pluses y tipos de turno desde la interfaz, modo de calculo de pluses por tipo de turno, correcciones del feed iCal y de PostHog, y documentacion de buffers de proxies.

### Anadido

- Acceso a ayuda por WhatsApp en el panel de ayuda, el menú Más y el sidebar, con el nombre del usuario y la empresa activa en el mensaje prefijado (#497)
- Contador "Miembros con avisos activos" en `/admin/notifications`: miembros activos con los avisos activados y al menos un dispositivo suscrito, para distinguirlos de las suscripciones activas (#458)
- Base de avisos al administrador de plataforma: preferencias propias (`GET` y `PUT /api/v2/admin/notification-preferences/me`), avisos sin empresa con textos fijos, encolado que no bloquea la operacion origen y despacho que respeta categorias y horas de silencio salvo en avisos criticos; el correo de estos avisos muestra "Ver en el panel" (#467)
- Edicion en la interfaz del importe de cada plus (`extras`) en la tarifa de un miembro, con importe y modo por unidad, en el perfil, la ficha del miembro del manager y el dialogo del administrador de plataforma; respeta los permisos de edicion de tarifas (#477)
- El worker que es el unico miembro activo de su empresa autonoma crea y edita desde su perfil los tipos de turno y los pluses de la empresa (`PUT /api/v2/companies/{id}/worklog-definitions`), sin rol de manager ni acceso a impuestos o ajustes (#466)
- Documentacion de los buffers de cabeceras que necesitan los proxies delante del gateway para que la suplantacion de usuario no responda 502 (#498)

### Cambiado

- El modo de calculo de cada plus (fijo por turno o por unidad) se define en el tipo de turno y es igual para todos los miembros; la tarifa del miembro lleva solo el importe. La migracion `b7e1a0d1001f` convierte los pluses existentes a importe fijo; los turnos ya guardados no se recalculan (#484)
- PostHog recibe también el nombre de la empresa activa en el identify (`company_name`), obtenido en silencio al identificar la sesión; si la empresa conserva el nombre por defecto `Empresa de <Nombre> <Apellido>`, se envía el valor genérico `usuario` en lugar del nombre (#480)

### Corregido

- Las grabaciones de sesion de PostHog enmascaran solo los datos privados (`data-sensitive`) y los campos, en lugar de todo el texto, y no graban las pantallas de acceso, invitaciones, perfil ni `/admin`; se actualiza la politica de privacidad (#479)
- Guardar la tarifa desde la interfaz ya no borra los `extras` que el miembro tenia (#477)
- Las horas de los turnos del feed iCal ya no salen desplazadas al importarlo: `DTSTART` y `DTEND` con hora llevan `TZID=Europe/Madrid`, y el calendario incluye `VTIMEZONE` y `X-WR-TIMEZONE` (#465)

## [1.1.1] - 2026-12-13

### Tipo de Cambio SemVer

PATCH: correcciones del parte diario por monitor (nombres en escritorio y tamano del circulo en movil) y de la URL de los avisos push (ya no abren una pagina 404); sin cambios incompatibles.

### Corregido

- Los avisos push ya no abren una pagina 404: los avisos de turno abren `/list`, las difusiones sin `url` abren `/dashboard` y `/worker/work-logs` redirige de forma permanente a `/list` para los avisos ya enviados (#456)
- Parte diario por monitor: en escritorio vuelve a verse el nombre del monitor (la variable `--monitor-col` se define solo con clases de Tailwind) y en movil el circulo con la inicial pasa a 32 px manteniendo el area tactil de 44 px (#454).

## [1.1.0] - 2026-12-13

### Tipo de Cambio SemVer

MINOR: selector de fecha y rango horario en los calendarios, parte diario compacto en movil, "ver como manager" del administrador de plataforma, selector de cuentas de Google, primera contrasena para usuarios de Google, creacion de cuenta desde la landing, correcciones del asistente y de los avisos push, y documentacion de producto y legal; sin cambios incompatibles.

### Anadido

- Selector de fecha emergente (en espanol y empezando en lunes, visible en escritorio y movil), selector de rango horario global (`calendar_hours_preference`) aplicado a `WorkLogCalendar` y `DayTimeline` y recuerdo de la ultima vista por pagina (`calendarView:<pageKey>`) centralizados en `frontend/src/lib/calendar-preferences.ts` con respaldo seguro frente a SSR y `localStorage` corrupto o bloqueado (#362)
- Evaluacion de la creacion de empresa autonoma inicial para usuarios existentes en `docs/producto/evaluacion-empresa-autonoma-usuarios-existentes.md` (consulta SQL de solo lectura preparada para produccion sin datos personales, comparativa de opciones, analisis de auditoria/limites/selector, propuesta de redaccion para `R-EMP-15` y borradores de cierre/implementacion) e indexacion en `docs/README.md` (#404)
- Analisis y matriz de notificaciones push y correo para el administrador de plataforma en `docs/producto/notificaciones-administrador.md` (10 eventos v1, payloads sin datos sensibles, umbrales antirruido, cierre de preguntas abiertas y 6 issues propuestas en 4 fases) e indexacion en `docs/README.md` (#402)
- Analisis de capacidades y limites del trabajador y plan de contenidos en video (TikTok, Reels, YouTube y bloque para escuelas) con guia de produccion en `docs/producto/contenido-video.md`, enlazado desde `docs/README.md` (#365)
- Auditoria documentada del acceso del administrador de plataforma a datos personales y su encaje legal (RGPD y LSSI) en `docs/legal/acceso-administrador-plataforma.md`, actualizacion de `docs/legal/README.md` y propuesta de reglas R-ACC-101 a R-ACC-103 en `docs/dominio/acceso.md` (#406)
- Presentacion del proyecto y documentacion de producto y arranque local: nuevo `README.md` sin emojis orientado a producto (`https://clases.vesotel.com`, cuenta gratuita con Google o correo y arranque local), `docs/producto/resumen-producto.md`, `docs/producto/dossier-producto.md` (inventario verificado por bloques y seccion de estado y limites), `docs/operaciones/probar-en-local.md` (guia con prompt copiable para agentes de IA), traslado actualizado del pipeline CI/CD y tunel SSH a `docs/operaciones/despliegue.md`, indexacion en `docs/README.md` y cambio de correos de monitores en `backend/scripts/seed_demo_data.py` y `docs/operaciones/datos-de-prueba.md` de `@vesotel.com` a `@example.com` (#399)
### Corregido

- "Ver como manager" del administrador de plataforma: `GET /v2/me/companies` devuelve al PA en "ver como" solo la empresa del token con el rol elegido, de modo que dashboard, usuarios, calendario, turnos y facturacion de `/manager/*` muestran los datos de esa empresa; en el frontend `isActingPlatformAdmin` (PA sin `viewAs`) hace que `usePermissions` y `useModules` lo traten como ese rol, y la configuracion deja de llamar a `/v2/admin/...` (403). Sigue siendo de solo lectura y sin difusiones push; `docs/dominio/acceso.md` recupera "ver como" (R-ACC-26, R-ACC-44 a R-ACC-49) (#440)
- Perfil (`/profile`): `PushSettings` ya no da por suscrito un dispositivo cuyo navegador conserva la suscripcion push pero el servidor no la tiene (por ejemplo tras cerrar sesion); cuando la lista de dispositivos carga sin incluir el id local, la vuelve a registrar con `subscribePush` a partir de las claves de la suscripcion del navegador y, si falla, ofrece "Activar"; el cierre de sesion da de baja tambien la suscripcion del navegador (`unsubscribe()`, best-effort con tope de 2 s) incluso sin id guardado (#441)
- Inicio de sesion con Google: la URL de autorizacion (`authorization_url` en `backend/src/access/infrastructure/google_oauth_provider.py`) incluye `prompt=select_account`, de modo que Google muestra siempre el selector de cuentas y se puede entrar con una cuenta distinta tras cerrar sesion en la aplicacion; state, callback e identidad por `sub` no cambian, con tests en `backend/tests/access/test_google_oauth_provider.py` (#442)
- Landing publica (`/`): la seccion de monitores deja de anunciar "proximamente" con lista de espera y contacto por WhatsApp; el titular y el texto indican que el monitor ya puede crear su cuenta y el boton "Crear mi cuenta" enlaza a `/register`, conservando el bloque "Recomiendaselo a tu escuela"; se eliminan `MONITOR_WAITLIST_SUBJECT`, `MONITOR_WAITLIST_MESSAGE` y `MONITOR_CONTACT_MESSAGE` de `frontend/src/lib/landing-contact.ts` y se actualizan sus tests (#438)
- Entrada con sesion activa sin parpadeo: el backend fija la pista `session_hint=1` (sin datos del usuario, no HttpOnly, misma vida que el refresh) al iniciar sesion y la borra en `logout`, en el fallo de `refresh-token` (salvo durante una suplantacion, R-ACC-52) y al terminar una suplantacion sin sesion que restaurar; el `proxy` de Next (`frontend/src/proxy.ts`) redirige `/` a la ruta puente `/home` antes de pintar la landing, y `SessionRedirect`, `(app)/layout.tsx` y `/home` comparten el splash `AppSplash` en lugar del texto "Loading..." (#436)
- Calendario del manager (`/manager/calendar`): se elimina el selector de vista duplicado de FullCalendar en escritorio y movil mediante la nueva prop `showViewButtons` de `WorkLogCalendar` (sin depender de un selector CSS sobre clases internas; `/calendar` y el parte diario no cambian), flechas y "Hoy" quedan en una sola fila en movil, y la vista "Lista" pasa a `listMonth` (todos los turnos del mes visible); un valor `listWeek` ya guardado en `calendarView:manager-calendar` se migra a `listMonth` en `resolveCalendarView` (#431)
- Parte diario del administrador de plataforma (`/admin/daily-reports`) y `DailyReportView` del detalle de empresa: la rejilla del calendario no se pintaba (`.fc-view-harness` medía 0 px porque `WorkLogCalendar` usa `height="100%"` y su contenedor no tenia altura tras #362); ahora van en un contenedor con altura explicita como `/calendar`, conservan los turnos del dia anterior mientras carga el nuevo (`keepPreviousData`) y muestran un aviso en lugar de un calendario vacio cuando la API falla o el modulo esta apagado (#430)
- Asistente de ayuda: `docs/producto/mapa-de-pantallas.md` corrige que en "Más" la entrada "Asistente" abre el chat (`/help`) y "Ayuda" el tutorial, anade un apartado "Como llegar" (menu y boton, escritorio y movil) a cada pantalla sin superar 800 caracteres por seccion, y la barra lateral de escritorio incorpora la entrada "Asistente" hacia `/help`; la recuperacion de `MarkdownKnowledgeSource` puntua con tope de apariciones, peso por rareza de la palabra, raiz de 4 letras y extra por titulo, con 14 preguntas "donde hago X" en `backend/tests/assistant/test_mapa_pantallas.py` (#429)
- Primera contrasena para usuarios de Google (`users.has_password`, migracion Alembic `7b2e4f1a8c31` reversible que anade la columna `NOT NULL` con `server_default true` sin modificar usuarios existentes; solo los usuarios nuevos de Google nacen con `has_password = false`): los usuarios sin clave propia ven en `/profile` el flujo "Crear contraseña" con confirmacion por correo mediante `POST /api/v2/me/password-setup-email` (limitado en Redis y gateway `auth_zone`, enlace de un solo uso hacia `/reset-password` y `POST /api/v2/auth/reset-password` que fija `has_password = true` y revoca todas las sesiones activas); `POST /api/v2/me/change-password` rechaza con 400 si falta la contrasena actual o si `has_password = false`, y `GET /api/v2/me` expone `has_password` (`R-ACC-104` en `docs/dominio/acceso.md`) (#401)
- Chat del asistente con teclado abierto en movil y PWA iOS (`/help`): `useVisualViewport` detecta el teclado comparando `visualViewport.height` contra la altura de referencia por ancho aunque `window.innerHeight` se encoja a la vez; `HelpButton` se oculta con el teclado abierto en movil junto a `BottomNav` y `AppVersion`, y en `/help` el shell movil bloquea el scroll de pagina, omite la altura inline cuando el teclado esta cerrado y unifica el restablecimiento de `window.scrollTo(0, 0)` (#366)
- Dialogo de alta de turno en movil: el boton "+" de `BottomNav` abre `MobileCreateWorkLogDialog` sobre la pantalla actual sin navegar al calendario (manteniendo `?nuevo=1` por compatibilidad) e invalida las consultas de turnos al guardar; `DialogContent` incorpora la variante `animation="centered"` (fundido y zoom centrado sin `slide-in-from-left`) aplicada en `UserCreateWorkLogDialog` y `ManagerAddWorkLogDialog` (#360)
- Barra de pestanas (`TabsList` y `TabsTrigger` en `frontend/src/components/ui/tabs.tsx`): scroll horizontal contenido (`max-w-full`, `overflow-x-auto`, `justify-start`, barra de desplazamiento oculta y `shrink-0` en los triggers) para evitar el desbordamiento en movil sin alterar el aspecto en escritorio, y `flex-wrap` en la cabecera secundaria de `/manager/users/[userId]` (#405)
- Selector de calendario (`Calendar` en `frontend/src/components/ui/calendar.tsx`): fija `locale={es}` de `date-fns/locale` por defecto para mostrar meses y dias en espanol con la semana empezando en lunes en los filtros de rango (`filter-bar.tsx` y `date-range-filter.tsx`), manteniendo la sobreescritura de `locale` y `weekStartsOn` por el llamador (#358)
- Prompt del asistente de ayuda (`SYSTEM_PROMPT_BASE` en `backend/src/assistant/domain/prompt.py`): anade reglas obligatorias para responder en texto plano sin markdown (sin asteriscos, almohadillas, guiones de lista, tablas ni bloques de codigo), de forma breve y concreta con pantalla y boton exactos y pidiendo un dato en una sola frase ante preguntas ambiguas, manteniendo las reglas existentes (#367)
### Cambiado

- Parte diario por monitor (`day-timeline.tsx`): en movil la columna fija de monitores pasa de 176 px a 44 px y muestra un circulo con el color e inicial del monitor, cuyo nombre completo (y el estado "Inactivo") aparece al tocarlo en un popover con `aria-label`; el ancho se controla con la variable CSS `--monitor-col` (cabecera, filas, indicador de hora y ancho minimo de la rejilla) y en escritorio (`sm` y superiores) no cambia (#444)
- Landing publica (`/`): se eliminan las referencias a "Pide una demo", el formulario de contacto (`contact-form.tsx` y su test) y la seccion `#contacto`, sustituyendolos por los CTA "Crear cuenta gratis" (`/register`) y "Acceder" (`/login`) en cabecera, hero y cierre, manteniendo un canal de contacto por correo (`mailto:hugo@vesotel.com`) en modulos, cierre y la calculadora de precios para mas de 50 monitores, con enlaces de planes a `/register` y textos de pasos/FAQ actualizados al alta autonoma (#400)
- Capturas de la landing (`panel-responsable`, `calendario-equipo`, `parte-diario`, `facturacion` y `panel-monitor-movil` en `frontend/public/landing/`) regeneradas con la empresa Demo y el shell movil actual, manteniendo nombre, formato webp y dimensiones (#424)
- Listado de auditoria del administrador de plataforma (`GET /api/v2/admin/audit-logs` y `/admin/audit-logs`): resuelve y devuelve `target_email` junto a `actor_email` en una unica consulta por pagina y muestra el correo del usuario objetivo en la tabla (con el UUID como alternativa si el usuario ya no existe y `-` sin objetivo) (#403)
- Documentacion de la cache Redis de acceso: se deja constancia de que la retirada prevista en P11 queda descartada/aplazada por decision del responsable y que la cache sigue en uso en `backend/access_cache.py` (TTL 60 s, clave `access:<user>:<company>`), `load_company_facts` (`backend/routers/deps.py`, lectura/escritura antes de BD con respaldo en BD si Redis falla o no hay dato y sin cachear empresas inexistentes) e invalidacion en `company_repository.py` y `company_member_repository.py`; se alinean `docs/decisiones/ADR-0003-autenticacion.md`, `docs/decisiones/ADR-0011-rate-limit.md`, `docs/dominio/acceso.md` (R-ACC-03, R-ACC-21, R-ACC-22 vigentes y R-ACC-79 retirada), `docs/dominio/membresia.md` (R-MEM-08), `docs/producto/revision-base.md` (P11), `docs/producto/dossier-producto.md` y `docs/legal/acceso-administrador-plataforma.md`, sin cambios de codigo (#397)
- Feed iCal de turnos (`GET /api/v2/calendar-feed/{token}.ics`): `SUMMARY` de cada evento usa la etiqueta legible del tipo de turno (`worklog_definitions`) de la empresa del token en lugar del codigo interno, manteniendo el codigo como alternativa si falta la definicion o la etiqueta y conservando `DESCRIPTION` (#375).
### Corregido

- Avisos al equipo (`/manager/notifications`): en modo suplantacion (`isReadOnlyView`) se muestra "En modo suplantación (solo lectura) no se pueden enviar avisos." en lugar del mensaje de rol de manager; el bloqueo del envio y el mensaje para usuarios sin rol de manager ni administrador de plataforma no cambian (#341)
- Preferencias de avisos push (`/profile`): con horas de silencio guardadas se muestra el boton "Quitar horas de silencio" junto a los campos de silencio (area tactil minima de 44 px) para vaciar inicio y fin y guardar `quietHours: null`; sin horas guardadas el boton no aparece y se mantiene la validacion actual (#384)
- Panel de ayuda (`HelpButton`): los botones "Preguntar al asistente" y "Ver tutorial" se agrupan en un contenedor vertical con separacion entre si y respecto al texto superior (`flex flex-col gap-3 pt-4`), tanto en la hoja movil como en el panel lateral de escritorio y en `/help` (#369)
- Selector de contexto (`ScopeSelectionDialog`): para usuarios que no son administradores de plataforma, la tarjeta de la empresa activa muestra el boton deshabilitado "Empresa activa" con un check en lugar de "Entrar" y pulsarla no llama a `switchScope` ni recarga la pantalla; las demas empresas mantienen "Entrar" y la vista de administrador de plataforma no cambia (#354)
- Frontend: se fija `legacy-peer-deps=true` en `frontend/.npmrc` (por los conflictos de `peerDependencies` de `react-day-picker@8.10.1` y `vaul@0.9.9` con React 19.2.0) y se retira la bandera `--legacy-peer-deps` de `frontend/Dockerfile` (copiando `.npmrc` en la etapa `deps`) y `.github/workflows/ci.yml` para que `npm ci` funcione sin banderas en CI, Docker y desarrollo local (#398)

## [1.0.0] - 2026-12-10

### Tipo de Cambio SemVer

- **MAJOR**: primera version estable (1.0.0). Incluye notificaciones push, reportes de soporte, acceso con Google, asistente y 11 migraciones. Incluye cambios incompatibles de API: se retiran las rutas v1 `/api/token`, `/api/verify-2fa`, `/api/users`, `/api/modules...`, `/api/auth/switch-scope`, `/api/admin/impersonate` y `/audit-logs` (sustituidas por `/api/v2/...`), y los campos de `/v2/admin/audit-logs` pasan a `snake_case`.

### Anadido

- Listado de reportes de soporte para el administrador de plataforma en `/admin/support-reports` y endpoints `GET /api/v2/admin/support-reports`, `GET /api/v2/admin/support-reports/{id}` y `PATCH /api/v2/admin/support-reports/{id}` (paginado, filtros por estado y tipo, panel de detalle, cambio de estado entre `nuevo` y `resuelto` con auditoria `support_report.status_changed` y entrada en el menu de administracion) (#359)
- Alta de impuestos propios en el perfil de una empresa autonoma: el editor de impuestos de `/profile` ofrece "Añadir impuesto" (nombre y porcentaje, tambien cuando la empresa no tiene impuestos), lo guarda como override del miembro, valida nombre no vacio, sin duplicados y de hasta 50 caracteres, porcentaje entre 0 y 100 y suma efectiva de hasta 100 %, y no aparece en empresa gestionada (R-TAR-08, R-TAR-16) (#356)
- Paso de instalacion en iPhone integrado en el tutorial de bienvenida (instrucciones para Safari o aviso para abrir en Safari desde otros navegadores de iOS, oculto en Android, escritorio y modo standalone), con registro propio de visto por usuario en localStorage (`install-guide-seen:<userId>`) para mostrarlo una vez tambien a quienes ya completaron el tutorial anterior, y boton "Instalar en iPhone" en el menu Mas (grupo Ayuda) que abre el tutorial en ese paso (#363)
- ADR-0014 con el contrato de errores entre backend, gateway y frontend: cuerpo `{"error": {"code", "message", "fields", "request_id"}}`, catalogo inicial de codigos con mensaje en espanol, tratamiento por estado (401, 403, 404, 409, 422, 429, 5xx, red y timeout), que ve cada rol y que va solo a logs, JSON de 429, 502 y 504 en Nginx, compatibilidad transitoria con `detail`, toast de shadcn como unica libreria y lista de issues de implementacion (`docs/decisiones/ADR-0014-contrato-de-errores.md`) (#364)
- Boton para mostrar u ocultar la contrasena en las pantallas de inicio de sesion (`/login`) y registro (`/register`) mediante el componente reutilizable `PasswordInput` (`frontend/src/components/ui/password-input.tsx`), oculto por defecto y accesible por teclado y movil (#352)
- Perfil (`/profile`) separado en dos bloques con cabecera propia y texto de ambito: "Mi cuenta" (afecta a todas tus empresas: datos personales, contrasena, verificacion en dos pasos y "Notificaciones" con permiso y dispositivos de la cuenta) y "En <empresa activa>" (solo esta empresa, oculto sin empresa activa: "Preferencias de avisos", "Calendario de turnos" y "Tarifas de la Empresa"), sin desborde horizontal a 390 px y documentado en `docs/producto/mapa-de-pantallas.md` (#370)
- Ajustes de avisos de turno en la pestana Configuracion de `/admin/companies/[companyId]`: el administrador de plataforma actuando puede ver y editar la configuracion reutilizando `NotificationSettings`; en vista de solo lectura (`isReadOnlyView`) el bloque no se monta ni consulta el backend, y si la empresa no tiene activo el modulo `push_notifications` se informa del modulo ausente en lugar de mostrar un error generico (#372)
- Calendario y lista de turnos del worker para movil (con `useMobileLayout`): en `/calendar`, cuadricula compacta del mes con marcas en los dias con turnos, panel inferior con `WorkLogCard` del dia seleccionado y hoja de detalle `WorkLogDetailSheet`; correccion del desborde horizontal en las vistas de mes, semana y dia a 390 px con barra de controles en dos filas, vista semanal legible (`listWeek`) y objetivos tactiles de al menos 44 px. En `/list`, lista de turnos con `WorkLogCard` ordenados por fecha sin tabla ni scroll horizontal, filtros por tipo y rango de fechas (sin filtros de cobro) y hoja de detalle; se ocultan en movil los botones textuales "Add Work Log" y "Anadir registro" (sustituidos por el "+" de la barra inferior), manteniendo el escritorio sin cambios y usando `slate-900` como primario segun `docs/frontend/design.md` (#303)
- Parte diario por monitor en la vista `Dia` de `/manager/calendar`: nuevo componente `DayTimeline` (`frontend/src/components/work-log-calendar/day-timeline.tsx`) con monitores en el eje vertical, jornada configurable (por defecto 6 a 22) en el horizontal, subfilas para turnos solapados, recorte de cruces de medianoche, franja "Todo el dia" para turnos sin horas, color por monitor, importes solo para manager y PA, indicador de hora actual, apertura de `WorkLogDetailsDialog` al pulsar una barra y de `ManagerAddWorkLogDialog` con monitor y hora al pulsar un hueco; `Semana`, `Mes` y `Lista` siguen en FullCalendar sin `timeGridDay` (#335)
- Script idempotente de datos de prueba para la empresa Demo (`backend/scripts/seed_demo_data.py`): crea 12 monitores `worker` con tarifas y tipos en las tres unidades (`hours`, `days`, `fixed`) y turnos en dos meses (con solapes y cruce de medianoche) calculados mediante `CreateWorkLogUseCase`, con contrasenas aleatorias en ejecucion, modo `--dry-run`, bloqueo si `ENVIRONMENT` es `production` o `prod` y guia en `docs/operaciones/datos-de-prueba.md` (#334)
- Mapa de pantallas del asistente de ayuda: nuevo `docs/producto/mapa-de-pantallas.md` (ruta, nombre en el menu de escritorio y movil, rol y datos de cada pantalla, y diferencias entre empresa gestionada y autonoma), anadido a la lista cerrada de `markdown_knowledge.py`, y regla en `SYSTEM_PROMPT_BASE` para citar solo pantallas y rutas de la documentacion (#328)
- Logo de Google (la G multicolor, SVG inline en `frontend/src/components/auth/google-icon.tsx`, oculto a lectores de pantalla) a la izquierda del texto en el boton "Continuar con Google" de las pantallas de inicio de sesion, registro y aceptacion de invitacion; texto y comportamiento del boton sin cambios (#320)
- Guia de identidad visual `docs/frontend/design.md`, extraida del escritorio: colores con clase Tailwind y hex, tipografia, radios, sombras, botones, tarjeta de metrica, reglas del movil, prohibiciones y decisiones abiertas; indexada en `docs/README.md` (#316)
- Pantalla del asistente de ayuda rehecha como chat y acceso reubicado: `/help` muestra un historial con burbujas diferenciadas, mensaje de bienvenida con "¿En que puedo ayudarte?" y tres preguntas de ejemplo, un unico campo de entrada (Enter envia, Mayus+Enter salto de linea) con boton de enviar y estado de carga. La entrada "Ayuda" se retira del menu lateral y el acceso pasa al panel del boton flotante de ayuda ("Preguntar al asistente", junto a "Ver tutorial"); el tutorial incluye un paso que lo senala (#310).
- Dashboard del worker para movil (con `useMobileLayout`): componente reutilizable `WorkLogCard` (hora de inicio y fin o fecha a la izquierda; estado en empresa gestionada o importe en autonoma a la derecha, chips verde, ambar e indigo) y hoja inferior de detalle del turno con los campos del dialogo de edicion y acciones de editar y borrar solo con permiso. Empresa gestionada: "Clases de hoy" y dos metricas (horas de la semana, clases del mes) sin importes. Empresa autonoma: cuatro metricas compactas (horas del mes, turnos, cobrado, pendiente) y los ultimos 5 turnos como tarjetas; sin tabla, sin scroll horizontal y sin analitica en movil. La API no trae estado de pago, asi que cobrado y pendiente se derivan de la fecha del turno (hecho o futuro). Capturas Playwright en 390x844. Escritorio sin cambios (#302).
- Shell movil con barra de navegacion inferior: con la pantalla vertical y menor de 1024 px (hook unico `useMobileLayout`) desaparecen la barra lateral y el drawer y aparecen una cabecera compacta `indigo-700` con avatar y una barra inferior fija (Inicio, Calendario, boton "+" solo con permiso de crear partes, Turnos y Mas) con zona segura y objetivos tactiles de 44 px; la hoja "Mas" reune perfil, informes, ayuda y asistente, cambio de rol o empresa, soporte y cierre de sesion, y las entradas de manager y admin. El boton de ayuda y los avisos quedan por encima de la barra, el menu del worker pasa a espanol (Inicio, Turnos, Calendario), `?nuevo=1` abre el dialogo de nuevo parte en ambos calendarios y se anade Playwright (`npm run test:e2e`, capturas en 390x844 y 844x390, fuera del CI obligatorio; guia en `docs/frontend/e2e-movil.md`). Escritorio sin cambios (#301).
- Preferencias de notificaciones push por usuario (F4 de #60): tabla propia `push_preferences`, una fila por membresia (migracion `6a1d0c9e3b52`, que anade ademas `deliver_after` y `expires_at` a `notification_events`; `CompanyMember.settings` no se toca), con `GET` y `PUT /api/v2/companies/{company_id}/push-preferences/me` (aviso de turno y difusiones por separado, horas de silencio con zona horaria, opt-in desactivado por defecto con fecha de consentimiento y de baja; 403 en "ver como"). El despachador respeta las preferencias: un aviso generado en horas de silencio se aplaza hasta que termina el silencio y se descarta si ya ha caducado (por ejemplo, turno ya empezado). Nuevo recordatorio `work_log_reminder` 60 minutos antes del inicio del turno, sin duplicados, generado por un bucle periodico en `lifespan`. Seccion "Preferencias de avisos" en el perfil con baja en un clic e invitacion tras el primer login (#99).
- Contadores de entrega de notificaciones push por empresa (F5 de #60): `GET /api/v2/admin/companies/{company_id}/notification-stats` (solo PA, rango maximo de 90 dias, por defecto los ultimos 30) devuelve eventos enviados, fallidos, descartados y pendientes, desglose por tipo y suscripciones activas y dadas de baja, sin texto de mensajes ni claves de suscripcion; nueva pantalla `/admin/notifications` con tasa de entrega (#100).
- Difusion del manager por Web Push (F3 de #60): `POST /api/v2/companies/{company_id}/notifications/broadcast` envia un aviso a todo el equipo o a una seleccion de miembros activos (solo manager y PA, nunca en "ver como"; 422 si algun destinatario no es miembro activo o la `url` no es una ruta relativa; 429 por encima de 10 difusiones por empresa y hora, con contador en Redis), con auditoria `notification.broadcast` (actor, empresa y numero de destinatarios, sin el texto). Funcion protegida por el modulo `push_notifications` (migracion `5a8e2c1f9d07` que lo da de alta y suscribe a las empresas existentes; las empresas nuevas lo reciben al crearse; sin el modulo tampoco se generan los avisos de turno) y pantalla "Avisos al equipo" en el menu del manager (#98).
- Panel de consumo del manager e informe mensual de uso del PA (parte 3 de 3 de #147): `GET /api/v2/companies/{company_id}/usage` devuelve al manager el plan, los adicionales, el pico y el importe previsto del mes en curso (sin limites crudos ni ajustes de plataforma) y `GET /api/v2/admin/usage-report?month=YYYY-MM` devuelve al PA una fila por escuela con plan, mes activo y pico de monitores y responsables. En el mes en curso el pico es el maximo entre el guardado y los miembros activos ahora; en meses pasados sin dato es `null`. Panel en la pantalla de facturacion del manager y pagina "Informe de uso" con selector de mes en `/admin` (#281).
- Feed de calendario iCal con los turnos de cada worker, uno por membresia: tabla `calendar_feed_tokens` (migracion `b7e1a0d1001e`, token guardado solo como SHA-256), `GET /api/v2/calendar-feed/{token}.ics` sin sesion (turnos propios de esa empresa de 3 meses atras a 12 adelante, sin importes ni `extra_data`, 404 uniforme si el token no vale o el usuario, la membresia o la empresa estan inactivos), `GET`, `POST` y `DELETE /api/v2/me/calendar-feed` para consultar, crear o regenerar y revocar el enlace de la empresa activa (403 en "ver como" y suplantacion, auditoria `calendar_feed.token_created` y `calendar_feed.token_revoked`), zona `calendar_feed_zone` y location sin log de acceso en el gateway, redaccion del token en los logs del backend y seccion "Calendario de turnos" en el perfil (#128).
- Cuenta ligada al identificador estable de Google: columna `users.google_sub` (unica y nula, migracion `b7e1a0d1001d`). El alta con Google guarda el `sub`, una cuenta existente sin `sub` lo guarda en su primer acceso valido y un acceso con otro `sub` para el mismo correo, o con un `sub` ya ligado a otra cuenta, se rechaza con `google_error=google_account_mismatch` (#272).
- Pico mensual de uso y limites del plan con aviso (parte 2 de 3 de #147): tabla `company_monthly_usage` (migracion `b7e1a0d1001c`) con el maximo de monitores y responsables activos a la vez en cada mes natural, que suben el alta, la reactivacion, la aceptacion de invitacion y el cambio de rol. En Pista Verde y Pista Azul superar los incluidos ya no bloquea: responde 409 con el coste adicional del mes, el pico previsto y, si sale mas barato, la sugerencia del plan superior (coste total real con monitores y responsables), y se permite reenviando `confirm_over_limit: true` con auditoria `member.over_limit_confirmed`; el aviso al invitar cuenta las invitaciones pendientes como coste previsto y aceptar la invitacion no bloquea. Pista Roja bloquea el monitor 51 y remite a Pista Negra; los planes personalizados bloquean como antes. Dialogo de aviso con importe y confirmacion al invitar, anadir y reactivar miembros (#280).
- Avisos de turno por Web Push (F2 de #60): un manager o PA que asigna, cambia o cancela el turno de un worker genera un evento en la bandeja `notification_events` (tablas `notification_events` y `company_notification_settings`, migracion `b7e1a0d1001b`), enviado fuera de la peticion con `BackgroundTasks` detras de un puerto de cola, con reintentos acotados, baja de suscripciones muertas (404 o 410), email de respaldo opcional para turno asignado y cancelado, y limpieza oportunista de eventos de mas de 90 dias. Cada empresa configura modo (automatico o manual), email de respaldo y plantillas por tipo con variables cerradas (`{empresa}`, `{tipo}`, `{fecha_inicio}`, `{fecha_fin}`) mediante `GET` y `PUT /api/v2/companies/{company_id}/notification-settings` (solo manager y PA, nunca en "ver como", con auditoria `notification_settings.updated`) y una seccion en la configuracion del manager (#97).
- Tope global de procesos `claude` simultaneos del asistente de ayuda: semaforo en memoria por proceso uvicorn, configurable con `ASSISTANT_MAX_CONCURRENCY` (defecto 4); al agotarse responde 503 sin esperar, el hueco se libera tambien en timeout, error o salida excesiva, y el proceso se termina si la peticion se cancela (#268).
- Meses activos e inactivos por empresa fijados por el PA (parte 1 de 3 de #147): tabla `company_plan_months` (migracion `b7e1a0d1001a`), endpoints `GET /api/v2/admin/companies/{company_id}/plan-months` y `PUT /api/v2/admin/companies/{company_id}/plan-months/{month}` (una fecha que no es dia 1 se normaliza al dia 1 de su mes), evento de auditoria `company.plan_months_changed` y selector de meses en la configuracion de la empresa del panel de administracion (#279).- Suscripcion de dispositivos a Web Push (F1 de #60): contexto `backend/src/push`, tabla `push_subscriptions` (migracion `b7e1a0d10019`), endpoints `GET /api/v2/push/vapid-public-key`, `POST` y `GET /api/v2/push/subscriptions`, `DELETE /api/v2/push/subscriptions/{id}` y `POST /api/v2/push/test`, con validacion del `endpoint` contra servicios de push conocidos (anti SSRF); manejadores `push` y `notificationclick` en `sw.js` (solo abre rutas relativas del propio origen), seccion "Notificaciones" en el perfil y baja de la suscripcion del dispositivo al cerrar sesion. Nota de despliegue: las variables `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_SUBJECT` deben existir en dev y prod antes de desplegar; generarlas una sola vez con `scripts/generate_vapid_keys.py` (rotarlas invalida todas las suscripciones) (#96).
- Limite de peticiones por usuario al asistente de ayuda: `POST /api/v2/assistant/ask` cuenta por `user_id` autenticado con Redis (por defecto 10 por minuto y 100 por dia, configurables con `ASSISTANT_RATE_LIMIT_PER_MINUTE` y `ASSISTANT_RATE_LIMIT_PER_DAY`); al superarlo responde 429 con `Retry-After` y, si Redis no responde, cierra con 503 para no disparar el coste (#253).
- Fuentes de conocimiento del asistente de ayuda: `MarkdownKnowledgeSource` sustituye a la fuente vacia y devuelve, por palabras clave y rol, fragmentos acotados (numero y tamano) de `docs/dominio/*.md`, `docs/glosario.md` y `docs/planes-y-precios.md`, con lista cerrada de ficheros; las reglas "objetivo" se marcan como no implementadas y las acciones exclusivas de otro rol llevan advertencia. Los documentos se empaquetan en la imagen con `scripts/empaquetar_conocimiento.sh` (workflows de build) y en dev se montan en `/app/knowledge`; directorio configurable con `ASSISTANT_DOCS_DIR` (#252).
- CLI `claude` en la imagen del backend (version fijada, binario nativo copiado desde una etapa `node:22-slim`) y guia `docs/operaciones/asistente.md`: token de suscripcion por variable de entorno de Komodo, limites de la suscripcion y paso a API key; sin credencial el asistente sigue respondiendo 503 (#255).
- Registro visible en el portal: enlace "Crear cuenta" en el login, pantallas `/register` (con aceptacion expresa de terminos y privacidad) y `/verify-email` (con reenvio), aviso de cuenta sin verificar con reenvio en el login, registro desde el enlace de invitacion y alta y entrada con Google (`GET /api/v2/auth/google/start` y `/callback`, `authlib`): Google cuenta como correo verificado, crea la empresa autonoma con el mismo caso de uso del alta publica, solo enlaza cuentas existentes ya verificadas y respeta suspension y 2FA. Nuevas variables `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` y `GOOGLE_OAUTH_REDIRECT_URI` (sin ellas, 503 solo en Google) (#202).
- Frontend del asistente de ayuda: entrada "Ayuda" en el menu de worker, manager y administrador de plataforma y pagina `/help` con el chat "Asistente de ayuda" (sin persistencia, `history` acotado a 10 turnos, respuesta como texto plano, avisos de error, 429 con tiempo de espera y 503) y cliente `askAssistant` en `lib/api/v2/assistant.ts` (#254).
- Frontend de reportes de soporte: entrada "Soporte" en el menu de usuario con dialogo de reporte manual, boton "Enviar a soporte" en los avisos de error de servidor (5xx y fallo de red) desde el interceptor de `api.ts`, y en los error boundaries de React; el detalle tecnico solo lleva endpoint, metodo, estado, mensaje y `X-Request-ID` (#94).
- Backend del asistente de ayuda: contexto `assistant` con puerto intercambiable, adaptador que invoca `claude -p` sin herramientas ni shell, rol resuelto desde BD y `POST /api/v2/assistant/ask` (sesion obligatoria; 503 si `ASSISTANT_PROVIDER` no esta configurado). Decision en ADR-0013 (#251).
- Backend de reportes de soporte: `POST /api/v2/support/reports` (autenticado, empresa y usuario del token, limite de 5 reportes por usuario y hora), tabla `support_reports` (migracion `b7e1a0d10018`), aviso por correo a la nueva variable `SUPPORT_EMAIL` y middleware `X-Request-ID` (cabecera en toda respuesta, cuerpo de los errores 5xx y logs) (#59).
- Anti-abuso del registro publico y del reenvio de verificacion: zona propia en el gateway por IP real (5 por minuto), limite de 3 por hora por correo normalizado con Redis (429 con `Retry-After`, igual exista o no el correo), cierre con 503 sin crear nada si Redis cae y rechazo generico de dominios de correo desechables con una lista versionada en el repo; el contador de Redis queda como puerto reutilizable para #93 (#201).
- Base PWA con identidad propia: manifest "Clases Vesotel", iconos generados desde el triangulo de Vesotel (`scripts/generate_pwa_icons.sh`), `sw.js` minimo sin cache ni push, cabeceras de gateway para `/sw.js` y `/manifest.webmanifest`, y pantalla guiada de instalacion y permiso por plataforma (F0 de #60) (#95).
- Alta publica con correo y contrasena (`POST /api/v2/auth/register`), creacion transaccional de empresa autonoma propia con tres tipos de turno iniciales y membresia `worker`, confirmacion de correo por enlace de un solo uso de 24 h (`POST /api/v2/auth/verify-email`), reenvio uniforme (`POST /api/v2/auth/resend-verification`) y bloqueo 403 en login hasta verificar el correo (oculto en el frontend hasta el PR 3) (#200).
- Tutorial guiado de bienvenida por rol (administrador de plataforma, manager y trabajador): se lanza la primera vez que el usuario entra en cada navegador, se puede saltar en cualquier paso y se relanza desde "Ver tutorial" en el panel de ayuda (#192).
- Boton de ayuda siempre visible en el area autenticada: abre un panel con la lista "En esta pagina puedes:" segun la ruta y el rol activo (#181).
- Backup automatico antes de migrar: el servicio `migrate` hace un `pg_dump -Fc` validado con `pg_restore --list` cuando hay migraciones pendientes y falla (sin arrancar `backend`) si el volcado falla. En prod va a `${BACKUP_DIR}/pre-migrate/`; en dev es temporal. Nueva variable obligatoria `DEPLOY_ENV` (`prod` o `dev`) en cada stack (#189).
- Dialogo de aviso del plan al cambiar el rol de un miembro (pantallas de empresa y de usuario del administrador de plataforma) y al dar de alta un usuario con empresa: el 409 `plan_limit_confirmation_required` abre `PlanLimitWarning` y al confirmar se reenvia con `confirm_over_limit: true`. `POST /api/v2/admin/users` acepta `confirm_over_limit` y lo aplica a la comprobacion previa y al alta de la membresia. El interceptor deja de mostrar el toast "Conflicto" con ese codigo y lo mantiene en `plan_hard_limit` y en los 409 sin `plan_limit` (#288).

### Cambiado

- Boton de guardar tarifas deshabilitado cuando no hay cambios sin guardar (`formState.isDirty`) y restablecido tras guardar con exito en `/profile` ("Guardar Tarifas"), `UserRatesEditDialog` ("Guardar Cambios") y las fichas de usuario de administrador y manager ("Actualizar Configuración"), normalizando inputs numericos y overrides vacios de empresa para que revertir manualmente un campo vuelva a deshabilitarlo (#357).
- Menu movil "Mas", perfil, tutorial y boton de ayuda: la hoja "Mas" agrupa las entradas con encabezados y separadores en Secciones, Cuenta (Perfil, Cambiar contexto), Ayuda (Ayuda que abre el tutorial, Asistente hacia `/help`, Soporte, Informacion legal) y Sesion (Cerrar sesion con estilo propio), todas con icono y altura tactil minima de 44 px; la pantalla de perfil deja de mostrar "Logout" en modo movil (se mantiene en escritorio); el tutorial con `useMobileLayout` sustituye las referencias al menu lateral por pasos anclados a la barra inferior y al menu "Mas"; y el boton flotante de ayuda se oculta mientras haya un dialogo u hoja Radix abierta (#327).
- Tests: la contrasena por defecto de `make_user` y las contrasenas de los tests se generan al ejecutar en lugar de ser literales (#262).
- Backend: se retira `crud.py` y los esquemas legacy; todo el backend de negocio vive en capas y en la API v2 (sin cambio de comportamiento) (#235).
- Calendario: se sustituye el componente propio por FullCalendar con solo paquetes MIT (sin licencia Premium). `/manager/calendar` arranca en vista de dia como parte diario por monitor, nueva `/daily-report` de solo lectura y sin importes para el worker (modulo `worker_daily_report`), y se eliminan `event-calendar/`, `/manager/daily-reports` y las matrices duplicadas (#247).
- Empresa: el dashboard del manager pasa a un caso de uso y a la API v2 (sin cambio de comportamiento) (#233).
- Auditoria: la consulta y la purga de los registros pasan a casos de uso y a la API v2 de administracion (sin cambio de comportamiento). Los campos de `/v2/admin/audit-logs` pasan a `snake_case` y se retiran las rutas `/audit-logs` de v1 (#234).
- Turnos: el calculo de importes y tarifas pasa a un servicio de dominio (sin cambio de comportamiento) (#230).
- Reorganizacion interna de `backend/src/` por contexto (ADR-0006), sin cambios de comportamiento ni de API (#239).
- Turnos: alta, alta masiva, edicion, recalculo y borrado pasan a casos de uso y a la API v2 (sin cambio de comportamiento) (#231).
- Modulos y billing: catalogo, suscripciones y guardia de modulo pasan a casos de uso y a la API v2 (sin cambio de comportamiento); se retiran las rutas `/api/modules...` en favor de `/api/v2/modules...` y `/api/v2/admin/modules...` (#229).
- Acceso: el cambio de empresa activa y la suplantacion pasan a la API v2 y a casos de uso; se retiran `/api/auth/switch-scope` y `/api/admin/impersonate` (#199).
- Acceso: login, 2FA, sesiones y contrasena olvidada pasan a la API v2 y a casos de uso; se retiran las rutas `/api/token`, `/api/verify-2fa`, etc. (#198).
- El ajuste bruto/neto (`is_gross`) pasa de cada tipo de turno a un unico valor por miembro (`company_members.is_gross`); los miembros nuevos reciben `default_is_gross` de la empresa. La migracion pasa al `default_is_gross` de la empresa a los miembros con bruto/neto mezclado y deja un `member.rates_changed` en la auditoria; `python3 -m scripts.repair_member_is_gross` queda para revisarlo antes en modo consulta (#116).
- El flujo de issues deja de usar el Project: el estado se deduce de worktrees, PR abiertos y la label `listo`, y se elimina `scripts/project-estado.sh` (#185).
- Se retiran los esquemas legacy `UserCompanyRate` de `backend/schemas.py` y el reexport de compatibilidad de `routers/v2/schemas.py`; los routers de miembros importan de `routers.v2.member_schemas`. Sin cambio de API ni de comportamiento (#188).
- Usuarios: la gestion de usuarios pasa a la API v2 y a casos de uso; se retira `/api/users` (rutas en `/api/v2/me`, `/api/v2/users/{id}` y `/api/v2/admin/users`, cuerpos en `snake_case`) y las invariantes del PA pasan a un servicio de dominio. El limite de tasa de `change-password` y `reset-password-email` sigue aplicandose en las rutas nuevas (#197).
- Membresias: limite de miembros, alta y consultas de rol pasan a casos de uso. Unico cambio de comportamiento: el alta de usuario con empresa desde `POST /users` ahora registra la auditoria `MEMBER_ADDED` (#196).
- El panel de ayuda explica ahora, en las paginas de uso diario de worker, manager y administrador, para que sirve la pagina, como se hace cada accion y cuando algo puede no aparecer segun el rol o el modo gestionado; `HelpEntry` admite los campos opcionales `summary` y `notes` (#206).
- Turnos: listados, resumen, informes, billing-summary y parte diario pasan a casos de uso y a la API v2 (sin cambio de comportamiento) (#232)

### Corregido

- Calendario y lista moviles (`/calendar`, `/list`): en empresas sin ningun tipo `hours` activo se oculta la vista horaria `timeGridDay` en movil (dejando `Mes` y `Semana`), los eventos sin descripcion muestran la etiqueta de `worklogDefinitions` en lugar de la clave interna, la `queryKey` de turnos en `/calendar` incluye `activeCompanyId` para aislar la cache entre empresas, y la lista movil filtra por solape de fechas y oculta chips de tipos inactivos sin turnos (#340)
- Dashboard movil: las tarjetas del mes (horas, turnos, ingresos neto y bruto, dias de actividad, clases del mes en empresa gestionada) salen de `GET /api/v2/work-logs/summary` y ya no se suman en cliente sobre 100 filas. El resumen separa el volumen por unidad (`totals.total_hours` solo turnos `hours`, nuevos `total_days` para `days` y `fixed_count` para `fixed`, y `unit` en `by_type`) y `unique_days` expande los rangos de turnos `days` acotados al rango consultado; la tarjeta "Días trabajados" aparece si hay turnos por dias (#339)
- Mapa de pantallas del asistente: la seccion "Perfil (ruta /profile)" se acorta a 800 caracteres o menos sin perder rutas ni bloques, y el test `test_secciones_con_ruta_caben_en_800_caracteres` vuelve a pasar (#385).
- Selector de tarifa neta o bruta sin interruptor ambiguo: el componente compartido RateModeField muestra el estado actual como texto fijo ("Tarifa neta (sin deduccion)" o "Tarifa bruta (se descuentan los impuestos)") y debajo el boton de accion ("Cambiar a tarifa bruta" o "Cambiar a tarifa neta") en /profile, el dialogo de edicion de tarifas de usuario y las fichas de usuario de admin y manager, sin cambios en el payload isGross (#355)
- Alta de turnos: si la empresa activa no tiene ningun tipo de turno activo, el boton "+" del movil y las acciones de creacion del dashboard desaparecen, y los formularios de alta (`WorkLogForm`, `UserCreateWorkLogDialog`, `ManagerAddWorkLogDialog`) muestran "Tu empresa aun no tiene tipos de turno" y no permiten enviar, en vez de asumir horas y enviar `type: "particular"` (HTTP 400). Con al menos un tipo activo no cambia nada (#338)
- Perfil en movil (`/profile`): la lista de dispositivos suscritos a notificaciones ya no ensancha la pagina con un `userAgent` largo; el contenedor de tarjetas pasa a `grid-cols-1`, la fila lleva `min-w-0` y el boton de eliminar mantiene 44 px (`min-h-11 min-w-11 shrink-0`), sin cambios en escritorio (#368)
- Lista movil (`/list`): los campos "Desde" y "Hasta" del filtro ya no se salen del ancho en iOS Safari; el grid usa columnas `minmax(0,1fr)` y los `input type="date"` llevan `max-w-full appearance-none`, manteniendo `min-h-11` y el filtrado por solape (#361)
- Calendario del manager (`/manager/calendar`): la leyenda de monitores pasa a chips con muestra de color y nombre abreviado que filtran la vista (comparten estado con el selector "Miembro" y se pliegan con "+n" a partir de 12); `Mes` limita a 3 turnos por celda con "+n mas", `Semana` agrupa los solapes con mas de 4 turnos y fija un ancho minimo por columna, y `Lista` muestra monitor, tipo e importe (solo manager y PA). Sin dependencias nuevas (#336)
- La sesion ya no se cierra al caducar el access token ni tras un deploy: ante un 401, el interceptor de `frontend/src/lib/api.ts` renueva la sesion con `POST /api/v2/auth/refresh-token` (una sola renovacion compartida entre peticiones concurrentes) y repite la peticion una vez; solo si la renovacion falla (refresh revocado, expirado, ausente o de una suplantacion) `AuthContext` cierra la sesion y redirige a `/login` (#349).
- Colores corporativos en la pestana Modulos del admin de plataforma: se sustituyen las clases `indigo` y `sky` por `slate` en `admin/modules/page.tsx`, `admin/modules/[moduleId]/page.tsx` y `ModuleCard.tsx` (botones primarios `slate-900`, anillos de foco `slate-500`, iconos, degradado y botones de accion), segun `docs/frontend/design.md` (#348).
- Teclado virtual en movil en hojas inferiores, formularios en pagina y shell: la cabecera queda fija, la barra inferior y el pie se ocultan al abrirse el teclado y el scroll se contiene en `main`; `AssistantChat` y `/help` ocupan el espacio flexible sin el calculo fijo de `12rem`; `SheetContent` (`side="bottom"`), `DialogContent` y `WorkLogDetailSheet` ajustan posicion y altura maxima al viewport visual con respaldo `dvh` y el campo enfocado se mantiene visible con `scrollFocusedFieldIntoView` en `useVisualViewport` (#337).
- Favicon de la pestana del navegador: `metadata.icons.icon` en `frontend/src/app/layout.tsx` vuelve a `/logo.webp` (como en `main`) para mantener la legibilidad en pestanas de escritorio; `apple-icon.png` y los iconos del manifiesto PWA no cambian (#332).
- Teclado virtual en movil en el chat del asistente y en los dialogos: nuevo hook `useVisualViewport` (`frontend/src/hooks/use-visual-viewport.ts`) sobre `window.visualViewport` (`resize` y `scroll`); `AssistantChat` ajusta su altura al viewport visual con respaldo `100dvh` y evita el desplazamiento vertical al abrir el teclado, y `DialogContent` limita su altura (`max-h-[calc(100dvh-2rem)]`, `overflow-y-auto`) y se recentra segun el viewport visual para hacer scroll interno (#326).
- La lista de turnos (`/list`) y los turnos del manager (`/manager/shifts`) pedian la ruta v1 retirada `/api/work-logs` y mostraban "Not Found"; ahora usan `GET /api/v2/work-logs` paginado (`getAllWorkLogs`) con la respuesta adaptada a camelCase, y con cero turnos se muestra el estado vacio (#325).
- Movil alineado con la identidad del escritorio (`docs/frontend/design.md`): el viewport declara `viewportFit: "cover"` para que la barra inferior respete la curva del iPhone; barra inferior mas grande (zona tactil de 64 px, iconos de 24 px, boton "+" de 56 px) con `main`, avisos y boton de ayuda recalculados; cabecera, avatar, pestana activa y boton "+" pasan de `indigo` a `slate-900`; se retiran "Cobrado" y "Pendiente" (el turno no tiene estado de pago): los chips de la tarjeta son "En curso", "Programado" y "Hecho", y el dashboard autonomo muestra horas, turnos e ingresos (neto) del mes y dias de actividad. Se sustituye tambien `indigo` por `slate` en `components/work-log/` (#317).
- Notificaciones push que no se activaban: nada registraba el service worker, asi que `navigator.serviceWorker.ready` no se resolvia nunca. El nuevo componente `SwRegister` registra `/sw.js` con scope `/` al cargar la zona autenticada, solo si el navegador lo soporta y hay contexto seguro, y las preferencias de avisos muestran "Las notificaciones necesitan HTTPS" cuando no lo hay en lugar de quedarse esperando; se corrige tambien el comentario desfasado de `sw.js` (#318).
- Acceso a paginas de manager: quien no tiene rol activo de manager ni es administrador de plataforma ya no ve `/manager/*` por URL directa; un guard comun (`manager/layout.tsx`) lo redirige a `/dashboard` sin cerrar sesion y con el aviso "No tienes acceso a esta página". El parte diario hace lo mismo ante un 403 (solo el administrador de plataforma ve el nombre del modulo), y la pantalla de inicio tras entrar o cambiar la contrasena se decide por el rol activo y no por ser manager en cualquier empresa (#307).
- Iconos de la PWA: `icon-192.png` e `icon-512.png` pasan a fondo transparente, y `icon-512-maskable.png` y `apple-icon.png` llevan fondo solido de marca `#002845` con la marca en blanco (Android maskable e iOS no admiten transparencia); regenerados con `scripts/generate_pwa_icons.sh` (#306).
>- Calendario (`/calendar`, `/manager/calendar`): el boton de vista activo vuelve a leerse (texto con `--primary-foreground`, el selector anterior perdia frente a FullCalendar) y el calendario ocupa el alto disponible de la pagina, sin hueco blanco debajo y con scroll interno en las vistas dia y semana (#309).
- Landing: la marca de la cabecera ya no se solapa con los botones a 320, 360 y 390 px (`min-w-0` y `truncate`; en pantallas estrechas solo queda visible "Acceder"), y las pantallas de perfil, parte diario e informes del worker apilan sus cabeceras y botones sin solapes en movil, con objetivos tactiles de 44 px (#304).
- Alta de usuario por el PA (`POST /api/v2/admin/users`): si falla la membresia (empresa inexistente o limite duro del plan) ya no queda un usuario sin membresia; el alta se revierte, el correo de bienvenida se envia solo despues de confirmar la membresia y un nuevo intento con el mismo correo ya no responde "Email already registered" (#295).
- El indicador "Guardando cambios..." de la configuracion de empresa ya no se solapa con el boton de ayuda: se desplaza a la izquierda del boton y sube su z-index (#205).
- Usuarios: `UpdateUserUseCase` y `SetUserStatusUseCase` releen al usuario objetivo con bloqueo `FOR UPDATE` dentro de las invariantes del administrador de plataforma para evitar lost updates y comprobaciones sobre snapshots previos (#215).
- La actualizacion de usuarios rechaza correos duplicados con 409 y guarda los emails normalizados en minusculas (#212).
- La lista de usuarios de administracion se ordena por fecha de creacion e identificador para paginar de forma determinista (#213).
- El boton de ayuda ya no tapa las acciones de la cabecera en escritorio: pasa a la esquina inferior derecha (#203).
- Usuarios: `PUT /api/v2/admin/users/{id}` ya no permite conceder el rol de administrador de plataforma (responde 422; degradar a `user` sigue permitido con R-ACC-30 a R-ACC-32) y los dialogos de administracion de usuarios dejan de ofrecer el rol `admin` (R-ACC-65) (#210).

### Seguridad

- Gateway: `GET /api/v2/auth/google/start` y `/callback` pasan a `auth_zone` (10 por minuto por IP, rafaga de 5, 429) en `nginx.conf` y `nginx.dev.conf`, para acotar las llamadas salientes a Google provocadas por `callback` con un `code` inventado (R-ACC-94) (#271).
- Acceso: `POST /api/v2/auth/logout` invalida tambien la sesion de respaldo del PA guardada durante una suplantacion: el `admin_access_token` pasa a la lista negra y se revoca la sesion del `admin_refresh_token`, ademas de borrar sus cookies (`R-ACC-52`) (#264).
- Acceso: `POST /api/v2/auth/logout` durante una suplantacion registra `impersonation.ended` una sola vez y pasa el access y el refresh de suplantacion a la lista negra durante la vida del refresh, de modo que un `stop-impersonation` posterior no vuelve a auditar; los tokens de suplantacion con `iat` anterior a la vida del refresh ya no sirven para `stop-impersonation` (401 sin otra sesion) ni se auditan (`R-ACC-67`) (#242).
- Acceso: `POST /api/v2/auth/forgot-password` envia el correo en segundo plano tras responder, para no revelar por tiempo de respuesta que correos existen (`R-ACC-89`); `POST /api/v2/auth/reset-password` con un token valido de un usuario ya borrado responde 400 con el mismo mensaje que un token invalido, en lugar de 404 (`R-ACC-88`) (#240).
- Acceso: `POST /api/v2/auth/forgot-password` responde siempre 200 uniforme aunque falle el envio del correo (antes 500, permitia enumerar usuarios); el login verifica contra un hash ficticio si el usuario no existe; el token de reset se reclama de forma atomica en Redis (`SET NX`, fallo cerrado) antes de cambiar la contrasena, y el restablecimiento revoca todas las sesiones activas en la misma transaccion (`R-ACC-88`, `R-ACC-89`); `logout` borra las cookies con `Secure`, `HttpOnly` y `SameSite=lax` (#224).
- Acceso: el PA no puede suplantarse a si mismo ni suplantar a otro PA (403, `R-ACC-87`); `POST /api/v2/auth/stop-impersonation` exige un access valido o un token de suplantacion firmado, revoca la sesion suplantada, pasa su access a la lista negra y borra las cookies con `Secure`, `HttpOnly` y `SameSite=lax`; `switch-scope` revoca la sesion antigua y crea la nueva en un solo commit; las invariantes del PA bloquean siempre el recuento de PA antes que la fila del objetivo (evita deadlocks y 409 falsos); `AuditLogPort.commit` pasa a abstracto (#227).
- Acceso: repetir `POST /api/v2/auth/stop-impersonation` con el mismo token ya no registra otro `impersonation.ended` (el access y el refresh de suplantacion pasan a la lista negra tras auditar, aunque hayan caducado); solo se restaura la sesion del PA si `admin_access_token` y `admin_refresh_token` son validos y pertenecen al PA del token de suplantacion; `POST /api/v2/auth/logout` borra las cookies con `Secure`, `HttpOnly` y `SameSite=lax`; las invariantes del PA repiten el recuento bloqueado antes de responder 409 si el objetivo paso a PA activo entre medias; los repositorios de usuarios y sesiones reutilizan `commit_or_rollback` (#237).
- Cambiar la contrasena propia (`POST /api/v2/me/change-password`) revoca el resto de sesiones activas del usuario en la misma transaccion, conservando la sesion actual identificada por la cookie `refresh_token` (`R-ACC-82`) (#214).

## [0.29.0] - 2026-11-28

### Tipo de Cambio SemVer

- **MINOR**: invitaciones por correo y gestion de workers por el manager, catalogo de modulos con suscripciones solo de empresa y limites de plan, auditoria con purga manual, claves RSA fijas obligatorias (#170), alineacion de acceso, turnos, tarifas y empresa con las reglas de dominio, y migraciones de esquema (`timestamptz`, `lower(email)`, integridad, indices e invitaciones). Incluye cambios incompatibles de API (retirada de `DELETE /modules/subscriptions/{sub_id}` y de las suscripciones de usuario, administracion bajo `/api/v2/admin/...`), que se publican como MINOR por estar en 0.x.

### Anadido
- El dashboard del manager recuerda por empresa el periodo y el rango personalizado elegidos en el navegador (#172)
- **Invitaciones por correo y gestion de workers por el manager**: nueva tabla `company_invitations` (migracion Alembic `b7e1a0d10014` con `token_hash` SHA-256, `email` en minusculas y caducidad `timestamptz` a 7 dias), flujo completo de invitacion (`GET/POST /v2/companies/{id}/invitations`, reenvio, cancelacion, previsualizacion y `POST /v2/invitations/accept` con respuesta neutra anti-enumeracion, verificacion de correo, limites del plan `R-MEM-24` y auditoria `member.invited`, `member.invitation_cancelled`, `member.added` y `member.reactivated`), reactivacion de membresias conservando el rol previo (`R-MEM-12`), habilitacion al manager para desactivar, reactivar y dar de baja solo `workers` de su empresa activa (`R-MEM-04`, `R-MEM-10`, `R-MEM-11`), bloqueo a `admin` de plataforma (`R-ACC-26`), seccion de invitaciones en gestion de equipo y pagina `/invitations/accept` (#139)
- **Auditoria (nuevas acciones y purga manual)**: emision de `user.status_changed` en activacion/desactivacion de usuario (`R-AUD-21`), registro de `impersonation.started` e `impersonation.ended` (`R-AUD-23`, `R-AUD-24`), registro de `user.platform_admin_granted` en `seed.py`, `dev_seed.py` y el comando `python3 -m scripts.grant_platform_admin` (`R-AUD-25`), y endpoints (`GET /audit-logs/purge-preview`, `POST /audit-logs/purge` y equivalentes en `/v2/admin`) mas flujo UI de purga manual con confirmacion en `/admin/audit-logs` dejando apunte `audit.purged` (`R-AUD-28`) (#143)
- **Evaluacion de librerias de calendario**: informe comparativo `docs/frontend/evaluacion-librerias-calendario.md` entre FullCalendar, Schedule-X, `@event-calendar/core` (vkurko) y el componente propio `frontend/src/components/event-calendar/` para `/manager/calendar` y `/daily-report` (`R-ACC-78`), indexado en `docs/README.md` (#144)
- **Modelo de cobro, planes y limites**: nuevo documento `docs/producto/cobros.md` (reparto portal/Odoo, flujo mensual, fases 0-4 y datos conocidos de Odoo), reglas `R-MOD-23` a `R-MOD-31` y actualizacion de `R-MOD-22` en `docs/dominio/modulo.md`, actualizacion de `docs/planes-y-precios.md` (C1, C2, C3, C5, C7, C8 y C11) y alta de las preguntas abiertas O29 y O30 en `docs/preguntas-abiertas.md` (#130)
- **Indices de BD**: migracion Alembic con los 6 indices faltantes (`work_logs(company_id, start_date)`, `work_logs(user_id, start_date)`, `company_members(company_id)`, `user_sessions(user_id)`, `module_subscriptions(company_id)` y `audit_logs(target_user_id)`) y alineacion de los modelos SQLAlchemy con los indices de `audit_logs` (#133)
- **Reglas de modulos**: `docs/dominio/modulo.md` con las reglas `R-MOD-01` a `R-MOD-22` segun la revision de base (catalogo, suscripciones solo de empresa, duplicados con 409, guardia de modulo, modulos efectivos, `billing`, `target_scope`, `price_monthly` y `settings.modules` retirados, planes comerciales); pregunta abierta O26 (lo vendido frente a lo implementado) y se alinean las filas de modulos del glosario (#70)
- **Reglas de tarifas**: `docs/dominio/tarifa.md` con las reglas `R-TAR-01` a `R-TAR-29` segun la revision de base (tarifa por miembro y tipo, bruto o neto por miembro, impuestos propios, liquidacion de un turno con ejemplos contrastados con los tests, pluses, importe manual y `price_type` retirados, billing basica); preguntas abiertas O27 y O28 y referencia a O17 (#69)
- **Reglas de turnos**: `docs/dominio/turno.md` con las reglas `R-TUR-01` a `R-TUR-34` segun la revision de base (empresa del turno, escritura segun modo de empresa, validaciones, importes guardados `gross_amount` y `net_amount`, importe manual retirado, recalculo con aviso, solapes con `warnings`, listados y agregados, parte diario); preguntas abiertas O23 y O24 (#68)
- **Reglas de membresia**: `docs/dominio/membresia.md` con las reglas `R-MEM-01` a `R-MEM-22` segun la revision de base (alta y baja por PA y manager, reactivacion sin cambio de rol, roles, estados, orden y lista de miembros, `CompanyMember.settings` retirada); se actualizan O8 y O10, se anade la pregunta O25 (tabla 5 de `logica-negocio-empresa.md` desactualizada) y se alinean R-ACC-24, R-ACC-55 y R-ACC-62 y el glosario (#67)
- **Reglas de auditoria**: `docs/dominio/auditoria.md` con las reglas `R-AUD-01` a `R-AUD-28` segun la revision de base (campos del evento, consulta solo para el PA, acciones vigentes contrastadas con `AuditAction`, acciones nuevas de suplantacion y concesion del rol de PA, acciones historicas de turnos); preguntas abiertas O20 a O22 (retencion, auditoria general de turnos y nombre de las acciones nuevas) (#71)
- **Reglas de empresa**: `docs/dominio/empresa.md` con las reglas `R-EMP-01` a `R-EMP-50` segun la revision de base (atributos, ciclo de vida, empresa gestionada y autonoma, suspension y contratos de `tax_config`, `worklog_definitions` y `settings`); preguntas abiertas O17 a O19; correcciones de glosario, `docs/dominio/README.md` y `revision-base.md` (T4 y configuracion por capas) (#66)
- Documentacion: ADR-0003 a ADR-0012 en `docs/decisiones/` con las decisiones de arquitectura vigentes (autenticacion, aislamiento multiempresa, matriz de permisos, estructura del backend, limites de lineas, API v1 y v2, modo de empresa, migraciones con paso previo, rate limit y soporte del PA); se actualiza el indice de `docs/README.md` y `CLAUDE.md` (#72)
- La aplicacion muestra la version desplegada (`vX.Y.Z`, `vX.Y.Z-dev.N` o `dev` en local) en el pie del layout autenticado, y `GET /health` devuelve tambien `version`; ambas se inyectan como build-arg `APP_VERSION` desde `deploy-dev` y `deploy-prod` (#58)

### Cambiado
- **Limpieza del editor JSON obsoleto**: eliminado `JsonEditor` y su test, ya sin uso desde la sustitucion de las pestanas de edicion por `ReadOnlyJsonButton` (#166)
- **Test de limites de lineas (ADR-0007)**: `backend/tests/test_limites_de_lineas.py` falla si un fichero de `backend/src/` o `backend/routers/` supera 300 lineas fuera de la lista de excepciones `backend/tests/limites_excepciones.json` (que solo puede encoger) o si una clase `*UseCase` supera 120 lineas; `routers/v2/admin.py` pasa a un paquete con un router por recurso (empresas, membresias, invitaciones, usuarios, modulos y auditoria) y `invitations.py` se parte en un fichero por caso de uso (ADR-0006), sin cambiar rutas ni comportamiento (#164)
- **Catalogo de modulos, suscripciones solo de empresa y limites de plan**: migracion Alembic `b7e1a0d10015` (actualizacion de `worker_daily_report` a `"Cuadrante compartido"`, alta de `push_notifications` inactivo, retirada de `billing`, eliminacion de suscripciones de usuario, `SubscriptionScope`, `user_id`, `scope`, `target_scope` y `price_monthly`, y endurecimiento `NOT NULL` + `CHECK` de `module_subscriptions.company_id`), bloqueo al suscribir o reactivar modulos inactivos (`R-MOD-05`), retirada del borrado fisico `DELETE /modules/subscriptions/{sub_id}` conservando filas `cancelled` (`R-MOD-09`), `GET /modules/me` restringido a las suscripciones de la empresa activa (`R-MOD-16`, `R-MOD-17`), y presets de planes comerciales (`pista_verde`, `pista_azul`, `pista_roja`, `personalizado`) en `PlatformSettings` y configuracion de empresa con control de limites en altas, reactivaciones, cambios de rol, `crud.join_company` e invitaciones (`R-MOD-22`) (#142)
- **Alineacion restante de Empresa con `R-EMP`**: `seed.py` y `dev_seed.py` crean la empresa inicial sin `tax_config` por defecto (`tax_config={}`) y las pantallas de administracion de empresas (`CompaniesPageClient.tsx`) e informe PDF corporativo (`CompanyPDFReport.tsx`) recorren los impuestos existentes sin asumir claves fijas (`R-EMP-37`); retirada de la busqueda por nombre `"Personal"` en `user-dialog.tsx` (`R-EMP-15`), verificacion y documentacion de inmutabilidad de clave en tipos de turno (`R-EMP-40`), y eliminacion de los constructores obsoletos `business-logic-builder.tsx` y `worker-ux-builder.tsx` (`R-EMP-45`, `R-EMP-48`) (#117)
- **Configuracion, tipos de turno y ajustes de empresa**: separacion entre `settings` de empresa (editable por manager y PA, con `default_is_gross`) y `platform_settings` (plan, limites y modulos, solo PA); eliminacion de `settings` en `CompanyReduced`, `fields` en `WorklogDefinition` y edicion JSON cruda en frontend; guardado sin cambios devolviendo 200 sin `audit_logs`; desactivacion, reactivacion y borrado seguro de tipos de turno con limpieza de `rates_config`; porcentajes de impuestos en 0-100 aceptando coma o punto decimal; y script idempotente `backend/scripts/create_personal_companies.py` para dotar de empresa propia a usuarios sin membresias (#138)
- **Auditoria (formato comun y limpieza de columnas heredadas)**: paso de `2fa_reset` a `record_audit` (`actor_user_id`, `target_user_id`) (`R-AUD-22`), retirada de escrituras de turnos en `record_impersonation_audit` conservando `LEGACY_ACTIONS` para consulta (`R-AUD-26`), y migracion Alembic `b7e1a0d10013` que preserva datos y elimina `admin_user_id` e `impersonated_user_id` de `audit_logs` (`R-AUD-04`) (#143)
- **Alineacion de acceso con `R-ACC`**: API de administracion centralizada bajo `/api/v2/admin/...` con guarda unica de administrador de plataforma en la entrada del router (`R-ACC-25`), retirada de comprobaciones inline repetidas, `GET /v2/me/companies` reducido a `id`, `name` y `role` de membresias activas (`R-ACC-81`) con actualizacion del cliente frontend para consultar el detalle de la empresa activa por `GET /v2/companies/{id}`, `seed.py` y `dev_seed.py` sin membresia para el PA y con empresa normal `"Demo"` con manager y worker demo (`R-ACC-26`, `R-ACC-69`), bloqueo de altas de PA como miembro (422) y de dominios `.invalid`/`.test`/`.local`, `switch-scope` durante suplantacion entre empresas activas del suplantado manteniendo solo lectura y caducidad restante de 10 minutos (`R-ACC-42`, `R-ACC-66`), y mensaje especifico en login ante usuario inactivo 403 (`R-ACC-10`) (#137)
- **Turnos (membresia inactiva, importe manual y recalculo)**: devolver HTTP 403 al escribir turnos con membresia inactiva (`R-TUR-03`), validar fechas obligatorias en unidad `days` (422, `R-TUR-12`) y tipo existente en `worklog_definitions` (400, `R-TUR-13`), retirar por completo el importe manual (`allow_manual_amount`, `keep_manual_amount`, `manual_override` y `manual_amount_choice`, `R-TUR-18`), y anadir previsualizacion y confirmacion comparativa (`POST /work-logs/{id}/recalculate-preview`) al recalcular con tarifa vigente o cambiar de tipo (`R-TUR-20`, `R-TUR-21`) (#140)
- **Pie legal en la aplicacion**: `LegalFooter` deja de mostrarse en el pie comun del layout operativo (`(app)/layout.tsx`, que conserva `AppVersion`), se traslada a la pagina de ajustes del usuario (`/profile`), se mantiene en las vistas publicas y de acceso (landing, login, recuperacion y restablecimiento de contrasena y layout legal) y se anade el enlace permanente «Informacion legal» (`/aviso-legal`) en la barra lateral conforme al art. 10.1 LSSI (#127)
- **Esquema de BD (email y fechas)**: normalizacion a minusculas e indice unico funcional `lower(email)` en `users`, migracion de las 18 columnas `DateTime` a `timestamptz` (UTC) con recreacion de vistas dependientes y sustitucion de `datetime.utcnow` por `datetime.now(UTC)` (#135)
- **Integridad de BD**: migracion Alembic con `NOT NULL` y `server_default` en booleanos, `users.role`, timestamps y `work_logs.gross_amount`, restriccion `CHECK (end_date >= start_date)` en `work_logs` e indice unico parcial de suscripciones activas por `(module_id, company_id)` (#134)
- Documentacion: se consolidan en `docs/dominio/` las decisiones del repaso de dominio (D1-D9 y ronda 2), pasan a `Cerrado` las reglas confirmadas, se cierran O17 a O28 en `docs/preguntas-abiertas.md` (con O16 abierto solo en cobro B2C aplazado) y se precisa el recuento simultaneo de monitores en `docs/planes-y-precios.md` (#129)
- Documentacion: se consolidan las decisiones de la revision de base del producto (P1-P17 y ajustes, tarifas e impuestos S1-S10) en `docs/producto/revision-base.md`, con las reglas `R-ACC-64` a `R-ACC-79` nuevas y las retiradas en `docs/dominio/acceso.md` y los cierres en `docs/preguntas-abiertas.md` (#114)
- Documentacion: la empresa con `is_managed = false` se llama "autonoma" y no "libre" en `docs/dominio/acceso.md` (R-ACC-71 y casos limite) y en ADR-0009; "libre" queda reservado a la futura unidad de tipo de turno (#120)
- `deploy-prod` deja de desplegar por webhook y crea el tag git `vX.Y.Z`; `docker-compose.prod.yml` exige `IMAGE_TAG`, y el despliegue y el rollback de produccion se hacen cambiando esa variable en Komodo (`docs/operaciones/despliegue.md`, ADR-0001) (#111)

### Eliminado
- **Documentacion obsoleta**: se eliminan `docs/superpowers/`, `docs/empresa/` (moviendo `tareas-manuales-release.md` a `docs/operaciones/tareas-manuales-release.md` y resumiendo el paso previo de despliegue de migraciones en `docs/operaciones/despliegue.md`), `docs/ANALISIS_DOCKER_COMPOSE.md`, `docs/FASE_2_PLAN_GOBERNANZA_UI.md`, `docs/PLAN_IMPLEMENTACION_POSTHOG_Y_ESTRATEGIA_PRODUCTO.md`, `docs/functional_requirements_document.md`, `docs/propuesta-iliberis.md`, `docs/propuesta-iliberis.pdf` y `docs/auditoria-propuesta-iliberis.md`, y se actualizan las referencias rotas (#131)

### Corregido
- **Claves RSA fijas y sin reintento de 401**: el backend ya no genera un par RSA al vuelo salvo con `ALLOW_EPHEMERAL_JWT_KEYS=true` (activado solo en `docker-compose.dev.yml` y en los tests); sin claves en `backend/keys/` ni en `PRIVATE_KEY`/`PUBLIC_KEY` falla al arrancar con un mensaje claro, lo que evita los 401 intermitentes por tener un par distinto por worker; `PRIVATE_KEY` y `PUBLIC_KEY` por variable se cargan como los ficheros, respetando `JWT_PRIVATE_KEY_PASSPHRASE`. React Query deja de reintentar las respuestas 401 y 403. Paso previo de despliegue en `docs/operaciones/tareas-manuales-release.md`: el `.env` de dev y produccion debe definir las claves (#170)
- **Guardia del modulo `reports` y retirada de `billing` del menu**: nuevo endpoint dedicado `GET /work-logs/reports` protegido con `deps.authorize(..., module="reports")` (`R-MOD-15`, `R-ACC-24`), migracion de `/reports` y `/reports/print` a ese endpoint y a `useModules` sin bloquear los listados y resumenes de turnos ni la facturacion basica, y retirada de `billing` de `MODULE_SIDEBAR_REGISTRY` mostrando siempre «Facturación» para el rol `manager` (`R-MOD-04`) (#103)
- **Tarifas, decimales exactos, impuestos y netos de periodo**: calculo integro con `Decimal` y redondeo `ROUND_HALF_UP` en `calculate_dynamic_work_log` (`R-TAR-14`), rechazo con HTTP 422 si la suma efectiva de impuestos supera 100 % con suma y aviso en el editor frontend (`R-TAR-16`), restriccion de impuestos propios con nombre nuevo a empresas autonomas conservando sin edicion los existentes al pasar a gestionada (`R-ACC-74`, `R-TAR-08`), calculo de netos de periodo agrupados por trabajador y conjunto efectivo de impuestos en dashboard y billing (`R-TAR-27`, `R-TAR-30`, `R-TUR-25`) e inclusion de miembros inactivos con turnos en `get_billing_summary` (`R-TAR-29`) (#141)
- **Refresh de sesion del PA**: `POST /refresh-token` comprueba que la empresa del claim `cid` sigue existiendo cuando el usuario es administrador de plataforma; si fue eliminada, emite el nuevo access token en contexto neutro (sin `cid` ni `view_as`), conservandolo si existe aunque este suspendida (#109)

### Seguridad
- **Sesiones de refresh**: `user_sessions` guarda el hash SHA-256 (`refresh_token_hash`) en lugar del JWT en claro, registra `expires_at` y `revoked_at`, y rechaza con 401 sesiones caducadas o revocadas (#132)

## [0.28.0] - 2026-11-22

### Tipo de Cambio SemVer

- **MINOR**: rate limit en el gateway por IP real tras proxies de confianza (`TRUSTED_PROXIES`), correccion de seguridad de autenticacion (un refresh token ya no vale como access token, #78), nuevo flujo de trabajo con agentes, hooks y versionado (ADR-0001), y documentacion de dominio y producto.

### Anadido

- **Documentacion de dominio**: `docs/dominio/README.md` con el formato de reglas `R-<ENT>-nn`, los prefijos reservados y la plantilla por entidad, `docs/glosario.md` (termino, nombre en codigo y donde vive) y `docs/preguntas-abiertas.md` con las decisiones abiertas y cerradas de la seccion 11 de `logica-negocio-empresa.md` (#64).
- **Reglas de acceso**: `docs/dominio/acceso.md` con las reglas `R-ACC-01` a `R-ACC-63` (token, comprobaciones por peticion, roles, empresa activa, "ver como", suplantacion y que ve cada rol), cada una con su implementacion; preguntas abiertas O14 y O15 y terminos nuevos en el glosario (#65).
- **Rate limit en el gateway con IP real**: zonas `auth_zone` (10 por minuto en login, 2FA, restablecer contrasena, cambio de contrasena, suplantacion), `refresh_zone` y `api_zone` por IP real. La variable `TRUSTED_PROXIES` (stack de Komodo, sin valores en el repo) define los proxies de confianza; `gateway/docker-entrypoint.d/40-real-ip.sh` genera `real-ip.d/real-ip.conf` (tmpfs en produccion) con `real_ip_header X-Forwarded-For` y `real_ip_recursive on`. El log de acceso registra `$realip_remote_addr` y `X-Forwarded-For`. Documentado en `docs/operaciones/gateway-ip-real.md` (#61).
- **Revision de base del producto**: `docs/producto/revision-base.md` (estado Propuesta) con el producto en una pagina, el modelo minimo, la matriz de permisos con la regla de concesion, la configuracion por capas, la lista de recortes, las reglas de estructura para la migracion hexagonal y un cuestionario de 17 preguntas (#102).

### Cambiado

- **CI**: Backend QA y Frontend QA se saltan si el PR no toca su codigo (job `changes` con `dorny/paths-filter`) y terminan en verde sin ejecutar los pasos pesados si el mismo codigo ya paso en el PR (marca `actions/cache` `<job>-ok-<hash>`, solo tras un run en verde). Nuevo disparador `workflow_dispatch` para forzar una ejecucion completa; documentado en `docs/flujo/git.md` (#86).
- **Cuestionario de dominio (2026-11-21)**: `docs/preguntas-abiertas.md` cierra O1, O4 (migracion por contextos a `backend/src/` y `crud.py` se vacia poco a poco), O10 a O15 y abre O16 (registro publico B2C gratuito y capa freemium); `R-ACC-56` y `R-ACC-60` pasan a `Cerrado` (el manager solo ve su empresa activa y no ve `is_active`), `R-ACC-06` cita O16, y `CLAUDE.md` deja de decir que la v2 es solo del area empresa (#90).
- **Flujo de trabajo con agentes**: issues como unica cola de trabajo (plantillas, labels, Project "saas-ski-portal" y `scripts/project-estado.sh`), skills `issue-create`, `issue-triage`, `issue-start`, `issue-work` y `release`, hooks locales de proteccion (`proteger-ramas`, `guardas-git`, `bloquear-env`, `.githooks/pre-push`) con sus tests en `tests/hooks/`, y documentacion en `docs/flujo/`, `docs/decisiones/` (ADR-0001 versionado y ADR-0002 ramas, PR y merge) y `docs/README.md`.
- **Versionado (ADR-0001)**: `deploy-dev` etiqueta cada despliegue como `X.Y.Z-dev.<run_number>` (imagenes `dev-v...` y tag git) en lugar de reutilizar `dev-vX.Y.Z`. Los PR dejan de subir la version.
- **`CLAUDE.md`**: autonomia del agente de `issue-work` (commit, PR y merge commit a `develop` con checks en verde y veredicto APTO), nuevo versionado y nueva lista de subagentes.
- **Suite del backend mas rapida**: bcrypt baja a 4 rondas solo en `backend/tests/conftest.py` (la suite en SQLite pasa de 7m20s a 52s) y el job "Backend QA" ejecuta los tests con `pytest-xdist` (`-n auto`), dejando en serie los tests que hacen DDL. Se elimina el paso muerto `pytest test_*.py || true` de `ci.yml` (#57).
- **Delegacion en subagentes**: `CLAUDE.md` fija que el orquestador delega lo mecanico en haiku y lo que exige criterio en sonnet, prohibe los forks y exige `model` explicito al delegar cuando el frontmatter del agente no lo fija (#77).

### Corregido

- **Cierre de `issue-work`**: tras el merge a `develop` la skill cierra la issue si sigue abierta (`Closes` solo actua en la rama por defecto), la mueve a "Hecho", publica el informe en la issue y archiva su propio worktree con Orca; sin merge no archiva. `docs/flujo/orca.md` actualizado (#83).
- **Hooks de agentes**: `proteger-ramas` expande `~`, `$HOME` y las variables asignadas en el mismo comando y deja de bloquear escrituras fuera del repo; `bloquear-env` ignora los filtros jq (#74).
- **Hooks de agentes**: `bloquear-env` ya no falla cerrado con codigo en linea que lleva corchetes (`[-60:]`, `[z-a]`): un glob con clase de caracteres invalida se evalua como texto literal. Las clases POSIX (`[[:alpha:]]`), colaciones, equivalencias y `]` inicial (`.e[]n]v`) ya no eluden el bloqueo: se tratan como cualquier caracter (#81).

### Seguridad

- **Refresh token como access token**: `get_current_user` y `get_verified_user` responden 401 a cualquier JWT cuyo claim `type` no sea `access` (refresh, reset o sin `type`), tanto en la cabecera `Authorization: Bearer` como en la cookie `access_token`. Antes un refresh token se aceptaba como access con `scope = full` aunque su sesion estuviera revocada (#78).
- **Refresh conserva el contexto de la sesion**: el refresh token lleva los claims `scope`, `cid` y `view_as`, y `POST /refresh-token` los reutiliza (el `cid` se revalida con `resolve_active_company`). El refresh de una sesion impersonada responde 401 y revoca la sesion, por lo que no se amplia el limite de 10 minutos ni se pierde la auditoria de turnos. `POST /auth/switch-scope` registra la sesion del refresh nuevo y revoca la anterior (antes el refresh posterior respondia 401). Los refresh de impersonacion emitidos antes del despliegue no llevan `scope`: revocar las sesiones con `device_name` que empiece por `IMPERSONATED by Admin` al desplegar (#79).

### Eliminado

- Subagentes `planner`, `reviewer` (fusionado en `code-reviewer`), `devops`, `b2b-monetization-strategist`, `build-error-resolver` y `e2e-runner`, y 21 skills genericas o duplicadas sin uso.

## [0.27.0] - 2026-11-03

### Tipo de Cambio SemVer

- **MINOR**: Paginas legales publicas (aviso legal, privacidad, cookies y terminos), enlaces legales en el pie de login, area autenticada y landing, y plantilla del contrato de encargado del tratamiento (art. 28 RGPD). Los textos son una base que debe validar un abogado o DPO.

### Anadido

- **`src/app/(legal)/`**: grupo de rutas publico con `/aviso-legal`, `/privacidad`, `/cookies` y `/terminos`. La politica de cookies describe las cookies reales de sesion (`access_token`, `refresh_token`), el almacenamiento local tecnico y PostHog (sin cookies, solo si esta activado).
- **`src/lib/legal-config.ts`**: unico sitio con los datos del titular (Vesotel Soporte y Telecomunicaciones, S.L., tomados de vesotel.com) y las categorias de proveedores. Solo el minimo del art. 10 LSSI, con enlace a vesotel.com; el correo sale de `NEXT_PUBLIC_CONTACT_EMAIL` o, si falta, `hola@vesotel.com`.
- **`src/components/legal-footer.tsx`** y **`src/components/legal-contact-email.tsx`**: enlaces legales reutilizables y correo de contacto de las paginas, con pruebas.
- **Login**: aviso con enlaces a los terminos de uso y a la politica de privacidad.
- **`docs/legal/`**: plantilla del contrato de encargado del tratamiento e indice con los puntos a validar por el asesor.

### Corregido

- **`src/context/AuthContext.tsx`**: las paginas legales se tratan como publicas; un visitante sin sesion ya no es redirigido a `/login` ni ve errores de la comprobacion de sesion.

---

## [0.26.0] - 2026-10-29

### Tipo de Cambio SemVer

- **MINOR**: Landing publica en `/` orientada a escuelas de esqui, con funciones, capturas reales, tres planes (Pista Verde, Pista Azul y Pista Roja) para la temporada 2026-2027, calculadora de cuota, preguntas frecuentes, formulario de contacto y apartado para monitores (lista de espera). Incluye la correccion del desfase horario del Parte Diario del responsable.

### Anadido

- **`src/app/page.tsx`**: la raiz deja de redirigir a `/login` y muestra la landing. "Acceder" lleva a `/login`.
- **`src/lib/landing-pricing.ts`**: modelo de los tres planes (cuota mensual, monitores incluidos, monitor y responsable adicionales, modulos, puesta en marcha y mantenimiento), calculo de la cuota y sugerencia del plan mas barato, con pruebas de los cruces entre planes.
- **`src/lib/landing-contact.ts`**: validacion del formulario y construccion del mensaje, del enlace de WhatsApp y del correo.
- **`src/components/landing/`**: calculadora de cuota, tarjetas de plan, formulario de contacto y apartado para monitores. El formulario abre WhatsApp o el correo del usuario con los datos rellenados; no hay endpoint en el backend.
- **`public/landing/`**: capturas de la aplicacion con una escuela de demostracion (datos ficticios).
- **Meses activos a elegir**: la escuela paga solo los meses que activa, sin temporada fija. La calculadora incluye un selector de meses activos y el mantenimiento opcional de los meses inactivos (15, 20 o 30 € al mes segun el plan). Con mantenimiento, la escuela conserva su precio la temporada siguiente.
- **Calculadora**: el campo de responsables adicionales se puede vaciar y tiene botones de sumar y restar.
- **`docs/planes-y-precios.md`**: condiciones comerciales de los planes publicos: meses activos, puesta en marcha, mantenimiento, precio garantizado, cambio de plan y recuento de monitores.

### Corregido

- **Parte Diario del responsable**: con rangos horarios amplios (por ejemplo 0:00 a 24:00) las clases se dibujaban horas antes de su hora real. Las celdas de la cabecera tenian ancho minimo y las de las filas no, asi que la cabecera se desbordaba y dejaba de coincidir con la rejilla. Ahora ambas comparten `min-w-[50px]`.

### Cambiado

- **`AuthContext`**: `/` se trata como ruta publica, para que un visitante sin sesion no sea expulsado a `/login`.
- **`AuthContext`**: la pantalla de inicio segun el rol pasa a la funcion exportada `homePathFor`, usada por `login` y `devLogin`. `verify2FA` conserva su logica propia.
- **Textos de la landing**: reformulados segun `docs/auditoria-propuesta-iliberis.md`. Se retiran la promesa de arrastrar clases en el calendario, el aviso "al instante", la exportacion de datos gratuita, las copias "fuera del servidor" y la cifra de horas ahorradas sin fuente.
- **`src/components/landing/session-redirect.tsx`**: quien entra en `/` con sesion activa (por ejemplo, desde un marcador) va directo a su pantalla de inicio sin ver la landing.

---

## [0.25.0] - 2026-10-29

### Tipo de Cambio SemVer

- **MINOR** (cambio incompatible en la API v1, version principal 0): PR-21, retirada de los endpoints de empresa y membresia de la API v1 (cierre de X1). Sin migracion de base de datos. Los clientes deben usar `/api/v2/`.

### Cambio incompatible

- Retirados de v1 (responden 404): `GET/POST /companies`, `PUT/DELETE /companies/{id}`, `GET /companies/detailed`, `GET /companies/{id}`, `GET /companies/{id}/members`, `PUT /companies/{id}/members/order`, `POST /companies/{id}/members/add`, `PUT /companies/{id}/members/{user_id}/status|role|rates|settings`, `DELETE /companies/{id}/members/{user_id}`, `GET /companies/{id}/rates-v2`, `GET /users/me/companies` y `GET /users/{id}/companies`.
- Se mantienen en v1: `GET /companies/{id}/dashboard-summary`, `GET /companies/{id}/daily-report`, turnos, auth, usuarios, modulos y auditoria.
- Despliegue: en produccion `main` lleva backend y frontend a la vez; durante el cambio de contenedores una pestana abierta con el frontend antiguo puede recibir 404 en los endpoints retirados (se acepta; basta refrescar la pagina).

### Funcionalidades y Mejoras

- Eliminadas de `crud.py` las funciones de empresa y membresia sin uso (v2 tiene su propia capa en `src/`) y de `schemas.py` los esquemas v1 asociados.
- Tests: casos de v1 portados a `tests/routers/v2/`; borrada la paridad de empresa de `tests/parity/` (se conserva `test_calculation_parity.py`); nuevo `test_v1_company_endpoints_removed.py`.

---

## [0.24.1] - 2026-10-29

### Tipo de Cambio SemVer

- **PATCH**: Frontend: `getUserCompanies` pasa de `GET /users/{id}/companies` (v1) a `GET /v2/users/{user_id}/companies` (prerrequisito de PR-21). Sin cambios de backend ni de base de datos. Las pantallas `admin/users/[userId]` y `manager/users/[userId]` siguen recibiendo los mismos campos en `camelCase`.

### Funcionalidades y Mejoras

- `listUserCompanies` (`lib/api/v2`) devuelve `CompanyFullWithMembership` (administrador de plataforma) o `CompanyReduced` (manager); el adaptador `fromV2Company` acepta el nuevo tipo y conserva `role`, `isActiveMember` y `ratesConfig`.
- `getUserCompanies` devuelve `Company[]` en lugar de `any[]`. Para ello `mapMemberToLegacyRate` (`lib/utils/rates.ts`) acepta cualquier objeto con `ratesConfig` y, opcionalmente, `userId`, `companyId` y `user`; si faltan `userId` o `companyId`, devuelve `""` en lugar de `undefined`. Sin cambio para los llamadores que pasan un `CompanyMember` completo.
- Tests de cliente v2, adaptador y `getUserCompanies`.

### Notas

- Deuda anotada: en `manager/users/[userId]/page.tsx` el bloque `effectiveUserSettings` (lineas 380-388) no se usa en ninguna parte y es lo que motivo relajar la firma de `mapMemberToLegacyRate`. Borrarlo en el PR que migre las pantallas a `snake_case` haria innecesario ese relajamiento.
- PR-21 queda desbloqueado en lo que respecta a `getUserCompanies`. Sigue pendiente `lib/api/settings.ts`, que llama a `GET /companies/{id}/members/me` (no existe).

---

## [0.24.0] - 2026-10-29

### Tipo de Cambio SemVer

- **MINOR**: API v2: la vista completa de `GET /v2/users/{user_id}/companies` incluye la membresia del usuario consultado (prerrequisito de PR-21). Sin migracion de base de datos. v1 no cambia.

### Funcionalidades y Mejoras

- **Campos nuevos** en la vista completa (administrador de plataforma actuando): `role`, `is_active_member` y `rates_config` de la membresia del usuario objetivo en cada empresa, planos y en `snake_case`, con la misma forma que v1. Los `settings` fusionan, como en v1, las claves permitidas del miembro.
- Esquema nuevo `CompanyFullWithMembership` (extiende `CompanyFull`). La vista reducida del manager no cambia y no expone `is_active`, `allowed_rates`, `cost_markup` ni `fiscal_id`.
- Reglas de acceso sin cambios: administrador de plataforma todas las empresas, manager solo la interseccion con sus membresias activas, worker y "ver como" 403.

### Notas

- Queda pendiente el PR de frontend que migre `getUserCompanies` a `GET /v2/users/{id}/companies`; hasta entonces PR-21 sigue bloqueado.

---

## [0.23.1] - 2026-10-29

### Tipo de Cambio SemVer

- **PATCH**: Cierre de E2 del plan de empresa (PR-23): se elimina la columna `companies.fiscal_id`, con migracion `b7e1a0d10006` y script de exportacion previo. El campo ya no se mostraba ni se devolvia en ninguna respuesta. **Despliegue**: requiere el paso previo de `docs/empresa/plan-implementacion-empresa.md`, seccion 10 (backup, `repair_fiscal_id.py --dry-run` y, si procede, `--apply`).

### Cambiado

- **Migracion `b7e1a0d10006`**: aborta con `RuntimeError` si hay empresas con `fiscal_id` real (no nulo, no vacio y distinto de `B00000000`) y `FISCAL_ID_EXPORTED` no vale `1`, o si una vista de PostgreSQL depende de la columna (la nombra). `downgrade` recrea la columna vacia: el rollback con datos es restaurar el backup.
- **`models.Company`** sin `fiscal_id`; se retiran sus menciones en esquemas y pruebas.

### Cambios Internos

- `backend/scripts/repair_fiscal_id.py`: exporta `fiscal_id` a un JSON fuera del repo (`--dry-run` por defecto, `--apply` exige `--backup-dir`) sin modificar la BD.
- Variable de entorno `FISCAL_ID_EXPORTED=1`: confirma la exportacion para que la migracion pueda borrar valores reales.

---

## [0.23.0] - 2026-10-29

### Tipo de Cambio SemVer

- **MINOR**: Frontend: migracion de las llamadas de empresa y miembros a la API v2 (PR-20 del plan de empresa; X1 cliente, X7). Sin migracion de base de datos. Los endpoints v1 de empresa siguen disponibles hasta PR-21.

### Funcionalidades y Mejoras

- **Cliente v2** en `frontend/src/lib/api/v2/` (`types.ts`, `companies.ts`, `members.ts`, `adapters.ts`): tipos `snake_case` y funciones `listCompanies`, `getCompany`, `createCompany`, `updateCompany`, `deleteCompany`, `listMyCompanies`, `listUserCompanies`, `listMembers`, `addMember`, `removeMember`, `setMemberStatus`, `setMemberRole`, `setMemberRates`, `setMemberSettings`, `reorderMembers` y `listRates`.
- **Pantallas sin cambios de tipos**: `lib/api/companies.ts` delega en v2 y devuelve los tipos `camelCase` actuales mediante un adaptador temporal (`fromV2Company`, `fromV2Member`), que se eliminara cuando las pantallas pasen a `snake_case`.
- **Listado con miembros**: `getCompaniesDetailed` usa `GET /v2/companies?include=members` para el administrador de plataforma y `GET /v2/me/companies` mas `GET /v2/companies/{id}/members` para el manager.
- Selector de contexto, ajustes y facturacion del manager obtienen la empresa con el cliente v2 en lugar de llamadas directas a `/companies`.

### Notas

- Siguen en v1: `dashboard-summary`, `daily-report`, turnos, auditoria, modulos, usuarios, auth y `GET /users/{id}/companies` (la vista completa de v2 no incluye `role`, `is_active_member` ni `rates_config` de la membresia que usan las fichas de usuario).

---

## [0.22.0] - 2026-10-28

### Tipo de Cambio SemVer

- **MINOR**: API v2: membresias, tarifas e impuestos (PR-18 del plan de empresa; X1 parte 3, X3, Q3). Sin migracion. v1 no cambia de comportamiento.

### Funcionalidades y Mejoras

- **Endpoints de miembros y tarifas en `/api/v2/`** (JSON en `snake_case`, politica identica a v1): `GET /v2/companies/{id}/members?is_active=`, `POST .../members` (PA; 201 si crea la membresia, 200 si ya existia), `DELETE .../members/{user_id}` (PA), `PUT .../members/{user_id}/status` (PA, cuerpo `{is_active}`), `PUT .../role` (PA), `PUT .../rates`, `PUT .../settings`, `PUT .../members/order` y `GET /v2/companies/{id}/rates` (sustituye a `rates-v2`, X3).
- **Casos de uso de membresia** en `backend/src/application/use_cases/company/` (`add_member`, `remove_member`, `set_member_status`, `set_member_role`, `set_member_rates`, `set_member_settings`, `reorder_members`, `list_members`, `list_rates`) con las mismas reglas M1-M6, M9, eventos de auditoria y lista blanca de `settings` (M2) que v1. Sin guardia de ultimo manager (E7).
- **Pruebas de paridad**: `test_members_parity.py` (v1/v2 por endpoint, con `KNOWN_DIFFERENCES`), `test_v2_members.py` y `test_calculation_parity.py` (rejilla de mas de 200 entradas: `crud.calculate_dynamic_work_log` y el motor de `src/` devuelven el mismo `net_amount`, `gross_amount`, `duration` y `tax_applied`).

### Cambiado

- **Motor de calculo de `backend/src`** alineado con `crud.calculate_dynamic_work_log` (PR-10): `TaxConfiguration` pasa de tres tasas fijas a `taxes: Dict[str, Decimal]` (equivalente a `contracts.resolve_taxes`; un valor no numerico cuenta como 0), el snapshot incluye `tax_applied` y la version `2.3-free-taxes`, y las lineas de impuestos usan el nombre libre como `code`. Semantica de `is_gross` segun P-10.

### Cambios Internos

- `CompanyMemberRepositoryPort`: `get_membership(for_update=)` y `reorder`; el repositorio SQLAlchemy invalida `company_rates:{id}` y la cache de acceso tras `save` y `delete`, y fuerza la escritura de `rates_config` y `settings`.

---

## [0.21.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: API v2: empresa y vistas (PR-17 del plan de empresa; X1 parte 2, X3, X7, Q3). Sin migracion. v1 no cambia de comportamiento.

### Funcionalidades y Mejoras

- **Endpoints de empresa en `/api/v2/`** (JSON en `snake_case`, politica identica a v1): `GET /v2/companies?include=members&skip&limit` (PA, respuesta `{items, total}`), `POST /v2/companies` (PA, 201), `GET /v2/companies/{id}` (vista completa para el PA actuando, reducida para el resto), `PUT /v2/companies/{id}` (PA), `DELETE /v2/companies/{id}` (PA, 204), `GET /v2/me/companies` y `GET /v2/users/{id}/companies`.
- **Casos de uso de empresa** en `backend/src/application/use_cases/company/` (alta, edicion con un evento de auditoria por campo, borrado con motivos de bloqueo, lectura y tres listados) sobre los puertos del dominio.
- **X3**: `include=members` unifica el listado y el detalle con miembros.
- **Pruebas de paridad v1/v2 de empresa** (`backend/tests/parity/test_company_parity.py`) con la tabla `KNOWN_DIFFERENCES`, y matriz de permisos, validaciones, auditoria y aislamiento de v2 (`backend/tests/routers/v2/test_v2_companies.py`).

### Cambiado

- **Repositorio de empresa (SQLAlchemy)**: `save` y `delete` invalidan la cache de acceso (`access_cache`), igual que v1.
- v2 rechaza `null` explicito en `tax_config`, `worklog_definitions` y `settings` en `PUT` (422), en lugar de fallar al persistir.

---

## [0.20.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: Frontend transversal (PR-19 del plan de empresa; U1, U4, U7, U8, U10 y banner "ver como"). Sin migracion. No toca el backend.

### Funcionalidades y Mejoras

- **Errores de la API (U1)**: interceptor de respuesta en `lib/api.ts` que muestra un toast con el `detail` del backend en 403, 404, 409, 422 y 5xx (el `detail` en lista del 422 se une de forma legible). El 401 no notifica (lo gestiona `AuthContext`). Las peticiones con `meta: { silent: true }` no notifican.
- **Banner "ver como"**: `components/view-as-banner.tsx` en el layout de la app; avisa del modo de solo lectura del administrador de plataforma y permite salir del modo.
- **Empresa suspendida (U4)**: el selector de empresa y el dialogo de ambito no ofrecen empresas inactivas a worker y manager; un 403 al listar turnos se muestra como error y no como lista vacia.
- **Tarifas del perfil (U7)**: solo son editables si la empresa es autonoma (`isManaged === false`); sin empresa cargada, solo lectura.
- **Contacto y tipado (U10)**: toasts del alta de empresa en espanol, `updateCompany` y `tax_config` tipados sin `any`, y `json-editor` rechaza valores no finitos antes de guardar.

### Cambiado

- **Empresa activa (U8)**: desaparece `?companyId=` de la URL; la empresa activa sale solo de `user.activeCompanyId` y se cambia con `switchScope`. Al estar en una cookie compartida, cambiar de empresa en una pestana la cambia en todas las pestanas abiertas. `reports/print` tambien usa la empresa activa (un administrador de plataforma sin empresa activa ve todas).
- **Correo de contacto (U10)**: el correo fijo de la pantalla sin empresa y del dialogo "Request Access" del login pasa a `CONTACT_EMAIL`, leido de `NEXT_PUBLIC_CONTACT_EMAIL`. Sin valor por defecto: si la variable no esta definida, no se muestra. Se anade como `ARG` en `frontend/Dockerfile` y como `build-arg` en `deploy-dev.yml` y `deploy-prod.yml`; requiere la variable de GitHub Actions del mismo nombre (ver `docs/empresa/tareas-manuales-release.md`).
- **Toasts de error**: se eliminan los toasts locales que duplicaban el del interceptor.

---

## [0.19.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: API v2: cimientos y alineacion del dominio (PR-16 del plan de empresa; X1 parte 1, arnes de paridad de Q3). Sin migracion. v1 no cambia de comportamiento.

### Funcionalidades y Mejoras

- **API v2**: se monta el router `/api/v2/` (`backend/routers/v2/`) con `GET /v2/ping` (unica ruta publica), `deps.py` con fabricas de repositorios y `schemas.py` con `V2Model` (snake_case, sin alias). Los endpoints del area empresa llegan en PR-17 y PR-18.
- **Manejador de `DomainException`**: `EntityNotFoundException` responde 404, `ConflictException` 409, `ValidationDomainException` 422 y `UnauthorizedDomainActionException` 403.
- **Dominio y persistencia de `backend/src/`**: `Company` con `is_active`, `is_managed` y `updated_at` y sin `fiscal_id`; `CompanyMember` con `settings` y `updated_at`; nuevos puertos `CompanyRepositoryPort`, `CompanyMemberRepositoryPort` y `AuditLogPort` con sus implementaciones SQLAlchemy; `UserRepositoryPort.count_active_platform_admins`.
- **Arnes de paridad v1/v2** en `backend/tests/parity/` (`to_snake`, `assert_parity`, `call_both`, fixture `parity_world`).

### Cambiado

- **`backend/Dockerfile`**: `PYTHONPATH=/app:/app/src`, para que el codigo de produccion pueda importar `backend/src/`.
- **Repositorio de empresa**: antes no se podia importar por un puerto inexistente.

---

## [0.18.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: Recalculo y avisos de turnos, dashboard (PR-12 del plan de empresa). Sin migracion.

### Funcionalidades y Mejoras

- **Recalculo al editar un turno**: editar solo campos sin efecto en el importe (por ejemplo la descripcion) ya no modifica `net_amount`, `gross_amount`, `duration` ni `calculation_snapshot`. Si cambian la hora, las fechas o las opciones del turno, se recalcula con la tarifa, la definicion y los impuestos guardados en el snapshot del turno. Si cambia el `type`, se usa la tarifa vigente del miembro (exige membresia activa, si no 422). Un turno sin tarifa ni importe manual responde 400.
- **Turnos con importe manual**: si una edicion cambia hora, fechas, tipo o extras de un turno manual sin `netAmount` ni `recalculate_with_current_rates=true`, `PUT /work-logs/{id}` responde 409 con `detail.code = "manual_amount_choice"` y no modifica nada. El frontend pregunta: "Conservar importe" (reenvia con `keep_manual_amount=true`, cualquier rol; cada turno manual, tambien en un grupo, conserva su propio importe) o "Calcular por tarifa" (`recalculate_with_current_rates=true`, solo manager y administrador de plataforma). Un worker solo puede conservar el importe.
- **Edicion de grupo atomica**: `PUT /work-logs/{id}?apply_to_group=true` aplica todos los turnos del grupo o ninguno; ante un error se deshace el grupo entero y el mensaje nombra al trabajador afectado.
- **`PUT /work-logs/{id}?recalculate_with_current_rates=true`**: recalcula con la tarifa vigente. Solo manager y administrador de plataforma; un worker recibe 403.
- **Avisos de solape**: `POST /work-logs`, `POST /work-logs/bulk` y `PUT /work-logs/{id}` devuelven `warnings` con `code: "overlap"` y los ids en conflicto cuando el turno se solapa con otro del mismo trabajador y empresa. Solo avisa, nunca rechaza. El frontend lo muestra en un aviso tras guardar.
- **Dashboard**: `GET /companies/{id}/dashboard-summary` responde aunque Redis falle; `workersSummary` incluye a los miembros inactivos (`isActive: false`) y la tabla del equipo muestra la insignia "Inactivo".

### Cambiado

- **`calculate_dynamic_work_log`** sin cambios; `crud._update_single_work_log` decide cuando recalcular. Un cambio en `extraData.opciones` tambien fuerza el recalculo.
- **`frontend/`**: se elimina el componente vacio `NotificationsSection` y su uso en el dashboard.

---

## [0.17.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: Vista reducida y completa de empresa en v1 (PR-13 del plan de empresa; P7, P8, U11). Sin migracion. CAMBIA LA FORMA DE LAS RESPUESTAS de empresa: backend y frontend se despliegan juntos (P-1).

### Funcionalidades y Mejoras

- **Vista reducida**: `GET /users/me/companies`, `GET /companies/{id}`, `GET /companies/detailed` (con `members`) y `GET /users/{id}/companies` devuelven a worker, manager y platform admin en "ver como" solo `id`, `name`, `isManaged`, `role`, `isActiveMember`, `ratesConfig`, `worklogDefinitions`, `taxConfig` y `settings` de interfaz (`worker_experience`, `ui_customization`, `modules`, `business_logic.price_type`). Ya no llegan `isActive`, `createdAt`, `updatedAt` ni `allowed_rates`.
- **Vista completa**: solo el platform admin actuando recibe la empresa completa.
- **`GET /users/{id}/companies` (P8)**: el platform admin ve todas las empresas del usuario (incluidas inactivas); el manager solo la empresa del token, si es manager de ella y el usuario es miembro activo; el resto recibe 403. En "ver como", worker recibe 403 y manager queda limitado a la empresa del token.
- **`GET /modules/subscriptions`**: para quien no es platform admin, la empresa embebida solo lleva `id` y `name`.
- **`settings` de miembro**: al leer, solo se fusionan las claves de la lista blanca.

### Cambiado

- **`frontend/`**: `Company` pasa a vista reducida con `isActive`, `createdAt` y `updatedAt` opcionales; nuevo tipo `CompanyFull` para los endpoints solo de platform admin.

---

## [0.16.0] - 2026-10-27

### Tipo de Cambio SemVer

- **MINOR**: Contratos de `settings`, tipos de turno y tarifas (PR-11 del plan de empresa). Con migracion de datos: antes de desplegar hay que hacer backup y ejecutar `backend/scripts/repair_settings_definitions.py` en `--dry-run` y despues con `--apply` (seccion 10 de `docs/empresa/plan-implementacion-empresa.md`).

### Funcionalidades y Mejoras

- **Rollback**: el `downgrade` de la migracion `b7e1a0d10005` es incompleto (solo restaura `is_range` a partir de `unit == "days"`; no recrea las claves retiradas ni los `settings` antiguos). El rollback de esta version requiere RESTAURAR EL BACKUP previo al despliegue (seccion 10, paso d). Los ficheros `settings_definitions_before_<ts>.json` del script permiten recuperar solo esos datos.
- **`settings` de empresa**: contrato estricto (`CompanySettings`) con `business_logic.price_type` (por defecto `net`), `worker_experience`, `ui_customization`, `modules` y `allowed_rates`. `PUT /companies/{id}` con claves desconocidas o tipos incorrectos responde 422. Las respuestas devuelven los `settings` con los valores por defecto aplicados y la lectura de empresas existentes es tolerante (descarta claves desconocidas con aviso).
- **Tipos de turno**: `unit` (`hours`, `days` o `fixed`) es obligatorio y `label` tiene de 1 a 60 caracteres. Un turno cuyo tipo no tiene `unit` responde 422 ("El tipo de turno no tiene unidad definida (unit)").
- **Tarifas**: `PUT .../members/{userId}/rates` valida `base_rate`, `extras` e impuestos (finitos y mayores o iguales que 0), limita a 50 tipos y 64 KiB, y rechaza con 422 los tipos de turno nuevos que la empresa no define.
- **`settings` de miembro**: solo admiten una lista blanca de claves (`notifications`, `ui_preferences`) con tope de 8 KiB.
- **Valores por defecto en el frontend**: se retiran los valores propios del cliente; ahora los entrega el backend. `price_type` pasa de `gross` a `net` y `modules` queda vacio por defecto.

### Cambiado

- **Migracion `b7e1a0d10005`**: solo actualiza datos JSONB de `companies.settings` y `companies.worklog_definitions`, sin alterar columnas. Mapea `features` a `modules`, `billing.price_type` a `business_logic.price_type` e `input_mode` a `worker_experience.input_mode`; retira `allow_tutorial`, `allow_coordination`, `is_managed`, `business_logic.cost_markup` y `billing.cost_markup_percent`; fija `unit` a partir de `is_range` y borra `is_range`. Valida antes de escribir y aborta con `RuntimeError` si hay claves o tipos que no puede normalizar.
- **`frontend/`**: los constructores de `settings` y tipos de turno escriben solo `unit`; se retiran `settings.is_managed`, `cost_markup` y los respaldos a claves antiguas. Se elimina `company-settings-dialog.tsx` (sin uso).
- **`backend/seed.py`**: siembra `modules.worker_daily_report` en lugar de `features`.

### Cambios Internos

- **`backend/scripts/repair_settings_definitions.py`**: script de reparacion previo a la migracion (`--dry-run` por defecto, `--apply` escribe la copia de seguridad, `--apply --drop-unknown CLAVE[,CLAVE]` elimina claves desconocidas).
- **Defaults JSONB mutables**: los `default={}` de `models.py` pasan a `default=dict`.
- **Pendiente (O10)**: `allow_tutorial` y `allow_coordination` siguen en la lista blanca de `settings` de miembro (`MEMBER_SETTINGS_ALLOWED_KEYS` en `backend/contracts.py`) solo porque `member-settings-dialog.tsx` aun los guarda. Hay que eliminarlas de la lista cuando se retire ese dialogo.

---

## [0.15.1] - 2026-10-27

### Tipo de Cambio SemVer

- **PATCH**: Las migraciones `b7e1a0d10007` y `b7e1a0d10002` se aplican sobre bases con vistas manuales de PostgreSQL. Antes de desplegar, inventariar las vistas (paso "a bis" de la seccion 10 de `docs/empresa/plan-implementacion-empresa.md`).

### Corregido

- **Migracion `b7e1a0d10007`**: si la vista manual "Usuarios" lee `users.default_company_id`, se recrea sin la columna (sin `default_company_name`) conservando propietario y privilegios; si otra vista depende de la columna, aborta con `RuntimeError` que la nombra. `downgrade` restaura la columna y la definicion original de "Usuarios".
- **Migracion `b7e1a0d10002`**: elimina y recrea todas las vistas que dependen de `companies.name` (incluidas las que dependen de otras vistas) con su definicion, propietario y privilegios, en lugar de solo "Work Logs".

### Cambios Internos

- **`backend/migration_helpers.py`**: utilidades reutilizables por migraciones para localizar, eliminar y recrear vistas dependientes de una columna.
- **Pruebas**: `backend/tests/test_migration_manual_views.py` (marcador `postgres`, base desechable por prueba).

---

## [0.15.0] - 2026-10-26

### Tipo de Cambio SemVer

- **MINOR**: Impuestos con claves libres (PR-10 del plan de empresa). Con migracion de datos: antes de desplegar hay que ejecutar `backend/scripts/repair_tax_values.py` (seccion 10 de `docs/empresa/plan-implementacion-empresa.md`).

### Anadido

- **`backend/contracts.py`**: `TaxConfig` (nombre libre de 1 a 50 caracteres, tasa numerica de 0 a 1 con 0 permitido, maximo 20 entradas, sin duplicados tras `strip`), `validate_tax_overrides` y `resolve_taxes`.
- **`frontend/`**: `tax-overrides-fields.tsx` y editor de pares nombre/tasa en `tax-config-builder.tsx`.

### Cambiado

- **`POST /companies`**: `taxConfig` es obligatorio (`{}` es valido); `null` o ausente responde 422. `PUT /companies/{id}` y `PUT .../members/{userId}/rates` validan impuestos y `tax_overrides` (422 si no son validos).
- **Calculo de importes (`crud.calculate_dynamic_work_log`)**: los impuestos son las claves libres de la empresa mas los overrides del miembro. Con `is_gross=true` se descuentan todos del bruto; con `is_gross=false` (por defecto) la tarifa es neta y no se deduce ninguno (el bruto devuelto es informativo). El snapshot incluye `tax_applied` y su version pasa a `2.3-free-taxes`. Los turnos ya guardados no cambian.
- **Migracion `b7e1a0d10004`**: renombra `ss` a `social_security` e `irpf` a `irpf_base` en los `tax_overrides` de las tarifas y elimina los `extra` a 0 que la empresa no define. Aborta sin cambios si hay valores no validos.
- **`frontend/`**: los formularios de tarifas y de empresa usan impuestos libres; el control `is_gross` se rotula "Tarifa bruta (se descuentan los impuestos)" / "Tarifa neta (sin deduccion)".

### Cambios Internos

- **`backend/scripts/repair_tax_values.py`**: script de reparacion previo a la migracion (`--dry-run` por defecto, `--apply` explicito).
- **Divergencia temporal**: `backend/src` conserva las tres tasas fijas hasta PR-18.

---

## [0.14.0] - 2026-10-25

### Tipo de Cambio SemVer

- **MINOR**: Consulta de logs de auditoria (PR-15 del plan de empresa). Solo lectura, sin migracion.

### Anadido

- **`GET /audit-logs`**: consulta paginada (`limit` 1..200, por defecto 50; `offset`) de los eventos de auditoria, solo para el administrador de plataforma (manager y worker reciben 403, el administrador en "ver como" tambien). Filtros `company_id`, `actor_user_id`, `target_user_id`, `action` (igualdad exacta), `from` y `to` (422 si `from` > `to`). Orden por fecha descendente y `total` del conjunto filtrado.
- **`GET /audit-logs/actions`**: catalogo de acciones de auditoria.
- **`frontend/`**: pagina `admin/audit-logs` con tabla, filtros, paginacion y detalle JSON de `oldValue`, `newValue` y `extraData`; enlace "Auditoria" en el menu del administrador; `lib/api/audit-logs.ts`.
- **Pruebas**: `backend/tests/routers/test_audit_logs.py` y pruebas vitest de la API y de la pagina.

---

## [0.13.0] - 2026-10-25

### Tipo de Cambio SemVer

- **MINOR**: Parte diario y modulos (PR-14 del plan de empresa). Cambio incompatible en 0.y.z: el worker con el modulo `worker_daily_report` deja de ver la empresa en `GET /work-logs` y `GET /companies/detailed`; la vista de empresa pasa al nuevo endpoint del parte diario.

### Anadido

- **`GET /companies/{company_id}/daily-report?date=`**: miembros activos (y los inactivos con turno ese dia) y turnos del dia de toda la empresa, incluidos los que cruzan medianoche. Exige el modulo `worker_daily_report`. Manager y administrador de plataforma reciben `netAmount` y `grossAmount`; el worker, incluido el administrador en "ver como" worker, recibe un esquema sin esas claves (ausentes, no `null`). `workTypes` devuelve la definicion de cada tipo de turno y cada turno incluye `companyId`.
- **`backend/tests/routers/test_daily_report.py`** y **`test_subscriptions.py`**: pruebas del parte diario, de la retirada de la vista de empresa y de las validaciones de suscripcion.

### Cambiado

- **`backend/schemas.py` y `backend/crud.py`**: `scope`, `status` y `target_scope` de modulos y suscripciones pasan a valores cerrados (422 si no son validos); `scope` exige `companyId` o `userId` coherente; el `target_scope` del modulo debe admitir el `scope`; el alta o la reactivacion de una suscripcion `active` o `trial` duplicada de la misma empresa o usuario y modulo responde 409. Solo afecta a altas nuevas; no hay migracion.
- **`GET /work-logs` y `GET /companies/detailed`**: se elimina la rama "worker con modulo ve la empresa".
- **`frontend/`**: `manager/daily-reports/page.tsx` y `admin/daily-reports/DailyReportPageClient.tsx` usan `getDailyReport` en lugar de `getCompaniesDetailed` y `getWorkLogs` con `limit: 2000`; la pagina de administrador muestra la empresa elegida con un selector. Nuevos `getDailyReport` y tipos del parte diario.

### Cambios Internos

- **Pruebas**: `test_company_access.py` y `test_work_logs_supervisor.py` pasan a esperar que el worker con modulo no vea la empresa.

---

## [0.12.1] - 2026-10-20

### Tipo de Cambio SemVer

- **PATCH**: Reglas de turnos (PR-08 del plan de empresa): membresia activa obligatoria, solo lectura del worker en empresa gestionada, turno inmutable en empresa y usuario, grupo generado por el servidor, validaciones de entrada y tope de `limit`.

### Corregido

- **`backend/routers/work_logs.py`**: crear un turno exige que el usuario del turno sea miembro activo de la empresa (tambien para el administrador de plataforma); `POST /work-logs/bulk` comprueba a todos los usuarios antes de crear ninguno y descarta usuarios duplicados. El worker en empresa gestionada no puede crear, editar ni borrar. `PUT /work-logs/{id}` rechaza (422) cambiar empresa o usuario del turno. Para quien no es administrador de plataforma, un turno inexistente responde 403 igual que uno ajeno.
- **`backend/crud.py`**: `update_work_log` ya no falla con 500 en `apply_to_group` (el grupo se busca en `extra_data` y solo dentro de la misma empresa; la validacion es todo o nada). `update_work_log` y `delete_work_log` filtran por `company_id`. `create_work_log` y `create_work_log_bulk` rechazan miembros inactivos y generan siempre el `group_id` del lote; el `groupId` enviado por el cliente se ignora. Los turnos antiguos de miembros inactivos siguen siendo editables.
- **`backend/schemas.py`**: `companyId` obligatorio al crear; fechas entre 2000-01-01 y hoy + 730 dias y `startDate <= endDate`; `duration`, `netAmount`, `grossAmount` y `amount` no negativos; `userIds` de 1 a 500; nuevo `WorkLogUpdate` con campos opcionales; `WorkLogResponse.groupId` se rellena desde `extra_data`. Las reglas de entrada no se aplican a las respuestas, para no romper la lectura de turnos antiguos.
- **`GET /work-logs`**: `limit` limitado a 1..2000 (decision P-12); `X-Total-Count` sigue reflejando el total real.
- **`frontend/`**: `list/page.tsx`, `calendar/page.tsx`, `work-logs-table.tsx` y `details-dialog.tsx` ocultan crear, editar y borrar turnos segun `usePermissions`; el worker en empresa gestionada ve el aviso "En esta empresa los turnos los registra el equipo gestor". `user-dialog.tsx` muestra el `detail` del 422 del backend y conserva el titular original al editar. `lib/types.ts` retira `groupId` de `WorkLogCreate`.

### Cambios Internos

- **Pruebas**: nuevo `backend/tests/routers/test_work_log_rules.py` y `frontend/src/__tests__/components/work-log-permissions.test.tsx`; `test_company_access.py` pasa a esperar 422 con `limit` por encima de 2000.
- **`docs/empresa/plan-implementacion-empresa.md`**: decision sobre la carrera de `crud.remove_member` anotada en los seguimientos de PR-05.

---

## [0.12.0] - 2026-10-20

### Tipo de Cambio SemVer

- **MINOR**: Gestion de empresa solo plataforma, con migracion y script de reparacion de nombres (PR-06 del plan de empresa). Cambio incompatible en 0.y.z: manager y worker pierden los endpoints de lista, alta y edicion de empresa, y se retira `fiscalId` de las respuestas.

### Anadido

- **`backend/routers/companies.py`**: `DELETE /companies/{company_id}` (204) solo para el administrador de plataforma; responde 409 con los motivos si la empresa tiene miembros, turnos o suscripciones, sin cascadas.
- **`backend/audit.py`**: eventos de empresa `company.created`, `company.updated`, `company.suspended`, `company.reactivated`, `company.managed_changed`, `company.tax_config_changed`, `company.settings_changed`, `company.worklog_definitions_changed` y `company.deleted`, con `reason` opcional al suspender o reactivar.
- **`backend/crud.py`**: `get_company_for_actor`; `update_company` y `create_company` reciben el actor y registran auditoria.
- **`frontend`**: confirmacion con motivo opcional antes de suspender, reactivar o cambiar `isManaged`, y edicion del nombre en el detalle de empresa.

### Seguridad

- **Empresa solo plataforma**: `GET`, `POST`, `PUT` y `DELETE /companies` devuelven 403 a manager, worker y administrador en modo "ver como". Un `PUT` sin cambios responde 422 (`No hay cambios que guardar`).
- El nombre de empresa se normaliza (sin espacios sobrantes, de 1 a 120 caracteres) y `null` o vacio responde 422 en lugar de 500.

### Cambiado

- **`fiscalId`**: se retira de los esquemas, respuestas, seeds, dominio y frontend; la columna se conserva hasta PR-23.
- **`frontend`**: el manager solo ve la tarjeta de modulos activos en la configuracion de empresa; la lista de empresas deja de ofrecer acciones de edicion sin permiso.
- **`docs/empresa/analisis-entidad-empresa.md`**: una empresa sin manager es un estado valido; se documenta el procedimiento de recuperacion (E7).

### Cambios Internos

- **Migracion `b7e1a0d10002`**: limita `companies.name` a 120 caracteres (recrea la vista `"Work Logs"` porque depende de la columna) y aborta con `RuntimeError` si quedan nombres no validos; `downgrade` completo. Requiere el paso previo de despliegue de la seccion 10 del plan.
- **Nuevo `backend/scripts/repair_company_names.py`** (con `repair_common.py`): obligatorio ejecutarlo en `--dry-run` y despues `--apply --backup-dir <directorio fuera del repo>` antes de desplegar (seccion 10 del plan).

## [0.11.0] - 2026-10-20

### Tipo de Cambio SemVer

- **MINOR**: Membresias solo plataforma y endpoints de miembro, con la retirada de `users.default_company_id` (PR-05 del plan de empresa). Cambio incompatible en 0.y.z: se elimina una ruta y cambian los permisos de membresia.

### Anadido

- **`backend/routers/companies.py`**: endpoints `PUT /companies/{company_id}/members/{user_id}/role`, `PUT .../rates`, `PUT .../settings` y `DELETE .../members/{user_id}` (con turnos desactiva la membresia en lugar de borrarla). `GET /companies/{company_id}/members` acepta `status=active|inactive`.
- **`backend/audit.py`**: eventos `member.added`, `member.reactivated`, `member.deactivated`, `member.removed`, `member.role_changed` y `member.rates_changed`.
- **`frontend`**: hook `usePermissions` y funciones `updateMemberRole`, `updateMemberRates`, `updateMemberSettings` y `removeCompanyMember`.

### Seguridad

- **Membresias solo plataforma**: anadir miembro, cambiar estado, cambiar rol, eliminar miembro y `POST /users/{id}/reset-password-email` solo para el administrador de plataforma (403 para manager y worker, y para el administrador en modo "ver como"). Reactivar una membresia fuerza el rol `worker`. Tarifas y ajustes siguen la politica central (`can_edit_member_rates`, `can_edit_member_settings`).
- **Administradores de plataforma (M9)**: un administrador no puede desactivarse ni degradarse a si mismo (403); un cambio que deje la plataforma sin administradores activos se rechaza (409), con bloqueo de filas para evitar la carrera entre dos cambios simultaneos.
- **`PUT /users/me`**: ya no borra nombre y apellidos cuando no se envian o llegan nulos (M4).

### Cambiado

- **Ruta eliminada**: `PUT /companies/{company_id}/members/{user_id}` se sustituye por `role`, `rates` y `settings`.
- **`backend/crud.py`**: `create_user` ya no une al usuario a la empresa "Personal" (sin empresas "Personal" en produccion, M8).
- **`frontend`**: la interfaz oculta a quien no es administrador de plataforma el estado de membresia, el selector de rol, el alta de miembros y el reinicio de contrasena; se retira el selector de empresa por defecto del perfil y el aviso de "no hay empresa por defecto".

### Cambios Internos

- **Migracion `b7e1a0d10007`**: elimina `users.default_company_id`; `downgrade` la recrea nullable y sin datos (el rollback con datos es restaurar el backup). Requiere el paso previo de despliegue con backup (seccion 10 del plan). El codigo deja de leer y escribir la columna en backend v1 y v2, seeds y frontend.

## [0.10.0] - 2026-10-19

### Tipo de Cambio SemVer

- **MINOR**: Agregados de turnos y migracion de pantallas (PR-07 del plan de empresa).

### Anadido

- **`backend/routers/work_logs.py`**: `GET /work-logs/summary` (totales, por tipo, por dia y por usuario sobre el rango completo, con la misma visibilidad que `GET /work-logs`; un worker solo recibe sus propios datos) y cabecera `X-Total-Count` en `GET /work-logs`, expuesta por CORS.
- **`backend/crud.py`**: `count_work_logs` y `get_work_log_summary` con agregacion SQL y cache Redis de 300 s invalidada con `invalidate_dashboard_summary`.
- **`frontend/src/lib/api/work-logs.ts`**: `getWorkLogsPage`, `getAllWorkLogs` (falla si el total supera `maxRows`) y `getWorkLogSummary`.

### Cambiado

- **`backend/crud.py`**: `get_work_logs` ordena con desempate por `id` para que la paginacion sea estable.
- **`frontend`**: el dashboard de empresa, los informes (PDF, impresion y texto), la tabla de turnos de usuario del administrador y el calendario dejan de sumar filas de una pagina o de usar `limit` altos; los totales salen del resumen y los bloques por tipo usan las definiciones de turno de la empresa. El calendario consulta solo el rango visible.

## [0.9.3] - 2026-10-19

### Tipo de Cambio SemVer

- **PATCH**: Token minimo, emision de contexto y "ver como" del administrador de plataforma (PR-04 del plan de empresa).

### Seguridad

- **`backend/auth.py`**: el access token solo lleva `sub`, `scope` y, si hay empresa activa, `cid` (mas `exp`, `iat`, `type` y `jti`); desaparecen `role`, `is_admin` y `cid` nulo. Nuevo `resolve_active_company`: la empresa del token es siempre una membresia activa de una empresa activa (sugerencia del cliente, si no la primera por `sort_order` y `joined_at`); ya no se lee `users.default_company_id`. `view_as` solo se emite para el administrador de plataforma con empresa.
- **`backend/routers/auth.py`**: `POST /auth/switch-scope` deja de aceptar el rol del cliente y acepta `viewAs` (solo administrador de plataforma). Inexistente, ajena o sin membresia responden igual (403); empresa suspendida bloquea a worker y manager pero no al administrador. El login (`company_id` en el formulario) y `POST /verify-2fa` (`companyId`) aplican la misma regla; el token provisional de 2FA no lleva empresa. `switch-scope` se rechaza (403) con un token de impersonacion, que antes se reemitia con 30 min y sin `admin_user_id`.

### Cambiado

- **`frontend`**: `switchScope(companyId, viewAs?)` sin rol; el administrador de plataforma ve "Gestionar", "Ver como manager" y "Ver como worker" (solo lectura); worker y manager un unico boton "Entrar". La ultima empresa se recuerda en `localStorage` (clave `lastCompanyId`) y se envia al login y al paso 2FA.

## [0.9.2] - 2026-10-18

### Tipo de Cambio SemVer

- **PATCH**: Politica central de permisos, cache de acceso y modo "ver como" de solo lectura (PR-03 del plan de empresa).

### Seguridad

- **`backend/access_policy.py`** (nuevo, modulo puro sin FastAPI ni SQLAlchemy): unico sitio que decide quien puede que sobre una empresa. Anti-enumeracion: empresa inexistente, ajena o sin membresia responden igual (403 `No tienes acceso a esta empresa`); el 404 queda solo para el administrador de plataforma.
- **`backend/routers/deps.py`** (nuevo): `authorize`, `require_company`, `require_platform_admin`, `manages_user`, `require_active_member` y `require_module`. Un usuario que no es administrador de plataforma y tiene empresa activa en el token no accede a otra empresa hasta cambiar de scope.
- **`backend/auth.py`**: el rol de plataforma sale de la BD (el claim `is_admin` se ignora) y el rol de empresa de la membresia activa (el claim `role` se ignora). El manager pierde "entrar como worker". El claim `view_as` solo se respeta para un administrador de plataforma con empresa activa; en ese modo todo metodo no seguro se rechaza con `Modo 'ver como' de solo lectura`.
- **`backend/access_cache.py`** (nuevo), **`backend/crud.py`**: cache de acceso (usuario y empresa) con TTL de 60 s e invalidacion al cambiar rol o estado de membresia y estado o modo de la empresa; con Redis caido se lee de BD.
- **`backend/routers/companies.py`, `work_logs.py`, `modules.py`, `users.py`**: los handlers usan `deps` en lugar de las comprobaciones `is_platform_admin` dispersas; los parametros `company_id`, `user_id` y `work_log_id` pasan a `UUID`.

### Corregido

- Una empresa suspendida bloquea para no-administradores los turnos, el billing, el dashboard y `GET /modules/me` (ignora sus suscripciones de empresa).
- Los 403 dejan de incluir `is_manager`, `is_self` e ids.
- **`backend/crud.py`**: `user_has_module` ignora la suscripcion de una empresa suspendida.
- **`backend/routers/work_logs.py`**: `GET /work-logs` valida `skip >= 0` y `limit >= 1`.

### Cambios Internos

- **`backend/redis_config.py`**: backoff de 30 s tras un fallo de Redis para no esperar el timeout en cada llamada.
- **`backend/schemas.py`**: `UserResponse` anade `view_as` e `is_read_only_view`.
- Eliminados `backend/routers/utils.py` y `crud.get_subscriptions` (sin uso); los `print` de depuracion pasan a `logging`.
- **`backend/tests/`**: nuevos `policy/` y `routers/test_company_access.py`; los tests de `governance`, `work_logs_supervisor`, `modules`, `dashboard_summary` y `billing_summary` invocan por HTTP.

---

## [0.9.1] - 2026-10-18

### Tipo de Cambio SemVer

- **PATCH**: Seguridad inmediata de autenticacion (PR-01 del plan de empresa).

### Seguridad

- **`backend/routers/companies.py`**: `update_member_status`, `read_company`, `read_company_rates` y `update_company_member` usan `get_verified_user`; los tokens `2fa_pending` se rechazan en los endpoints de empresa.
- **`backend/auth.py`, `backend/routers/auth.py`**: los usuarios desactivados (`is_active` falso) no acceden con token vigente (401), no inician sesion (403) y su refresh revoca la sesion (401).
- **`backend/routers/users.py`**: eliminado el registro publico `POST /users/`. `POST /users` sigue exigiendo administrador de plataforma.
- **`backend/dev_seed.py`, `backend/main.py`**: el bypass de desarrollo exige `ENVIRONMENT=development` y `DEV_LOGIN_BYPASS` verdadero (`NODE_ENV` ya no cuenta). El arranque aborta si `DEV_LOGIN_BYPASS` esta activo fuera de `development`.
- **`backend/main.py`, `backend/seed.py`**: el sembrado inicial sale del arranque; `seed_initial_data` se omite si ya existe un administrador de plataforma. La membresia sembrada en desarrollo usa el rol `manager`.

### Cambios Internos

- **`backend/tests/routers/test_auth_security.py`**: nuevos tests de PR-01; `test_auth_dev_bypass.py` actualizado al nuevo contrato; `conftest.py` acepta cadenas en columnas UUID bajo SQLite.

---

## [0.9.0] - 2026-10-18

### Tipo de Cambio SemVer

- **MINOR**: Base del registro de auditoria de empresa y membresias (modelo, migracion y helper). Los eventos concretos se emiten en bloques posteriores.

### Funcionalidades y Mejoras

- **`backend/models.py`**: `AuditLog` admite actor, empresa, usuario objetivo, valor anterior, valor nuevo y motivo (`actor_user_id`, `company_id` sin clave foranea, `target_user_id`, `old_value`, `new_value`, `reason`); `impersonated_user_id` y `admin_user_id` pasan a nulos.
- **`backend/migrations/versions/b7e1a0d10001_extend_audit_logs.py`**: migracion reversible que anade las columnas, rellena `actor_user_id` con `admin_user_id` y crea los indices `ix_audit_logs_company_created` e `ix_audit_logs_action`. Compatible con el codigo anterior (solo anade y relaja `NOT NULL`).
- **`backend/audit.py`**: nuevo `AuditAction` y `record_audit`, que anade la entrada a la sesion sin confirmar la transaccion.
- **`backend/routers/users.py`, `backend/routers/work_logs.py`**: las entradas `2fa_reset` y de impersonacion rellenan tambien `actor_user_id`.

### Cambios Internos

- **`backend/tests/test_audit.py`**: pruebas del helper y de los dos escritores existentes.

---

## [0.8.1] - 2026-10-08

### Tipo de Cambio SemVer

- **PATCH**: Migraciones Alembic automaticas en el despliegue de produccion.

### Corregido

- **`docker-compose.prod.yml`**: nuevo servicio one-shot `migrate` que ejecuta `python3 -m alembic upgrade head` con la imagen del backend. El `backend` depende de `migrate` con `service_completed_successfully`, de modo que no arranca si la migracion falla. Tras el paso a Komodo ningun paso aplicaba las migraciones y las bases nuevas quedaban sin esquema.

---

## [0.8.0] - 2026-10-08

### Tipo de Cambio SemVer

- **MINOR**: Habilitacion del 2FA con aplicacion autenticadora (TOTP) desde el perfil, endurecimiento de la verificacion y reset de 2FA por el administrador de la plataforma.

### Funcionalidades y Mejoras

- **Perfil (`frontend/src/components/auth/two-factor-card.tsx`)**:
  - Tarjeta "Two-Factor Authentication" con el estado del 2FA. Activacion con codigo QR, clave manual y codigo de 6 digitos; desactivacion confirmada con un codigo valido.
  - Dependencia nueva `qrcode.react` para generar el QR en el navegador.
- **Panel de administracion (`frontend/src/components/admin/user-edit-dialog.tsx`)**:
  - Boton "Reset 2FA" en la ficha del usuario, visible solo si tiene el 2FA activo, con confirmacion previa.
- **Reset de 2FA (`POST /users/{user_id}/reset-2fa`)**:
  - Solo para el administrador de la plataforma. Desactiva el 2FA, elimina el secreto, cierra las sesiones activas del usuario y pone a cero su contador de intentos fallidos.
  - Registra la accion `2fa_reset` en `AuditLog` con el administrador y el usuario afectado.

### Seguridad

- **Verificacion de 2FA (`backend/auth.py` y `backend/routers/auth.py`)**:
  - `/verify-2fa` exige el token provisional (`2fa_pending`) y lo invalida tras verificar.
  - Limite de 5 fallos cada 10 minutos por usuario (429) en `/verify-2fa`, `/2fa/activate` y `/2fa/disable`. Fallo cerrado: si Redis no responde, 503.
  - Proteccion anti-replay: un mismo codigo solo se acepta una vez. Tolerancia de un paso (30 s) de desfase de reloj.
  - `/2fa/setup` devuelve 409 si el 2FA ya esta activo y `/2fa/disable` exige un codigo valido.
  - El emisor del QR se lee de `TOTP_ISSUER_NAME`.

### Cambios Internos

- Eliminados `resend2FA`, el boton "Resend Code" y la opcion "confiar en este dispositivo", que apuntaban a un endpoint inexistente. El login muestra mensajes especificos para los errores 429, 403 y 503.
- Corregido el comentario de `User.otp_secret`: el secreto ya se cifraba con Fernet.
- **Pruebas**: tests de backend para verificacion protegida, endpoints de 2FA y reset por administrador, y tests de vitest para la tarjeta del perfil, `verify2FA` y el cliente de API.

### Nota de despliegue

- Fijar `ENCRYPTION_KEY` en produccion: sin ella se genera una clave efimera y los secretos de 2FA quedan ilegibles tras cada reinicio.

---

## [0.7.1] - 2026-10-06

### Tipo de Cambio SemVer

- **PATCH**: Cabeceras de seguridad HTTP en el gateway Nginx.

### Seguridad

- **Gateway Nginx (`gateway/nginx.conf` y `gateway/nginx.dev.conf`)**:
  - `server_tokens off` para no exponer la version de Nginx.
  - Cabeceras `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` y `Permissions-Policy` restrictiva, todas con `always`.
  - `Content-Security-Policy-Report-Only` compatible con Next.js y react-pdf. En desarrollo permite ademas `'unsafe-eval'` y `ws:` por el HMR. Pendiente de pasar a modo `Content-Security-Policy` tras revisar la consola del navegador.
  - `proxy_hide_header X-Powered-By` en la ruta del frontend.
  - HSTS no incluido: la terminacion TLS esta fuera de este repositorio y debe confirmarse antes de anadirlo.

---

## [0.7.0] - 2026-10-05

### Tipo de Cambio SemVer

- **MINOR**: Integracion de analitica de producto con PostHog: inyeccion en build-time, inicializacion condicionada a la clave e identificacion de usuario sin datos personales.

### Funcionalidades y Mejoras

- **Analitica (`frontend/src/components/providers.tsx`)**:
  - Inicializacion de `posthog-js` solo si `NEXT_PUBLIC_POSTHOG_KEY` esta definida; sin clave no hace nada (desarrollo y tests).
  - Host por defecto `https://eu.i.posthog.com`, perfiles solo para usuarios identificados y grabacion de sesion con enmascarado de campos.
  - **Pageviews en SPA**: `capture_pageview: "history_change"` para capturar cambios de ruta en App Router sin reloads.
  - **Sanitizacion de URLs**: helper `sanitizeEvent` elimina query string y fragmentos en `$current_url`, `$referrer`, `$initial_current_url`, `$initial_referrer` (con tolerancia a valores no-URL) para evitar filtrar tokens en URLs como `/reset-password?token=...`.
  - **Proteccion en pagina de reset**: `disable_session_recording` desactiva la grabacion en `/reset-password` para no capturar el token en la sesion.
  - **Privacidad**: `persistence: "memory"` (sin almacenamiento entre sesiones) y `maskTextSelector: "*"` (enmascarado total de texto en replay).
- **Ciclo de vida de autenticacion (`frontend/src/context/AuthContext.tsx`)**:
  - `posthog.identify` con el id de usuario, el rol y el id de empresa; no se envia email ni nombre.
  - `posthog.reset` al cerrar sesion.
- **CI/CD**:
  - `frontend/Dockerfile` y workflows `deploy-dev.yml` y `deploy-prod.yml` pasan `NEXT_PUBLIC_POSTHOG_KEY` y `NEXT_PUBLIC_POSTHOG_HOST` como `build-args`.
- **Pruebas**: tests de vitest para `Providers` y `AuthProvider` (caso sin clave, identify y reset).

---

## [0.6.1] - 2026-10-05

### Tipo de Cambio SemVer

- **PATCH**: Endurecimiento operativo del despliegue de produccion: rotacion de logs, limites de recursos y workers de Uvicorn parametrizables.

### Funcionalidades y Mejoras

- **Despliegue (`docker-compose.prod.yml`)**:
  - Rotacion de logs `json-file` (`max-size: 20m`, `max-file: 5`) en todos los servicios mediante el ancla `x-logging`.
  - Limites de CPU y memoria (`deploy.resources.limits`) en `postgres`, `backend` y `frontend`, parametrizables con `POSTGRES_*_LIMIT`, `BACKEND_*_LIMIT` y `FRONTEND_*_LIMIT`.
  - Variable `WEB_CONCURRENCY` (por defecto 2) propagada al backend.
- **Backend (`backend/Dockerfile`)**:
  - `WEB_CONCURRENCY=2` por defecto para que Uvicorn arranque con 2 workers en produccion.
- **Documentacion**:
  - Nuevo analisis tecnico `docs/ANALISIS_DOCKER_COMPOSE.md` de los manifiestos Docker Compose.

---

## [0.6.0] - 2026-09-29

### Tipo de Cambio SemVer

- **MINOR**: Renovacion integral del Dashboard de Gestores con operativa en tiempo real, KPIs adaptativos, cache Redis e implementacion de bypass de autenticacion para desarrollo local.

### Funcionalidades y Mejoras

- **Dashboard de Gestores Modular (`frontend/src/components/manager/`)**:
  - `DashboardTodayCard`: Panel de operativa en tiempo real con conteo de monitores activos, horas programadas, resumen de tipos de turnos y listado cronologico de la jornada.
  - `DashboardKpis`: Selector de periodo (Hoy, Semana, Mes, Mes Anterior, Temporada, Personalizado) y tarjetas de KPIs adaptativas. Si la empresa no distingue bruto y neto, presenta una metrica unificada de liquidacion sin duplicar cifras.
  - `DashboardCharts`: Graficos dinamicos con Recharts y selector de metrica (Horas vs Coste). Muestra distribucion por servicios si hay 2+ tipos de turnos activos, o carga semanal acumulada por dias si hay 1 solo tipo.
  - `DashboardTeamTable`: Resumen de plantilla respetando el orden definido por el gestor (`sort_order`), eliminando clasificaciones de tipo ranking.
  - `DashboardHeaderActions`: Barra de acciones con boton principal para añadir partes de trabajo y exportacion en formato CSV.
- **Gestion y Administracion de Empresas**:
  - Ordenacion inteligente de empresas: activas primero y suspendidas al final, con ordenacion alfabetica secundaria.
  - Creacion de funcion de utilidad `formatPercentage` para evitar artefactos de punto flotante IEEE-754 en tipos de Seguridad Social.
  - Traduccion al espanol de todos los dialogos y componentes de administracion.
- **Backend y Rendimiento**:
  - Nuevo endpoint analitico `GET /companies/{company_id}/dashboard-summary` con agregacion optimizada de metricas del periodo, jornada actual y desglose por trabajador.
  - Integracion de cache Redis con TTL de 300 segundos e invalidacion reactiva ante mutaciones de partes de trabajo y cambios en ordenacion de miembros.
  - Manejo robusto de claves RSA no encriptadas en entornos locales de desarrollo.
- **Bypass de Desarrollo y Auto-Login**:
  - Creacion del modulo `dev_seed.py` para sembrado y garantia de existencia del usuario administrador (`admin@vesotel.com`) y empresa predeterminada.
  - Endpoints dedicados `GET /api/auth/dev-status` y `POST /api/auth/dev-login` para emision directa de cookies de sesion HttpOnly sin credenciales en entorno local.
  - Integracion en frontend (`AuthContext.tsx` y `LoginPage`) para detectar modo desarrollo, iniciar sesion automaticamente y auto-recuperar la sesion ante reinicios del backend (error 401).
- **Seguridad**:
  - Variable `ENCRYPTION_KEY` eliminada de la plantilla `env.example`; se documenta como comentario el comando para generarla.
- **Suite de Pruebas**:
  - Nuevos tests frontend en `manager-dashboard.test.tsx`, `companies.test.ts` y `utils.test.ts` (85 pruebas unitarias passing).
  - Nuevos tests backend en `test_dashboard_summary.py` (calculo de metricas, control de acceso y RBAC).
  - Pruebas de bypass de desarrollo y optimizaciones de compilacion frontend.

---

## [0.5.0] - 2026-09-29

### Tipo de Cambio SemVer

- **MINOR**: Transicion estructural a Arquitectura Hexagonal (Puertos y Adaptadores) y Clean Architecture, desacoplamiento del motor de calculo salarial y fiscal en capas de dominio puras, proteccion de endpoints y saneamiento contra replay attacks.

### Funcionalidades y Mejoras

- **Arquitectura Hexagonal en Backend (`backend/src/`)**:
  - Implementadas entidades de dominio puras (`User`, `Company`, `CompanyMember`, `WorkLog`) y Value Objects inmutables (`Money`, `WorkDuration`, `TaxConfiguration`, `RateDefinition`, `CalculationSnapshot`).
  - Creado `WorkLogCalculationService` para liquidacion de jornadas y retenciones impositivas, 100% aislado de SQLAlchemy, FastAPI y Redis.
  - Definidos puertos abstractos de repositorio (`UserRepositoryPort`, `CompanyRepositoryPort`, `WorkLogRepositoryPort`).
  - Desarrollados casos de uso de aplicacion (`CreateWorkLogUseCase`).
  - Implementados adaptadores y mappers de persistencia bidireccionales (`SqlAlchemyUserMapper`, `SqlAlchemyCompanyMapper`, `SqlAlchemyWorkLogMapper`, `SqlAlchemyWorkLogRepository`, `SqlAlchemyUserRepository`, `SqlAlchemyCompanyRepository`).
- **Seguridad, Autenticacion y Endpoints**:
  - Protegido el endpoint `GET /companies` requiriendo autenticacion obligatoria con `auth.get_verified_user` y filtrado multi-tenant por rol.
  - Subsanada vulnerabilidad de replay attack en reseteo de contrasenas mediante un solo uso de `jti` en tokens criptograficos.
  - Prevenido bypass de 2FA en incorporacion de miembros de empresa (`add_company_member`).
- **Clean Architecture en Frontend (`frontend/src/`)**:
  - Implementados Value Objects (`Money.ts`), entidades de dominio (`WorkLog.ts`) y servicios de calculo mensuales desacoplados (`WorkLogCalculationService.ts`).
  - Creado cliente HTTP tipado (`AxiosHttpClient.ts`) implementando el puerto `IHttpClient.ts`.
  - Desarrollados mappers (`WorkLogMapper.ts`) y repositorios API (`ApiWorkLogRepository.ts`).
- **Aseguramiento de Calidad**:
  - 100% de aprobacion en las suites de pruebas automatizadas en Pytest (backend) y Vitest (frontend).

---

## [0.4.0] - 2026-09-29

### Tipo de Cambio SemVer

- **MINOR**: Gobernanza visual de empresas (Fase 2 UI), aislamiento multi-tenant en supervision de miembros, desacoplamiento dinamico de turnos en partes, liquidaciones e informes PDF/impresion.

### Funcionalidades y Mejoras

- **Gobernanza de Empresas en UI**:
  - Incorporados switches y distintivos visuales de estado (Activa vs Suspendida, Gestionada vs Autonoma) en el panel de administracion de empresas (`CompaniesPageClient.tsx`) y dialogo de alta (`CompanyDialog.tsx`).
  - Incorporado alternador entre vista de tarjetas y vista de lista compacta con persistencia permanente en `localStorage` (`admin_companies_view_mode`).
  - Posibilidad de conmutar directamente el estado operativo y de gestion con persistencia inmediata.
- **Seguridad Multi-Tenant y Restriccion RBAC**:
  - Corregida fuga de datos en la vista de detalle de trabajador (`manager/users/[userId]/page.tsx`), garantizando que los registros filtrados pertenezcan estrictamente al conjunto de empresas visibles.
  - Bloqueada la alteracion no autorizada de roles en la edicion de miembros por parte de managers mediante conversion del selector a distintivo informativo de solo lectura.
  - Subsanado error de tipo en base de datos al activar/desactivar miembros con normalizacion booleana estricta y soporte para administradores de plataforma con contexto activo.
  - Protegida la configuracion de tasas contra valores invalidos (NaN) y solventado el bucle de renderizado en `CompanyMemberConfigCard`.
  - Auto-seleccion de la primera empresa gestionada en el panel de supervision de miembros (`manager/users/page.tsx`).
- **Gobernanza de Tarifas en Perfil**:
  - Resuelto error 403 Forbidden para trabajadores en la consulta de tarifas mediante eliminacion de dependencia con `/companies/detailed`.
  - Deteccion de modo gestionado en perfil de usuario con desactivacion de formulario, aviso informativo destacado y preservacion de configuraciones existentes.
- **Liquidaciones y Partes Diarios**:
  - Correccion en el conteo de servicios fijos (`unit === 'fixed'`) usando `logsCount` en lugar de `uniqueDays` en el resumen mensual de facturacion.
  - Formato de exportacion CSV compatible con hojas de calculo en Espana (separador punto y coma, coma decimal y codificacion BOM UTF-8).
  - Sustitucion de la pagina bloqueante de ajustes de manager por el panel completo de configuracion de escuela (`CompanyConfigurationTab`).
  - Soporte de turnos por rango de fechas (multidia) en partes diarios diarios para cualquier tipo configurado, sin restriccion estatica a turnos 'tutorial'.
  - Eliminacion de texto de depuracion y limites rigidos que descartaban franjas horarias tempranas o nocturnas.
- **Informes, Impresion y Exportacion**:
  - Erradicado el multiplicador fijo de 6 horas para tutoriales en informes visuales e impresion.
  - Calculo financiero basado en los campos efectivos de importes netos y brutos (`netAmount`, `grossAmount`).
  - Habilitado el filtrado por empresa y trabajador en la vista de impresion `/reports/print`.
  - Redisenado el informe PDF corporativo (`CompanyPDFReport.tsx`) con desglose de retenciones estimadas de IRPF y Seguridad Social segun `taxConfig`.

---

## [0.3.0] - 2026-09-28

### Tipo de Cambio SemVer

- **MINOR**: Gobernanza de empresas, modo empresa gestionada vs autonoma, control de actividad y restricciones estrictas RBAC.

### Funcionalidades y Mejoras

- **Base de Datos y Modelos**:
  - Migracion Alembic reversible \`8f10a2b3c4d5_anadir_is_active_e_is_managed_a_companies\` que anade columnas \`is_active\` e \`is_managed\` a la tabla \`companies\`.
  - Actualizados modelos SQLAlchemy y esquemas Pydantic con soporte camelCase (\`isActive\`, \`isManaged\`).
- **Gobernanza y RBAC**:
  - Restriccion estricta en cambio de roles: Se elimina la posibilidad de que un manager altere el rol de un usuario. Solo los administradores de empresa o administradores de plataforma pueden modificar roles.
  - Modo Empresa Gestionada (\`is_managed = True\`): Los trabajadores tienen sus tarifas (\`rates_config\`) en solo lectura y no pueden alterar turnos directamente.
  - Desactivacion de Empresa (\`is_active = False\`): Bloqueo total de operaciones, conmutacion de ambito y registro de turnos para usuarios regulares, permitiendo acceso administrativo unicamente a la administracion de plataforma.
- **Suite de Pruebas**:
  - Cobertura completa de politicas de gobernanza con \`test_governance.py\` (8/8 pruebas unitarias superadas).

---

## [0.2.0] - 2026-09-28

### Tipo de Cambio SemVer

- **MINOR**: Rediseño data-driven completo del dashboard de usuario y calculo dinamico de turnos laborales.

### Funcionalidades y Mejoras

- **Dashboard de Usuario Data-Driven**:
  - Eliminado el calculo estatico obsoleto de 6 horas por dia para turnos tutoriales (`days * 6`).
  - Agrupacion automatica y dinamica de metricas segun las unidades configuradas en la empresa (`hours`, `days`, turnos fijos o combinaciones hibridas) leyendo de `company.worklogDefinitions`.
  - Sustitucion de la tarta binaria rigida por tarjetas de ingresos y actividad real desglosada por tipo de turno.
  - Grafico de area interactivo y responsivo con Recharts adaptado a la tendencia mensual.
  - Internacionalizacion completa de fechas con soporte regional en espanol (`date-fns/locale/es`).

---

## [0.1.0] - 2026-09-24

### Tipo de Cambio SemVer

- **MINOR**: Version inicial del portal SaaS Ski (saas_ski_vesotel) con autenticacion, gestion de monitores, clases, jornadas y despliegue CI/CD en Komodo.

### Funcionalidades Iniciales

- **Arquitectura Monorepo y Gateway**:
  - Pasarela Nginx (gateway) unificando frontend Next.js en `/` y backend FastAPI en `/api/`.
  - Configurado entorno de desarrollo y produccion con Docker Compose.
- **Backend (FastAPI)**:
  - Modulos de autenticacion JWT y gestion de sesiones.
  - CRUD de usuarios, empresas, partes de trabajo (work logs) y modulos.
  - Base de datos PostgreSQL con migraciones Alembic y cache Redis.
- **Frontend (Next.js 16 / React 19)**:
  - Panel administrativo, planificador interactivo, gestion de monitores y partes.
  - Componentes de diseno accesibles con Tailwind CSS y Radix UI.
- **Pipelines CI/CD (GitHub Actions)**:
  - Flujo de integracion continua con linters, pruebas unitarias y comprobacion de tipos.
  - Workflows de despliegue continuo para desarrollo (`deploy-dev.yml`) y produccion (`deploy-prod.yml`) hacia Komodo con publicacion de imagenes en GHCR etiquetadas mediante SemVer.
