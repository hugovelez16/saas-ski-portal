// Registro estático de ayuda por página. Las claves son rutas normalizadas
// (segmentos dinámicos como [companyId]). Sin emojis.
//
// Las entradas ampliadas añaden `summary` (para qué sirve la página) y `notes`
// (avisos de rol o de reglas). Describen solo el comportamiento actual de la
// aplicación y citan los textos de la interfaz tal como aparecen en pantalla.

import { ASSISTANT_NAME } from "@/lib/assistant-name";

export type HelpRole = "admin" | "manager" | "worker";

export interface HelpEntry {
    title: string;
    actions: string[];
    /** Para qué sirve la página. Opcional: solo las entradas ampliadas lo llevan. */
    summary?: string;
    /** Avisos de rol o de reglas (cuándo algo puede no aparecer). Opcional. */
    notes?: string[];
}

/** Entrada con una sola variante o una por rol (páginas compartidas). */
export type HelpEntryDef = HelpEntry | Record<HelpRole, HelpEntry>;

export const DEFAULT_HELP: HelpEntry = {
    title: "Esta página",
    actions: [
        "Usar el menú lateral para moverte entre las secciones disponibles para tu rol.",
        "Cambiar de empresa o de rol desde el selector del menú, si tienes más de uno.",
        "Consultar tu perfil y cerrar sesión desde el menú.",
    ],
};

