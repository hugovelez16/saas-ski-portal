# Documentacion

No hace falta leerlo todo. Busca tu tarea en la tabla y lee solo lo que indica.
Las reglas generales estan en [../CLAUDE.md](../CLAUDE.md).

| Fichero o carpeta | Contenido | Cuando leerlo |
|---|---|---|
| [flujo/git.md](flujo/git.md) | Ramas, commits, PR, merge, versionado y proteccion local | Antes del primer commit o PR |
| [flujo/issues.md](flujo/issues.md) | Plantillas, labels, estados derivados y criterio de "listo" | Al crear o refinar issues |
| [flujo/orca.md](flujo/orca.md) | Ciclo con Orca y sin Orca, con los comandos | Al lanzar, reanudar o limpiar un worktree |
| [flujo/orquestacion.md](flujo/orquestacion.md) | Lanzar y vigilar issues desde la sesion principal: scripts, monitor, menus de permiso y cierre | Antes de lanzar o vigilar agentes, sobre todo en una sesion nueva |
| [decisiones/](decisiones/) | ADRs: el porque de cada decision. 0001 versionado, 0002 ramas y merge, 0003 autenticacion, 0004 aislamiento multiempresa, 0005 matriz de permisos, 0006 estructura del backend por contexto, 0007 limites de lineas, 0008 API v1 y v2, 0009 modo de empresa, 0010 migraciones con paso previo, 0011 rate limit, 0012 soporte del PA, 0013 asistente de ayuda, 0014 contrato de errores | Si dudas de una decision o vas a cambiarla |
| [dominio/README.md](dominio/README.md) | Formato de las reglas `R-<ENT>-nn`, prefijos reservados y plantilla de fichero por entidad | Al escribir o citar reglas de dominio; despues, el fichero de la entidad que toque |
| [glosario.md](glosario.md) | Terminos de negocio, su nombre en el codigo y donde viven | Si un termino de la issue no te es claro o no sabes donde vive en el codigo |
| [preguntas-abiertas.md](preguntas-abiertas.md) | Decisiones de negocio sin cerrar, con ID `O<n>` | Si una regla esta `Abierto` o vas a decidir algo de negocio |
| [producto/resumen-producto.md](producto/resumen-producto.md) | Resumen ejecutivo del producto: que es, para quien, capacidades, diferenciales y modelo comercial | Al presentar o evaluar el producto |
| [producto/dossier-producto.md](producto/dossier-producto.md) | Dossier completo de producto por bloques funcionales, arquitectura, operacion y limites actuales | Al revisar el inventario completo del software |
| [producto/contenido-video.md](producto/contenido-video.md) | Analisis de capacidades y limites del trabajador, plan de videos (TikTok, Reels y YouTube), bloque para empresas y guia de produccion | Al preparar o grabar videos de producto y marketing |
| [producto/revision-base.md](producto/revision-base.md) | Propuesta: modelo minimo, matriz de permisos, configuracion por capas, recortes y reglas de estructura para la migracion, con cuestionario | Antes de disenar reglas de dominio, permisos o la migracion hexagonal, mientras siga en estado Propuesta |
| [producto/cobros.md](producto/cobros.md) | Modelo objetivo de cobro, reparto portal/Odoo, flujo mensual, fases 0-4 y datos conocidos de Odoo | Tareas de planes, limites, cobros o integracion con Odoo |
| [producto/notificaciones-administrador.md](producto/notificaciones-administrador.md) | Matriz de eventos push y correo para el administrador de plataforma, umbrales antirruido, diseno tecnico e issues por fase (#402) | Diseno o implementacion de notificaciones para el administrador de plataforma |
| [producto/evaluacion-empresa-autonoma-usuarios-existentes.md](producto/evaluacion-empresa-autonoma-usuarios-existentes.md) | Evaluacion de empresa autonoma inicial para usuarios existentes, consulta SQL de solo lectura, comparativa de opciones y borrador de decision (#404) | Decision sobre empresa autonoma para usuarios existentes o creacion de la issue de implementacion |
| [producto/preguntas-frecuentes.md](producto/preguntas-frecuentes.md) | Preguntas frecuentes en vocabulario de usuario, con pasos y ruta de pantalla; las carga el asistente de ayuda (#620) | Al cambiar una pantalla o un flujo que la FAQ describe |
| [planes-y-precios.md](planes-y-precios.md) | Planes comerciales y cambio de plan | Tareas de landing, planes o modulos de pago |
| [frontend/design.md](frontend/design.md) | Identidad visual: colores con clase y hex, tipografia, radios, sombras, botones, tarjeta de metrica, reglas del movil y lo prohibido | Cualquier tarea de interfaz, escritorio o movil |
| [frontend/evaluacion-librerias-calendario.md](frontend/evaluacion-librerias-calendario.md) | Comparativa entre FullCalendar, Schedule-X y `@event-calendar/core`, y decision vigente: FullCalendar solo MIT (`components/work-log-calendar/`) | Tareas del calendario del manager (`/manager/calendar`) o de `/daily-report` (`R-ACC-78`) |
| [frontend/e2e-movil.md](frontend/e2e-movil.md) | Pruebas Playwright del shell movil (`npm run test:e2e`), capturas en 390x844 y 844x390, API mockeada; fuera del CI obligatorio | Tareas del shell movil o de las pantallas moviles del worker |
| [operaciones/backups.md](operaciones/backups.md) | Backups de produccion y restauracion | Tareas de infra, migraciones destructivas o despliegue |
| [operaciones/despliegue.md](operaciones/despliegue.md) | Despliegue, paso previo de migraciones, rollback en Komodo, pipeline CI/CD, acceso publico con tunel SSH y versiones publicadas | Releases, migraciones con riesgo, CI/CD, despliegue o rollback de produccion |
| [operaciones/probar-en-local.md](operaciones/probar-en-local.md) | Guia de arranque en local con Docker Compose y prompt copiable para un agente de IA | Al levantar y verificar el entorno local desde cero |
| [operaciones/asistente.md](operaciones/asistente.md) | CLI `claude` en la imagen, token de suscripcion, variables en Komodo, limites y paso a API key | Tareas del asistente de ayuda o su despliegue |
| [operaciones/gateway-ip-real.md](operaciones/gateway-ip-real.md) | IP real tras los proxies (`TRUSTED_PROXIES`) y rate limit del gateway | Tareas del gateway, auth o despliegue |
| [operaciones/tareas-manuales-release.md](operaciones/tareas-manuales-release.md) | Variables, secretos y pasos manuales por entorno | Antes de una release |
| [operaciones/datos-de-prueba.md](operaciones/datos-de-prueba.md) | Scripts idempotentes para poblar la empresa Demo y crear una empresa gestionada de prueba en local y preproduccion | Al cargar o comprobar datos de prueba |
| [legal/](legal/) | Textos legales y contrato de encargado del tratamiento | Tareas de paginas legales, RGPD o datos personales |
