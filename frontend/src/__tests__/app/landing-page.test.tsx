import React from "react";
import { render, screen, within } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import LandingPage from "@/app/page";

vi.mock("@/components/landing/session-redirect", () => ({
    SessionRedirect: () => null,
}));

vi.mock("next/image", () => ({
    // eslint-disable-next-line @next/next/no-img-element
    default: (p: { alt: string; src: string }) => <img alt={p.alt} src={p.src} />,
}));

const FORBIDDEN_PATTERNS: RegExp[] = [
    /arrastr/i,
    /al instante/i,
    /al momento/i,
    /4 y 5 horas/i,
    /exportaci[oó]n de tus datos/i,
    /Parte diario del equipo/,
    /fuera del servidor/i,
    /recuper/i,
    /contrase[ñn]a/i,
    /fundador/i,
    /testimonio/i,
    /bonific/i,
    /adelantad/i,
    /\d\s?%/,
    /demo/i,
    /Sierra/i,
    /bot[oó]n(es)? de gesti/i,
];

const REQUIRED_TEXTS: string[] = [
    "Crear cuenta gratis",
    "Ver planes",
    "Informes a medida: bajo consulta.",
    "Recomiéndaselo a tu escuela",
    "Crear mi cuenta",
    "La ve en cuanto entra en la app",
];

