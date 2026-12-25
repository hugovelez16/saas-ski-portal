import { useQuery } from "@tanstack/react-query";

import { useAuth } from "@/context/AuthContext";
import { getMyCompanies } from "@/lib/api/companies";
import { buildSupportWhatsAppMessage, buildWhatsAppUrl } from "@/lib/landing-contact";

/**
 * URL de WhatsApp de soporte con el nombre del usuario y el de la empresa activa (#497).
 * Nunca incluye correo ni ids. La analitica no debe capturar el href: lleva nombre y empresa.
 */
export function useSupportWhatsAppUrl(): string {
    const { user } = useAuth();
    const { data: companies = [] } = useQuery({
        queryKey: ["myCompanies"],
        queryFn: getMyCompanies,
        enabled: !!user,
    });

    const userName = [user?.firstName, user?.lastName].filter(Boolean).join(" ");
    const companyName = companies.find((company) => company.id === user?.activeCompanyId)?.name;

    return buildWhatsAppUrl(
        buildSupportWhatsAppMessage({
            userName: userName || undefined,
            companyName,
        }),
    );
}
