export const CONTACT_EMAIL = "hugo@vesotel.com";
export const WHATSAPP_NUMBER = "34685710117";
export const CUSTOM_PLAN_SUBJECT = "Consulta sobre el plan Pista Negra";
export const CUSTOM_PLAN_MESSAGE =
    "Hola, tenemos una escuela con más de 50 monitores y queremos consultar sobre el plan Pista Negra de Vesotel Jornadas.";

export function buildWhatsAppUrl(message: string): string {
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
}

/** Mensaje prefijado de soporte (#497): incluye nombre y empresa solo si se conocen. */
export function buildSupportWhatsAppMessage({
    userName,
    companyName,
}: {
    userName?: string;
    companyName?: string;
}): string {
    const base = "Hola, necesito ayuda con Vesotel Jornadas";
    if (userName && companyName) return `${base}. Soy ${userName} de ${companyName}.`;
    if (userName) return `${base}. Soy ${userName}.`;
    if (companyName) return `${base}. Mi empresa es ${companyName}.`;
    return `${base}.`;
}

/** Los clientes de correo esperan saltos CRLF en el cuerpo del mailto. */
export function buildMailtoUrl(subject: string, message: string): string {
    const body = message.replace(/\n/g, "\r\n");
    return `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
