import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { AxiosError, AxiosHeaders, CanceledError, InternalAxiosRequestConfig } from "axios";
import api, {
  setErrorNotifier,
  setAuthToken,
  formatErrorDetail,
  isSuspendedCompanyError,
  describeLoadError,
  SUSPENDED_COMPANY_DETAIL,
  SUSPENDED_COMPANY_MESSAGE,
  wasErrorNotified,
} from "@/lib/api";

const NETWORK_TITLE = "Error de conexion";
const NETWORK_DESCRIPTION = "No se ha podido conectar con el servidor. Comprueba tu conexion.";
const SUPPORT_DETAIL_KEYS = ["endpoint", "method", "status", "message", "request_id"];

function failWith(status: number, data: unknown, headers: Record<string, string> = {}) {
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    throw new AxiosError(
      `status ${status}`,
      "ERR_BAD_RESPONSE",
      config,
      null,
      {
        status,
        statusText: String(status),
        data,
        headers,
        config: { ...config, headers: new AxiosHeaders() },
      },
    );
  };
}

function failNetwork() {
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    throw new AxiosError("Network Error", "ERR_NETWORK", config);
  };
}

describe("api response interceptor", () => {
  const notifier = vi.fn();

  beforeEach(() => {
    notifier.mockReset();
    setErrorNotifier(notifier);
  });

  afterEach(() => {
    setErrorNotifier(null);
  });

  // R-ACC-47 (issue #94): el 403 (y los 4xx de negocio) notifica sin supportDetail: no se ofrece boton de soporte.
  it.each([
    [403, "Sin permiso"],
    [404, "No encontrado"],
    [409, "Conflicto"],
    [422, "Datos no validos"],
  ])("status %i notifica con titulo %s, el detail del backend y sin supportDetail", async (status, title) => {
    failWith(status, { detail: "Mensaje del backend" });

    await expect(api.get("/x")).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    expect(notifier).toHaveBeenCalledWith({
      variant: "destructive",
      title,
      description: "Mensaje del backend",
    });
    expect(notifier.mock.calls[0][0].supportDetail).toBeUndefined();
  });

  // R-ACC-15: el 401 no notifica ni ofrece el boton (AuthContext cierra la sesion); el 400 tampoco.
  it.each([400, 401])("status %i no notifica", async (status) => {
    failWith(status, { detail: "Peticion no valida" });

    await expect(api.get("/x")).rejects.toBeTruthy();

    expect(notifier).not.toHaveBeenCalled();
  });

  it("une de forma legible el detail lista de FastAPI 422", async () => {
    failWith(422, {
      detail: [
        { msg: "Field required", loc: ["body", "name"] },
        { msg: "Input should be a valid number", loc: ["body", "rate"] },
      ],
    });

    await expect(api.post("/x", {})).rejects.toBeTruthy();

    const arg = notifier.mock.calls[0][0];
    expect(arg.title).toBe("Datos no validos");
    expect(arg.description).toBe(
      "name: Field required; rate: Input should be a valid number",
    );
  });

  it("usa un texto generico si no hay detail", async () => {
    failWith(500, {});

    await expect(api.get("/x")).rejects.toBeTruthy();

    const arg = notifier.mock.calls[0][0];
    expect(typeof arg.description).toBe("string");
    expect(arg.description.length).toBeGreaterThan(0);
  });

  it("no notifica con meta.silent", async () => {
    failWith(403, { detail: "No tienes acceso a esta empresa" });

    await expect(api.get("/x", { meta: { silent: true } })).rejects.toBeTruthy();

    expect(notifier).not.toHaveBeenCalled();
  });

  it("no notifica en 401 (lo gestiona AuthContext)", async () => {
    failWith(401, { detail: "Not authenticated" });

    await expect(api.get("/x")).rejects.toBeTruthy();

    expect(notifier).not.toHaveBeenCalled();
  });

  it("propaga el error original para que el llamador lo gestione", async () => {
    failWith(409, { detail: "Conflicto" });

    await expect(api.get("/x")).rejects.toMatchObject({
      response: { status: 409 },
    });
  });

  it("sin notificador registrado no falla", async () => {
    setErrorNotifier(null);
    failWith(500, { detail: "boom" });

    await expect(api.get("/x")).rejects.toBeTruthy();
  });

  // #94:5xx lleva supportDetail con las 5 claves; no se incluye nada mas.
  describe("errores 5xx con supportDetail", () => {
    it.each([500, 502, 503])("status %i notifica con titulo de servidor y supportDetail", async (status) => {
      failWith(status, { detail: "Mensaje del backend" }, { "x-request-id": "req-abc" });

      await expect(api.get("/x")).rejects.toBeTruthy();

      expect(notifier).toHaveBeenCalledTimes(1);
      expect(notifier).toHaveBeenCalledWith({
        variant: "destructive",
        title: "Error del servidor",
        description: "Mensaje del backend",
        supportDetail: {
          endpoint: "/x",
          method: "GET",
          status,
          message: "Mensaje del backend",
          request_id: "req-abc",
        },
      });
    });

    it("supportDetail solo contiene las 5 claves permitidas", async () => {
      failWith(500, { detail: "boom" }, { "x-request-id": "req-1" });

      await expect(api.get("/x")).rejects.toBeTruthy();

      const detail = notifier.mock.calls[0][0].supportDetail;
      expect(Object.keys(detail).every((key) => SUPPORT_DETAIL_KEYS.includes(key))).toBe(true);
      expect(Object.keys(detail).sort()).toEqual([...SUPPORT_DETAIL_KEYS].sort());
    });

    it("request_id queda vacio si la respuesta no trae x-request-id", async () => {
      failWith(500, { detail: "boom" });

      await expect(api.get("/x")).rejects.toBeTruthy();

      const detail = notifier.mock.calls[0][0].supportDetail;
      expect(detail.request_id).toBeUndefined();
      expect(detail.status).toBe(500);
    });

    it("endpoint no incluye la query string y method va en mayusculas", async () => {
      failWith(500, { detail: "boom" });

      await expect(api.post("/v2/companies?limit=10&page=2", {})).rejects.toBeTruthy();

      const detail = notifier.mock.calls[0][0].supportDetail;
      expect(detail.endpoint).toBe("/v2/companies");
      expect(detail.method).toBe("POST");
    });

    it("no incluye el cuerpo de la peticion, las cabeceras ni el token", async () => {
      const token = crypto.randomUUID();
      const secretBody = crypto.randomUUID();
      setAuthToken(token);
      failWith(500, { detail: "boom" }, { "x-request-id": "req-2" });

      try {
        await expect(api.post("/x", { clave: secretBody })).rejects.toBeTruthy();
      } finally {
        setAuthToken(null);
      }

      const serialized = JSON.stringify(notifier.mock.calls[0][0].supportDetail);
      expect(serialized).not.toContain(token);
      expect(serialized).not.toContain(secretBody);
      expect(serialized).not.toContain("Authorization");
    });
  });

  // #94:fallo de red (sin respuesta) notifica con supportDetail sin status.
  describe("fallo de red con supportDetail", () => {
    it("notifica Error de conexion con supportDetail sin status", async () => {
      failNetwork();

      await expect(api.get("/x")).rejects.toBeTruthy();

      expect(notifier).toHaveBeenCalledTimes(1);
      const arg = notifier.mock.calls[0][0];
      expect(arg.variant).toBe("destructive");
      expect(arg.title).toBe(NETWORK_TITLE);
      expect(arg.description).toBe(NETWORK_DESCRIPTION);
      expect(arg.supportDetail.endpoint).toBe("/x");
      expect(arg.supportDetail.method).toBe("GET");
      expect(typeof arg.supportDetail.message).toBe("string");
      expect(arg.supportDetail.message.length).toBeGreaterThan(0);
      expect(arg.supportDetail).not.toHaveProperty("status");
    });

    // #764: sin conexion del navegador el fallo de red se anuncia como "Sin conexion" y sin
    // datos de soporte (no hay nada que enviar a soporte si el dispositivo esta offline).
    it("con navigator.onLine=false notifica Sin conexion sin supportDetail", async () => {
      const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
      try {
        failNetwork();

        await expect(api.get("/x")).rejects.toBeTruthy();

        expect(notifier).toHaveBeenCalledTimes(1);
        const arg = notifier.mock.calls[0][0];
        expect(arg.title).toBe("Sin conexión");
        expect(arg.description).toBe("Comprueba tu conexión a internet e inténtalo de nuevo.");
        expect(arg.supportDetail).toBeUndefined();
      } finally {
        onLine.mockRestore();
      }
    });

    it("supportDetail de red solo contiene claves permitidas", async () => {
      failNetwork();

      await expect(api.get("/x")).rejects.toBeTruthy();

      const keys = Object.keys(notifier.mock.calls[0][0].supportDetail);
      expect(keys.every((key) => SUPPORT_DETAIL_KEYS.includes(key))).toBe(true);
    });

    it("no notifica con meta.silent aunque no haya respuesta", async () => {
      failNetwork();

      await expect(api.get("/x", { meta: { silent: true } })).rejects.toBeTruthy();

      expect(notifier).not.toHaveBeenCalled();
    });
  });

  // #94:una peticion cancelada nunca notifica.
  it("una peticion cancelada no notifica", async () => {
    api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      throw new CanceledError("canceled", "ERR_CANCELED", config);
    };

    await expect(api.get("/x")).rejects.toBeTruthy();

    expect(notifier).not.toHaveBeenCalled();
  });

  // #94:el propio endpoint de soporte no ofrece supportDetail (evita bucles).
  it("un 500 en /v2/support/reports no lleva supportDetail", async () => {
    failWith(500, { detail: "boom" }, { "x-request-id": "req-3" });

    await expect(api.post("/v2/support/reports", {})).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    expect(notifier.mock.calls[0][0].supportDetail).toBeUndefined();
  });

  it("un fallo de red en /v2/support/reports no lleva supportDetail", async () => {
    failNetwork();

    await expect(api.post("/v2/support/reports", {})).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    expect(notifier.mock.calls[0][0].supportDetail).toBeUndefined();
  });

  // #744: el aviso local de la pantalla no debe sustituir al del interceptor.
  describe("marca de error ya notificado", () => {
    const rejectionOf = (request: Promise<unknown>) => request.then(() => null, (error: unknown) => error);

    it("marca el error que notifica, con respuesta y de red", async () => {
      failWith(500, { detail: "boom" });
      expect(wasErrorNotified(await rejectionOf(api.get("/x")))).toBe(true);

      failNetwork();
      expect(wasErrorNotified(await rejectionOf(api.get("/x")))).toBe(true);
    });

    it("no marca con meta.silent", async () => {
      failWith(500, { detail: "boom" });

      expect(wasErrorNotified(await rejectionOf(api.get("/x", { meta: { silent: true } })))).toBe(false);
    });

    it("no marca el 409 plan_limit_confirmation_required", async () => {
      failWith(409, {
        detail: "Superas los 10 monitores de tu plan",
        plan_limit: { code: "plan_limit_confirmation_required", plan: "pista_verde", role: "worker" },
      });

      expect(wasErrorNotified(await rejectionOf(api.post("/x", {})))).toBe(false);
    });

    it("no marca un status sin aviso, sin notificador ni valores que no son errores", async () => {
      failWith(400, { detail: "x" });
      expect(wasErrorNotified(await rejectionOf(api.get("/x")))).toBe(false);

      setErrorNotifier(null);
      failWith(500, { detail: "boom" });
      expect(wasErrorNotified(await rejectionOf(api.get("/x")))).toBe(false);

      expect(wasErrorNotified(undefined)).toBe(false);
      expect(wasErrorNotified("boom")).toBe(false);
    });
  });

  // #288: el 409 de confirmacion de plan lo gestiona el dialogo (PlanLimitWarning), no el toast.
  it("409 plan_limit_confirmation_required no notifica (lo gestiona PlanLimitWarning)", async () => {
    failWith(409, {
      detail: "Superas los 10 monitores de tu plan",
      plan_limit: { code: "plan_limit_confirmation_required", plan: "pista_verde", role: "worker" },
    });

    await expect(api.post("/v2/companies/c-1/members", {})).rejects.toBeTruthy();

    expect(notifier).not.toHaveBeenCalled();
  });

  // #288: el limite duro sigue notificando por toast con titulo "Conflicto" y el detail del backend.
  it("409 plan_hard_limit notifica con titulo Conflicto y el detail del backend", async () => {
    failWith(409, {
      detail: "Has alcanzado el maximo de monitores de este plan",
      plan_limit: { code: "plan_hard_limit", plan: "pista_roja", limit: 50, contact_plan: "pista_negra" },
    });

    await expect(api.post("/v2/companies/c-1/members", {})).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    expect(notifier).toHaveBeenCalledWith({
      variant: "destructive",
      title: "Conflicto",
      description: "Has alcanzado el maximo de monitores de este plan",
    });
  });

  // #288: un 409 sin plan_limit (p. ej. planes personalizados) sigue notificando como conflicto.
  it("409 sin plan_limit notifica con titulo Conflicto", async () => {
    failWith(409, { detail: "Ya existe un miembro con ese email" });

    await expect(api.post("/v2/companies/c-1/members", {})).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    expect(notifier.mock.calls[0][0].title).toBe("Conflicto");
    expect(notifier.mock.calls[0][0].description).toBe("Ya existe un miembro con ese email");
  });
});

