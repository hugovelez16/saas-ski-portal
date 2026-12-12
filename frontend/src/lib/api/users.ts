import api from "@/lib/api";
import { Company, User, Token } from "@/lib/types";
import { fromV2Company, fromV2User, toV2UserBody } from "@/lib/api/v2/adapters";
import * as v2 from "@/lib/api/v2/users";
import * as authV2 from "@/lib/api/v2/auth";
import { listUserCompanies } from "@/lib/api/v2/companies";

export interface CreateUserRequest {
    email: string;
    firstName: string;
    lastName: string;
    companyId?: string | null;
    sendEmail?: boolean;
    /** Confirmacion del cargo extra por superar el plan (409 `plan_limit_confirmation_required`). */
    confirmOverLimit?: boolean;
}

const pick = (obj: Record<string, any>, keys: string[]): Record<string, any> =>
    Object.fromEntries(keys.filter((k) => obj[k] !== undefined).map((k) => [k, obj[k]]));

export const getUsers = async (): Promise<User[]> => {
    const users = await v2.listUsers();
    return users.map(fromV2User);
};

export const getUser = async (userId: string): Promise<User> => {
    return fromV2User(await v2.getUser(userId));
};

export const getUserCompanies = async (userId: string): Promise<Company[]> => {
    const companies = await listUserCompanies(userId);
    return companies.map(fromV2Company);
};

export const createUser = async (data: CreateUserRequest): Promise<User> => {
    const body = toV2UserBody<v2.UserCreateV2>(
        pick(data, ["email", "firstName", "lastName", "companyId", "sendEmail", "confirmOverLimit"])
    );
    // `confirm_over_limit` solo viaja cuando es true.
    if (!data.confirmOverLimit) delete body.confirm_over_limit;
    return fromV2User(await v2.createUser(body));
};

export const updateUserStatus = async (userId: string, isActive: boolean): Promise<any> => {
    return v2.updateUserStatus(userId, isActive);
};

export const updateUser = async (userId: string, data: Partial<User> & { password?: string }): Promise<User> => {
    const body = toV2UserBody<v2.UserUpdateV2>(pick(data, ["firstName", "lastName", "email", "role", "isActive"]));
    return fromV2User(await v2.updateUser(userId, body));
};

export const updateMe = async (data: Partial<User>): Promise<User> => {
    const body = toV2UserBody<v2.MeUpdateV2>(pick(data, ["firstName", "lastName"]));
    return fromV2User(await v2.updateMe(body));
};

export const changePassword = async (data: any): Promise<void> => {
    await v2.changePassword(pick(data, ["current_password", "new_password"]) as v2.ChangePasswordV2);
};

export const requestPasswordSetupEmail = async (): Promise<{ message: string }> => {
    return v2.requestPasswordSetupEmail();
};

export const resetPasswordEmail = async (userId: string) => {
    return v2.resetPasswordEmail(userId);
};

// Two-Factor Authentication (TOTP)
export interface TwoFactorSetup {
    secret: string;
    qrCodeUri: string;
}

export const setup2fa = async (): Promise<TwoFactorSetup> => {
    const data = await authV2.setup2faV2();
    return {
        secret: data.secret,
        qrCodeUri: data.qr_code_uri,
    };
};

export const activate2fa = async (code: string): Promise<{ message: string }> => {
    return authV2.activate2faV2(code);
};

export const disable2fa = async (code: string): Promise<{ message: string }> => {
    return authV2.disable2faV2(code);
};

// Platform admin: reset 2FA for a user who lost their authenticator app
export const resetUser2fa = async (userId: string): Promise<{ message: string }> => {
    return v2.resetUser2fa(userId);
};

// Master Admin: Impersonation
export const impersonateUser = async (userId: string): Promise<Token> => {
    const data = await v2.impersonateUser(userId);
    return {
        accessToken: data.access_token,
        tokenType: data.token_type,
        requires2Fa: data.requires_2fa,
    };
};

// Password Recovery
export const forgotPassword = async (email: string): Promise<{ message: string }> => {
    return authV2.forgotPasswordV2(email);
};

export const resetPassword = async (data: { token: string; newPassword?: string; new_password?: string }): Promise<{ message: string }> => {
    return authV2.resetPasswordV2({
        token: data.token,
        new_password: data.new_password ?? data.newPassword ?? "",
    });
};



