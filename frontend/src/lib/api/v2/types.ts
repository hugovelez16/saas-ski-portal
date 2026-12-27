/**
 * Tipos de la API v2 del area empresa (`/api/v2/`). JSON en snake_case sin alias [Q-2].
 * Reflejan `backend/routers/v2/schemas.py`. Las pantallas actuales consumen los tipos
 * camelCase de `lib/types.ts` a traves de `adapters.ts` (temporal).
 */

export interface Page<T> {
    items: T[];
    total: number;
}

/** Turno del chat de ayuda (`POST /v2/assistant/ask`). Solo cliente: no se persiste. */
export type AssistantMessage = {
    role: "user" | "assistant";
    content: string;
    /** Solo en turnos del asistente: la respuesta indica que necesita una persona (#621). */
    needsHuman?: boolean;
};

export interface UserBrief {
    id: string;
    email: string;
    first_name: string | null;
    last_name: string | null;
    is_active: boolean;
}

/** Membresia incluida en `include=members` (sin `updated_at`). */
export interface CompanyMemberV2 {
    user_id: string;
    company_id: string;
    role: string;
    is_active: boolean;
    sort_order: number;
    rates_config: Record<string, any>;
    is_gross: boolean;
    settings: Record<string, any>;
    joined_at: string | null;
    user: UserBrief | null;
}

/** Membresia de `/companies/{id}/members` y `/companies/{id}/rates`. */
export interface MemberOut extends CompanyMemberV2 {
    updated_at: string | null;
}

export interface MemberDeleteOut {
    deleted: boolean;
    deactivated: boolean;
    reason: string | null;
}

/** Elemento minimo del selector de empresas (`GET /v2/me/companies`, R-ACC-81). */
export interface MyCompanyItem {
    id: string;
    name: string;
    role: string;
}

/** Respuesta de PUT /v2/companies/{companyId}/name (renombrado por el worker unico de empresa autonoma, #495). */
export interface CompanyNameOut {
    id: string;
    name: string;
}

/** Ajustes de empresa editables por manager y PA (`companies.settings`, R-EMP-45). */
export interface CompanySettingsV2 {
    default_is_gross: boolean;
}

/** Limites de plataforma de una empresa (solo PA, R-EMP-45). */
export interface PlatformLimitsV2 {
    max_monitors: number | null;
    max_managers: number | null;
}

/** Ajustes de plataforma de una empresa (solo PA, R-EMP-45, R-EMP-49). */
export interface PlatformSettingsV2 {
    plan: string | null;
    limits: PlatformLimitsV2;
    modules: Record<string, boolean>;
}

/** Vista completa (solo PA actuando). */
export interface CompanyFull {
    id: string;
    name: string;
    is_active: boolean;
    is_managed: boolean;
    tax_config: Record<string, any>;
    worklog_definitions: Record<string, any>;
    settings: CompanySettingsV2 & Record<string, any>;
    platform_settings: PlatformSettingsV2;
    created_at: string | null;
    updated_at: string | null;
}

/** Vista completa de `/users/{id}/companies` para PA: la empresa mas la membresia del usuario consultado. */
export interface CompanyFullWithMembership extends CompanyFull {
    role: string | null;
    is_active_member: boolean;
    rates_config: Record<string, any> | null;
    is_gross: boolean | null;
}

export interface CompanyFullWithMembers extends CompanyFull {
    /** Solo presente con `include=members`. */
    members?: CompanyMemberV2[];
}

/** Vista reducida (worker, manager y PA en "ver como"): no expone settings ni platform_settings (R-ACC-55). */
export interface CompanyReduced {
    id: string;
    name: string;
    is_managed: boolean;
    role: string | null;
    is_active_member: boolean;
    rates_config: Record<string, any> | null;
    is_gross: boolean | null;
    worklog_definitions: Record<string, any>;
    tax_config: Record<string, number>;
    /** Solo se informa para el worker de una empresa autonoma (#466). */
    has_single_active_member?: boolean | null;
}

/** Respuesta de PUT /v2/companies/{companyId}/worklog-definitions (#466). */
export interface CompanyWorklogDefinitions {
    worklog_definitions: Record<string, any>;
}

export interface CompanyManagerSettings {
    tax_config: Record<string, number>;
    worklog_definitions: Record<string, any>;
    settings: CompanySettingsV2;
}

export interface CompanyManagerSettingsUpdate {
    tax_config?: Record<string, number>;
    worklog_definitions?: Record<string, any>;
    settings?: Partial<CompanySettingsV2>;
}

export interface WorklogDefinitionUsage {
    work_logs_count: number;
    member_rates_count: number;
}

