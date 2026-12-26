# Documentación legal

> **Todos los textos de esta carpeta y las páginas legales públicas son una base y deben ser revisados y validados por un abogado o DPO antes de utilizarse con clientes.**

## Documentos

- [Plantilla de contrato de encargado del tratamiento (art. 28 RGPD)](contrato-encargado-tratamiento.md)
- [Auditoría del acceso del administrador de plataforma y encaje legal (RGPD, LSSI)](acceso-administrador-plataforma.md)

Páginas públicas de la aplicación (sin sesión), en `frontend/src/app/(legal)/`:

- `/aviso-legal`: aviso legal (art. 10 LSSI).
- `/privacidad`: política de privacidad (art. 13 RGPD).
- `/cookies`: política de cookies.
- `/terminos`: términos de uso del servicio.

## Ubicación y criterio normativo de los enlaces legales

El artículo 10.1 de la Ley 34/2002 (LSSI) exige que la información general del prestador sea accesible por medios electrónicos de forma «permanente, fácil, directa y gratuita»; los artículos 12 y 13 del RGPD y la Guía sobre el uso de las cookies de la AEPD (art. 22.2 LSSI) exigen además transparencia y facilidad de acceso tanto en los puntos de recogida de datos como para su consulta posterior:

- **Vistas públicas y de acceso**: el componente `LegalFooter` (`frontend/src/components/legal-footer.tsx`), con enlaces directos a `/aviso-legal`, `/privacidad`, `/cookies` y `/terminos`, se muestra completo en la landing (`/`), inicio de sesión (`/login`), recuperación y restablecimiento de contraseña (`/forgot-password`, `/reset-password`) y en el layout común de las páginas legales (`(legal)/layout.tsx`).
- **Aplicación autenticada**: el layout operativo (`(app)/layout.tsx`) prescinde de `LegalFooter` en su pie inferior (donde solo permanece `AppVersion`) para no ocupar espacio vertical en cada pantalla de trabajo. El acceso permanente, fácil y directo exigido por el art. 10.1 LSSI se garantiza mediante el enlace «Información legal» (`/aviso-legal`, desde cuyo pie se enlaza también al resto de textos legales) fijo en la zona inferior de la barra lateral (`Sidebar`), complementado con `LegalFooter` completo al final de la página de perfil y ajustes del usuario (`/profile`).

## Configuración de los datos del titular y contacto

Los datos del titular de las páginas web están en un único fichero, `frontend/src/lib/legal-config.ts`, tomados del aviso legal y la política de privacidad de https://vesotel.com. Solo se muestra el mínimo del art. 10 LSSI en `/aviso-legal`, con un enlace a vesotel.com para ampliar información; las demás páginas nombran al titular y remiten al aviso legal. Los proveedores (alojamiento y correo) se indican por categoría, sin nombre.

El correo de contacto procede de la variable de entorno `NEXT_PUBLIC_CONTACT_EMAIL`; si no está definida, se usa `hola@vesotel.com`.

Los campos `PENDIENTE_DE_RELLENAR` de la plantilla de contrato se completan con cada escuela al firmarlo:

```sh
grep -rn PENDIENTE_DE_RELLENAR docs/legal
```

## Puntos a validar por el asesor

1. **Analítica y grabación de sesiones con PostHog.** PostHog está integrado en el frontend (`frontend/src/components/providers.tsx`, `AuthContext.tsx`) y se activa solo si `NEXT_PUBLIC_POSTHOG_KEY` tiene valor. Usa persistencia en memoria, sin instalar cookies ni utilizar `localStorage`; identifica al usuario por su `id` interno, rol, `company_id` y `company_name` (nombre de la empresa; si empieza por `Empresa de `, como el nombre por defecto `Empresa de <Nombre> <Apellido>`, o el usuario es el worker unico de una empresa autonoma, el valor generico `usuario`), y graba sesiones con los campos y los datos marcados como sensibles enmascarados, salvo en las rutas excluidas en `frontend/src/lib/posthog.ts` y en las sesiones suplantadas. No captura eventos de los elementos pulsados (autocapture desactivado). Hay que validar si el tratamiento requiere consentimiento previo bajo ePrivacy/LSSI y si el interés legítimo basta para grabar sesiones de trabajadores B2B.
2. **Almacenamiento local técnico y cookies.** La aplicación utiliza `localStorage` para `lastCompanyId`, `dataTable-visibility-*`, `admin_companies_view_mode`, `dashboardPeriod:*`, `push_subscription_id`, `tutorial-seen:*`, `install-guide-seen:*` y `push-invitation-seen:*` (`calendar_hours_preference` ya no existe en código y `device_token` es solo una lectura residual). Además, el código emite cuatro cookies técnicas no listadas aún en `/cookies`: `admin_access_token`, `admin_refresh_token`, `google_oauth_state` y `google_oauth_next`. El asesor debe validar finalidad, necesidad y exención de consentimiento de cada elemento.
3. **Aceptación de términos durante el alta.** El formulario `/register` exige en cliente una casilla de aceptación para el alta por correo, pero no la envía al backend ni la persiste en base de datos, y el botón «Continuar con Google» ni las invitaciones pasan por ella. Falta persistir versión y fecha de aceptación en todos los flujos de alta.
4. **Acceso del administrador de plataforma y suplantación.** Validar el alcance propuesto en [acceso-administrador-plataforma.md](acceso-administrador-plataforma.md): eliminación del bypass operativo (`R-ACC-101`, `R-ACC-102`), suplantación de solo lectura de 10 minutos con motivo obligatorio (`R-ACC-103`) y transparencia hacia las escuelas y usuarios suplantados.
5. **Modalidad B2C (alta pública gratuita) frente a B2B (escuelas).** Validar el encaje de Vesotel S.L. como responsable del tratamiento en cuentas individuales gratuitas y el tratamiento de datos de terceros introducidos en texto libre.
6. **Proveedores, transferencias internacionales y gobierno.** Validar contrato/DPA y transferencia internacional con Anthropic (`ClaudeCliAssistant` en el asistente IA), Google OAuth, SMTP y Web Push, así como los plazos de retención, el Registro de Actividades de Tratamiento (RAT), la necesidad de DPO y la posible EIPD.