describe("empresa suspendida", () => {
  const suspended = { response: { status: 403, data: { detail: SUSPENDED_COMPANY_DETAIL } } };

  it("isSuspendedCompanyError reconoce solo el 403 con el detail exacto", () => {
    expect(isSuspendedCompanyError(suspended)).toBe(true);
    expect(isSuspendedCompanyError({ response: { status: 403, data: { detail: "otro" } } })).toBe(false);
    expect(isSuspendedCompanyError({ response: { status: 404, data: { detail: SUSPENDED_COMPANY_DETAIL } } })).toBe(false);
    expect(isSuspendedCompanyError(new Error("x"))).toBe(false);
  });

  it("describeLoadError da el mensaje de suspension, el detail o el texto por defecto", () => {
    expect(describeLoadError(suspended, "fallback")).toBe(SUSPENDED_COMPANY_MESSAGE);
    expect(describeLoadError({ response: { status: 403, data: { detail: "Sin acceso" } } }, "fallback")).toBe("Sin acceso");
    expect(describeLoadError(new Error("x"), "fallback")).toBe("fallback");
  });
});

describe("formatErrorDetail", () => {
  it("devuelve la cadena tal cual", () => {
    expect(formatErrorDetail("hola")).toBe("hola");
  });

  it("devuelve cadena vacia para valores no soportados", () => {
    expect(formatErrorDetail(undefined)).toBe("");
    expect(formatErrorDetail(42)).toBe("");
  });

  it("omite 'body' y 'query' del loc y tolera entradas sin msg", () => {
    expect(
      formatErrorDetail([{ msg: "x", loc: ["query", "page"] }, { loc: ["body"] }]),
    ).toBe("page: x");
  });
});

