import api from "@/lib/api";
import type { QuietHours } from "@/lib/api/push";

// Avisos de plataforma del administrador (issue #468) contra `/api/v2/admin/notification-preferences/me`.
// Las llamadas son silenciosas: el componente que las usa muestra su propio aviso.

const SILENT = { meta: { silent: true } };
const RUTA = "/v2/admin/notification-preferences/me";

/** Preferencias de avisos de plataforma del administrador, en camelCase. */
export interface AdminNotificationPreferences {
  pushEnabled: boolean;
  pushSupportReports: boolean;
  pushRegistrations: boolean;
  pushOperationalAlerts: boolean;
  emailSupportReports: boolean;
  emailOperationalAlerts: boolean;
  quietHours: QuietHours | null;
  consentAt: string | null;
  consentRevokedAt: string | null;
}

/** Campos que se envian al guardar. El backend fija `consent_at` y `consent_revoked_at`. */
export type AdminNotificationPreferencesInput = Pick<
  AdminNotificationPreferences,
  | "pushEnabled"
  | "pushSupportReports"
  | "pushRegistrations"
  | "pushOperationalAlerts"
  | "emailSupportReports"
  | "emailOperationalAlerts"
  | "quietHours"
>;

interface AdminNotificationPreferencesWire {
  push_enabled: boolean;
  push_support_reports: boolean;
  push_registrations: boolean;
  push_operational_alerts: boolean;
  email_support_reports: boolean;
  email_operational_alerts: boolean;
  quiet_hours: QuietHours | null;
  consent_at: string | null;
  consent_revoked_at: string | null;
}

function preferenciasDesdeWire(item: AdminNotificationPreferencesWire): AdminNotificationPreferences {
  return {
    pushEnabled: item.push_enabled,
    pushSupportReports: item.push_support_reports,
    pushRegistrations: item.push_registrations,
    pushOperationalAlerts: item.push_operational_alerts,
    emailSupportReports: item.email_support_reports,
    emailOperationalAlerts: item.email_operational_alerts,
    quietHours: item.quiet_hours ?? null,
    consentAt: item.consent_at ?? null,
    consentRevokedAt: item.consent_revoked_at ?? null,
  };
}

/** GET /v2/admin/notification-preferences/me. Solo administradores. */
export const getAdminNotificationPreferences = async (): Promise<AdminNotificationPreferences> => {
  const response = await api.get<AdminNotificationPreferencesWire>(RUTA, SILENT);
  return preferenciasDesdeWire(response.data);
};

/** PUT /v2/admin/notification-preferences/me. Devuelve las preferencias guardadas. */
export const saveAdminNotificationPreferences = async (
  input: AdminNotificationPreferencesInput,
): Promise<AdminNotificationPreferences> => {
  const response = await api.put<AdminNotificationPreferencesWire>(
    RUTA,
    {
      push_enabled: input.pushEnabled,
      push_support_reports: input.pushSupportReports,
      push_registrations: input.pushRegistrations,
      push_operational_alerts: input.pushOperationalAlerts,
      email_support_reports: input.emailSupportReports,
      email_operational_alerts: input.emailOperationalAlerts,
      quiet_hours: input.quietHours,
    },
    SILENT,
  );
  return preferenciasDesdeWire(response.data);
};
