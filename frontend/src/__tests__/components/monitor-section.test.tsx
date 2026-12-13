import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MonitorSection } from "@/components/landing/monitor-section";

describe("MonitorSection", () => {
    it("el enlace 'Crear mi cuenta' apunta a /register", () => {
        render(<MonitorSection />);

        const link = screen.getByRole("link", { name: "Crear mi cuenta" });
        expect(link).toHaveAttribute("href", "/register");
    });

    it("no muestra mensajes de proximidad ni lista de espera", () => {
        const { container } = render(<MonitorSection />);

        expect(container.textContent).not.toMatch(/próximamente/i);
        expect(container.textContent).not.toMatch(/lista de espera/i);
        expect(container.textContent).not.toMatch(/todavía no está disponible/i);
    });

    it("no muestra el enlace de contacto por WhatsApp ni enlaces mailto o wa.me", () => {
        const { container } = render(<MonitorSection />);

        expect(screen.queryByRole("link", { name: "Escríbeme sin compromiso" })).toBeNull();
        expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
        expect(container.querySelector('a[href*="wa.me"]')).toBeNull();
    });

    it("muestra el bloque para recomendar a la escuela sin formulario ni campos", () => {
        const { container } = render(<MonitorSection />);

        expect(screen.getByText("Recomiéndaselo a tu escuela")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Ver planes para escuelas" })).toHaveAttribute("href", "#precios");
        expect(container.querySelector("form, input")).toBeNull();
    });

    it("usa la palabra 'gratuita' una sola vez, en el titular", () => {
        const { container } = render(<MonitorSection />);

        expect(container.textContent?.match(/gratuit\w*/gi)).toEqual(["gratuita"]);
        expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Una versión gratuita para monitores");
    });
});
