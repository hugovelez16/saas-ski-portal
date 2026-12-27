import { describe, it, expect, vi, afterEach } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { TaxConfigBuilder } from "@/components/admin/tax-config-builder";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

// Issue #547, contrato 3: boton "Guardar" de TaxConfigBuilder deshabilitado sin cambios, habilitado con
// cambios, deshabilitado mientras `saving` y tras guardar (el padre actualiza initialValue). Aviso al salir.

afterEach(() => {
  cleanup();
});

function botonGuardar() {
  return screen.getByRole("button", { name: "Guardar" });
}

describe("TaxConfigBuilder: boton Guardar segun cambios", () => {
  it("deshabilitado al abrir con valores guardados y sin cambios", () => {
    // Issue #547, contrato 3: sin cambios no se puede guardar
    render(<TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={vi.fn()} />);
    expect(botonGuardar()).toBeDisabled();
  });

  it("se habilita al renombrar un impuesto", () => {
    // Issue #547, contrato 3: renombrar es un cambio del usuario
    render(<TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/Nombre del impuesto/i), { target: { value: "Retencion" } });
    expect(botonGuardar()).toBeEnabled();
  });

  it("se habilita al quitar un impuesto", () => {
    // Issue #547, contrato 3: quitar una fila es un cambio del usuario
    render(<TaxConfigBuilder initialValue={{ IRPF: 0.15, SS: 0.0648 }} onSave={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /Quitar impuesto SS/i }));
    expect(botonGuardar()).toBeEnabled();
  });

  it("permanece deshabilitado mientras saving es true, aunque haya cambios", () => {
    // Issue #547, contrato 3: prop opcional saving bloquea el guardado en curso
    render(<TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={vi.fn()} saving />);
    fireEvent.change(screen.getByLabelText(/Nombre del impuesto/i), { target: { value: "Retencion" } });
    expect(botonGuardar()).toBeDisabled();
  });

  it("vuelve a deshabilitarse cuando el padre entrega el valor guardado", () => {
    // Issue #547, contrato 3: tras guardar con exito el padre actualiza initialValue
    const onSave = vi.fn();
    const { rerender } = render(<TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={onSave} />);
    fireEvent.change(screen.getByLabelText(/Nombre del impuesto/i), { target: { value: "Retencion" } });
    fireEvent.click(botonGuardar());
    expect(onSave).toHaveBeenCalledWith({ Retencion: 0.15 });

    rerender(<TaxConfigBuilder initialValue={{ Retencion: 0.15 }} onSave={onSave} />);
    expect(botonGuardar()).toBeDisabled();
  });

  it("con cambios sin guardar cancela beforeunload y sin cambios no", () => {
    // Issue #547, contrato 3: aviso al salir solo con cambios sin guardar
    render(
      <>
        <UnsavedChangesGuard />
        <TaxConfigBuilder initialValue={{ IRPF: 0.15 }} onSave={vi.fn()} />
      </>,
    );

    const sinCambios = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(sinCambios);
    });
    expect(sinCambios.defaultPrevented).toBe(false);

    fireEvent.change(screen.getByLabelText(/Nombre del impuesto/i), { target: { value: "Retencion" } });
    const conCambios = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(conCambios);
    });
    expect(conCambios.defaultPrevented).toBe(true);
  });
});