describe("LandingPage", () => {
    const renderPage = () => {
        const { container } = render(<LandingPage />);
        const text = container.textContent ?? "";
        return { container, text };
    };

    it("no contiene textos prohibidos por las reglas de la landing", () => {
        const { text } = renderPage();
        for (const pattern of FORBIDDEN_PATTERNS) {
            expect(text, `patron prohibido encontrado: ${pattern}`).not.toMatch(pattern);
        }
    });

    it('contiene la palabra "gratuita" exactamente una vez en el texto visible', () => {
        const { text } = renderPage();
        expect(text.match(/gratuit\w*/gi)).toEqual(["gratuita"]);
    });

    it("contiene los textos obligatorios", () => {
        const { text } = renderPage();
        for (const required of REQUIRED_TEXTS) {
            expect(text, `texto obligatorio ausente: ${required}`).toContain(required);
        }
    });

    it('muestra "Cuadrante compartido" como titulo del modulo en la seccion de modulos', () => {
        renderPage();
        const heading = screen.getByRole("heading", { level: 3, name: "Cuadrante compartido" });
        expect(heading).toBeInTheDocument();
        const modules = document.querySelector("#modulos");
        expect(modules).not.toBeNull();
        expect(modules!.contains(heading)).toBe(true);
    });

    it('contiene la frase exacta "Mantenimiento fuera de temporada" en los planes', () => {
        const { text } = renderPage();
        expect(text).toContain("Mantenimiento fuera de temporada");
    });

    it("la cabecera de precios no fija los meses de temporada ni explica los nombres de pista", () => {
        const { text } = renderPage();
        expect(screen.getByRole("heading", { level: 2, name: "Pagas solo los meses que abres" })).toBeInTheDocument();
        expect(text).not.toMatch(/diciembre a abril|mayo a noviembre/);
        expect(text).not.toContain("se llaman como las pistas");
    });

    it('contiene "Sin permanencia" (sin distinguir mayusculas)', () => {
        const { text } = renderPage();
        expect(text).toMatch(/sin permanencia/i);
    });

    it("presenta el problema tras el hero, antes de la comparativa", () => {
        const { text } = renderPage();
        expect(screen.getByRole("heading", { level: 2, name: "Cada fin de mes, horas sumando clases de monitores a mano" })).toBeInTheDocument();
        expect(text).toContain("¿Te suena?");
        expect(text).toContain("avisas a cada monitor uno a uno");
        expect(text).toContain("repasas las retenciones a mano");
        expect(text).toContain("toca buscar clase por clase");
        expect(text.indexOf("¿Te suena?")).toBeLessThan(text.indexOf("Hoy, a mano"));
    });

    it("la cabecera, el hero y el cierre tienen CTA 'Crear cuenta gratis' (/register) y 'Acceder' (/login)", () => {
        const { container } = renderPage();
        const header = container.querySelector("header");
        expect(header).not.toBeNull();
        expect(header!.className).toContain("sticky");

        const hero = container.querySelector<HTMLElement>("main > section");
        const closing = container.querySelector<HTMLElement>("main > section:last-of-type");
        expect(hero).not.toBeNull();
        expect(closing).not.toBeNull();

        for (const section of [header!, hero!, closing!]) {
            const registerLink = within(section).getByRole("link", { name: "Crear cuenta gratis" });
            const loginLink = within(section).getByRole("link", { name: "Acceder" });
            expect(registerLink).toHaveAttribute("href", "/register");
            expect(loginLink).toHaveAttribute("href", "/login");
        }

        const registerLinks = screen.getAllByRole("link", { name: "Crear cuenta gratis" });
        expect(registerLinks).toHaveLength(3);
        for (const link of registerLinks) {
            expect(link).toHaveAttribute("href", "/register");
        }

        const loginLinks = screen.getAllByRole("link", { name: "Acceder" });
        expect(loginLinks.length).toBeGreaterThanOrEqual(3);
        for (const link of loginLinks) {
            expect(link).toHaveAttribute("href", "/login");
        }
    });

    it("no hay menciones a 'Pide una demo' ni enlaces a #contacto, y mantiene contacto por correo", () => {
        const { container } = renderPage();
        expect(container.querySelectorAll('a[href="#contacto"]')).toHaveLength(0);
        expect(screen.queryAllByRole("link", { name: /Pide una demo/i })).toHaveLength(0);

        const modules = container.querySelector("#modulos");
        expect(modules).not.toBeNull();
        expect(within(modules as HTMLElement).getByRole("link", { name: "cuéntanoslo" })).toHaveAttribute(
            "href",
            "mailto:hugo@vesotel.com",
        );

        const closing = container.querySelector("main > section:last-of-type");
        expect(closing).not.toBeNull();
        expect(within(closing as HTMLElement).getByRole("link", { name: "hugo@vesotel.com" })).toHaveAttribute(
            "href",
            "mailto:hugo@vesotel.com",
        );
    });

    it("existen las anclas #precios, #preguntas y #funciones y no existe #contacto", () => {
        const { container } = renderPage();
        for (const id of ["precios", "preguntas", "funciones"]) {
            expect(container.querySelector(`#${id}`), `ancla #${id} ausente`).not.toBeNull();
        }
        expect(container.querySelector("#contacto")).toBeNull();
    });

    it("nombra los planes como pistas: Pista Verde, Pista Azul, Pista Roja y Pista Negra", () => {
        const { text } = renderPage();
        for (const name of ["Pista Verde", "Pista Azul", "Pista Roja", "Pista Negra"]) {
            expect(text, `nombre de pista ausente: ${name}`).toContain(name);
        }
    });

    it('hay al menos 3 enlaces "Quiero este plan" apuntando a /register', () => {
        renderPage();
        const links = screen.getAllByRole("link", { name: /Quiero este plan/ });
        expect(links.length).toBeGreaterThanOrEqual(3);
        for (const link of links) {
            expect(link).toHaveAttribute("href", "/register");
        }
    });

    it('issue #752 criterio 1: en la cabecera, "Crear cuenta gratis" no esta oculto y ambos CTA tienen min-h-11', () => {
        const { container } = renderPage();
        const header = container.querySelector("header");
        expect(header).not.toBeNull();

        const register = within(header!).getByRole("link", { name: "Crear cuenta gratis" });
        expect(register.classList.contains("hidden")).toBe(false);
        expect(register.classList.contains("min-h-11")).toBe(true);

        const login = within(header!).getByRole("link", { name: "Acceder" });
        expect(login.classList.contains("min-h-11")).toBe(true);
    });

    it('issue #752 criterio 2: el bloque oscuro "Para los monitores" contiene "Crear mi cuenta" apuntando a /register', () => {
        const { container } = renderPage();
        const block = Array.from(container.querySelectorAll("section")).find((section) =>
            (section.textContent ?? "").includes("Para los monitores"),
        );
        expect(block, "seccion 'Para los monitores' ausente").toBeDefined();

        const link = within(block!).getByRole("link", { name: "Crear mi cuenta" });
        expect(link).toHaveAttribute("href", "/register");
    });

    it('issue #752 criterio 3: los 2 enlaces "Crear mi cuenta" y todos los "Crear cuenta gratis" apuntan a /register', () => {
        renderPage();

        const monitorLinks = screen.getAllByRole("link", { name: "Crear mi cuenta" });
        expect(monitorLinks).toHaveLength(2);
        for (const link of monitorLinks) {
            expect(link).toHaveAttribute("href", "/register");
        }

        const registerLinks = screen.getAllByRole("link", { name: "Crear cuenta gratis" });
        expect(registerLinks.length).toBeGreaterThanOrEqual(1);
        for (const link of registerLinks) {
            expect(link).toHaveAttribute("href", "/register");
        }
    });
});
