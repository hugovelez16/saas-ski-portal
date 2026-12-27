"use client";

import { useQuery } from "@tanstack/react-query";
import { getMyModules } from "@/lib/api/v2/modules";
import { useAuth } from "@/context/AuthContext";
import { isActingPlatformAdmin } from "@/lib/acting-platform-admin";
import { AppModule } from "@/lib/types";
import { isPasswordChangePending } from "@/lib/password-change-pending";

/**
 * Hook para acceder a los módulos activos del usuario actual.
 * Uso: const { hasModule } = useModules();
 *      if (hasModule("export_pdf")) { ... }
 */
export function useModules(companyId?: string) {
    const { user } = useAuth();
    const activeCompanyId = companyId || user?.activeCompanyId || undefined;

    const { data: modules = [], isLoading } = useQuery<AppModule[]>({
        queryKey: ["myModules", user?.id, activeCompanyId],
        queryFn: () => getMyModules(activeCompanyId),
        enabled: !!user && !isPasswordChangePending(user),
        staleTime: 5 * 60 * 1000, // 5 minutos — los módulos cambian poco
    });

    const hasModule = (codeName: string): boolean => {
        // PA sin "ver como" tiene acceso a todo; en "ver como" solo tiene los modulos de la empresa
        if (isActingPlatformAdmin(user)) return true;
        return modules.some((m) => m.codeName === codeName && m.isActive);
    };

    return { modules, hasModule, isLoading };
}
