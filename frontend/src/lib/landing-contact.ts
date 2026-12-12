export const CONTACT_EMAIL = "hugo@vesotel.com";
export const WHATSAPP_NUMBER = "34685710117";
export const CUSTOM_PLAN_SUBJECT = "Consulta sobre el plan Pista Negra";
export const CUSTOM_PLAN_MESSAGE =
    "Hola, tenemos una escuela con más de 50 monitores y queremos consultar sobre el plan Pista Negra de Vesotel Jornadas.";
export const MONITOR_WAITLIST_SUBJECT = "Lista de espera para monitores";
export const MONITOR_WAITLIST_MESSAGE =
    "Hola, soy monitor y quiero apuntarme a la lista de espera de la versión gratuita de Vesotel Jornadas.\nMi nombre es: ";
export const MONITOR_CONTACT_MESSAGE =
    "Hola, soy monitor y me gustaría saber más sobre la versión gratuita de Vesotel Jornadas, sin compromiso.";

export function buildWhatsAppUrl(message: string): string {
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
}

/** Los clientes de correo esperan saltos CRLF en el cuerpo del mailto. */
export function buildMailtoUrl(subject: string, message: string): string {
    const body = message.replace(/\n/g, "\r\n");
    return `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
