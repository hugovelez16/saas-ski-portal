import { describe, it, expect, vi, beforeEach } from 'vitest';

// Mock the api module
vi.mock('@/lib/api', () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

import api from '@/lib/api';
import {
    getUsers,
    getUser,
    getUserCompanies,
    createUser,
    updateUser,
    updateMe,
    changePassword,
    updateUserStatus,
    getUserSessions,
    revokeUserSession,
    impersonateUser,
    resetPasswordEmail,
    forgotPassword,
    resetPassword,
} from '@/lib/api/users';

const mockedApi = vi.mocked(api);

describe('Users API Client', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe('getUsers', () => {
        it('should GET /v2/admin/users and return camelCase users', async () => {
            (mockedApi.get as any).mockResolvedValue({
                data: [{ id: 'u-1', email: 'a@test.com', first_name: 'Ana', is_active: true }],
            });
            const result = await getUsers();
            expect(mockedApi.get).toHaveBeenCalledWith('/v2/admin/users');
            expect(result).toEqual([{ id: 'u-1', email: 'a@test.com', firstName: 'Ana', isActive: true }]);
        });
    });

    describe('getUser', () => {
        it('should GET /v2/users/:id and return a camelCase user', async () => {
            const mockUser = { id: 'u-1', email: 'test@test.com', first_name: 'Test', is_2fa_enabled: true };
            (mockedApi.get as any).mockResolvedValue({ data: mockUser });
            const result = await getUser('u-1');
            expect(mockedApi.get).toHaveBeenCalledWith('/v2/users/u-1');
            expect(result).toEqual({ id: 'u-1', email: 'test@test.com', firstName: 'Test', is2faEnabled: true });
        });
    });

    describe('getUserCompanies', () => {
        it('should GET /v2/users/:id/companies', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: [] });
            await getUserCompanies('u-1');
            expect(mockedApi.get).toHaveBeenCalledWith('/v2/users/u-1/companies');
        });

        it('should return camelCase companies with the user membership', async () => {
            (mockedApi.get as any).mockResolvedValue({
                data: [
                    {
                        id: 'c-1',
                        name: 'Escuela Sierra',
                        is_active: true,
                        is_managed: false,
                        tax_config: { iva: 21 },
                        worklog_definitions: {},
                        settings: {},
                        created_at: null,
                        updated_at: null,
                        role: 'manager',
                        is_active_member: false,
                        rates_config: { particular: { base_rate: 10 } },
                    },
                ],
            });
            const result = await getUserCompanies('u-1');
            expect(result).toHaveLength(1);
            expect(result[0].role).toBe('manager');
            expect(result[0].isActiveMember).toBe(false);
            expect(result[0].ratesConfig).toEqual({ particular: { base_rate: 10 } });
            expect(result[0].taxConfig).toEqual({ iva: 21 });
            expect(result[0]).not.toHaveProperty('is_active_member');
        });
    });

    describe('createUser', () => {
        it('should POST /v2/admin/users with snake_case data and without password or role', async () => {
            const userData = {
                email: 'new@test.com',
                firstName: 'New',
                lastName: 'User',
                companyId: 'c-1',
                sendEmail: true,
                role: 'user',
                password: crypto.randomUUID(),
            };
            (mockedApi.post as any).mockResolvedValue({ data: { id: 'u-new', email: 'new@test.com', first_name: 'New' } });
            const result = await createUser(userData);
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/admin/users', {
                email: 'new@test.com',
                first_name: 'New',
                last_name: 'User',
                company_id: 'c-1',
                send_email: true,
            });
            expect(result.id).toBe('u-new');
            expect(result.firstName).toBe('New');
        });
    });

    describe('updateUser', () => {
        it('should PUT /v2/admin/users/:id with snake_case data', async () => {
            (mockedApi.put as any).mockResolvedValue({ data: { id: 'u-1', first_name: 'Updated' } });
            const result = await updateUser('u-1', { firstName: 'Updated', isActive: false, password: 'x' });
            expect(mockedApi.put).toHaveBeenCalledWith('/v2/admin/users/u-1', {
                first_name: 'Updated',
                is_active: false,
            });
            expect(result.firstName).toBe('Updated');
        });
    });

    describe('updateMe', () => {
        it('should PUT /v2/me with snake_case data', async () => {
            (mockedApi.put as any).mockResolvedValue({ data: { id: 'u-1', first_name: 'Me' } });
            const result = await updateMe({ firstName: 'Me', lastName: 'Too' });
            expect(mockedApi.put).toHaveBeenCalledWith('/v2/me', { first_name: 'Me', last_name: 'Too' });
            expect(result.firstName).toBe('Me');
        });
    });

    describe('changePassword', () => {
        it('should POST /v2/me/change-password', async () => {
            (mockedApi.post as any).mockResolvedValue({});
            await changePassword({ current_password: 'old', new_password: 'new' });
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/me/change-password', {
                current_password: 'old',
                new_password: 'new',
            });
        });
    });

    describe('updateUserStatus', () => {
        it('should PUT /v2/admin/users/:id/status with is_active query param', async () => {
            (mockedApi.put as any).mockResolvedValue({ data: {} });
            await updateUserStatus('u-1', false);
            expect(mockedApi.put).toHaveBeenCalledWith('/v2/admin/users/u-1/status', null, {
                params: { is_active: false },
            });
        });
    });

    describe('Session Management', () => {
        it('getUserSessions should GET /users/:id/sessions', async () => {
            (mockedApi.get as any).mockResolvedValue({ data: [] });
            await getUserSessions('u-1');
            expect(mockedApi.get).toHaveBeenCalledWith('/users/u-1/sessions');
        });

        it('revokeUserSession should DELETE /users/:id/sessions/:sessionId', async () => {
            (mockedApi.delete as any).mockResolvedValue({ data: {} });
            await revokeUserSession('u-1', 's-1');
            expect(mockedApi.delete).toHaveBeenCalledWith('/users/u-1/sessions/s-1');
        });
    });

    describe('Admin Functions', () => {
        it('impersonateUser should POST /v2/admin/impersonate/:id', async () => {
            (mockedApi.post as any).mockResolvedValue({
                data: { access_token: 'cookie', token_type: 'bearer', requires_2fa: false },
            });
            const result = await impersonateUser('u-1');
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/admin/impersonate/u-1');
            expect(result).toEqual({ accessToken: 'cookie', tokenType: 'bearer', requires2Fa: false });
        });


        it('resetPasswordEmail should POST /v2/admin/users/:id/reset-password-email', async () => {
            (mockedApi.post as any).mockResolvedValue({ data: {} });
            await resetPasswordEmail('u-1');
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/admin/users/u-1/reset-password-email');
        });

        it('forgotPassword should POST /v2/auth/forgot-password', async () => {
            (mockedApi.post as any).mockResolvedValue({ data: { message: 'sent' } });
            const result = await forgotPassword('test@test.com');
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/auth/forgot-password', { email: 'test@test.com' });
            expect(result.message).toBe('sent');
        });

        it('resetPassword should POST /v2/auth/reset-password in snake_case', async () => {
            const token = crypto.randomUUID();
            const newPassword = crypto.randomUUID();
            (mockedApi.post as any).mockResolvedValue({ data: { message: 'success' } });
            const result = await resetPassword({ token, newPassword });
            expect(mockedApi.post).toHaveBeenCalledWith('/v2/auth/reset-password', {
                token,
                new_password: newPassword,
            });
            expect(result.message).toBe('success');
        });
    });

});
