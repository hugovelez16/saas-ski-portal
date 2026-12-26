import { describe, it, expect, afterEach } from "vitest";
import {
  SENSITIVE_ATTR,
  isRecordingExcluded,
  maskSensitiveAttribute,
  stripRequestUrl,
} from "@/lib/posthog";

// #479 contrato 3 (CLAUDE.md regla 9, RGPD): la URL de las peticiones de red capturadas no lleva query ni hash.
describe("stripRequestUrl", () => {
  // Una URL absoluta con token en la query: se conserva solo origen y ruta.
  it("elimina la query de una URL absoluta (CLAUDE.md regla 9, RGPD)", () => {
    const token = crypto.randomUUID();
    const request = { name: `https://api.example.test/api/v2/reset?token=${token}` };

    expect(stripRequestUrl(request).name).toBe("https://api.example.test/api/v2/reset");
  });

  // Una URL absoluta con fragmento: el hash tambien se elimina.
  it("elimina el hash de una URL absoluta (CLAUDE.md regla 9, RGPD)", () => {
    const request = { name: "https://api.example.test/invitations/accept#abc" };

    expect(stripRequestUrl(request).name).toBe("https://api.example.test/invitations/accept");
  });

  // Una URL con query y hash a la vez: ambos se eliminan.
  it("elimina query y hash juntos de una URL absoluta (CLAUDE.md regla 9, RGPD)", () => {
    const request = { name: "https://api.example.test/a/b?x=1&y=2#seccion" };

    expect(stripRequestUrl(request).name).toBe("https://api.example.test/a/b");
  });

  // Una URL relativa (la que usa el cliente API) tambien se limpia.
  it("elimina la query de una URL relativa (CLAUDE.md regla 9, RGPD)", () => {
    const token = crypto.randomUUID();
    const request = { name: `/api/v2/auth/verify?code=${token}` };

    expect(stripRequestUrl(request).name).toBe("/api/v2/auth/verify");
  });

  // Una URL relativa con hash sin query: se elimina el hash.
  it("elimina el hash de una URL relativa (CLAUDE.md regla 9, RGPD)", () => {
    const request = { name: "/dashboard#tab" };

    expect(stripRequestUrl(request).name).toBe("/dashboard");
  });

  // Una URL sin query ni hash no cambia.
  it("conserva una URL que ya no tiene query ni hash (CLAUDE.md regla 9, RGPD)", () => {
    const request = { name: "https://api.example.test/api/v2/companies" };

    expect(stripRequestUrl(request).name).toBe("https://api.example.test/api/v2/companies");
  });

  // La entrada no se modifica: se devuelve una copia.
  it("no muta el objeto original y devuelve una copia (CLAUDE.md regla 9, RGPD)", () => {
    const url = `https://api.example.test/x?token=${crypto.randomUUID()}`;
    const original = { name: url, method: "GET" };

    const result = stripRequestUrl(original);

    expect(result).not.toBe(original);
    expect(original.name).toBe(url);
    expect(result.method).toBe("GET");
  });

  // Sin name no hay URL que limpiar: el objeto se devuelve con el mismo contenido.
  it("devuelve igual el objeto cuando no tiene name (CLAUDE.md regla 9, RGPD)", () => {
    const request = { initiatorType: "fetch", duration: 12 } as { name?: string; initiatorType: string; duration: number };

    expect(stripRequestUrl(request)).toEqual({ initiatorType: "fetch", duration: 12 });
  });
});

// #479 contrato 1: atributo que marca los campos a enmascarar en las grabaciones.
describe("SENSITIVE_ATTR", () => {
  it("es el atributo data-sensitive", () => {
    expect(SENSITIVE_ATTR).toBe("data-sensitive");
  });
});

// #479 contrato 1: rutas excluidas de la grabacion de sesion.
describe("isRecordingExcluded", () => {
  // Rutas exactas de la lista de exclusion.
  it.each([
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
    "/verify-email",
    "/force-change-password",
    "/profile",
    "/admin",
    "/invitations/accept",
  ])("excluye la ruta exacta %s", (pathname) => {
    expect(isRecordingExcluded(pathname)).toBe(true);
  });

  // Issue #493 contrato 4: la pagina de tarifas no se graba (datos salariales).
  it("excluye /my-rates (#493)", () => {
    expect(isRecordingExcluded("/my-rates")).toBe(true);
  });

  // Coincidencia por subruta: el prefijo debe ir seguido de "/".
  it.each([
    "/login/callback",
    "/reset-password/abc123",
    "/verify-email/token",
    "/admin/companies",
    "/admin/companies/42/edit",
    "/profile/security",
    "/invitations/accept/9f8e",
    "/force-change-password/step",
  ])("excluye la subruta %s", (pathname) => {
    expect(isRecordingExcluded(pathname)).toBe(true);
  });

  // Rutas que solo comparten texto inicial con una excluida no se excluyen.
  it.each([
    "/administracion",
    "/administracion/usuarios",
    "/profiles",
    "/profiles/1",
    "/logins",
    "/register-company",
  ])("no excluye %s (solo comparte prefijo de texto)", (pathname) => {
    expect(isRecordingExcluded(pathname)).toBe(false);
  });

  // Rutas de negocio que siguen grabandose.
  it.each(["/", "/dashboard", "/manager/users"])("no excluye la ruta %s", (pathname) => {
    expect(isRecordingExcluded(pathname)).toBe(false);
  });

  // Caso frontera: /invitations sin /accept no esta en la lista.
  it("no excluye /invitations sin el segmento accept", () => {
    expect(isRecordingExcluded("/invitations")).toBe(false);
  });
});

