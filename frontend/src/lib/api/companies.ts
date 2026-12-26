import { CompanyFull, CompanyResponse, CompanyUpdatePayload, CompanyWithMembers, CompanyMemberResponse, MyCompany } from "@/lib/types";
import { fromV2Company, fromV2CompanyWithMembers, fromV2Member, toV2CompanyBody } from "@/lib/api/v2/adapters";
import * as v2Companies from "@/lib/api/v2/companies";
import * as v2Members from "@/lib/api/v2/members";
import type {
    CompanyCreateV2,
    CompanyManagerSettings,
    CompanyManagerSettingsUpdate,
    CompanyUpdateV2,
    CompanyWorklogDefinitions,
    WorklogDefinitionUsage,
} from "@/lib/api/v2/types";

// Las funciones de empresa y miembros consumen la API v2 (`/api/v2/`) y devuelven los tipos
// camelCase actuales mediante `lib/api/v2/adapters.ts` (temporal, hasta migrar a snake_case).

/** Tope de `limit` de `GET /v2/companies`: equivale al listado completo de v1. */
const LIST_ALL_LIMIT = 2000;

export const createCompany = async (data: {
    name: string;
    taxConfig: Record<string, number>;
    worklogDefinitions?: Record<string, any>;
    isManaged?: boolean;
    isActive?: boolean;
    settings?: Record<string, any>;
    platformSettings?: Record<string, any>;
}) => {
    const created = await v2Companies.createCompany(toV2CompanyBody<CompanyCreateV2>(data));
    return fromV2Company(created);
};

export type { CompanyUpdatePayload };

/** PUT /v2/companies/:id (solo platform admin). Tipo en lib/types.ts. */
export const updateCompany = async (companyId: string, data: CompanyUpdatePayload): Promise<CompanyFull> => {
    const updated = await v2Companies.updateCompany(companyId, toV2CompanyBody<CompanyUpdateV2>(data));
    return fromV2Company(updated) as CompanyFull;
};

/** Ajustes editables por manager (`GET /v2/companies/:id/settings`). */
export const getCompanyManagerSettings = async (companyId: string): Promise<CompanyManagerSettings> => {
    return v2Companies.getCompanyManagerSettings(companyId);
};

/** Edicion de ajustes por manager (`PUT /v2/companies/:id/settings`). */
export const updateCompanyManagerSettings = async (
    companyId: string,
    data: CompanyManagerSettingsUpdate,
): Promise<CompanyManagerSettings> => {
    return v2Companies.updateCompanyManagerSettings(companyId, data);
};

/** Uso de tipos de turno en BD para borrado seguro o desactivacion. */
export const getWorklogDefinitionsUsage = async (
    companyId: string,
    options?: { asAdmin?: boolean },
): Promise<Record<string, WorklogDefinitionUsage>> => {
    return v2Companies.getWorklogDefinitionsUsage(companyId, options);
};

/** Edicion de tipos de turno y pluses (`PUT /v2/companies/:id/worklog-definitions`, #466). */
export const updateWorklogDefinitions = async (
    companyId: string,
    worklogDefinitions: Record<string, any>,
): Promise<CompanyWorklogDefinitions> => {
    return v2Companies.updateWorklogDefinitions(companyId, worklogDefinitions);
};

// Solo platform admin. Los demas roles deben usar getMyCompanies.
export const getCompanies = async (): Promise<CompanyFull[]> => {
    const page = await v2Companies.listCompanies({ limit: LIST_ALL_LIMIT });
    return page.items.map((item) => fromV2Company(item) as CompanyFull);
};

export const getCompany = async (companyId: string): Promise<CompanyResponse> => {
    return fromV2Company(await v2Companies.getCompany(companyId));
};

