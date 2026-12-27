import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { useUnsavedChanges, confirmNavigation, allowUnload } from "@/hooks/use-unsaved-changes";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";

// Issue #547, contrato 1 y 2: hook useUnsavedChanges / confirmNavigation y componente UnsavedChangesGuard.
// El router de next/navigation se mockea; se acepta router.push o router.replace para navegar.

const routerMock = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
}));

// Radix (Dialog) necesita ResizeObserver, que jsdom no trae.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const TITULO = "Cambios sin guardar";
const SALIR = "Salir sin guardar";
const SEGUIR = "Seguir editando";

function lanzarBeforeUnload(): Event {
  const evento = new Event("beforeunload", { cancelable: true });
  act(() => {
    window.dispatchEvent(evento);
  });
  return evento;
}

function lanzarPopState() {
  act(() => {
    window.dispatchEvent(new PopStateEvent("popstate", { state: null }));
  });
}

function navegaciones(): string[] {
  return [...routerMock.push.mock.calls, ...routerMock.replace.mock.calls].map((args) => args[0] as string);
}

// Formulario de prueba: un enlace interno y un enlace que no debe interceptarse.
function Formulario({ dirty }: { dirty: boolean }) {
  useUnsavedChanges(dirty);
  return (
    <nav>
      <a href="/otra-pagina">Ir a otra</a>
      <a href="/otra-pagina" target="_blank" rel="noreferrer">Nueva pestaña</a>
      <a href="/descarga.pdf" download>Descargar</a>
      <a href="https://otro-origen.example.com/ruta">Otro origen</a>
      <a href="#seccion">Ancla</a>
    </nav>
  );
}

beforeEach(() => {
  routerMock.push.mockReset();
  routerMock.replace.mockReset();
  routerMock.back.mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useUnsavedChanges: aviso al cerrar o recargar", () => {
  it("sin cambios no marca beforeunload como cancelado", () => {
    // Issue #547, contrato 1: sin dirty no hay aviso
    renderHook(() => useUnsavedChanges(false));
    expect(lanzarBeforeUnload().defaultPrevented).toBe(false);
  });

  it("con cambios sin guardar marca beforeunload como cancelado", () => {
    // Issue #547, contrato 1: dirty registra el aviso de cambios sin guardar
    renderHook(() => useUnsavedChanges(true));
    expect(lanzarBeforeUnload().defaultPrevented).toBe(true);
  });

  it("al pasar de dirty a limpio deja de avisar", () => {
    // Issue #547, contrato 1: tras guardar (dirty=false) el aviso desaparece
    const { rerender } = renderHook(({ dirty }) => useUnsavedChanges(dirty), {
      initialProps: { dirty: true },
    });
    rerender({ dirty: false });
    expect(lanzarBeforeUnload().defaultPrevented).toBe(false);
  });

  it("al desmontar con cambios deja de avisar", () => {
    // Issue #547, contrato 1: el registro se limpia al desmontar
    const { unmount } = renderHook(() => useUnsavedChanges(true));
    unmount();
    expect(lanzarBeforeUnload().defaultPrevented).toBe(false);
  });
});

describe("confirmNavigation", () => {
  it("sin cambios llama a proceed de inmediato y no abre dialogo", () => {
    // Issue #547, contrato 1: sin dirty, proceed se ejecuta ya
    const proceed = vi.fn();
    renderHook(() => useUnsavedChanges(false));
    confirmNavigation(proceed);
    expect(proceed).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(TITULO)).toBeNull();
  });

  it("con cambios abre el dialogo y no llama a proceed hasta confirmar", async () => {
    // Issue #547, contrato 1: con dirty se pide confirmacion antes de proceed
    const proceed = vi.fn();
    render(
      <>
        <UnsavedChangesGuard />
        <Accion dirty proceed={proceed} />
      </>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Navegar" }));

    expect(await screen.findByText(TITULO)).toBeInTheDocument();
    expect(proceed).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: SALIR }));
    await waitFor(() => expect(proceed).toHaveBeenCalledTimes(1));
  });

  it("con cambios y 'Seguir editando' no llama a proceed", async () => {
    // Issue #547, contrato 1 y 2: cancelar el dialogo mantiene la pantalla
    const proceed = vi.fn();
    render(
      <>
        <UnsavedChangesGuard />
        <Accion dirty proceed={proceed} />
      </>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Navegar" }));
    fireEvent.click(await screen.findByRole("button", { name: SEGUIR }));

    await waitFor(() => expect(screen.queryByText(TITULO)).toBeNull());
    expect(proceed).not.toHaveBeenCalled();
  });
});

function Accion({ dirty, proceed }: { dirty: boolean; proceed: () => void }) {
  useUnsavedChanges(dirty);
  return <button onClick={() => confirmNavigation(proceed)}>Navegar</button>;
}

