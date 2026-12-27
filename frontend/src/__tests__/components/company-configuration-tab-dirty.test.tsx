import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #547, contrato 3: "Guardar Ajustes" y "Guardar Ajustes de Plataforma" deshabilitados sin cambios,
// habilitados con cambios y aviso al salir.

const { permissions } = vi.hoisted(() => ({
    permissions: { isPlatformAdmin: true, role: "manager" as string | null },
}));

vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => ({
        isPlatformAdmin: permissions.isPlatformAdmin,
        role: permissions.role,
        canEditCompany: permissions.isPlatformAdmin,
    }),
}));

vi.mock("@/lib/api/companies", () => ({
    updateCompany: vi.fn(),
    getCompanyManagerSettings: vi.fn().mockResolvedValue({
        id: "c-1",
        name: "Escuela Sierra",
        settings: { default_is_gross: false },
        taxConfig: { social_security: 0, irpf_base: 0 },
        worklogDefinitions: {},
    }),
    updateCompanyManagerSettings: vi.fn(),
    getWorklogDefinitionsUsage: vi.fn().mockResolvedValue({ items: {} }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock("@/components/modules/CompanyModulesList", () => ({
    CompanyModulesList: () => null,
}));
vi.mock("@/components/admin/worklog-definition-builder", () => ({
    WorklogDefinitionBuilder: () => <div data-testid="worklog-builder" />,
}));
vi.mock("@/components/admin/company-plan-months", () => ({
    CompanyPlanMonths: () => <div data-testid="plan-months" />,
}));
vi.mock("@/components/admin/tax-config-builder", () => ({
    TaxConfigBuilder: () => <div data-testid="tax-builder" />,
}));

import { CompanyConfigurationTab } from "@/components/admin/company-configuration-tab";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

const personalizada = {
    id: "c-1",
    name: "Escuela Sierra",
    settings: { default_is_gross: false },
    platformSettings: { plan: "personalizado", limits: { max_monitors: 15, max_managers: 3 }, modules: {} },
    taxConfig: { social_security: 0, irpf_base: 0 },
    worklogDefinitions: {},
};

function renderTab(conGuard = false) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            {conGuard && <UnsavedChangesGuard />}
            <CompanyConfigurationTab company={personalizada} />
        </QueryClientProvider>,
    );
}

describe("CompanyConfigurationTab: botones Guardar segun cambios", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("Guardar Ajustes deshabilitado sin cambios y habilitado al cambiar el interruptor", () => {
        // Issue #547, contrato 3: ajustes de empresa solo se guardan con cambios
        permissions.isPlatformAdmin = false;
        permissions.role = "manager";
        renderTab();

        const boton = screen.getByRole("button", { name: "Guardar Ajustes" });
        expect(boton).toBeDisabled();
        fireEvent.click(screen.getByRole("switch"));
        expect(screen.getByRole("button", { name: "Guardar Ajustes" })).toBeEnabled();
    });

    it("Guardar Ajustes de Plataforma deshabilitado sin cambios y habilitado al editar un limite", () => {
        // Issue #547, contrato 3: ajustes de plataforma solo se guardan con cambios
        permissions.isPlatformAdmin = true;
        permissions.role = "admin";
        renderTab();

        expect(screen.getByRole("button", { name: "Guardar Ajustes de Plataforma" })).toBeDisabled();
        fireEvent.change(screen.getByLabelText("Límite de monitores"), { target: { value: "20" } });
        expect(screen.getByRole("button", { name: "Guardar Ajustes de Plataforma" })).toBeEnabled();
    });

    it("un limite escrito con ceros a la izquierda igual al guardado no cuenta como cambio", () => {
        // Issue #547: "015" y 15 son el mismo limite
        permissions.isPlatformAdmin = true;
        permissions.role = "admin";
        renderTab();

        fireEvent.change(screen.getByLabelText("Límite de monitores"), { target: { value: "015" } });
        expect(screen.getByRole("button", { name: "Guardar Ajustes de Plataforma" })).toBeDisabled();
    });

    it("con cambios sin guardar cancela beforeunload y sin cambios no", () => {
        // Issue #547, contrato 3: aviso al salir de la pestana de configuracion
        permissions.isPlatformAdmin = true;
        permissions.role = "admin";
        renderTab(true);

        const sinCambios = new Event("beforeunload", { cancelable: true });
        act(() => {
            window.dispatchEvent(sinCambios);
        });
        expect(sinCambios.defaultPrevented).toBe(false);

        fireEvent.change(screen.getByLabelText("Límite de monitores"), { target: { value: "20" } });
        const conCambios = new Event("beforeunload", { cancelable: true });
        act(() => {
            window.dispatchEvent(conCambios);
        });
        expect(conCambios.defaultPrevented).toBe(true);
    });
});
