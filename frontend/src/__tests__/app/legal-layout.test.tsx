// Issue #532: el layout de las paginas legales muestra "Volver" en su cabecera.
// Reserva "/" porque la pagina legal puede abrirse sin historial (por ejemplo desde un enlace externo).

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, within } from "@testing-library/react";

const navMocks = vi.hoisted(() => ({
    back: vi.fn(),
    replace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ back: navMocks.back, replace: navMocks.replace }),
}));

vi.mock("next/image", () => ({
    default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img alt={alt} {...props} />
    ),
}));

import LegalLayout from "@/app/(legal)/layout";

function fijarLongitudHistorial(length: number) {
    Object.defineProperty(window.history, "length", { value: length, configurable: true });
}

describe("LegalLayout: boton Volver (#532)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        delete (window as unknown as { navigation?: unknown }).navigation;
        delete (window.history as unknown as { length?: number }).length;
    });

    afterEach(() => {
        delete (window.history as unknown as { length?: number }).length;
    });

    // Issue #532: el boton Volver vive dentro del <header> de la pagina legal.
    it("muestra el boton Volver dentro del header", () => {
        const { container } = render(
            <LegalLayout>
                <p>Texto legal</p>
            </LegalLayout>,
        );

        const cabecera = container.querySelector("header");
        expect(cabecera).not.toBeNull();
        expect(within(cabecera!).getByRole("button", { name: "Volver" })).toBeInTheDocument();
    });

    // Issue #532: sin historial propio, Volver sustituye la entrada por "/".
    it('sin historial propio Volver lleva a "/" con replace', () => {
        fijarLongitudHistorial(1);
        render(
            <LegalLayout>
                <p>Texto legal</p>
            </LegalLayout>,
        );

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.replace).toHaveBeenCalledWith("/");
        expect(navMocks.back).not.toHaveBeenCalled();
    });

    // Issue #532: con historial propio (por ejemplo, llegada desde /login) Volver retrocede.
    it("con historial propio Volver llama a router.back", () => {
        fijarLongitudHistorial(3);
        render(
            <LegalLayout>
                <p>Texto legal</p>
            </LegalLayout>,
        );

        fireEvent.click(screen.getByRole("button", { name: "Volver" }));

        expect(navMocks.back).toHaveBeenCalledTimes(1);
        expect(navMocks.replace).not.toHaveBeenCalled();
    });
});
