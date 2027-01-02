# Mapa de pantallas

Que pantalla usar para cada tarea, con su ruta, su nombre en el menu, como llegar (menu y boton) y el rol que la ve. Lo usa el asistente de ayuda (#328, #429) para citar pantallas reales. Fuentes: `frontend/src/app/(app)/` (rutas), `frontend/src/app/(app)/layout.tsx` (menus de escritorio y movil), `frontend/src/components/mobile/more-sheet.tsx` (hoja "Más") y `frontend/src/lib/help/content.ts` (textos de cada pagina). Si una pantalla no esta aqui, no existe: no se debe inventar su nombre ni su ruta. Cada seccion cabe en 800 caracteres (limite de recuperacion del asistente): al anadir texto, comprueba `backend/tests/assistant/test_mapa_pantallas.py`.

## Acceso

### Iniciar sesion (ruta /login)

Como llegar: "Acceder" en la portada. Arriba, "Continuar con Google"; debajo, correo, contraseña (con "¿Olvidaste tu contraseña?") y el boton "Iniciar sesión". Quien no tiene cuenta usa "Crear cuenta" o entra con la invitacion de una empresa.

## Menus y navegacion

El menu depende del rol y de la empresa activa. En escritorio es el menu lateral; abajo tiene "Cambiar de empresa", el nombre del usuario (perfil), "Tutorial", "Novedades", "Soporte", "Cerrar sesión" y, debajo, el enlace "Información legal". En movil hay una barra inferior con tres entradas, un boton "+" para anadir un turno y un boton "Más" que abre una hoja con: las demas pantallas del rol, Perfil, Tutorial, Novedades, Soporte y Cerrar sesión. En movil, "Cambiar de empresa" y la información legal estan en el Perfil. El chat del asistente (ruta `/help`), el WhatsApp y el tutorial estan en el boton de ayuda ("?"). "Novedades" muestra lo nuevo de cada version; un punto avisa si hay una sin ver. La version aparece junto a "Novedades" en el menu lateral y en la hoja "Más".

### Cambiar de empresa y empresas propias

Como llegar: "Cambiar de empresa" en el menu lateral en escritorio; en el Perfil en movil. Abre "Tus empresas": ademas de elegir empresa o rol, permite crear una empresa propia (autonoma, en la que solo estas tu) con el boton "Nueva empresa": se escribe el nombre, se pulsa "Crear" y la sesion pasa a esa empresa. Si la empresa activa es propia, "Cambiar nombre" la renombra. Cada usuario puede tener como maximo 5 empresas propias activas (R-EMP-52). El administrador de la plataforma no ve "Nueva empresa".

### Volver atras en movil

Como llegar: en movil, toda pantalla que no este en la barra inferior tiene una flecha "Volver" a la izquierda de la cabecera. Lleva a la pantalla anterior; si la pantalla se abrio directamente (un enlace o un aviso), lleva a la lista de la que depende o a la primera entrada de la barra. Los textos legales tienen la misma flecha. En el acceso, "Volver a la página de inicio" lleva a la portada y, en el paso del codigo de verificacion, "Volver a iniciar sesión" permite cambiar de cuenta. Las hojas que suben desde abajo ("Más", la ayuda y el detalle de un turno) se cierran deslizando hacia abajo, con la X o pulsando fuera.

## Trabajador

### Inicio del trabajador (ruta /dashboard)

Como llegar: menu "Inicio", en escritorio y en la barra inferior del movil. Pantalla "Mi panel": resumen mensual de la actividad y de lo ganado en la empresa activa. Muestra ingresos, dias de actividad, actividad por tipo de turno y los ultimos turnos en "Actividad Reciente". Al pulsar un turno se abre su detalle con el desglose de pago. Se cambia de mes con las flechas. En movil y empresa gestionada no muestra importes ni desglose.

### Turnos del trabajador (ruta /list)

Como llegar: menu "Turnos", en escritorio y en la barra inferior del movil. Lista de todos los turnos propios. Para ver los turnos y lo que se gana por cada uno es la pantalla indicada: se filtra por tipo y rango de fechas, y pulsar un turno abre su detalle. En escritorio (pantalla "Mis partes de trabajo") cada turno lleva su importe, se ordena por importe y se exporta con "Exportar CSV". En movil (pantalla "Turnos") no se ordena ni se exporta, y en empresa gestionada no hay importes: estan en "Informes Personales" (`/reports`). Editar o eliminar un turno solo es posible en empresa autonoma.

### Calendario del trabajador (ruta /calendar)

Como llegar: menu "Calendario", en escritorio y en la barra inferior del movil. Pantalla "Mi calendario": los turnos propios sobre un calendario, con colores para vacaciones, baja medica y asuntos propios. Pulsar un turno abre su detalle. En empresa autonoma se crea un turno con "Añadir registro" o pulsando un dia, y en movil con el boton "+" de la barra inferior; en gestionada no.

### Parte diario del trabajador (ruta /daily-report)

Como llegar: menu "Parte Diario" en escritorio; en movil, "Más" y "Parte Diario". Solo aparece si la empresa tiene activo el modulo de parte diario. Muestra, por dia, los turnos de la empresa y quien trabaja cuando. Es solo de consulta.

### Informes del trabajador (ruta /reports)

Como llegar: menu "Informes Personales" en escritorio; en movil, "Más" y "Informes Personales". Es gratis: no necesita el modulo de informes. Pantalla "Mis informes": genera un informe de los turnos propios con sus importes en la empresa activa para un mes, una temporada o un rango, y se descarga en PDF o CSV. No incluye datos de otros usuarios. Los informes de empresa y de empleado son otra pantalla, la de informes del gestor.

### Perfil y contrasena (ruta /profile)

Como llegar: en escritorio, pulsa tu nombre abajo del menu lateral; en movil, "Más" y "Perfil". Sirve para cambiar la contrasena, activar la verificacion en dos pasos y editar tus datos. Dos bloques. "Mi cuenta" (todas tus empresas): datos personales ("Datos personales"), cambio de contrasena ("Cambiar contraseña"), verificacion en dos pasos ("Verificación en dos pasos") y "Notificaciones". "En <nombre de la empresa activa>" (solo esa empresa, no se muestra sin ella): "Preferencias de avisos", "Calendario de turnos" (enlace iCal privado). Las tarifas y los tipos de turno estan en "Mis tarifas".

### Mis tarifas (ruta /my-rates)

Como llegar: menu "Mis tarifas" en escritorio; en movil, "Más" y "Mis tarifas". La ven el trabajador y el gestor, para la empresa activa. Tarjeta "Tarifas de la empresa": importe por tipo de turno, pluses, bruta o neta, impuestos y "Guardar tarifas". El trabajador de empresa gestionada solo las consulta; en autonoma las edita. La tarjeta "Tipos de turno y pluses" la ve el gestor, y el trabajador de empresa autonoma si es el unico miembro activo.

## Gestor (manager)

### Dashboard del gestor (ruta /manager/dashboard)

Como llegar: menu "Dashboard" en escritorio; "Inicio" en la barra inferior del movil. Pantalla "Panel de la empresa": operativa de hoy, metricas del periodo (horas, partes registrados, liquidacion y coste), graficos por tipo de turno y "Resumen de Plantilla". Se anade un registro con "Añadir Registro" y se exportan los registros con "Exportar CSV".

### Calendario del gestor (ruta /manager/calendar)

Como llegar: menu "Calendario", en escritorio y en la barra inferior del movil. Sirve para anadir un turno al equipo. Pantalla "Calendario del equipo" con vistas Dia, Semana, Mes y Lista. Permite filtrar por miembro y anadir (boton "Añadir Registro"), abrir, editar y eliminar turnos del equipo. La vista Dia hace de parte diario.

### Turnos del gestor (ruta /manager/shifts)

Como llegar: menu "Turnos", en escritorio y en la barra inferior del movil. Tabla con todos los turnos de la empresa activa, cada uno con su importe. Se filtra por rango de fechas, usuario y tipo; pulsar un turno abre el desglose de pago; se edita o elimina con el lapiz o la papelera. Aqui no se crean turnos: se anaden desde el dashboard o el calendario.

### Usuarios de la empresa (ruta /manager/users)

Como llegar: menu "Usuarios" en escritorio; en movil, "Más" y "Usuarios". Sirve para invitar a un trabajador por correo. Pantalla "Usuarios de la empresa": miembros, activar o desactivar trabajadores, orden de la plantilla e invitaciones por correo. Pulsar un miembro abre su ficha en `/manager/users/[userId]`, con las pestanas "Actividad", "Historial de turnos" y "Tarifas" (tarifas del miembro).

### Facturacion (ruta /manager/billing)

Como llegar: menu "Facturación" en escritorio; en movil, "Más" y "Facturación". Tabla de facturacion por mes o rango de fechas, exportable a CSV con "Exportar CSV".

### Informes del gestor (ruta /manager/reports)

Como llegar: menu "Informes" en escritorio; en movil, "Más" y "Informes". Solo con el modulo de informes (`reports`) activo. Informes de horas e importes de la empresa o de un empleado, en PDF o CSV. El informe de los turnos propios es gratis para todos y esta en `/reports`.

### Avisos al equipo (ruta /manager/notifications)

Como llegar: menu "Avisos al equipo" en escritorio; en movil, "Más" y "Avisos al equipo". Solo con el modulo de notificaciones push activo. Envia un aviso de texto a todo el equipo o a miembros elegidos.

### Parte diario del gestor

Como llegar: el gestor no tiene entrada "Parte Diario" en el menu. El parte de un dia se consulta en "Calendario" (`/manager/calendar`), con la vista Dia.

### Ajustes de la empresa (ruta /manager/settings)

Como llegar: entrada "Ajustes" en el menu lateral del gestor; en movil, boton "Más" y "Ajustes". Sirve para cambiar los tipos de turno de la empresa. Pantalla "Ajustes de la empresa": tipos de turno, impuestos por defecto, tarifa bruta por defecto y modulos activos.

## Administrador de plataforma

Sin empresa activa (sin elegir empresa ni rol) el menu lateral muestra el grupo "Administración Plataforma". En movil la barra inferior lleva "Empresas", "Usuarios" y "Módulos", y el resto va en "Más". Si el administrador suplanta a un usuario, ve las pantallas de ese usuario en solo lectura. Cada pantalla de administrador tiene su seccion abajo.

### Gestion de empresas (ruta /admin/companies)

Como llegar: menu "Gestión de Empresas" en escritorio; "Empresas" en la barra inferior del movil. Sirve para suspender una empresa. Alta, suspension y modo gestionado o autonomo de cada empresa. El detalle esta en `/admin/companies/[companyId]`.

### Parte diario del administrador (ruta /admin/daily-reports)

Como llegar: menu "Parte Diario" en escritorio; en movil, "Más" y "Parte Diario". Lo que hace cada miembro de una empresa hora a hora.

### Usuarios de la plataforma (ruta /admin/users)

Como llegar: menu "Usuarios" en escritorio y en la barra inferior del movil. Usuarios de la plataforma, su ficha en `/admin/users/[userId]` y la simulacion de un usuario. La ficha tiene las pestanas "Historial de Partes", "Empresas & Configuración" y "Sesiones". En "Sesiones" se ven las sesiones del usuario (dispositivo, IP, creacion, ultima actividad y si esta activa, revocada o caducada) y se cierra una con "Cerrar sesión" o todas las activas con "Cerrar todas"; cada consulta y cada cierre quedan en la auditoria.

### Modulos (ruta /admin/modules)

Como llegar: menu "Módulos" en escritorio y en la barra inferior del movil. Modulos y suscripciones por empresa. Detalle en `/admin/modules/[moduleId]`.

### Auditoria (ruta /admin/audit-logs)

Como llegar: menu "Auditoría" en escritorio; en movil, "Más" y "Auditoría". Registro de acciones.

### Reportes de soporte (ruta /admin/support-reports)

Como llegar: menu "Reportes de soporte" en escritorio; en movil, "Más" y "Reportes de soporte". Listado, filtro y resolucion de reportes de soporte.

### Notificaciones del administrador (ruta /admin/notifications)

Como llegar: menu "Notificaciones" en escritorio; en movil, "Más" y "Notificaciones". Contadores de envios por empresa.

### Informe de uso (ruta /admin/usage-report)

Como llegar: menu "Informe de uso" en escritorio; en movil, "Más" y "Informe de uso". Uso mensual por escuela para facturar.

## Empresa gestionada y autonoma

### Diferencias entre empresa gestionada y autonoma

En una empresa gestionada los turnos los registra el equipo gestor: el trabajador ve sus turnos en "Turnos" (`/list`), con importes solo en escritorio. En movil, ni "Turnos" ni "Inicio" (`/dashboard`) muestran importes: estan en "Informes Personales" (`/reports`). El trabajador no crea ni edita turnos ni cambia sus tarifas. En una empresa autonoma el trabajador registra y edita sus propios turnos y edita sus tarifas en "Mis tarifas".
