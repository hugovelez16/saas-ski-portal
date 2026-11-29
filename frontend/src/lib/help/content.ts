// Registro estático de ayuda por página. Las claves son rutas normalizadas
// (segmentos dinámicos como [companyId]). Sin emojis.

export type HelpRole = "admin" | "manager" | "worker";

export interface HelpEntry {
    title: string;
    actions: string[];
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
    "/admin/companies": {
        title: "Gestión de empresas",
        actions: [
            "Buscar una empresa por nombre.",
            "Alternar la vista entre tarjetas y lista.",
            "Crear una empresa nueva.",
            "Suspender o reactivar una empresa, con motivo de auditoría opcional.",
            "Activar o desactivar el modo gestionado de una empresa.",
        ],
    },
    "/admin/companies/[companyId]": {
        title: "Detalle de empresa",
        actions: [
            "Editar el nombre de la empresa.",
            "Añadir un miembro a la empresa.",
            "Promover a manager o pasar a trabajador a un miembro.",
            "Gestionar las invitaciones en la pestaña Invitaciones.",
            "Editar las tarifas de un usuario.",
            "Ajustar la configuración de la empresa en la pestaña Configuración.",
        ],
    },
    "/admin/daily-reports": {
        title: "Parte diario",
        actions: [
            "Navegar entre días con Hoy, anterior y siguiente, o elegir una fecha.",
            "Seleccionar la empresa.",
            "Crear un registro de turno.",
            "Ver o editar el detalle de un turno.",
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
    "/admin/users": {
        title: "Usuarios",
        actions: [
            "Crear un usuario nuevo.",
            "Buscar y ordenar la tabla de usuarios.",
            "Simular a un usuario para ver la aplicación como él.",
            "Abrir la ficha de un usuario pulsando su fila.",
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
        actions: [
            "Registrar un turno nuevo.",
            "Cambiar de mes con las flechas.",
            "Alternar entre la vista general y la analítica.",
            "Abrir el detalle de un turno y editarlo.",
        ],
    },
    "/list": {
        title: "Mis partes de trabajo",
        actions: [
            "Filtrar por tipo y rango de fechas.",
            "Agrupar los partes por mes o por tipo.",
            "Ordenar la tabla.",
            "Exportar tus turnos.",
            "Crear, editar o eliminar un turno.",
        ],
    },
    "/calendar": {
        title: "Mi calendario",
        actions: [
            "Ver tus turnos en el calendario.",
            "Crear un turno con el botón o pulsando un día, si tu empresa lo permite.",
            "Abrir el detalle de un turno.",
            "Editar o eliminar un turno desde su detalle.",
        ],
    },

    // Manager
    "/manager/dashboard": {
        title: "Panel de la empresa",
        actions: [
            "Consultar el resumen de la empresa activa.",
            "Cambiar de empresa desde el selector del menú si gestionas varias.",
        ],
    },
    "/manager/calendar": {
        title: "Calendario del equipo",
        actions: [
            "Filtrar el calendario por miembro.",
            "Añadir un registro desde el botón o desde un día.",
            "Abrir el detalle de un turno.",
            "Editar o eliminar un registro del equipo.",
        ],
    },
    "/manager/daily-reports": {
        title: "Parte diario",
        actions: [
            "Navegar entre días con Hoy, anterior y siguiente, o elegir una fecha.",
            "Filtrar los reportes.",
            "Añadir un registro de trabajo a un miembro.",
            "Abrir el detalle de un turno y eliminarlo.",
        ],
    },
    "/manager/users": {
        title: "Usuarios de la empresa",
        actions: [
            "Buscar un usuario por email.",
            "Cambiar el orden arrastrando las filas y guardarlo.",
            "Activar o desactivar la membresía de un usuario.",
            "Abrir la ficha de un usuario pulsando su fila.",
            "Invitar usuarios a la empresa, si tienes permiso.",
        ],
    },
    "/manager/users/[userId]": {
        title: "Ficha de miembro",
        actions: [
            "Alternar entre el panel, el historial de trabajo y las tarifas.",
            "Consultar el historial de trabajo con filtros.",
            "Abrir el detalle de un turno.",
            "Configurar el rol, las opciones y los impuestos del miembro, y guardar.",
        ],
    },
    "/manager/shifts": {
        title: "Turnos",
        actions: [
            "Filtrar por usuario, tipo y fecha.",
            "Ordenar la tabla de turnos de la empresa.",
            "Abrir el detalle de un turno.",
            "Ver el resumen por usuario.",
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
        actions: [
            "Gestionar los tipos de turno y los impuestos.",
            "Editar los ajustes de la empresa.",
            "Consultar los módulos activos.",
        ],
    },

    // Compartidas: varían según el rol activo
    "/reports": {
        admin: {
            title: "Informes",
            actions: [
                "Elegir cualquier empresa de la plataforma.",
                "Elegir el periodo: mes, temporada o rango personalizado.",
                "Elegir el usuario del que quieres el informe.",
                "Descargar el informe en PDF o CSV.",
                "Generar un resumen de texto y copiarlo.",
            ],
        },
        manager: {
            title: "Informes",
            actions: [
                "Alternar entre informe individual y de empresa.",
                "Elegir el periodo: mes, temporada o rango personalizado.",
                "Elegir el empleado, o tu propio informe.",
                "Descargar el informe en PDF o CSV.",
                "Generar un resumen de texto y copiarlo.",
            ],
        },
        worker: {
            title: "Mis informes",
            actions: [
                "Elegir el periodo: mes, temporada o rango personalizado.",
                "Descargar tu informe en PDF o CSV.",
                "Generar un resumen de texto de tus turnos y copiarlo.",
            ],
        },
    },
    "/profile": {
        admin: {
            title: "Mi perfil",
            actions: [
                "Editar tu nombre y apellidos.",
                "Cambiar tu contraseña.",
                "Activar o gestionar la verificación en dos pasos.",
                "Editar las tarifas de la empresa activa, si hay una seleccionada.",
            ],
        },
        manager: {
            title: "Mi perfil",
            actions: [
                "Editar tu nombre y apellidos.",
                "Cambiar tu contraseña.",
                "Activar o gestionar la verificación en dos pasos.",
                "Editar las tarifas de la empresa activa, neta o bruta, con sus impuestos.",
            ],
        },
        worker: {
            title: "Mi perfil",
            actions: [
                "Editar tu nombre y apellidos.",
                "Cambiar tu contraseña.",
                "Activar o gestionar la verificación en dos pasos.",
                "Consultar tus tarifas; solo puedes editarlas si tu empresa no es gestionada.",
            ],
        },
    },
};
