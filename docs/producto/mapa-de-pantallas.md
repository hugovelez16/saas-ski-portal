# Mapa de pantallas

Que pantalla usar para cada tarea, con su ruta, su nombre en el menu y el rol que la ve. Lo usa el asistente de ayuda (#328) para citar pantallas reales. Fuentes: `frontend/src/app/(app)/` (rutas), `frontend/src/app/(app)/layout.tsx` (menus de escritorio y movil) y `frontend/src/lib/help/content.ts` (textos de cada pagina). Si una pantalla no esta aqui, no existe: no se debe inventar su nombre ni su ruta.

## Menus y navegacion

El menu depende del rol activo y de la empresa activa. En escritorio es el menu lateral. En movil hay una barra inferior con tres entradas, un boton "+" para anadir un turno (solo si el usuario puede registrar turnos) y un boton "Más" que abre una hoja con el resto: Perfil, las demas pantallas del rol, Ayuda (el chat del asistente), Asistente (abre el tutorial guiado), Cambiar contexto, Soporte, Informacion legal y Cerrar sesion. Con "Cambiar contexto" se elige otra empresa u otro rol, si hay mas de uno. La ruta `/help` es el chat del asistente de ayuda; en escritorio se llega con "Preguntar al asistente" en el boton flotante de ayuda.

## Trabajador

### Inicio del trabajador (ruta /dashboard)

Menu "Inicio" en escritorio y en movil (barra inferior). Pantalla "Mi panel": resumen mensual de la actividad y de lo ganado en la empresa activa. Muestra ingresos, dias de actividad, actividad por tipo de turno y los ultimos turnos en "Actividad Reciente". Al pulsar un turno se abre su detalle con el desglose de pago. Se cambia de mes con las flechas.

### Turnos del trabajador (ruta /list)

Menu "Turnos" en escritorio y en movil (barra inferior). Pantalla "Mis partes de trabajo": lista de todos los turnos propios, cada uno con fecha, tipo, descripcion, duracion e importe. Para ver los turnos y lo que se gana por cada uno es la pantalla indicada: se filtra por tipo y rango de fechas, se ordena por importe y se exporta con "Export CSV". Pulsar un turno abre su detalle con el desglose de pago. Editar o eliminar un turno solo es posible en empresa autonoma.

### Calendario del trabajador (ruta /calendar)

Menu "Calendario" en escritorio y en movil (barra inferior). Pantalla "Mi calendario": los turnos propios sobre un calendario, con colores para vacaciones, baja medica y asuntos propios. Pulsar un turno abre su detalle. En empresa autonoma se crea un turno con "Add Work Log" o pulsando un dia; en gestionada no.

### Parte diario del trabajador (ruta /daily-report)

Menu "Parte Diario" (en movil dentro de "Más"). Solo aparece si la empresa tiene activo el modulo de parte diario. Muestra, por dia, los turnos de la empresa y quien trabaja cuando. Es solo de consulta.

### Informes del trabajador (ruta /reports)

Menu "Informes Personales" (en movil dentro de "Más"). Solo aparece si la empresa tiene activo el modulo de informes. Pantalla "Mis informes": genera un informe de los turnos propios con sus importes para un mes, una temporada o un rango, y se descarga en PDF o CSV.

### Perfil (ruta /profile)

Enlace al nombre del usuario en el menu lateral y entrada "Perfil" de "Más" en movil. Se organiza en dos bloques:

- "Mi cuenta" (afecta a todas tus empresas): datos personales ("User Information"), cambio de contrasena ("Change Password"), verificacion en dos pasos ("Two-Factor Authentication") y "Notificaciones" (permiso del navegador y dispositivos suscritos).
- "En <nombre de la empresa activa>" (solo esta empresa; cambia con la empresa activa y no se muestra sin ella): "Preferencias de avisos" (tipos de aviso y horas de silencio), "Calendario de turnos" (enlace iCal privado) y "Tarifas de la Empresa" (importe por tipo de turno). En empresa gestionada las tarifas las fija la empresa y no se pueden editar; en autonoma el trabajador las edita.

## Gestor (manager)

### Dashboard del gestor (ruta /manager/dashboard)

Menu "Dashboard" en escritorio; "Inicio" en movil (barra inferior). Pantalla "Panel de la empresa": operativa de hoy, metricas del periodo (horas, partes registrados, liquidacion y coste), graficos por tipo de turno y "Resumen de Plantilla". Desde aqui se anade un registro con "Añadir Registro" y se exportan los registros con "Exportar CSV".

### Calendario del gestor (ruta /manager/calendar)

Menu "Calendario" en escritorio y en movil (barra inferior). Pantalla "Calendario del equipo" con vistas Dia, Semana, Mes y Lista. Permite filtrar por miembro, anadir, abrir, editar y eliminar turnos del equipo. La vista Dia hace de parte diario.

### Turnos del gestor (ruta /manager/shifts)

Menu "Turnos" en escritorio y en movil (barra inferior). Tabla con todos los turnos de la empresa activa, cada uno con su importe. Se filtra por rango de fechas, usuario y tipo; pulsar un turno abre el desglose de pago; se edita o elimina con el lapiz o la papelera. Aqui no se crean turnos: se anaden desde el dashboard, el calendario o el parte diario.

### Usuarios de la empresa (ruta /manager/users)

Menu "Usuarios" (en movil dentro de "Más"). Pantalla "Usuarios de la empresa": miembros, activar o desactivar trabajadores, orden de la plantilla e invitaciones por correo. Pulsar un miembro abre su ficha en `/manager/users/[userId]`, con las pestanas "Dashboard", "Work History" y "Rates" (tarifas del miembro).

### Facturacion (ruta /manager/billing)

Menu "Facturación" (en movil dentro de "Más"). Tabla de facturacion por mes o rango de fechas, exportable a CSV.

### Informes del gestor (ruta /reports)

Menu "Informes" (en movil dentro de "Más"). Solo con el modulo de informes activo. Informes de horas e importes de la empresa, de un empleado o propios, en PDF o CSV.

### Avisos al equipo (ruta /manager/notifications)

Menu "Avisos al equipo" (en movil dentro de "Más"). Solo con el modulo de notificaciones push activo. Envia un aviso de texto a todo el equipo o a miembros elegidos.

### Parte diario del gestor

El gestor no tiene una entrada "Parte Diario" en el menu: consulta el parte de un dia en la vista Dia de "Calendario" (`/manager/calendar`).

### Ajustes de la empresa (ruta /manager/settings)

Pantalla "Ajustes de la empresa": tipos de turno, impuestos por defecto, tarifa bruta por defecto y modulos activos. No tiene entrada en el menu de escritorio ni en el movil: solo se llega con su ruta.

## Administrador de plataforma

Con el contexto neutro (sin elegir empresa ni rol) el menu lateral muestra el grupo "Administración Plataforma". En movil la barra inferior lleva "Empresas", "Usuarios" y "Módulos", y el resto va en "Más". Si el administrador cambia a un contexto de gestor o de trabajador, ve las pantallas de ese rol.

### Pantallas del administrador

- "Gestión de Empresas" (`/admin/companies`): alta, suspension y modo gestionado o autonomo de cada empresa. El detalle esta en `/admin/companies/[companyId]`.
- "Parte Diario" (`/admin/daily-reports`): lo que hace cada miembro de una empresa hora a hora.
- "Usuarios" (`/admin/users`): usuarios de la plataforma, su ficha en `/admin/users/[userId]` y la simulacion de un usuario.
- "Módulos" (`/admin/modules`): modulos y suscripciones por empresa. Detalle en `/admin/modules/[moduleId]`.

### Control y seguimiento del administrador

- "Auditoría" (`/admin/audit-logs`): registro de acciones.
- "Reportes de soporte" (`/admin/support-reports`): listado, filtro y resolucion de reportes de soporte.
- "Notificaciones" (`/admin/notifications`): contadores de envios por empresa.
- "Informe de uso" (`/admin/usage-report`): uso mensual por escuela para facturar.

## Empresa gestionada y autonoma

### Diferencias entre empresa gestionada y autonoma

En una empresa gestionada los turnos los registra el equipo gestor: el trabajador ve sus turnos y sus importes en "Turnos" (`/list`); en movil, "Inicio" (`/dashboard`) no muestra importes en empresa gestionada. El trabajador no crea ni edita turnos ni cambia sus tarifas. En una empresa autonoma el trabajador registra y edita sus propios turnos y edita sus tarifas en "Perfil".