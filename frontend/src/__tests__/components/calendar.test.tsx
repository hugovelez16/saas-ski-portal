import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { enUS } from "date-fns/locale";
import { Calendar } from "@/components/ui/calendar";

// Issue #358: locale espanol por defecto y semana empezando en lunes, sobreescribible por el llamador
describe("Calendar", () => {
  it("muestra meses y cabeceras en espanol con la semana empezando en lunes por defecto", () => {
    render(<Calendar mode="single" defaultMonth={new Date(2026, 0, 1)} />);

    const headers = screen.getAllByRole("columnheader");
    expect(headers).toHaveLength(7);
    expect(headers[0]).toHaveTextContent(/^lu$/i);
    expect(headers[0].getAttribute("aria-label")).toMatch(/^lunes$/i);
    expect(headers[1]).toHaveTextContent(/^ma$/i);
    expect(headers[2]).toHaveTextContent(/^mi$/i);
    expect(headers[6]).toHaveTextContent(/^do$/i);
    expect(headers[6].getAttribute("aria-label")).toMatch(/^domingo$/i);

    expect(screen.queryByText(/^Su$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/^Mo$/)).not.toBeInTheDocument();
    expect(screen.getByText(/enero 2026/i)).toBeInTheDocument();
  });

  it("permite sobreescribir locale desde el llamador", () => {
    render(
      <Calendar mode="single" defaultMonth={new Date(2026, 0, 1)} locale={enUS} />
    );

    const headers = screen.getAllByRole("columnheader");
    expect(headers).toHaveLength(7);
    expect(headers[0]).toHaveTextContent(/^Su$/i);
    expect(headers[0].getAttribute("aria-label")).toMatch(/^sunday$/i);
    expect(screen.getByText(/January 2026/i)).toBeInTheDocument();
    expect(screen.queryByText(/enero 2026/i)).not.toBeInTheDocument();
  });

  it("permite sobreescribir weekStartsOn manteniendo el locale por defecto", () => {
    render(
      <Calendar mode="single" defaultMonth={new Date(2026, 0, 1)} weekStartsOn={0} />
    );

    const headers = screen.getAllByRole("columnheader");
    expect(headers).toHaveLength(7);
    expect(headers[0]).toHaveTextContent(/^do$/i);
    expect(headers[0].getAttribute("aria-label")).toMatch(/^domingo$/i);
    expect(screen.getByText(/enero 2026/i)).toBeInTheDocument();
  });
});