// #582: los 422 de Pydantic se traducen a espanol; los mensajes propios del backend se conservan.
describe("formatErrorDetail traduce errores 422 de validacion", () => {
  it("quita el prefijo 'Value error, ' y conserva el mensaje propio en espanol", () => {
    expect(
      formatErrorDetail([
        {
          type: "value_error",
          loc: ["body", "email"],
          msg: "Value error, No se admite este correo. Usa otra direccion de correo.",
        },
      ]),
    ).toBe("email: No se admite este correo. Usa otra direccion de correo.");
  });

  it("quita el prefijo 'Assertion failed, ' y conserva el mensaje propio en espanol", () => {
    expect(
      formatErrorDetail([
        {
          type: "assertion_error",
          loc: ["body", "name"],
          msg: "Assertion failed, El nombre no cumple la politica",
        },
      ]),
    ).toBe("name: El nombre no cumple la politica");
  });

  // Payload real de Pydantic para un correo mal formado.
  it("traduce 'value is not a valid email address' a Correo electronico no valido", () => {
    expect(
      formatErrorDetail([
        {
          type: "value_error",
          loc: ["body", "email"],
          msg: "value is not a valid email address: An email address must have an @-sign.",
          ctx: { reason: "An email address must have an @-sign." },
        },
      ]),
    ).toBe("email: Correo electrónico no válido");
  });

  it("traduce type 'missing' a Campo obligatorio", () => {
    expect(
      formatErrorDetail([{ type: "missing", loc: ["body", "name"], msg: "Field required" }]),
    ).toBe("name: Campo obligatorio");
  });

  it("traduce string_too_short con min_length de ctx", () => {
    expect(
      formatErrorDetail([
        {
          type: "string_too_short",
          loc: ["body", "name"],
          msg: "String should have at least 8 characters",
          ctx: { min_length: 8 },
        },
      ]),
    ).toBe("name: Debe tener al menos 8 caracteres");
  });

  it("traduce string_too_long con max_length de ctx", () => {
    expect(
      formatErrorDetail([
        {
          type: "string_too_long",
          loc: ["body", "name"],
          msg: "String should have at most 100 characters",
          ctx: { max_length: 100 },
        },
      ]),
    ).toBe("name: Debe tener como máximo 100 caracteres");
  });

  it("type desconocido cae en Valor no valido sin exponer el msg en ingles", () => {
    const result = formatErrorDetail([
      { type: "something_new", loc: ["body", "rate"], msg: "Input should be weird" },
    ]);
    expect(result).toBe("rate: Valor no válido");
    expect(result).not.toContain("Input should be");
  });

  it("un item sin type conserva el msg (comportamiento actual)", () => {
    expect(
      formatErrorDetail([{ msg: "Input should be a valid number", loc: ["body", "rate"] }]),
    ).toBe("rate: Input should be a valid number");
  });

  it("combina varios items traducidos con '; '", () => {
    expect(
      formatErrorDetail([
        { type: "missing", loc: ["body", "name"], msg: "Field required" },
        {
          type: "value_error",
          loc: ["body", "email"],
          msg: "value is not a valid email address: An email address must have an @-sign.",
          ctx: { reason: "An email address must have an @-sign." },
        },
      ]),
    ).toBe("name: Campo obligatorio; email: Correo electrónico no válido");
  });
});

// #582: el interceptor muestra el 422 traducido en el toast.
describe("api response interceptor traduce el 422 de registro", () => {
  const notifier = vi.fn();

  beforeEach(() => {
    notifier.mockReset();
    setErrorNotifier(notifier);
  });

  afterEach(() => {
    setErrorNotifier(null);
  });

  it("muestra 'Correo electrónico no válido' y no el texto en ingles de Pydantic", async () => {
    failWith(422, {
      detail: [
        {
          type: "value_error",
          loc: ["body", "email"],
          msg: "value is not a valid email address: An email address must have an @-sign.",
          ctx: { reason: "An email address must have an @-sign." },
        },
      ],
    });

    await expect(api.post("/v2/auth/register", {})).rejects.toBeTruthy();

    expect(notifier).toHaveBeenCalledTimes(1);
    const arg = notifier.mock.calls[0][0];
    expect(arg.title).toBe("Datos no validos");
    expect(arg.description).toBe("email: Correo electrónico no válido");
    expect(arg.description).not.toContain("value is not");
  });
});
