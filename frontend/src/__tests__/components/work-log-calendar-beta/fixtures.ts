import type { WorkLog } from '@/lib/types';

// Turno de prueba. Los ids se generan al ejecutar; no hay literales con aspecto de secreto.
export const makeLog = (over: Partial<WorkLog> = {}): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: crypto.randomUUID(),
        companyId: crypto.randomUUID(),
        type: 'particular',
        startDate: '2027-01-06',
        endDate: '2027-01-06',
        startTime: '09:00:00',
        endTime: '11:00:00',
        netAmount: 0,
        grossAmount: 0,
        extraData: { datos: {}, opciones: {} },
        description: null,
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;
