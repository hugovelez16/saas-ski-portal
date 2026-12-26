// @vitest-environment node
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// #479 contrato 2: los componentes que muestran datos personales o de negocio
// deben marcarse con data-sensitive para que la grabacion los enmascare.
// Ruta base: src/ (dos niveles por encima de src/__tests__/lib).
const SRC_DIR = fileURLToPath(new URL("../../", import.meta.url));

const SENSITIVE_FILES = [
  "components/ui/sidebar.tsx",
  "components/ui/toaster.tsx",
  "components/ui/filter-bar.tsx",
  "components/mobile/mobile-header.tsx",
  "components/view-as-banner.tsx",
  "components/company/company-invitations-section.tsx",
  "components/company/plan-limit-warning.tsx",
  "components/dashboard/overview-v2.tsx",
  "components/dashboard/analytics-v2.tsx",
  "app/(app)/list/page.tsx",
  "components/work-log/work-log-card.tsx",
  "components/work-log/work-log-detail-sheet.tsx",
  "components/work-log/details-dialog.tsx",
  "components/work-log/recalculate-confirm-dialog.tsx",
  "components/work-log/user-dialog.tsx",
  "components/work-log/work-logs-table.tsx",
  "components/work-log/manager-add-log-dialog.tsx",
  "components/work-log-calendar/work-log-calendar.tsx",
  "components/work-log-calendar/day-timeline.tsx",
  "app/(app)/manager/calendar/page.tsx",
  "app/(app)/manager/calendar/member-legend.tsx",
  "components/manager/dashboard/dashboard-kpis.tsx",
  "components/manager/dashboard/dashboard-charts.tsx",
  "components/manager/dashboard/dashboard-team-table.tsx",
  "components/manager/dashboard/dashboard-today-card.tsx",
  "components/manager/billing-table.tsx",
  "components/manager/billing-breakdown-dialog.tsx",
  "components/manager/usage-panel.tsx",
  "app/(app)/manager/billing/BillingPageClient.tsx",
  "app/(app)/manager/users/page.tsx",
  "app/(app)/manager/users/[userId]/page.tsx",
  "components/push/broadcast-form.tsx",
  "components/reports/ReportsView.tsx",
  "components/reports/PrintableReport.tsx",
  "components/admin/readonly-json-dialog.tsx",
  "components/admin/tax-config-builder.tsx",
  "components/admin/tax-overrides-fields.tsx",
  "components/help/assistant-chat.tsx",
];

describe("marcado data-sensitive en componentes con datos personales", () => {
  it.each(SENSITIVE_FILES)("%s contiene data-sensitive", (relativePath) => {
    const content = readFileSync(`${SRC_DIR}${relativePath}`, "utf8");
    expect(content).toContain("data-sensitive");
  });
});