export const HELP_CONTENT: Record<string, HelpEntryDef> = {
    // Administración de plataforma
    "/admin/audit-logs": {
        title: "Auditoría",
        actions: [
            "Filtrar los registros por empresa, acción, actor, usuario afectado y rango de fechas.",
            "Aplicar o limpiar los filtros.",
            "Expandir una fila para ver el detalle del registro.",
            "Paginar con Anterior y Siguiente.",
            "Purgar los registros anteriores a una fecha, con motivo opcional.",
        ],
    },
    "/admin/support-reports": {
        title: "Reportes de soporte",
        actions: [
            "Filtrar los reportes por estado (nuevo o resuelto) y tipo (manual o error).",
            "Expandir una fila con Ver para revisar descripción, URL, detalle técnico, User-Agent, autor y empresa.",
            "Marcar un reporte como resuelto o reabrirlo.",
            "Paginar con Anterior y Siguiente.",
        ],
    },
    "/admin/notifications": {
        title: "Notificaciones",
        actions: [
            "Elegir la empresa cuyos contadores quieres consultar.",
            "Filtrar los contadores por rango de fechas con Desde y Hasta.",
            "Revisar enviadas, fallidas, descartadas y pendientes, y la tasa de entrega.",
            "Revisar las suscripciones activas y deshabilitadas.",
            "Ver el desglose por tipo de notificación.",
        ],
    },
    "/admin/companies": {
        title: "Gestión de empresas",
        summary:
            "Aquí das de alta y supervisas todas las empresas de la plataforma, y decides si están activas y si funcionan en modo gestionado o autónomo.",
        actions: [
            "Buscar una empresa: escribe en el campo \"Buscar empresa...\".",
            "Cambiar la vista entre \"Tarjetas\" y \"Lista\" con los botones junto al buscador.",
            "Crear una empresa: pulsa \"Nueva Empresa\", escribe el nombre, elige si es gestionada y si está activa, define los impuestos y guarda.",
            "Suspender o reactivar una empresa con el interruptor de Activa/Suspendida de su tarjeta o fila. Se pide confirmación y, al suspender, un motivo opcional que solo queda en la auditoría.",
            "Pasar una empresa a modo gestionado o autónomo con el interruptor \"Modo Gestionada\", también con confirmación.",
            "Abrir el detalle de una empresa pulsando su tarjeta o su fila.",
        ],
        notes: [
            "En una empresa gestionada, la dirección central fija las tarifas y gestiona los turnos; los trabajadores no pueden modificar turnos ni salarios.",
            "Mientras una empresa está suspendida, sus miembros no pueden operar. Las empresas suspendidas aparecen al final del listado.",
            "Si no ves los interruptores de suspensión y de modo gestionado, tu cuenta no tiene permiso de escritura sobre empresas.",
        ],
    },
    "/admin/companies/[companyId]": {
        title: "Detalle de empresa",
        summary:
            "Panel avanzado de una empresa: sus miembros, invitaciones, tarifas e impuestos por miembro y su configuración.",
        actions: [
            "Editar el nombre: pulsa el lápiz junto al título de la empresa.",
            "Añadir un miembro: pulsa \"Add Member\", elige un usuario de la lista y confirma.",
            "Promover a manager o pasar a trabajador: en las pestañas \"Trabajadores\" y \"Managers\", usa los botones \"Promover\" o \"Degradar\" de la fila.",
            "Activar o desactivar a un miembro con el interruptor \"Activo\" de su fila.",
            "Revisar las tarifas e impuestos de todos en la pestaña \"Tasas & IRPF\" y pulsar la fila de un usuario para abrir \"Editar Tarifas\".",
            "Ajustar tipos de turno, impuestos por defecto y ajustes de la empresa en la pestaña \"Configuración\".",
            "Gestionar las invitaciones por correo en la pestaña \"Invitaciones\".",
        ],
        notes: [
            "Editar el nombre, añadir miembros, promover y degradar solo está disponible para el administrador de plataforma con permiso de escritura; si no ves esos botones, es por eso.",
            "La pestaña \"Invitaciones\" solo aparece si tu rol puede invitar miembros.",
            "Pulsar la fila de un miembro para abrir su ficha de usuario solo funciona como administrador de plataforma.",
        ],
    },
    "/admin/daily-reports": {
        title: "Parte diario",
        summary:
            "Muestra, para el día elegido, qué hace cada miembro de una empresa hora a hora, y permite añadir registros.",
        actions: [
            "Elegir la empresa en el selector \"Selecciona una empresa\".",
            "Cambiar de día con \"Today\", las flechas de día anterior y siguiente, o el selector de fecha.",
            "Añadir un registro: pulsa \"Add Log\", o pulsa una celda vacía del usuario y la hora que quieras.",
            "Consultar un turno pulsando sobre él para abrir su detalle.",
            "Abrir la ficha de un usuario pulsando su nombre.",
        ],
        notes: [
            "En esta página el detalle del turno es de solo lectura: no ofrece editar ni eliminar. Para modificar un turno usa la ficha del usuario.",
            "Los usuarios activos aparecen primero, después los inactivos, y los managers y administradores al final.",
            "Si no hay empresas, verás \"No hay empresas disponibles.\".",
        ],
    },
    "/admin/modules": {
        title: "Módulos",
        actions: [
            "Crear un módulo nuevo con código, nombre y descripción.",
            "Abrir el detalle de un módulo desde su tarjeta.",
            "Añadir una suscripción a una empresa, con estado, caducidad y notas.",
            "Editar o cancelar una suscripción existente.",
        ],
    },
    "/admin/modules/[moduleId]": {
        title: "Detalle de módulo",
        actions: [
            "Editar el nombre y la descripción del módulo.",
            "Activar o desactivar el módulo y guardar los cambios.",
            "Añadir una suscripción a una empresa.",
            "Editar o cancelar una suscripción asignada.",
            "Volver a la lista de módulos.",
        ],
    },
    "/admin/usage-report": {
        title: "Informe de uso",
        actions: [
            "Elegir el mes del informe con el selector \"Mes\".",
            "Consultar por escuela el plan, si el mes está activo y el pico de monitores y responsables, para facturar en Odoo.",
        ],
    },
    "/admin/users": {
        title: "Usuarios",
        summary:
            "Lista de todos los usuarios de la plataforma, para crearlos, localizarlos, abrir su ficha o ver la aplicación como ellos.",
        actions: [
            "Buscar un usuario: escribe su email en \"Buscar por email...\".",
            "Crear un usuario: pulsa \"Add New User\" y rellena nombre, apellidos, email, rol de sistema, estado y empresa (o \"No company (Personal)\"). Por defecto se envía un correo de bienvenida.",
            "Simular a un usuario: pulsa el botón del fantasma de su fila. Entras como ese usuario y vas a su panel.",
            "Abrir la ficha de un usuario pulsando su fila.",
        ],
        notes: [
            "Mientras simulas a un usuario ves la aplicación como él, en modo de solo lectura: no podrás crear ni editar turnos.",
            "Esta página es solo para administradores de plataforma.",
        ],
    },
    "/admin/users/[userId]": {
        title: "Ficha de usuario",
        actions: [
            "Añadir un parte de trabajo al usuario.",
            "Editar los datos del usuario.",
            "Revisar y paginar el historial de partes.",
            "Configurar por empresa el rol, las opciones y los impuestos del usuario.",
        ],
    },

    // Trabajador
    "/dashboard": {
        title: "Mi panel",
        summary:
            "Resumen mensual de tu actividad y de lo que has ganado en la empresa activa.",
        actions: [
            "Cambiar de mes con las flechas de \"Mes anterior\" y \"Mes siguiente\".",
            "Alternar entre \"Vista General\" (ingresos, días de actividad, actividad por tipo, tendencia y últimos partes) y \"Analítica\" (evolución de ingresos y desglose por tipo).",
            "Registrar un turno nuevo con el botón \"Añadir registro\".",
            "Abrir el detalle de un turno pulsando su fila en \"Actividad Reciente\"; ahí ves el desglose de pago.",
        ],
        notes: [
            "En el detalle, el botón \"Editar\" solo aparece si tienes permiso para editar ese turno; no hay opción de eliminar desde este panel.",
            "Si tu empresa es gestionada, los turnos los registra el equipo gestor: aunque veas el botón \"Añadir registro\", no podrás crear ni editar turnos.",
            "Si tu empresa es autónoma, para eliminar un turno ve a \"Turnos\".",
        ],
    },
    "/list": {
        title: "Mis partes de trabajo",
        summary:
            "Listado de todos tus turnos en la empresa activa, para filtrarlos, exportarlos y mantenerlos.",
        actions: [
            "Filtrar con \"Tipo\" y \"Rango de fechas\".",
            "Agrupar los partes por mes o por tipo con \"Agrupar por\".",
            "Ordenar pulsando la cabecera de fecha, tipo, descripción, duración o importe.",
            "Exportar: pulsa \"Exportar CSV\", marca las columnas que quieres y pulsa \"Descargar CSV\".",
            "Crear un turno con \"Añadir registro\".",
            "Editar o eliminar un turno con el lápiz o la papelera de su fila; al eliminar se pide confirmación.",
            "Ver el detalle de un turno pulsando su fila.",
        ],
        notes: [
            "\"Añadir registro\", el lápiz y la papelera solo aparecen si puedes registrar o editar turnos. En una empresa gestionada los registra el equipo gestor y no los verás.",
            "\"Exportar CSV\" está disponible siempre.",
        ],
    },
    "/calendar": {
        title: "Mi calendario",
        summary:
            "Tus turnos sobre un calendario, con colores propios para vacaciones, baja médica y asuntos propios.",
        actions: [
            "Ver tus turnos del mes en el calendario.",
            "Abrir el detalle de un turno pulsándolo.",
            "Crear un turno con \"Añadir registro\" o pulsando un día, que rellena esa fecha.",
        ],
        notes: [
            "Desde el calendario solo consultas el detalle: para editar o eliminar un turno usa \"Turnos\".",
            "Si tu empresa es gestionada, no verás el botón ni podrás crear turnos pulsando un día: lo hace el equipo gestor.",
        ],
    },

    // Manager
    "/manager/dashboard": {
        title: "Panel de la empresa",
        summary:
            "Centro de control de la empresa activa: qué pasa hoy, métricas del periodo y estado de la plantilla.",
        actions: [
            "Ver la operativa de hoy: monitores, horas programadas y turnos. \"Planificación Diaria\" lleva al parte diario.",
            "Elegir el periodo (Hoy, Esta Semana, Este Mes, Mes Anterior, Temporada o Personalizado) para ver horas, partes registrados, liquidación y coste.",
            "Revisar la evolución de actividad y la distribución por tipo de turno en los gráficos.",
            "Buscar a un miembro en \"Resumen de Plantilla\" y pulsarlo para abrir su ficha.",
            "Añadir un registro a uno o varios miembros con \"Añadir Registro\".",
            "Exportar los registros del periodo con \"Exportar CSV\".",
            "Cambiar de empresa desde el selector del menú si gestionas varias.",
        ],
        notes: [
            "\"Exportar CSV\" está deshabilitado si el periodo no tiene registros.",
            "El periodo que eliges se recuerda para cada empresa.",
            "Solo ves el panel de una empresa que gestionas; si no, aparece un aviso para seleccionar o pedir acceso.",
        ],
    },
    "/manager/calendar": {
        title: "Calendario del equipo",
        summary:
            "Calendario de la empresa con vistas de día, semana, mes y lista. La vista de día hace de parte diario: muestra quién trabaja y cuándo.",
        actions: [
            "Cambiar entre las vistas Día, Semana, Mes y Lista, y moverte con las flechas o con \"Hoy\".",
            "Filtrar el calendario por miembro.",
            "Añadir un registro desde el botón o pulsando un día o una hora: se abre con esa fecha y hora.",
            "Abrir el detalle de un turno pulsándolo.",
            "Editar o eliminar un registro del equipo.",
        ],
        notes: [
            "Cada miembro tiene su propio color para distinguir sus turnos.",
            "Para consultar el parte de un día concreto usa la vista Día.",
        ],
    },
    "/daily-report": {
        title: "Parte diario",
        summary:
            "Vista de día con los turnos de la empresa, para ver quién trabaja y cuándo.",
        actions: [
            "Cambiar de día con las flechas o con \"Hoy\".",
            "Ver los turnos del día de cada miembro, con un color propio por persona.",
            "Abrir el detalle de un turno pulsándolo.",
        ],
        notes: [
            "Esta página solo aparece en el menú si la empresa tiene activo el módulo de parte diario.",
            "Es de consulta: los registros los gestiona el equipo gestor de la empresa.",
        ],
    },
    "/manager/users": {
        title: "Usuarios de la empresa",
        summary:
            "Miembros de la empresa activa: su estado, el orden en que se muestran y las invitaciones por correo.",
        actions: [
            "Buscar un miembro escribiendo su email en \"Buscar por email...\".",
            "Activar o desactivar la membresía con el interruptor de su fila.",
            "Cambiar el orden: pulsa \"Modificar orden\", arrastra las filas por el asa y pulsa \"Guardar orden\".",
            "Invitar a alguien: en \"Invitaciones por correo\", escribe el email y pulsa \"Enviar invitación\". Luego puedes \"Reenviar\" o \"Cancelar\" las pendientes.",
            "Abrir la ficha de un miembro pulsando su fila.",
        ],
        notes: [
            "Como gestor solo puedes activar o desactivar a trabajadores; sobre otros roles ves el estado sin interruptor.",
            "El enlace de invitación es de un solo uso y vale 7 días. Una invitación caducada aparece como \"Caducada\".",
            "El orden que guardas es el que se usa en la tabla del panel de la empresa.",
            "Si no ves \"Invitaciones por correo\", tu rol no puede invitar o estás en vista de solo lectura.",
        ],
    },
    "/manager/users/[userId]": {
        title: "Ficha de miembro",
        summary:
            "Actividad, historial y tarifas de un miembro de tu empresa.",
        actions: [
            "Cambiar entre las pestañas \"Actividad\" (con \"Resumen\" y \"Analítica\" y selector de mes), \"Historial de turnos\" y \"Tarifas\".",
            "Consultar el historial en \"Historial de turnos\" y abrir el detalle de un turno pulsando su fila.",
            "Editar o eliminar turnos del miembro con el lápiz o la papelera de su fila, si tienes permiso.",
            "Cambiar las tarifas en \"Tarifas\": escribe el importe por tipo de turno, elige tarifa bruta o neta y, si es bruta, ajusta sus impuestos.",
            "Guardar con \"Actualizar Configuración en\" y el nombre de la empresa.",
        ],
        notes: [
            "En \"Tarifas\" el interruptor \"Usuario Activo\" solo aparece si puedes activar o desactivar a ese miembro.",
            "Si la empresa es gestionada, los impuestos con nombre propio del miembro quedan bloqueados.",
            "La suma de impuestos no puede superar el 100%.",
            "Solo ves las empresas que gestionas; con una empresa activa, solo esa.",
        ],
    },
    "/manager/shifts": {
        title: "Turnos",
        summary:
            "Tabla con todos los turnos de la empresa activa, para localizarlos, consultarlos y corregirlos.",
        actions: [
            "Filtrar por \"Rango de fechas\", \"Usuario\" y \"Tipo\".",
            "Buscar por tipo en \"Buscar por tipo...\" y ordenar por las cabeceras.",
            "Abrir el detalle de un turno pulsando su fila para ver el desglose de pago.",
            "Editar o eliminar un turno con el lápiz o la papelera de su fila; al eliminar se pide confirmación.",
        ],
        notes: [
            "Aquí no se crean turnos: añádelos desde el panel de la empresa, el calendario del equipo o el parte diario.",
            "Los tipos del filtro son los tipos de turno que definiste en los ajustes de la empresa.",
        ],
    },
    "/manager/notifications": {
        title: "Avisos al equipo",
        summary:
            "Envía un aviso de texto libre a todo el equipo o a una selección de miembros activos. Disponible con el módulo de notificaciones push activo.",
        actions: [
            "Escribir el título (máximo 80 caracteres) y el cuerpo del aviso (máximo 240).",
            "Elegir \"Todo el equipo\" o \"Seleccionar miembros\" y marcar los destinatarios.",
            "Revisar la vista previa y pulsar \"Enviar aviso\".",
        ],
        notes: [
            "No se pueden enviar más de 10 avisos por hora desde la misma empresa.",
            "No incluyas importes ni datos personales en el texto.",
        ],
    },
    "/manager/billing": {
        title: "Facturación",
        actions: [
            "Cambiar de mes con las flechas.",
            "Elegir un rango de fechas.",
            "Consultar la tabla de facturación.",
            "Exportar los datos a CSV cuando haya resultados.",
        ],
    },
    "/manager/settings": {
        title: "Ajustes de la empresa",
        summary:
            "Configuración de la empresa activa: tipos de turno, impuestos por defecto, ajustes generales y módulos.",
        actions: [
            "Definir los tipos de turno: pulsa \"Añadir Tipo de Turno\", pon nombre, elige el modo de cálculo (Por Horas, Por Días o Precio Fijo), añade pluses si hacen falta (cada plus es fijo por turno o por unidad, se elige con dos botones) y pulsa \"Guardar Tipos de Turno\".",
            "Dejar de usar un tipo sin borrarlo con su interruptor Activo/Desactivado.",
            "Definir los impuestos por defecto: \"Anadir impuesto\", rellena nombre y porcentaje, y guarda.",
            "Marcar \"Tarifa bruta por defecto para miembros nuevos\" y pulsar \"Guardar Ajustes\".",
            "Consultar los módulos activos de la empresa en \"Módulos Activos\".",
        ],
        notes: [
            "Un tipo de turno con turnos registrados no se puede borrar: desactívalo.",
            "Los impuestos admiten hasta 20 entradas, con valores de 0 a 100 y una suma máxima del 100%.",
            "El ajuste de tarifa bruta solo afecta a miembros nuevos, no cambia a los actuales.",
            "Los \"Ajustes de Plataforma\" (plan y límites) solo los ve el administrador de plataforma.",
        ],
    },

    // Compartidas: varían según el rol activo
    "/reports": {
        admin: {
            title: "Informes",
            summary:
                "Genera informes de horas e importes de cualquier empresa de la plataforma, por persona o de toda la empresa.",
            actions: [
                "Elegir la empresa en \"Configuración de Reporte\".",
                "Elegir el \"Tipo de Informe\", individual o de empresa, y, si es individual, el empleado.",
                "Elegir el periodo en \"Generar Documento\": \"Mes\", \"Temporada\" o \"Custom\" con un rango de fechas.",
                "Descargar el informe con \"Descargar PDF\" o \"Descargar CSV\".",
                "Pulsar \"Copiar Resumen\" para ver y copiar un resumen de texto.",
            ],
            notes: [
                "Si hay una empresa activa en el menú, el selector de empresa queda fijado a ella.",
                "Si el periodo no tiene registros, el informe muestra un aviso de que no hay registros.",
            ],
        },
        manager: {
            title: "Informes",
            summary:
                "Genera informes de horas e importes de tu empresa, de un empleado o de ti mismo.",
            actions: [
                "Elegir el \"Tipo de Informe\": individual o de empresa.",
                "En individual, elegir el empleado, o \"Mí mismo (Mis registros)\" para el tuyo.",
                "Elegir el periodo en \"Generar Documento\": \"Mes\", \"Temporada\" o \"Custom\" con un rango de fechas.",
                "Descargar el informe con \"Descargar PDF\" o \"Descargar CSV\".",
                "Pulsar \"Copiar Resumen\" para ver y copiar un resumen de texto.",
            ],
            notes: [
                "Si ves \"Módulo de informes no habilitado\", tu empresa no tiene activo ese módulo.",
                "El selector de empresa queda fijado a la empresa activa del menú.",
                "Si el periodo no tiene registros, el informe muestra un aviso de que no hay registros.",
            ],
        },
        worker: {
            title: "Mis informes",
            summary:
                "Genera un informe de tus propios turnos e importes para el periodo que elijas.",
            actions: [
                "Elegir el periodo en \"Generar Documento\": \"Mes\", \"Temporada\" o \"Custom\" con un rango de fechas.",
                "Descargar tu informe con \"Descargar PDF\" o \"Descargar CSV\".",
                "Pulsar \"Copiar Resumen\" para ver y copiar un resumen de texto de tus turnos.",
            ],
            notes: [
                "Solo incluye tus registros; no puedes elegir a otros empleados.",
                "Si ves \"Módulo de informes no habilitado\", tu empresa no tiene activo ese módulo: contacta con tu administrador.",
                "Si el periodo no tiene registros, el informe muestra un aviso de que no hay registros.",
            ],
        },
    },
    "/profile": {
        admin: {
            title: "Mi perfil",
            summary:
                "Tus datos personales, tu contraseña, la verificación en dos pasos y los dispositivos con avisos. Si hay una empresa seleccionada, sus preferencias de avisos y su calendario.",
            actions: [
                "Editar nombre y apellidos en \"Datos personales\" y guardar.",
                "Cambiar la contraseña en \"Cambiar contraseña\": contraseña actual, nueva y confirmación.",
                "Activar o desactivar la verificación en dos pasos en \"Verificación en dos pasos\", con un código de 6 dígitos.",
                "Elegir qué avisos recibes de la empresa activa en \"Preferencias de avisos\". Sin empresa activa no aparece este bloque.",
            ],
            notes: [
                "La pantalla tiene dos bloques: \"Mi cuenta\" (datos, contraseña, verificación en dos pasos y dispositivos con avisos) y el de la empresa activa (preferencias de avisos y calendario). Sin empresa activa solo verás \"Mi cuenta\".",
            ],
        },
        manager: {
            title: "Mi perfil",
            summary:
                "Tus datos personales, tu contraseña, la verificación en dos pasos y los dispositivos con avisos, además de tus preferencias de avisos en la empresa activa.",
            actions: [
                "Editar nombre y apellidos en \"Datos personales\" y guardar.",
                "Cambiar la contraseña en \"Cambiar contraseña\": contraseña actual, nueva y confirmación.",
                "Activar o desactivar la verificación en dos pasos en \"Verificación en dos pasos\", con un código de 6 dígitos.",
                "Elegir qué avisos recibes de la empresa activa en \"Preferencias de avisos\" y revisar el bloque \"Calendario de turnos\" de esa empresa.",
            ],
            notes: [
                "Las preferencias de avisos y el calendario son de la empresa activa del menú; cambia de empresa para ver los de otra.",
            ],
        },
        worker: {
            title: "Mi perfil",
            summary:
                "Tus datos personales, tu contraseña, la verificación en dos pasos, los avisos de este dispositivo y tus preferencias de avisos en la empresa activa.",
            actions: [
                "Editar nombre y apellidos en \"Datos personales\" y guardar.",
                "Cambiar la contraseña en \"Cambiar contraseña\": contraseña actual, nueva y confirmación.",
                "Activar o desactivar la verificación en dos pasos en \"Verificación en dos pasos\", con un código de 6 dígitos.",
                "Activar los avisos de este dispositivo en \"Notificaciones\" y elegir qué avisos recibes de la empresa activa en \"Preferencias de avisos\".",
            ],
            notes: [
                "Las preferencias de avisos y el calendario son de la empresa activa del menú; cambia de empresa para ver los de otra.",
            ],
        },
    },
    "/my-rates": {
        admin: {
            title: "Mis tarifas",
            summary:
                "Tus importes por tipo de turno en la empresa activa, con sus pluses e impuestos, y los tipos de turno de la empresa si puedes editarlos.",
            actions: [
                "Escribir el importe por tipo de turno en \"Tarifas de la empresa\" y pulsar \"Guardar tarifas\".",
                "Elegir tarifa neta o bruta con el botón \"Cambiar a tarifa bruta\" o \"Cambiar a tarifa neta\"; si es bruta, ajustar tus impuestos.",
                "Ajustar el importe de cada plus en la misma tarjeta.",
                "Crear o adaptar los tipos de turno y sus pluses en \"Tipos de turno y pluses\" con \"Añadir Tipo de Turno\" y \"Guardar Tipos de Turno\".",
            ],
            notes: [
                "Esta pantalla aparece en el menú cuando cambias al rol de trabajador o de manager.",
                "La suma de impuestos no puede superar el 100%.",
            ],
        },
        manager: {
            title: "Mis tarifas",
            summary:
                "Tus importes por tipo de turno en la empresa activa, con sus pluses e impuestos, y los tipos de turno de la empresa si puedes editarlos.",
            actions: [
                "Escribir el importe por tipo de turno en \"Tarifas de la empresa\" y pulsar \"Guardar tarifas\".",
                "Elegir tarifa neta o bruta con el botón \"Cambiar a tarifa bruta\" o \"Cambiar a tarifa neta\"; si es bruta, ajustar tus impuestos.",
                "Ajustar el importe de cada plus en la misma tarjeta.",
                "Crear o adaptar los tipos de turno y sus pluses en \"Tipos de turno y pluses\" con \"Añadir Tipo de Turno\" y \"Guardar Tipos de Turno\".",
            ],
            notes: [
                "Puedes editar tus tarifas aunque la empresa sea gestionada.",
                "Las tarifas son las de la empresa activa del menú; cambia de empresa para ver o editar las de otra.",
                "La suma de impuestos no puede superar el 100%.",
            ],
        },
        worker: {
            title: "Mis tarifas",
            summary:
                "Tus importes por tipo de turno y tus impuestos en la empresa activa, con sus pluses. Solo puedes cambiarlos si la empresa es autónoma.",
            actions: [
                "Consultar los importes por tipo de turno en \"Tarifas de la empresa\".",
                "Si la empresa es autónoma, cambiar los importes y pulsar \"Guardar tarifas\".",
                "Si usas tarifa bruta en una empresa autónoma, ajustar tus impuestos; el botón \"Cambiar a tarifa bruta\" o \"Cambiar a tarifa neta\" elige el modo.",
                "Si la tarjeta \"Tipos de turno y pluses\" aparece, crear o adaptar los tipos de turno y sus pluses con \"Añadir Tipo de Turno\" y \"Guardar Tipos de Turno\".",
            ],
            notes: [
                "Si tu empresa es gestionada verás la insignia \"Modo gestionado\": las tarifas las fija la dirección y el formulario es de solo lectura.",
                "La tarjeta \"Tipos de turno y pluses\" solo aparece si tienes permiso para definir los tipos de turno de la empresa.",
                "Si la empresa no ha definido tipos de turno, no hay tarifas que editar.",
                "Sin empresa activa verás \"Selecciona una empresa para ver tus tarifas.\"; cambia de empresa en el menú.",
            ],
        },
    },
    "/help": {
        title: ASSISTANT_NAME,
        summary:
            "Un chat para preguntar cómo usar la aplicación y recibir respuestas del asistente.",
        actions: [
            "Escribir la pregunta en el campo \"Pregunta\" y pulsar \"Enviar\".",
            "Continuar la conversación con nuevas preguntas: el asistente tiene en cuenta los últimos mensajes.",
            "Reintentar la pregunta si aparece un aviso de error.",
        ],
        notes: [
            "La conversación no se guarda: se pierde al recargar la página.",
            "Si se alcanza el límite de preguntas, el aviso indica cuánto esperar.",
            "Si el asistente no está disponible, inténtalo más tarde.",
        ],
    },
};
