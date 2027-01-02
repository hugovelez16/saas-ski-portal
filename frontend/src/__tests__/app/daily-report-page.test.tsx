import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CALENDAR_PAGE_KEYS } from '@/lib/calendar-preferences';
import DailyReportPage from '@/app/(app)/daily-report/page';
import { getDailyReport } from '@/lib/api/v2/daily-report';
import { NO_ACCESS_MESSAGE } from '@/lib/api';
import { toast } from '@/hooks/use-toast';

const calendarProps = vi.hoisted(() => ({ current: null as any }));
const authState = vi.hoisted(() => ({
    current: {
        user: { id: 'u-self', activeCompanyId: 'c1', activeRole: 'worker', isPlatformAdmin: false, role: 'user' } as any,
        loading: false,
    },
}));
const replace = vi.hoisted(() => vi.fn());

vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace, push: vi.fn() }),
    usePathname: () => '/daily-report',
    useSearchParams: () => new URLSearchParams(),
}));

// Issue #744: un solo sistema de avisos; useToast y toast comparten el mismo mock.
vi.mock('@/hooks/use-toast', () => {
    const toast = vi.fn();
    return { toast, useToast: () => ({ toast, dismiss: vi.fn(), toasts: [] }) };
});

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => authState.current,
}));

const MODULE_OFF_TEXT = 'El módulo Parte diario no está activo para tu empresa';
const LOAD_ERROR_TEXT = 'No se pudo cargar el parte diario. Inténtalo de nuevo más tarde.';

vi.mock('@/lib/api/v2/daily-report', () => ({
    getDailyReport: vi.fn(),
}));

vi.mock('@/components/work-log-calendar', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/components/work-log-calendar')>()),
    WorkLogCalendar: (props: unknown) => {
        calendarProps.current = props;
        return null;
    },
}));

const mockedGetDailyReport = vi.mocked(getDailyReport);

const wrapper = ({ children }: { children: React.ReactNode }) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

const report = {
    companyId: 'c1',
    date: '2026-01-10',
    members: [
        { userId: 'u-self', firstName: 'Ana', lastName: 'Lopez', role: 'worker', isActive: true, sortOrder: 0 },
        { userId: 'u-otro', firstName: 'Luis', lastName: 'Perez', role: 'worker', isActive: false, sortOrder: 1 },
    ],
    workTypes: {},
    logs: [
        {
            id: 'log-ajeno',
            userId: 'u-otro',
            companyId: 'c1',
            type: 'particular',
            startDate: '2026-01-10',
            endDate: '2026-01-10',
            startTime: '09:00',
            endTime: '13:00',
            duration: 4,
            description: 'Clase de snowboard',
            netAmount: 123.45,
            grossAmount: 150,
        },
    ],
};

describe('Parte diario del worker', () => {
    beforeEach(() => {
        localStorage.clear();
        calendarProps.current = null;
        replace.mockClear();
        vi.mocked(toast).mockClear();
        authState.current = {
            user: { id: 'u-self', activeCompanyId: 'c1', activeRole: 'worker', isPlatformAdmin: false, role: 'user' },
            loading: false,
        };
        mockedGetDailyReport.mockReset();
        mockedGetDailyReport.mockResolvedValue(report as any);
    });

    it('es de solo lectura: sin onEventClick ni onDateClick y en vista de dia', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        expect(calendarProps.current.onEventClick).toBeUndefined();
        expect(calendarProps.current.onDateClick).toBeUndefined();
        expect(calendarProps.current.initialView).toBe('timeGridDay');
        expect(calendarProps.current.persistenceKey).toBe(CALENDAR_PAGE_KEYS.dailyReport);
    });

    it('muestra el turno ajeno sin importes en extendedProps.log', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        const [event] = calendarProps.current.events;
        expect(event.title).toContain('Clase de snowboard');
        expect(event.title).toContain('Luis');
        expect(event.start).toBe('2026-01-10T09:00:00');
        expect(event.end).toBe('2026-01-10T13:00:00');
        expect(event.extendedProps.log).not.toHaveProperty('netAmount');
        expect(event.extendedProps.log).not.toHaveProperty('grossAmount');
    });

    it('R-TUR-31: pide el parte por empresa y fecha yyyy-MM-dd y lista turnos de miembros inactivos', async () => {
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(calendarProps.current?.events).toHaveLength(1));
        expect(mockedGetDailyReport).toHaveBeenCalledTimes(1);
        const [companyId, date] = mockedGetDailyReport.mock.calls[0] as unknown[];
        expect(companyId).toBe('c1');
        expect(date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        const [event] = calendarProps.current.events;
        expect(event.extendedProps.log.userId).toBe('u-otro');
        expect(event.title).toContain('Luis');
    });

    it('worker con 403: redirige a /dashboard con aviso de acceso y no muestra el texto del modulo', async () => {
        // Issue #307: el 403 de un worker es falta de permiso, no modulo apagado. R-ACC-24: el
        // backend responde 403 cuando el modulo no esta suscrito; aqui solo se decide el aviso.
        mockedGetDailyReport.mockRejectedValue({ response: { status: 403 } });
        render(<DailyReportPage />, { wrapper });

        await waitFor(() => expect(replace).toHaveBeenCalledWith('/dashboard'));
        expect(toast).toHaveBeenCalledWith({ title: NO_ACCESS_MESSAGE });
        expect(screen.queryByText(MODULE_OFF_TEXT)).not.toBeInTheDocument();
        expect(screen.queryByText(LOAD_ERROR_TEXT)).not.toBeInTheDocument();
    });

    it('administrador de plataforma con 403: ve el aviso de modulo inactivo y no redirige', async () => {
        // Issue #307: el PA puede diagnosticar el modulo apagado en la empresa. R-ACC-24: 403 sin
        // modulo suscrito; el PA no se redirige y ve el aviso de modulo inactivo.
        authState.current = {
            user: { id: 'u-pa', activeCompanyId: 'c1', activeRole: null, isPlatformAdmin: true, role: 'user' },
            loading: false,
        };
        mockedGetDailyReport.mockRejectedValue({ response: { status: 403 } });
        render(<DailyReportPage />, { wrapper });

        expect(await screen.findByText(MODULE_OFF_TEXT)).toBeInTheDocument();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });

    it('error distinto de 403 (500): mantiene el mensaje de carga fallida y no redirige', async () => {
        // Issue #307: solo el 403 cambia de comportamiento
        mockedGetDailyReport.mockRejectedValue({ response: { status: 500 } });
        render(<DailyReportPage />, { wrapper });

        expect(await screen.findByText(LOAD_ERROR_TEXT)).toBeInTheDocument();
        expect(screen.queryByText(MODULE_OFF_TEXT)).not.toBeInTheDocument();
        expect(replace).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });
});
