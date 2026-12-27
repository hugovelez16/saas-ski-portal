import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #614: la entrada Novedades del menu de escritorio abre las novedades.
// #643: la entrada muestra la version a la derecha (cajon movil y escritorio) y
// su aria-label incluye la version; con el menu colapsado solo hay title.
const { abrirNovedadesMock, estado } = vi.hoisted(() => ({
  abrirNovedadesMock: vi.fn(),
  estado: { hayNovedadesNuevas: false },
}));

const ETIQUETA = "Novedades, versión v1.5.0";

// #643: version fijada para que la etiqueta sea estable (v1.5.0).
vi.mock("@/lib/config", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/config")>()),
  APP_VERSION: "1.5.0",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: null, logout: vi.fn(), stopImpersonation: vi.fn() }),
}));

vi.mock("@/context/NovedadesContext", () => ({
  useNovedades: () => ({ abrirNovedades: abrirNovedadesMock, hayNovedadesNuevas: estado.hayNovedadesNuevas }),
}));

vi.mock("@/lib/api/companies", () => ({
  getMyCompanies: vi.fn().mockResolvedValue([]),
}));

vi.mock("@/components/auth/scope-selection-dialog", () => ({
  ScopeSelectionDialog: () => null,
}));

vi.mock("@/components/support/support-report-context", () => ({
  useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

function renderSidebar() {
  const queryClient = new QueryClient();
  render(
    <QueryClientProvider client={queryClient}>
      <SidebarProvider>
        <Sidebar navGroups={[]} />
      </SidebarProvider>
    </QueryClientProvider>,
  );
}

// Menu de escritorio: el <aside> del sidebar. Su primer boton es el de colapsar/expandir.
function escritorio(): HTMLElement {
  return document.querySelector("aside") as HTMLElement;
}

// Cajon movil: se abre con el boton del encabezado movil (md:hidden) y es el
// contenedor fijo que lo cubre.
function abrirCajon(): HTMLElement {
  const cabecera = document.querySelector(".md\\:hidden.sticky") as HTMLElement;
  fireEvent.click(within(cabecera).getByRole("button"));
  return document.querySelector(".inset-y-0") as HTMLElement;
}

beforeEach(() => {
  abrirNovedadesMock.mockClear();
  estado.hayNovedadesNuevas = false;
});

describe("Sidebar: entrada Novedades de escritorio", () => {
  // Issue #614: el boton Novedades llama a abrirNovedades sin argumentos.
  it("el boton Novedades llama a abrirNovedades", () => {
    renderSidebar();

    fireEvent.click(screen.getByRole("button", { name: ETIQUETA }));

    expect(abrirNovedadesMock).toHaveBeenCalledTimes(1);
    expect(abrirNovedadesMock).toHaveBeenCalledWith();
  });

  // #643: con el menu expandido la version se muestra a la derecha de Novedades.
  it("con el menu expandido muestra la version dentro de la entrada", () => {
    renderSidebar();

    const entrada = screen.getByRole("button", { name: ETIQUETA });
    expect(within(entrada).getByText("Novedades")).toBeInTheDocument();
    expect(within(entrada).getByTestId("app-version")).toHaveTextContent("v1.5.0");
  });

  // #643: el texto accesible no cambia aunque la version no se pinte.
  it("el aria-label de la entrada incluye la version", () => {
    renderSidebar();

    expect(screen.getByRole("button", { name: ETIQUETA })).toHaveAttribute("aria-label", ETIQUETA);
  });

  // #643: con el menu colapsado no se pinta el texto de version, solo el title.
  it("con el menu colapsado no pinta la version y expone el title", () => {
    renderSidebar();

    fireEvent.click(within(escritorio()).getAllByRole("button")[0]);

    const entrada = screen.getByRole("button", { name: ETIQUETA });
    expect(entrada).toHaveAttribute("title", ETIQUETA);
    expect(screen.queryByText("v1.5.0")).not.toBeInTheDocument();
    expect(screen.queryByTestId("app-version")).not.toBeInTheDocument();
  });

  // #643: con novedades sin ver el aria-label anade el aviso y se pinta el punto.
  it("con novedades nuevas el aria-label anade 'hay novedades nuevas'", () => {
    estado.hayNovedadesNuevas = true;
    renderSidebar();

    const entrada = screen.getByRole("button", { name: `${ETIQUETA}, hay novedades nuevas` });
    expect(within(entrada).getByTestId("novedades-punto")).toBeInTheDocument();
  });
});

describe("Sidebar: entrada Novedades del cajon movil", () => {
  // #643: el cajon movil muestra la version con el mismo aria-label.
  it("la entrada del cajon tiene el aria-label con la version y muestra la version", () => {
    renderSidebar();

    const cajon = abrirCajon();

    const entrada = within(cajon).getByRole("button", { name: ETIQUETA });
    expect(within(entrada).getByTestId("app-version")).toHaveTextContent("v1.5.0");
  });

  // Issue #614 y #643: pulsar la entrada del cajon llama a abrirNovedades.
  it("pulsar la entrada del cajon llama a abrirNovedades", () => {
    renderSidebar();

    const cajon = abrirCajon();
    fireEvent.click(within(cajon).getByRole("button", { name: ETIQUETA }));

    expect(abrirNovedadesMock).toHaveBeenCalledTimes(1);
  });
});
