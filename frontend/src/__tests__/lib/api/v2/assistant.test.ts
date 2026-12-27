import { describe, it, expect, vi, beforeEach } from 'vitest';
import api from '@/lib/api';
import {
    askAssistant,
    ASSISTANT_MAX_CONTENT,
    ASSISTANT_MAX_HISTORY,
    ASSISTANT_MAX_QUESTION,
} from '@/lib/api/v2/assistant';
import type { AssistantMessage } from '@/lib/api/v2/types';

vi.mock('@/lib/api', () => ({
    default: {
        post: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

describe('Assistant API v2 Client', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (mockedApi.post as any).mockResolvedValue({ data: { answer: 'respuesta', needs_human: false } });
    });

    it('expone los limites del contrato', () => {
        // Contrato del chat de ayuda: 10 turnos, 2000 caracteres de pregunta, 4000 por turno
        expect(ASSISTANT_MAX_HISTORY).toBe(10);
        expect(ASSISTANT_MAX_QUESTION).toBe(2000);
        expect(ASSISTANT_MAX_CONTENT).toBe(4000);
    });

    it('envia POST /v2/assistant/ask con question e history en modo silencioso', async () => {
        const history: AssistantMessage[] = [
            { role: 'user', content: 'Hola' },
            { role: 'assistant', content: 'Buenas' },
        ];

        await askAssistant('Como registro una jornada?', history);

        expect(mockedApi.post).toHaveBeenCalledWith(
            '/v2/assistant/ask',
            { question: 'Como registro una jornada?', history },
            { meta: { silent: true }, timeout: 50_000 },
        );
    });

    it('usa un timeout de 50 s por encima del de servidor (45 s)', async () => {
        // Issue #622: el cliente espera mas que el backend (ASSISTANT_TIMEOUT_SECONDS por defecto 45)
        await askAssistant('Pregunta', []);

        const options = (mockedApi.post as any).mock.calls[0][2];
        expect(options.timeout).toBe(50_000);
    });

    it('devuelve { answer, needsHuman } a partir de response.data.answer y needs_human', async () => {
        // #621: el cliente devuelve objeto; needs_human llega en snake_case y se expone en camelCase
        (mockedApi.post as any).mockResolvedValue({
            data: { answer: 'Pulsa Nuevo parte', needs_human: true },
        });

        const reply = await askAssistant('Pregunta', []);

        expect(reply).toEqual({ answer: 'Pulsa Nuevo parte', needsHuman: true });
    });

    it('acota el historial a los ultimos 10 turnos (12 turnos -> 10 ultimos)', async () => {
        // ASSISTANT_MAX_HISTORY: se envian solo los turnos mas recientes
        const history: AssistantMessage[] = Array.from({ length: 12 }, (_, i) => ({
            role: i % 2 === 0 ? 'user' : 'assistant',
            content: `turno-${i}`,
        }));

        await askAssistant('Nueva', history);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body.history).toHaveLength(10);
        expect(body.history[0].content).toBe('turno-2');
        expect(body.history[9].content).toBe('turno-11');
    });

    it('no altera el historial cuando tiene 10 turnos o menos', async () => {
        const history: AssistantMessage[] = Array.from({ length: 10 }, (_, i) => ({
            role: 'user',
            content: `turno-${i}`,
        }));

        await askAssistant('Nueva', history);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body.history).toHaveLength(10);
        expect(body.history[0].content).toBe('turno-0');
    });

    it('recorta el contenido de cada turno a 4000 caracteres', async () => {
        // ASSISTANT_MAX_CONTENT
        const longContent = 'a'.repeat(4500);
        const history: AssistantMessage[] = [{ role: 'assistant', content: longContent }];

        await askAssistant('Nueva', history);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body.history[0].content).toHaveLength(4000);
        expect(body.history[0].content).toBe('a'.repeat(4000));
    });

    it('recorta la pregunta a 2000 caracteres', async () => {
        // ASSISTANT_MAX_QUESTION
        const longQuestion = 'q'.repeat(2500);

        await askAssistant(longQuestion, []);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body.question).toHaveLength(2000);
        expect(body.question).toBe('q'.repeat(2000));
    });

    it('envia solo las claves question e history, sin rol ni empresa', async () => {
        // Rol y empresa los resuelve el backend a partir de la sesion, no del cliente
        const history = [
            { role: 'user', content: 'Hola', companyId: 'empresa-ajena', activeRole: 'manager' },
        ] as unknown as AssistantMessage[];

        await askAssistant('Pregunta', history);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(Object.keys(body).sort()).toEqual(['history', 'question']);
        expect(body.history[0]).toEqual({ role: 'user', content: 'Hola' });
        expect(body).not.toHaveProperty('role');
        expect(body).not.toHaveProperty('companyId');
        expect(body).not.toHaveProperty('activeRole');
    });

    // #621: el dispositivo se envia en el cuerpo para que el backend elija el prompt de movil o escritorio
    it('envia device "mobile" en el cuerpo cuando se pasa', async () => {
        await askAssistant('Pregunta', [], 'mobile');

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body).toEqual({ question: 'Pregunta', history: [], device: 'mobile' });
    });

    it('envia device "desktop" en el cuerpo cuando se pasa', async () => {
        await askAssistant('Pregunta', [], 'desktop');

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body.device).toBe('desktop');
    });

    it('no incluye la clave device cuando no se pasa', async () => {
        await askAssistant('Pregunta', []);

        const body = (mockedApi.post as any).mock.calls[0][1];
        expect(body).not.toHaveProperty('device');
    });

    // #621: needsHuman solo es true con needs_human === true; cualquier otro valor cuenta como false
    it('needsHuman es false cuando el backend responde needs_human false', async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { answer: 'ok', needs_human: false } });

        const reply = await askAssistant('Pregunta', []);

        expect(reply.needsHuman).toBe(false);
    });

    it('needsHuman es false cuando la respuesta no trae needs_human', async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { answer: 'ok' } });

        const reply = await askAssistant('Pregunta', []);

        expect(reply.needsHuman).toBe(false);
    });

    it.each([['true'], [1], [null]])('needsHuman es false si needs_human vale %j (no es booleano true)', async (valor) => {
        (mockedApi.post as any).mockResolvedValue({ data: { answer: 'ok', needs_human: valor } });

        const reply = await askAssistant('Pregunta', []);

        expect(reply.needsHuman).toBe(false);
    });
});
