"use client";

import { Button } from "@/components/ui/button";
import { useSupportReport } from "@/components/support/support-report-context";

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const { openSupportReport } = useSupportReport();

  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-4 p-8 text-center">
      <h2 className="text-lg font-semibold">Ha ocurrido un error inesperado</h2>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <Button type="button" onClick={() => reset()}>
          Reintentar
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            openSupportReport(
              { message: error.message.slice(0, 1000) },
              "Error de la aplicacion",
            )
          }
        >
          Enviar a soporte
        </Button>
      </div>
    </div>
  );
}
