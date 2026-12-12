# Resumen de producto: Clases Vesotel (saas-ski-portal)

## Que es

Clases Vesotel (`saas-ski-portal`) es una plataforma SaaS multiempresa para la gestion operativa y economica de escuelas de esqui y profesionales del sector. Centraliza en una sola aplicacion web y movil instalable la planificacion de turnos y clases, el cuadrante diario por monitor, el calculo automatico de liquidaciones con tarifas, pluses y retenciones, las notificaciones al equipo y el control economico de cada escuela.

La aplicacion esta publicada en `https://clases.vesotel.com`, con acceso gratuito inmediato mediante registro autonomo con correo electronico o con Google.

## Para quien esta pensado

- **Escuelas de esqui con equipo gestionado**: centros de cualquier tamano (desde equipos de hasta 10 monitores hasta escuelas de mas de 50) que necesitan asignar turnos al equipo, controlar solapes y horarios, compartir cuadrantes diarios sin exponer importes y liquidar jornadas con exactitud.
- **Monitores y profesionales autonomos**: instructores que registran sus propias clases y jornadas, configuran sus tarifas e impuestos propios y llevan el seguimiento mensual de sus ingresos y calendario desde el movil o el escritorio.
- **Operadores multi-escuela**: usuarios que colaboran con varias escuelas simultaneamente y cambian de empresa activa sin cerrar sesion, manteniendo sus datos y tarifas completamente aislados entre una escuela y otra.

## Capacidades principales

- **Multiempresa con modos gestionado y autonomo**: cada escuela opera como un entorno aislado. En modo gestionado la direccion planifica turnos y fija tarifas mientras el monitor consulta su actividad; en modo autonomo cada profesional gestiona sus propios turnos, tarifas e impuestos. Un mismo usuario puede pertenecer a varias escuelas con roles distintos y cambiar de contexto al instante.
- **Turnos flexibles y liquidacion exacta en servidor**: los tipos de turno se definen por escuela en tres unidades (por horas, por dias o importe fijo) con pluses configurables (fijos o por unidad). El sistema admite altas individuales y en lote, detecta solapes sin bloquear la operativa, ajusta automaticamente los cruces de medianoche y calcula importes brutos y netos en el servidor con aritmetica decimal exacta. Cada turno conserva una instantanea de las tarifas e impuestos aplicados en el momento del calculo, de modo que futuras revisiones salariales no alteran el historico.
- **Calendario, parte diario y exportacion**: vista de dia por monitor (`DayTimeline`) que actua como parte diario del equipo, vistas de semana, mes y lista, cuadrante compartido de solo lectura sin importes para el equipo, feed de calendario iCal privado por membresia para sincronizar con aplicaciones externas, y generacion de informes en PDF y CSV.
- **Notificaciones Web Push y experiencia movil**: avisos en tiempo real ante asignaciones, cambios o cancelaciones de turno, recordatorios 60 minutos antes del inicio, difusiones del responsable al equipo, respaldo opcional por correo electronico y preferencias individuales con horas de silencio. La interfaz movil adapta la navegacion a barra inferior y tarjetas tactiles, con instalacion guiada como PWA en iPhone y escritorio.
- **Seguridad, soporte y ayuda integrada**: inicio de sesion con JWT RS256 en cookies HttpOnly, verificacion en dos pasos (2FA TOTP), acceso vinculado con Google, invitaciones por correo de un solo uso, registro de auditoria transaccional, reportes de soporte con trazabilidad de peticiones y asistente de ayuda contextual basado en la documentacion real del producto.

## Diferenciales

- **Adaptado a la estacionalidad real de la nieve**: las escuelas activan unicamente los meses en los que trabajan, sin permanencia ni minimo anual. En los meses inactivos, un mantenimiento mensual reducido conserva toda la escuela, sus usuarios, tarifas e historico. Si se paga en todos los meses inactivos, la temporada inmediatamente siguiente conserva los precios contratados.
- **Recuento justo por pico simultaneo**: los limites del plan se miden por el maximo de monitores y responsables activos a la vez durante el mes natural. Dar de baja a un monitor y dar de alta a un sustituto no suma consumo adicional, y la aplicacion avisa antes de superar lo incluido mostrando el coste exacto o si resulta mas economico cambiar al plan superior.
- **Integridad historica y aislamiento estricto**: el calculo economico reside exclusivamente en el servidor y cada turno guarda su instantanea de calculo. Ninguna escuela puede acceder a los datos de otra ni enumerar su existencia.

## Modelo comercial

Tarifas publicas de la temporada 2026-2027 (importes sin IVA, por mes natural activo; fuente: [../planes-y-precios.md](../planes-y-precios.md)):

| Concepto | Pista Verde | Pista Azul | Pista Roja |
|---|---|---|---|
| Cuota por mes activo | 129 EUR | 249 EUR | 399 EUR |
| Monitores incluidos | 10 | 25 | 50 |
| Monitor adicional | 9 EUR/mes | 7 EUR/mes | - |
| Responsables incluidos | 1 | 2 | Ilimitados |
| Responsable adicional | 50 EUR/mes | 50 EUR/mes | - |
| Cuadrante compartido | 5 EUR/mes | Incluido | Incluido |
| Informes | 15 EUR/mes | Incluido | Incluido |
| Mantenimiento por mes inactivo | 15 EUR | 20 EUR | 30 EUR |

Para escuelas de mas de 50 monitores existe el plan **Pista Negra** (bajo consulta). La puesta en marcha opcional tiene un pago unico de 150 EUR (jornada de formacion y configuracion inicial, igual en todos los planes).

**Alcance actual del modelo comercial en la plataforma**: el alta gratuita autonoma (empresa autonoma propia) esta operativa en `https://clases.vesotel.com`. En el portal estan implementados el catalogo de modulos, las suscripciones por empresa, la configuracion de planes y meses activos por parte del administrador de plataforma, el calculo del pico mensual simultaneo, los avisos de superacion con confirmacion auditada, el panel de consumo para el responsable y el informe mensual de uso. La facturacion mensual y los cobros se gestionan actualmente desde el ERP de Vesotel de forma asistida por administracion; el detalle completo de limites vigentes esta en [dossier-producto.md](dossier-producto.md).

## Documentacion relacionada

- [Dossier tecnico y funcional completo](dossier-producto.md)
- [Planes y precios publicos](../planes-y-precios.md)
- [Guia para probar el software en local](../operaciones/probar-en-local.md)
