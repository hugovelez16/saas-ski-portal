import { CompanyMember } from '@/lib/types';
import { fromV2Member } from './v2/adapters';
import * as v2Members from './v2/members';
import { getMyCompanies, updateMemberRates, updateMemberSettings } from './companies';

export const getUserRates = async (companyId?: string): Promise<CompanyMember[]> => {
    try {
        if (companyId) {
            return [fromV2Member(await v2Members.getMyMembership(companyId))];
        }

        // Una empresa que responde 403 (sin acceso) se omite sin romper el resto (R-ACC-33).
        const companies = await getMyCompanies();
        const results = await Promise.allSettled(
            companies.map((company) => v2Members.getMyMembership(company.id, { meta: { silent: true } }))
        );
        return results
            .filter((r): r is PromiseFulfilledResult<Awaited<ReturnType<typeof v2Members.getMyMembership>>> => r.status === 'fulfilled')
            .map((r) => fromV2Member(r.value));
    } catch (e) {
        console.warn("Failed to fetch rates from companies/membership", e);
        return [];
    }
};

// Deprecated alias
export const getUserSettings = async () => {
    const rates = await getUserRates();
    return rates.length > 0 ? rates[0] : null;
};

export const updateUserRates = async (companyId: string, userId: string, data: any) => {
    // Asegurar que acepte y envie existingSettings (si existen) junto a ratesConfig para que el backend no borre member.settings
    const { existingSettings, ratesConfig, isGross, ...rest } = data;
    let response = await updateMemberRates(companyId, userId, ratesConfig !== undefined ? ratesConfig : rest, isGross);
    if (existingSettings !== undefined) {
        response = await updateMemberSettings(companyId, userId, existingSettings);
    }
    return response;
};

// Deprecated alias
export const updateUserSettings = updateUserRates;
