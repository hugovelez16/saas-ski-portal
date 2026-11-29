import api from '../api';
import { CompanyMember } from '@/lib/types';
import { fromV2User } from './v2/adapters';
import type { UserV2 } from './v2/users';
import { getMyCompanies, updateMemberRates, updateMemberSettings } from './companies';

export const getUserRates = async (companyId?: string): Promise<CompanyMember[]> => {
    try {
        const user = fromV2User((await api.get<UserV2>('/v2/me')).data);

        // Si se especifica companyId, intentamos consultar directamente la membresia propia
        if (companyId) {
            try {
                const { data: member } = await api.get(`/companies/${companyId}/members/me`);
                if (member) {
                    return [member];
                }
            } catch {
                // Fallback a getMyCompanies si el endpoint /members/me no estuviera disponible
            }
        }

        // Obtener tarifas directamente desde getMyCompanies() sin llamar a /companies/detailed (que da 403 a trabajadores)
        const companies = await getMyCompanies();
        const membersList: CompanyMember[] = [];

        for (const company of companies) {
            if (companyId && company.id !== companyId) continue;

            const myMembership = (company as any).members?.find((m: any) => m.userId === user.id);
            if (myMembership) {
                membersList.push(myMembership);
            }
        }

        return membersList;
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