export interface CompanyCreateV2 {
    name: string;
    tax_config: Record<string, any>;
    worklog_definitions?: Record<string, any>;
    is_active?: boolean;
    is_managed?: boolean;
    settings?: Partial<CompanySettingsV2> & Record<string, any>;
    platform_settings?: Partial<PlatformSettingsV2>;
}

export interface CompanyUpdateV2 {
    name?: string;
    tax_config?: Record<string, any>;
    worklog_definitions?: Record<string, any>;
    is_active?: boolean;
    is_managed?: boolean;
    settings?: Partial<CompanySettingsV2> & Record<string, any>;
    platform_settings?: Partial<PlatformSettingsV2>;
    /** Solo auditoria; no se persiste en la empresa. */
    reason?: string;
}

export type MemberRoleV2 = 'worker' | 'manager';

/** Payload `plan_limit` de los 409 por superar los monitores o responsables incluidos del plan. */
export interface PlanLimitUpgradeSuggestion {
    plan: string;
    current_total: number;
    upgrade_total: number;
}

/** 409 con `plan_limit.code = plan_limit_confirmation_required`: el usuario puede confirmar el cargo extra. */
export interface PlanLimitConfirmationRequired {
    code: 'plan_limit_confirmation_required';
    plan: string;
    role: MemberRoleV2;
    included: number;
    projected_count: number;
    extra_members: number;
    unit_price: number;
    extra_cost: number;
    monthly_total: number;
    projected_peak_monitors: number;
    projected_peak_managers: number;
    pending_invitations: number;
    upgrade_suggestion: PlanLimitUpgradeSuggestion | null;
}

/** 409 con `plan_limit.code = plan_hard_limit`: no hay confirmacion posible; se consulta el plan de contacto. */
export interface PlanLimitHardLimit {
    code: 'plan_hard_limit';
    plan: string;
    limit: number;
    contact_plan: string;
}

export type PlanLimitInfo = PlanLimitConfirmationRequired | PlanLimitHardLimit;

export interface ListCompaniesParams {
    include?: 'members';
    skip?: number;
    limit?: number;
}

export type InvitationStatus = 'pending' | 'accepted' | 'cancelled' | 'expired';

export interface InvitationOut {
    id: string;
    company_id: string;
    email: string;
    status: InvitationStatus;
    invited_by_user_id: string;
    invited_by_name: string | null;
    expires_at: string;
    accepted_at: string | null;
    cancelled_at: string | null;
    created_at: string | null;
}

export interface InvitationPreviewOut {
    company_id: string;
    company_name: string;
    status: 'pending';
    expires_at: string;
}

export interface InvitationAcceptOut {
    company_id: string;
    company_name: string;
    membership: MemberOut;
}

/** Aviso de `warnings` de un turno (`/v2/work-logs`). */
export interface WorkLogWarningV2 {
    code: string;
    message: string;
    conflicting_log_ids: string[];
    user_id?: string | null;
}

/**
 * Turno de `/v2/work-logs` (respuesta). `extra_data` y `calculation_snapshot` se entregan
 * tal cual: su contenido no se convierte a camelCase.
 */
export interface WorkLogV2 {
    id: string;
    user_id: string;
    company_id: string;
    type: string;
    start_date: string;
    end_date: string;
    start_time?: string | null;
    end_time?: string | null;
    duration?: number | null;
    extra_data: Record<string, any>;
    description?: string | null;
    net_amount: number;
    gross_amount: number;
    group_id?: string | null;
    warnings?: WorkLogWarningV2[];
    calculation_snapshot?: Record<string, any> | null;
    created_at?: string | null;
    updated_at?: string | null;
}

/** Cuerpo de `POST /v2/work-logs`. */
export interface WorkLogCreateV2 {
    type: string;
    start_date: string;
    end_date: string;
    start_time?: string | null;
    end_time?: string | null;
    duration?: number | null;
    extra_data?: Record<string, any>;
    description?: string | null;
    company_id: string;
    user_id: string;
}

/** Cuerpo de `POST /v2/work-logs/bulk`: igual que el simple pero con `user_ids`. */
export interface WorkLogBulkCreateV2 extends Omit<WorkLogCreateV2, "user_id"> {
    user_ids: string[];
}

/** Cuerpo parcial de `PUT /v2/work-logs/{id}`. */
export type WorkLogUpdateV2 = Partial<WorkLogCreateV2>;

/** Respuesta de `POST /v2/work-logs/{id}/recalculate-preview`. */
export interface WorkLogRecalculatePreviewV2 {
    work_log_id: string;
    current_net_amount: number;
    current_gross_amount: number;
    current_duration: number;
    new_net_amount: number;
    new_gross_amount: number;
    new_duration: number;
    apply_to_group: boolean;
    group_count: number;
    current_group_net_amount?: number | null;
    current_group_gross_amount?: number | null;
    new_group_net_amount?: number | null;
    new_group_gross_amount?: number | null;
}
