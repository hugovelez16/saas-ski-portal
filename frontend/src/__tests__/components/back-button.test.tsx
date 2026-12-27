// Issue #532: boton "Volver" del shell movil y de las paginas legales.
// Contrato: con historial propio llama a router.back(); sin el, router.replace(fallbackHref).
// "Historial propio" = window.navigation.canGoBack si existe window.navigation;
// si no, window.history.length > 1.

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { BackButton } from "@/components/mobile/back-button";

const navMocks = vi.hoisted(() => ({
    back: vi.fn(),
    replace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ back: navMocks.back, replace: navMocks.replace }),
}));

// Simula la Navigation API (window.navigation) en jsdom, que no la implementa.
function setNavigation(value: { canGoBack: boolean } | undefined) {
    if (value === undefined) {
        delete (window as unknown as { navigation?: unknown }).navigation;
        return;
    }
    Object.defineProperty(window, "navigation", { value, configurable: true, writable: true });
}

// Fija la longitud del historial del navegador (jsdom la expone como getter).
function setHistoryLength(length: number) {
    Object.defineProperty(window.history, "length", { value: length, configurable: true });
}

function resetHistoryLength() {
    delete (window.history as unknown as { length?: number }).length;
}

describe("BackButton (#532)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setNavigation(undefined);
        resetHistoryLength();
    });

    afterEach(() => {
        setNavigation(undefined);
        resetHistoryLength();
    });

    // Issue #532: el boton es un <button type="button"> con aria-label "Volver" y objetivo tactil de 44 px.
    it("renderiza un button type=button con aria-label Volver y clases min-h-11 min-w-11", () => {
        render(<BackButton fallbackHref="/dashboard" />);

        const boton = screen.getByRole("button", { name: "Volver" });
        expect(boton.tagName).toBe("BUTTON");
        expect(boton).toHaveAttribute("type", "button");
        expect(boton).toHaveClass("min-h-11", "min-w-11");
    });

    // Issue #532: className se combina con las clases base y children se pinta dentro del boton.
    it("combina className recibido y pinta children dentro del boton", () => {
        render(
            <BackButton fallbackHref="/dashboard" className="text-slate-50">
                <span>Icono</span>
            </BackButton>,
        );

        const boton = screen.getByRole("button", { name: "Volver" });
        expect(boton).toHaveClass("text-slate-50", "min-h-11", "min-w-11");
        expect(boton).toContainElement(screen.getByText("Icono"));
    });

    // Issue #532: window.navigation.canGoBack = true -> router.back() y no replace.
    it("con window.navigation.canGoBack en true llama a router.back", () => {
        setNavigation({ canGoBack: true });
        render(<BackButton fallbackHref="/dashboard" />);

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.back).toHaveBeenCalledTimes(1);
        expect(navMocks.replace).not.toHaveBeenCalled();
    });

    // Issue #532: sin historial propio se sustituye la entrada por fallbackHref.
    it("con window.navigation.canGoBack en false llama a router.replace con fallbackHref", () => {
        setNavigation({ canGoBack: false });
        render(<BackButton fallbackHref="/login" />);

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.replace).toHaveBeenCalledWith("/login");
        expect(navMocks.back).not.toHaveBeenCalled();
    });

    // Issue #532: sin window.navigation, un historial de mas de una entrada cuenta como historial propio.
    it("sin window.navigation y con history.length mayor que 1 llama a router.back", () => {
        setHistoryLength(3);
        render(<BackButton fallbackHref="/dashboard" />);

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.back).toHaveBeenCalledTimes(1);
        expect(navMocks.replace).not.toHaveBeenCalled();
    });

    // Issue #532: sin window.navigation y con una sola entrada en el historial se usa fallbackHref.
    it("sin window.navigation y con history.length igual a 1 llama a router.replace con fallbackHref", () => {
        setHistoryLength(1);
        render(<BackButton fallbackHref="/" />);

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.replace).toHaveBeenCalledWith("/");
        expect(navMocks.back).not.toHaveBeenCalled();
    });

    // Issue #532: si existe window.navigation solo decide canGoBack, aunque history.length sea mayor.
    it("si existe window.navigation ignora history.length", () => {
        setNavigation({ canGoBack: false });
        setHistoryLength(5);
        render(<BackButton fallbackHref="/dashboard" />);

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.replace).toHaveBeenCalledWith("/dashboard");
        expect(navMocks.back).not.toHaveBeenCalled();
    });

    // Issue #532: el historial se evalua al pulsar, no al montar el boton.
    it("evalua el historial al pulsar y no al montar", () => {
        setNavigation({ canGoBack: false });
        render(<BackButton fallbackHref="/dashboard" />);

        setNavigation({ canGoBack: true });
        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.back).toHaveBeenCalledTimes(1);
        expect(navMocks.replace).not.toHaveBeenCalled();
    });
});
