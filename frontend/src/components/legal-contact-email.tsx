import { CONTACT_EMAIL } from "@/lib/config";
import { LEGAL_OWNER } from "@/lib/legal-config";

/** Correo de contacto de las paginas legales: enlace mailto si esta configurado, marcador pendiente si no. */
export function LegalContactEmail() {
    if (!CONTACT_EMAIL) return <span data-selectable>{LEGAL_OWNER.email}</span>;
    return <a href={`mailto:${CONTACT_EMAIL}`} data-selectable>{CONTACT_EMAIL}</a>;
}
