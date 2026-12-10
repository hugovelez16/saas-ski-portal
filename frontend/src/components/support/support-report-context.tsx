"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { SupportReportDialog } from "@/components/support/support-report-dialog";
import type { SupportErrorDetail } from "@/lib/api";

type SupportReportContextValue = {
  openSupportReport: (detail?: SupportErrorDetail, title?: string) => void;
};

// Fuera del provider la llamada no hace nada.
const SupportReportContext = createContext<SupportReportContextValue>({
  openSupportReport: () => {},
});

type DialogState = {
  open: boolean;
  errorDetail?: SupportErrorDetail;
  errorTitle?: string;
};

export function SupportReportProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<DialogState>({ open: false });

  const openSupportReport = useCallback((detail?: SupportErrorDetail, title?: string) => {
    setState({ open: true, errorDetail: detail, errorTitle: title });
  }, []);

  const onOpenChange = useCallback((open: boolean) => {
    setState((previous) => ({ ...previous, open }));
  }, []);

  const value = useMemo(() => ({ openSupportReport }), [openSupportReport]);

  return (
    <SupportReportContext.Provider value={value}>
      {children}
      <SupportReportDialog
        open={state.open}
        onOpenChange={onOpenChange}
        errorDetail={state.errorDetail}
        errorTitle={state.errorTitle}
      />
    </SupportReportContext.Provider>
  );
}

export function useSupportReport(): SupportReportContextValue {
  return useContext(SupportReportContext);
}
