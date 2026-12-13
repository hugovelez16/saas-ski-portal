import { describe, it, expect, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";

// Issue #405: scroll horizontal en TabsList para evitar desbordamiento en movil
describe("Tabs, TabsList y TabsTrigger (#405)", () => {
    afterEach(() => {
        cleanup();
    });

    const renderFiveTabs = (listClassName?: string) =>
        render(
            <Tabs defaultValue="workers">
                <TabsList data-testid="tabs-list" className={listClassName}>
                    <TabsTrigger value="workers">Trabajadores</TabsTrigger>
                    <TabsTrigger value="managers">Managers</TabsTrigger>
                    <TabsTrigger value="invitations">Invitaciones</TabsTrigger>
                    <TabsTrigger value="taxes">Tasas &amp; IRPF</TabsTrigger>
                    <TabsTrigger value="settings">Configuración</TabsTrigger>
                </TabsList>
                <TabsContent value="workers">Contenido trabajadores</TabsContent>
                <TabsContent value="managers">Contenido managers</TabsContent>
                <TabsContent value="invitations">Contenido invitaciones</TabsContent>
                <TabsContent value="taxes">Contenido tasas</TabsContent>
                <TabsContent value="settings">Contenido configuración</TabsContent>
            </Tabs>,
        );

    it("TabsList incluye clases de scroll horizontal sin barra visible y cada TabsTrigger lleva shrink-0", () => {
        renderFiveTabs();

        const list = screen.getByTestId("tabs-list");
        expect(list).toHaveClass(
            "max-w-full",
            "overflow-x-auto",
            "justify-start",
            "[scrollbar-width:none]",
            "[&::-webkit-scrollbar]:hidden",
        );

        const triggers = screen.getAllByRole("button");
        expect(triggers).toHaveLength(5);
        triggers.forEach((trigger) => {
            expect(trigger).toHaveClass("shrink-0", "whitespace-nowrap");
        });
    });

    it("mantiene el marcado del tab activo al iniciar y al cambiar de pestana", () => {
        renderFiveTabs();

        const workersTab = screen.getByRole("button", { name: "Trabajadores" });
        const settingsTab = screen.getByRole("button", { name: "Configuración" });

        expect(workersTab).toHaveClass("bg-background", "text-foreground", "shadow");
        expect(settingsTab).not.toHaveClass("bg-background", "text-foreground", "shadow");
        expect(screen.getByText("Contenido trabajadores")).toBeInTheDocument();
        expect(screen.queryByText("Contenido configuración")).not.toBeInTheDocument();

        fireEvent.click(settingsTab);

        expect(settingsTab).toHaveClass("bg-background", "text-foreground", "shadow");
        expect(workersTab).not.toHaveClass("bg-background", "text-foreground", "shadow");
        expect(screen.getByText("Contenido configuración")).toBeInTheDocument();
        expect(screen.queryByText("Contenido trabajadores")).not.toBeInTheDocument();
    });

    it("conserva max-w-full, overflow-x-auto y justify-start al recibir className adicional", () => {
        renderFiveTabs("bg-slate-100 p-1 rounded-lg");

        const list = screen.getByTestId("tabs-list");
        expect(list).toHaveClass("max-w-full", "overflow-x-auto", "justify-start", "bg-slate-100");
    });
});
