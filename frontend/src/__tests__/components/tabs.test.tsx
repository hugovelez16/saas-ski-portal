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

// Issue #597: cambiar de pestana no debe descartar el estado de un formulario sin guardar
describe("TabsContent keepMounted (#597)", () => {
    afterEach(() => {
        cleanup();
    });

    const renderSettingsTabs = (keepMounted?: boolean) =>
        render(
            <Tabs defaultValue="workers">
                <TabsList>
                    <TabsTrigger value="workers">Trabajadores</TabsTrigger>
                    <TabsTrigger value="settings">Configuración</TabsTrigger>
                </TabsList>
                <TabsContent value="workers">Contenido trabajadores</TabsContent>
                <TabsContent value="settings" keepMounted={keepMounted}>
                    <label htmlFor="ajuste-prueba">Ajuste de prueba</label>
                    <input id="ajuste-prueba" />
                </TabsContent>
            </Tabs>,
        );

    // Issue #597, contrato 1: con keepMounted el contenido no se monta hasta la primera activacion
    it("con keepMounted no monta el contenido antes de activar la pestana", () => {
        renderSettingsTabs(true);

        expect(screen.queryByLabelText("Ajuste de prueba")).not.toBeInTheDocument();
        expect(screen.getByText("Contenido trabajadores")).toBeVisible();
    });

    // Issue #597, contrato 1: tras activar, el valor no controlado sobrevive al cambio de pestana y el panel queda oculto
    it("con keepMounted conserva el valor del input al cambiar de pestana y oculta el panel", () => {
        renderSettingsTabs(true);

        fireEvent.click(screen.getByRole("button", { name: "Configuración" }));
        fireEvent.change(screen.getByLabelText("Ajuste de prueba"), { target: { value: "valor escrito" } });

        fireEvent.click(screen.getByRole("button", { name: "Trabajadores" }));
        expect(screen.getByLabelText("Ajuste de prueba")).not.toBeVisible();
        expect(screen.getByText("Contenido trabajadores")).toBeVisible();

        fireEvent.click(screen.getByRole("button", { name: "Configuración" }));
        expect(screen.getByLabelText("Ajuste de prueba")).toHaveValue("valor escrito");
        expect(screen.getByLabelText("Ajuste de prueba")).toBeVisible();
    });

    // Issue #597, contrato 1: sin keepMounted el comportamiento actual se mantiene: al cambiar se desmonta y pierde el valor
    it("sin keepMounted se desmonta al cambiar de pestana y pierde el valor del input", () => {
        renderSettingsTabs();

        fireEvent.click(screen.getByRole("button", { name: "Configuración" }));
        fireEvent.change(screen.getByLabelText("Ajuste de prueba"), { target: { value: "valor escrito" } });

        fireEvent.click(screen.getByRole("button", { name: "Trabajadores" }));
        expect(screen.queryByLabelText("Ajuste de prueba")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Configuración" }));
        expect(screen.getByLabelText("Ajuste de prueba")).toHaveValue("");
    });
});
