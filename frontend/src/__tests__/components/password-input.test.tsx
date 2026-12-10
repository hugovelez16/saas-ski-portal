import { describe, it, expect, vi } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { PasswordInput } from "@/components/ui/password-input";

// Issue #352: componente PasswordInput accesible para mostrar u ocultar la contrasena
describe("PasswordInput", () => {
  it("oculta la contrasena por defecto y muestra el boton de alternancia accesible", () => {
    render(<PasswordInput id="pwd" aria-label="Contraseña" />);

    const input = screen.getByLabelText("Contraseña");
    const toggle = screen.getByRole("button", { name: "Mostrar contraseña" });

    expect(input).toHaveAttribute("type", "password");
    expect(toggle).toHaveAttribute("type", "button");
    expect(toggle).toHaveAttribute("aria-pressed", "false");
  });

  it("alterna entre type=password y type=text conservando el valor", () => {
    const secret = crypto.randomUUID();
    render(<PasswordInput id="pwd" aria-label="Contraseña" />);

    const input = screen.getByLabelText("Contraseña");
    fireEvent.change(input, { target: { value: secret } });

    fireEvent.click(screen.getByRole("button", { name: "Mostrar contraseña" }));

    expect(input).toHaveAttribute("type", "text");
    expect(input).toHaveValue(secret);
    const hideButton = screen.getByRole("button", { name: "Ocultar contraseña" });
    expect(hideButton).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(hideButton);

    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveValue(secret);
    const showButton = screen.getByRole("button", { name: "Mostrar contraseña" });
    expect(showButton).toHaveAttribute("aria-pressed", "false");
  });

  it("no envia el formulario al pulsar el boton de mostrar u ocultar", () => {
    const onSubmit = vi.fn((e: React.FormEvent) => e.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <PasswordInput id="pwd" aria-label="Contraseña" />
      </form>
    );

    const input = screen.getByLabelText("Contraseña");
    fireEvent.click(screen.getByRole("button", { name: "Mostrar contraseña" }));

    expect(input).toHaveAttribute("type", "text");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("deshabilita el campo y el boton cuando disabled=true y reenvia la ref al input", () => {
    const ref = React.createRef<HTMLInputElement>();
    render(<PasswordInput ref={ref} id="pwd" aria-label="Contraseña" disabled />);

    const input = screen.getByLabelText("Contraseña");
    const toggle = screen.getByRole("button", { name: "Mostrar contraseña" });

    expect(input).toBeDisabled();
    expect(toggle).toBeDisabled();
    expect(ref.current).toBe(input);
  });
});