// #479 contrato 1: enmascarado de atributos sensibles en las grabaciones (DOM real de jsdom).
describe("maskSensitiveAttribute", () => {
  // #479 contrato 2 (CLAUDE.md regla 9, RGPD): placeholder tambien puede mostrar datos personales.
  const sensitiveNames = ["title", "aria-label", "alt", "placeholder"];

  // Elemento marcado con data-sensitive y un hijo sin marca dentro de el.
  const buildTree = () => {
    const wrapper = document.createElement("div");
    wrapper.setAttribute(SENSITIVE_ATTR, "");
    const child = document.createElement("span");
    wrapper.appendChild(child);
    const outside = document.createElement("span");
    document.body.appendChild(outside);
    return { wrapper, child, outside };
  };

  afterEach(() => {
    document.body.innerHTML = "";
  });

  // Atributos de texto: el valor se oculta cuando el propio elemento esta marcado.
  it.each(sensitiveNames)(
    "devuelve *** para %s en el propio elemento marcado",
    (name) => {
      const { wrapper } = buildTree();
      expect(maskSensitiveAttribute(name, "Juan Perez", wrapper)).toBe("***");
    },
  );

  // Atributos de texto: el valor se oculta cuando un ancestro esta marcado.
  it.each(sensitiveNames)(
    "devuelve *** para %s en un descendiente de un elemento marcado",
    (name) => {
      const { child } = buildTree();
      expect(maskSensitiveAttribute(name, "12345678Z", child)).toBe("***");
    },
  );

  // Caso frontera: el atributo se oculta aunque el elemento sea profundo dentro del arbol marcado.
  it("devuelve *** para un elemento anidado a varios niveles bajo un marcado", () => {
    const { wrapper } = buildTree();
    const deep = document.createElement("em");
    const deeper = document.createElement("b");
    wrapper.firstElementChild!.appendChild(deep);
    deep.appendChild(deeper);
    expect(maskSensitiveAttribute("title", "secreto", deeper)).toBe("***");
  });

  // Elemento fuera de cualquier marca: el valor original se conserva.
  it.each(sensitiveNames)(
    "devuelve el valor original para %s fuera de un elemento marcado",
    (name) => {
      const { outside } = buildTree();
      expect(maskSensitiveAttribute(name, "Ver detalle", outside)).toBe("Ver detalle");
    },
  );

  // Sin elemento no hay contexto de marca: el valor original se conserva.
  it.each(sensitiveNames)("devuelve el valor original para %s sin elemento", (name) => {
    expect(maskSensitiveAttribute(name, "Ver detalle")).toBe("Ver detalle");
  });

  // Atributos no sensibles: el valor se conserva aunque el elemento este marcado.
  it.each(["href", "src", "class", "data-id", "role", "value"])(
    "devuelve el valor original para el atributo no sensible %s dentro de un marcado",
    (name) => {
      const { wrapper, child } = buildTree();
      expect(maskSensitiveAttribute(name, "dato-no-sensible", wrapper)).toBe("dato-no-sensible");
      expect(maskSensitiveAttribute(name, "dato-no-sensible", child)).toBe("dato-no-sensible");
    },
  );

  // Coincidencia de nombre exacta: variantes parecidas no se enmascaran.
  it.each(["titles", "aria-label-x", "alt-text", "data-title", "placeholders", "data-placeholder"])(
    "devuelve el valor original para el nombre parecido %s dentro de un marcado",
    (name) => {
      const { child } = buildTree();
      expect(maskSensitiveAttribute(name, "visible", child)).toBe("visible");
    },
  );

  // Valor vacio: se enmascara igualmente cuando el atributo es sensible y el elemento esta marcado.
  it("devuelve *** aunque el valor sea cadena vacia dentro de un marcado", () => {
    const { child } = buildTree();
    expect(maskSensitiveAttribute("title", "", child)).toBe("***");
  });
});