describe("UnsavedChangesGuard: enlaces internos", () => {
  it("sin cambios no intercepta el clic en un enlace interno", () => {
    // Issue #547, contrato 2: sin dirty no hay aviso ni preventDefault
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty={false} />
      </>,
    );
    const continua = fireEvent.click(screen.getByRole("link", { name: "Ir a otra" }));
    expect(continua).toBe(true);
    expect(screen.queryByText(TITULO)).toBeNull();
  });

  it("con cambios cancela el clic en un enlace interno y abre el dialogo", async () => {
    // Issue #547, contrato 2: clic interno cancelado y dialogo de aviso
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    const continua = fireEvent.click(screen.getByRole("link", { name: "Ir a otra" }));
    expect(continua).toBe(false);
    expect(await screen.findByText(TITULO)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: SALIR })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: SEGUIR })).toBeInTheDocument();
  });

  it("'Salir sin guardar' navega al href con router.push o router.replace", async () => {
    // Issue #547, contrato 2: confirmar lleva al destino del enlace
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    fireEvent.click(screen.getByRole("link", { name: "Ir a otra" }));
    fireEvent.click(await screen.findByRole("button", { name: SALIR }));

    await waitFor(() => expect(navegaciones()).toEqual(["/otra-pagina"]));
    expect(screen.queryByText(TITULO)).toBeNull();
  });

  it("'Seguir editando' cierra el dialogo sin navegar", async () => {
    // Issue #547, contrato 2: cancelar no navega
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    fireEvent.click(screen.getByRole("link", { name: "Ir a otra" }));
    fireEvent.click(await screen.findByRole("button", { name: SEGUIR }));

    await waitFor(() => expect(screen.queryByText(TITULO)).toBeNull());
    expect(navegaciones()).toEqual([]);
  });

  it.each([
    ["target _blank", "Nueva pestaña", {}],
    ["atributo download", "Descargar", {}],
    ["otro origen", "Otro origen", {}],
    ["solo hash", "Ancla", {}],
    ["ctrl pulsado", "Ir a otra", { ctrlKey: true }],
    ["meta pulsado", "Ir a otra", { metaKey: true }],
  ])("con cambios no intercepta %s", (_caso, nombre, teclas) => {
    // Issue #547, contrato 2: estos enlaces siguen su comportamiento nativo
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    const continua = fireEvent.click(screen.getByRole("link", { name: nombre }), teclas);
    expect(continua).toBe(true);
    expect(screen.queryByText(TITULO)).toBeNull();
  });
});

describe("UnsavedChangesGuard: boton atras", () => {
  it("al pasar a dirty empuja una entrada centinela al historial", () => {
    // Issue #547, contrato 2: pushState de centinela al ensuciarse el formulario
    const pushState = vi.spyOn(window.history, "pushState");
    const { rerender } = render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty={false} />
      </>,
    );
    expect(pushState).not.toHaveBeenCalled();

    rerender(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    expect(pushState).toHaveBeenCalled();
  });

  it("popstate con cambios abre el dialogo", async () => {
    // Issue #547, contrato 2: el boton atras muestra el aviso
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    lanzarPopState();
    expect(await screen.findByText(TITULO)).toBeInTheDocument();
  });

  it("popstate sin cambios no abre dialogo", () => {
    // Issue #547, contrato 2: sin dirty el boton atras funciona sin aviso
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty={false} />
      </>,
    );
    lanzarPopState();
    expect(screen.queryByText(TITULO)).toBeNull();
  });

  it("'Salir sin guardar' tras popstate llama a history.go(-2)", async () => {
    // Issue #547, contrato 2: la entrada centinela y la de origen se descartan con go(-2)
    const go = vi.spyOn(window.history, "go").mockImplementation(() => undefined);
    // Hay una entrada previa a la pagina: previa, pagina y centinela.
    vi.spyOn(History.prototype, "length", "get").mockReturnValue(3);
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    lanzarPopState();
    fireEvent.click(await screen.findByRole("button", { name: SALIR }));

    await waitFor(() => expect(go).toHaveBeenCalledWith(-2));
  });

  it("sin entrada previa 'Salir sin guardar' va a /home con router.replace", async () => {
    // Issue #547: go(-2) no hace nada si la pagina es la primera del historial
    const go = vi.spyOn(window.history, "go").mockImplementation(() => undefined);
    vi.spyOn(History.prototype, "length", "get").mockReturnValue(2);
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    lanzarPopState();
    fireEvent.click(await screen.findByRole("button", { name: SALIR }));

    await waitFor(() => expect(routerMock.replace).toHaveBeenCalledWith("/home"));
    expect(go).not.toHaveBeenCalled();
    // No se ha autorizado la descarga de la pagina: sigue habiendo aviso mientras haya cambios.
    expect(lanzarBeforeUnload().defaultPrevented).toBe(true);
  });

  it("popstate que salta a otra URL no apila centinela ni abre dialogo", () => {
    // Issue #547: salto de varias entradas en el historial
    const inicial = window.location.href;
    render(
      <>
        <UnsavedChangesGuard />
        <Formulario dirty />
      </>,
    );
    window.history.replaceState(null, "", "/otra-url");
    const pushState = vi.spyOn(window.history, "pushState");
    lanzarPopState();

    expect(pushState).not.toHaveBeenCalled();
    expect(screen.queryByText(TITULO)).toBeNull();
    window.history.replaceState(null, "", inicial);
  });
});

describe("store: aviso de descarga", () => {
  it("un formulario que vuelve a ensuciarse recupera el aviso aunque se hubiera autorizado salir", () => {
    // Issue #547: unloadAllowed no sobrevive a un nuevo ciclo de cambios
    allowUnload(true);
    renderHook(() => useUnsavedChanges(true));
    expect(lanzarBeforeUnload().defaultPrevented).toBe(true);
  });
});
