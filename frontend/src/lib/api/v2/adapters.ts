/**
 * Adaptador TEMPORAL v2 (snake_case) -> tipos actuales (camelCase) [Q-2].
 * Se elimina cuando las pantallas migren a los tipos de `./types`.
 *
 * Solo se convierten las claves del nivel superior (y las de `user` y `members`):
 * el contenido de `settings`, `rates_config`, `tax_config` y `worklog_definitions`
 * ya es snake_case en v1 y se entrega tal cual. Las claves ausentes siguen ausentes
 * (la vista reducida no debe ganar `isActive`, `createdAt`, etc.).
 */
import type { AppModule, Company, CompanyMember, CompanyUpdatePayload, CompanyWithMembers, ModuleSubscription, UserProfile, WorkLog, WorkLogRecalculatePreview, WorkLogWarning } from "@/lib/types";
import type { CompanyCreateV2, CompanyFull, CompanyFullWithMembers, CompanyFullWithMembership, CompanyReduced, CompanyUpdateV2, CompanyMemberV2, MemberOut, WorkLogRecalculatePreviewV2, WorkLogV2, WorkLogWarningV2 } from "./types";
import type { ModuleV2, SubscriptionV2 } from "./modules";
import type { UserV2 } from "./users";

const snakeToCamel = (key: string): string => key.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());
const camelToSnake = (key: string): string => key.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);

const mapKeys = (obj: Record<string, any>, fn: (key: string) => string): Record<string, any> => {
    const out: Record<string, any> = {};
    for (const [key, value] of Object.entries(obj)) {
        out[fn(key)] = value;
    }
    return out;
};

export const fromV2Member = (member: CompanyMemberV2 | MemberOut): CompanyMember => {
    const { user, ...rest } = member as MemberOut;
    const out = mapKeys(rest, snakeToCamel);
    if (user) {
        out.user = mapKeys(user, snakeToCamel) as unknown as UserProfile;
    } else if ("user" in member) {
        out.user = undefined;
    }
    return out as unknown as CompanyMember;
};

export const fromV2Company = (
    company: CompanyFull | CompanyFullWithMembers | CompanyFullWithMembership | CompanyReduced
): Company => {
    const { members, ...rest } = company as CompanyFullWithMembers;
    return mapKeys(rest, snakeToCamel) as unknown as Company;
};

/** Empresa con sus miembros (`include=members`); `members` es `[]` si el backend no lo envia. */
export const fromV2CompanyWithMembers = (company: CompanyFullWithMembers): CompanyWithMembers => ({
    ...(fromV2Company(company) as Company),
    members: (company.members ?? []).map(fromV2Member),
});

/** Usuario v2 (snake_case) -> `User`/`UserProfile` camelCase (solo nivel superior). */
export const fromV2User = (user: UserV2): UserProfile => mapKeys(user, snakeToCamel) as unknown as UserProfile;

/** Cuerpo camelCase de las pantallas -> cuerpo v2 de usuario (solo nivel superior). */
export const toV2UserBody = <T extends Record<string, any>>(payload: Record<string, any>): T =>
    mapKeys(payload, camelToSnake) as T;

/** Cuerpo camelCase de las pantallas -> cuerpo v2 (solo nivel superior). */
export const toV2CompanyBody = <T extends CompanyUpdateV2 | CompanyCreateV2>(
    payload: CompanyUpdatePayload | Record<string, any>
): T => mapKeys(payload, camelToSnake) as T;

/** Módulo v2 (snake_case) -> `AppModule` camelCase. */
export const fromV2Module = (module: ModuleV2): AppModule => mapKeys(module, snakeToCamel) as unknown as AppModule;

/**
 * Suscripción v2 -> `ModuleSubscription` camelCase, incluidos `module` y `company` embebidos.
 * Un `null` embebido se conserva como `null`; una clave ausente sigue ausente.
 */
export const fromV2Subscription = (subscription: SubscriptionV2): ModuleSubscription => {
    const { module, company, ...rest } = subscription;
    const out: Record<string, any> = mapKeys(rest, snakeToCamel);
    if ("module" in subscription) {
        out.module = module ? fromV2Module(module) : module;
    }
    if ("company" in subscription) {
        out.company = company ? (mapKeys(company, snakeToCamel) as unknown as Company) : company;
    }
    return out as unknown as ModuleSubscription;
};

/** Cuerpo camelCase de turnos -> cuerpo v2 (solo nivel superior; `extraData` -> `extra_data` con su contenido intacto). */
export const toV2WorkLogInput = <T = Record<string, any>>(payload: Record<string, any>): T => mapKeys(payload, camelToSnake) as T;

const fromV2WorkLogWarning = (warning: WorkLogWarningV2): WorkLogWarning =>
    mapKeys(warning, snakeToCamel) as unknown as WorkLogWarning;

/**
 * Turno v2 -> `WorkLog` camelCase (solo nivel superior y cada aviso de `warnings`).
 * `extra_data` y `calculation_snapshot` conservan su contenido; una clave ausente sigue ausente.
 */
export const fromV2WorkLog = (log: WorkLogV2): WorkLog => {
    const { warnings, ...rest } = log;
    const out: Record<string, any> = mapKeys(rest, snakeToCamel);
    if ("warnings" in log) {
        out.warnings = warnings ? warnings.map(fromV2WorkLogWarning) : warnings;
    }
    return out as unknown as WorkLog;
};

/** Respuesta de recalculate-preview v2 -> `WorkLogRecalculatePreview` camelCase (solo nivel superior). */
export const fromV2RecalculatePreview = (preview: WorkLogRecalculatePreviewV2): WorkLogRecalculatePreview =>
    mapKeys(preview, snakeToCamel) as unknown as WorkLogRecalculatePreview;