// Empresas con sus miembros. PA usa GET /v2/companies?include=members; resto consulta
// /v2/me/companies y, para las empresas donde es manager, el detalle y los miembros.
export const getCompaniesDetailed = async (options?: { asAdmin?: boolean } | object): Promise<CompanyWithMembers[]> => {
    if (options && "asAdmin" in options && options.asAdmin) {
        const page = await v2Companies.listCompanies({ include: "members", limit: LIST_ALL_LIMIT });
        return page.items.map(fromV2CompanyWithMembers);
    }

    const mine = await v2Companies.listMyCompanies();
    if (mine.length === 0) return [];

    return Promise.all(
        mine.map(async (company): Promise<CompanyWithMembers> => {
            const canListMembers = company.role === "manager" || company.role === "admin";
            let detail: CompanyResponse | null = null;
            let members: Awaited<ReturnType<typeof v2Members.listMembers>> = [];
            if (canListMembers) {
                try {
                    const [rawDetail, rawMembers] = await Promise.all([
                        v2Companies.getCompany(company.id, { meta: { silent: true } }),
                        v2Members.listMembers(company.id, undefined, { meta: { silent: true } }),
                    ]);
                    detail = fromV2Company(rawDetail);
                    members = rawMembers;
                } catch (error) {
                    // 403 en empresas que no son la del token: sin detalle ni miembros.
                    if ((error as { response?: { status?: number } })?.response?.status !== 403) throw error;
                }
            }
            return {
                id: company.id,
                name: company.name,
                role: company.role,
                taxConfig: {},
                ...(detail ?? {}),
                members: members.map(fromV2Member),
            } as CompanyWithMembers;
        })
    );
};

export const getMyCompanies = async (): Promise<MyCompany[]> => {
    return v2Companies.listMyCompanies();
};

/** Crea un trabajo propio del usuario (`POST /v2/me/companies`, #495). */
export const createOwnCompany = async (name: string): Promise<MyCompany> => {
    return v2Companies.createOwnCompany(name);
};

/** Renombra la empresa activa (`PUT /v2/companies/:id/name`, #495). */
export const renameCompany = async (companyId: string, name: string): Promise<{ id: string; name: string }> => {
    return v2Companies.renameCompany(companyId, name);
};

// Admin & Manager actions
// `status`: los valores que activaban la membresia en v1 ("active", "approved", "true", "1"); cualquier otro la desactiva.
const ACTIVE_STATUS_VALUES = new Set(["active", "approved", "true", "1"]);

export const updateMemberStatus = async (
    companyId: string,
    userId: string,
    status: string,
    options?: v2Members.OverLimitOptions
): Promise<CompanyMemberResponse> => {
    return fromV2Member(await v2Members.setMemberStatus(companyId, userId, ACTIVE_STATUS_VALUES.has(status), options));
};

export const addCompanyMember = async (
    companyId: string,
    email: string,
    options?: v2Members.OverLimitOptions
): Promise<CompanyMemberResponse> => {
    return fromV2Member(await v2Members.addMember(companyId, email, options));
};

export type MemberRole = 'worker' | 'manager';

export const updateMemberRole = async (
    companyId: string,
    userId: string,
    role: MemberRole,
    options?: v2Members.OverLimitOptions
): Promise<CompanyMemberResponse> => {
    return fromV2Member(await v2Members.setMemberRole(companyId, userId, role, options));
};

export const updateMemberRates = async (
    companyId: string,
    userId: string,
    ratesConfig: Record<string, any>,
    isGross?: boolean
): Promise<CompanyMemberResponse> => {
    return fromV2Member(await v2Members.setMemberRates(companyId, userId, ratesConfig, isGross));
};

export const updateMemberSettings = async (companyId: string, userId: string, settings: Record<string, any>): Promise<CompanyMemberResponse> => {
    return fromV2Member(await v2Members.setMemberSettings(companyId, userId, settings));
};

export type MemberDeleteResponse = {
    deleted: boolean;
    deactivated: boolean;
    reason: string | null;
};

export const removeCompanyMember = async (companyId: string, userId: string): Promise<MemberDeleteResponse> => {
    return v2Members.removeMember(companyId, userId);
};

export const getCompanyRates = async (companyId: string): Promise<CompanyMemberResponse[]> => {
    return (await v2Members.listRates(companyId)).map(fromV2Member);
};

// `status`: "active" solo activos, "inactive" solo inactivos, sin valor todos.
export const getCompanyMembers = async (companyId: string, status?: string): Promise<CompanyMemberResponse[]> => {
    const params = status ? { is_active: status === "active" } : undefined;
    return (await v2Members.listMembers(companyId, params)).map(fromV2Member);
};

export const updateCompanyMembersOrder = async (companyId: string, userIds: string[]): Promise<any> => {
    return v2Members.reorderMembers(companyId, userIds);
};
