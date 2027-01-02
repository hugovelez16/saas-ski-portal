# Identidad visual de la aplicacion

Guia unica de interfaz para escritorio y movil. Se extrajo del escritorio ya hecho y de los componentes `ui/` en la rama `develop` (issue #316). Toda pantalla nueva y la alineacion del movil se rigen por este fichero.

Convenciones del documento:

- Cada valor cita su fichero y linea de origen (ruta desde `frontend/src/`). Las lineas pueden desplazarse con el tiempo; el valor manda sobre el numero.
- Los hex son los de la paleta por defecto de Tailwind (v4, `tailwindcss ^4` en `frontend/package.json`). No se pudieron comprobar contra `node_modules` (no instalado en el worktree donde se redacto): estan marcados como "paleta Tailwind", no como "verificado en codigo". La clase Tailwind y su uso si se comprobaron.
- Decision del usuario: el color principal del movil es `slate-900`, igual que el escritorio. `indigo` no es color de marca.

## 1. Color

### 1.1 Tokens de marca y estructura

| Rol | Clase Tailwind | Hex (paleta Tailwind) | Origen |
|---|---|---|---|
| Primario (botones, cabeceras, barra lateral, cabecera de tabla) | `bg-slate-900` | `#0f172a` | `components/ui/button.tsx:12`, `components/ui/sidebar.tsx:146,169,263`, `components/dashboard/overview-v2.tsx:510` |
| Texto sobre primario | `text-slate-50` / `text-white` | `#f8fafc` / `#ffffff` | `components/ui/button.tsx:12`, `components/ui/sidebar.tsx:263` |
| Primario al pasar el raton | `hover:bg-slate-800` | `#1e293b` | `components/ui/button.tsx:12` |
| Fondo de pagina | `bg-slate-50` | `#f8fafc` | `app/(app)/layout.tsx:355,386` |
| Superficie (tarjeta, panel, hoja) | `bg-white` (`bg-card`) | `#ffffff` | `components/ui/card.tsx:11`, `app/(app)/layout.tsx:300` |
| Borde de tarjeta y de campo | `border` (`--border`) | oklch(0.922 0 0), ver 1.3 | `app/globals.css:63`, `components/ui/card.tsx:11` |
| Borde de panel suelto | `border-slate-200` | `#e2e8f0` | `app/(app)/layout.tsx:300`, `components/mobile/bottom-nav.tsx:55` |
| Borde dentro de barra lateral | `border-slate-800` | `#1e293b` | `components/ui/sidebar.tsx:171,265,335` |
| Texto principal | `text-slate-900` | `#0f172a` | `components/dashboard/overview-v2.tsx:361`, `components/work-log/work-log-card.tsx:82` |
| Texto secundario | `text-muted-foreground` | oklch(0.556 0 0), ver 1.3 | `components/ui/card.tsx:52`, `app/globals.css:59` |
| Texto secundario sobre fondo oscuro | `text-slate-400` | `#94a3b8` | `components/ui/sidebar.tsx:122,174,269` |
| Foco | `ring-ring` (`--ring`) | oklch(0.708 0 0) | `components/ui/button.tsx:8`, `app/globals.css:65` |

### 1.2 Acento de enlace y semanticos

| Rol | Clase Tailwind | Hex (paleta Tailwind) | Origen |
|---|---|---|---|
| Enlace en pagina clara | `text-indigo-600` (un solo uso: correo de contacto) | `#4f46e5` | `app/(app)/layout.tsx:313` |
| Enlace en barra lateral (selector de empresa) | `text-indigo-400` | `#818cf8` | `components/ui/sidebar.tsx:220,340` |
| Exito | `bg-emerald-100 text-emerald-800` (chip); `text-emerald-600` (cifra o icono) | `#d1fae5` / `#065f46`; `#059669` | `components/work-log/work-log-card.tsx:21,27`, `components/dashboard/overview-v2.tsx:364,368` |
| Aviso | `bg-amber-100 text-amber-800` (chip); `text-amber-600` (icono) | `#fef3c7` / `#92400e`; `#d97706` | `components/work-log/work-log-card.tsx:22`, `app/(app)/layout.tsx:302` |
| Error o bajada | `text-destructive` / `bg-destructive`; en cifras `text-rose-600` | oklch(0.577 0.245 27.325); `#e11d48` | `components/ui/alert.tsx:13`, `components/ui/button.tsx:14`, `components/dashboard/overview-v2.tsx:366,368` |
| Error en barra lateral oscura | `text-red-400` | `#f87171` | `components/ui/sidebar.tsx:250` |

El acento de enlace solo es `indigo` en estos tres puntos heredados (todos fuera del movil y de la marca). Se documenta tal cual y queda como decision abierta (seccion 7): no es un color de marca y no debe extenderse a mas elementos.

### 1.3 Variables CSS (`app/globals.css`)

Tema claro (`:root`, L46-78): `--radius: 0.625rem`, `--background: oklch(1 0 0)`, `--foreground: oklch(0.145 0 0)`, `--primary: oklch(0.205 0 0)`, `--primary-foreground: oklch(0.985 0 0)`, `--muted-foreground: oklch(0.556 0 0)`, `--border: oklch(0.922 0 0)`, `--input: oklch(0.922 0 0)`, `--destructive: oklch(0.577 0.245 27.325)`.

Dos hechos que conviene conocer:

- `--primary` es un gris neutro (`oklch(0.205 0 0)`, aprox. `neutral-900`), no `slate-900` (azulado). El boton por defecto no usa `bg-primary` sino `bg-slate-900` fijo (`components/ui/button.tsx:12`), asi que en pantalla el primario efectivo es `slate-900`. Los elementos que usan `bg-primary` (por ejemplo el enlace activo de la barra lateral, `components/ui/sidebar.tsx:121`) salen en el gris neutro. Es una inconsistencia vigente (seccion 7).
- Existe tema oscuro (`.dark`, L81-112), pero ningun fichero de `src` ni `package.json` referencia `next-themes`, `ThemeProvider` ni cambia la clase `dark`: no hay selector de tema y no se aplica. No disenar pantallas nuevas para oscuro.

### 1.4 Color de grafico

| Uso | Valor | Origen |
|---|---|---|
| Serie principal (area de ingresos): trazo y degradado | `#1e293b` (`slate-800`), opacidad del degradado 0.3 a 0 | `components/dashboard/overview-v2.tsx:468-469,488` |
| Texto de tooltip y etiquetas de eje | `#1e293b` y `#64748b` (`slate-500`) | `components/dashboard/overview-v2.tsx:475,483` |
| Series categoricas (actividad por tipo) | `COLOR_PALETTE`: `#3b82f6`, `#10b981`, `#8b5cf6`, `#f59e0b`, `#06b6d4`, `#ec4899`, `#6366f1`, `#14b8a6` | `components/dashboard/overview-v2.tsx:18-27` |
| Variables `--chart-1..5` de shadcn | definidas en `app/globals.css:66-70` y `100-104`, no se referencian en ningun otro fichero de `src` |

## 2. Tipografia

- Fuente efectiva: la del sistema. `app/globals.css:9-10` apunta `--font-sans` y `--font-mono` a `--font-geist-sans` y `--font-geist-mono`, pero esas variables no se definen en ningun sitio de `src` (`app/layout.tsx` no importa `next/font`). Resultado: la fuente real es el valor por defecto del navegador y del sistema operativo. Decision abierta (seccion 7).
- Escala de tamanos usada de verdad (conteo de clases en `components/` y `app/`): `text-sm` (332 usos, texto de cuerpo y de controles), `text-xs` (289, secundario y etiquetas), `text-2xl` (45, titulos de pagina y `CardTitle`), `text-lg` (39), `text-3xl` (27, cifra de tarjeta de metrica), `text-base` (25), `text-xl` (19). En movil aparecen ademas `text-[10px]` y `text-[11px]` en chips y etiquetas minimas (`components/work-log/work-log-card.tsx:77,92`, `components/dashboard/overview-v2.tsx`).
- Pesos: `font-medium` en controles y etiquetas, `font-semibold` en titulos de tarjeta (`components/ui/card.tsx:38`), `font-bold` en cifras (`components/dashboard/overview-v2.tsx:361`).
- Titulo de tarjeta: `text-2xl font-semibold leading-none tracking-tight` por defecto (`components/ui/card.tsx:38`); en el dashboard se reduce a `text-sm font-medium text-muted-foreground` (`components/dashboard/overview-v2.tsx:356`).

## 3. Radios, sombras y espaciado

- Radio base: `--radius: 0.625rem` (`app/globals.css:47`); `rounded-lg` = 0.625rem, `rounded-md` = 0.625rem - 2px, `rounded-sm` = 0.625rem - 4px, `rounded-xl` = 0.625rem + 4px como utilidades de tema (`app/globals.css:40-43`; las clases `rounded-md` y `rounded-lg` de Tailwind se resuelven con estas variables).
- Uso: `rounded-md` en botones y campos (`components/ui/button.tsx:8`, `components/ui/input.tsx:13`), `rounded-lg` en tarjetas (`components/ui/card.tsx:11`), `rounded-xl` en paneles de pantalla completa (`app/(app)/layout.tsx:300`), `rounded-full` en avatares, chips y puntos. En el movil la tarjeta de turno usa `rounded-[14px]` (15 usos; `components/work-log/work-log-card.tsx:62`, `components/dashboard/overview-v2.tsx:264,285`): es un valor propio del movil, ver seccion 7.
- Sombras: `shadow-sm` en tarjetas (66 usos, `components/ui/card.tsx:11`), `shadow-md` en cabeceras fijas (`components/ui/sidebar.tsx:146`), `shadow-lg`/`shadow-xl` en paneles y menus laterales (`components/ui/sidebar.tsx:169`). Nada de sombras de color.
- Espaciado de tarjeta: `p-6` en cabecera y contenido (`components/ui/card.tsx:25,62`), `pt-0` en contenido y pie para encadenar con la cabecera, `space-y-1.5` en la cabecera. Rejilla de tarjetas del dashboard: `grid gap-4 md:grid-cols-2 lg:grid-cols-4` (`components/dashboard/overview-v2.tsx:351`). Relleno de pagina: `p-4 md:p-8` (`app/(app)/layout.tsx:392`).

## 4. Botones

`components/ui/button.tsx:8-26`:

| Variante | Clases |
|---|---|
| `default` | `bg-slate-900 text-slate-50 hover:bg-slate-800` |
| `destructive` | `bg-destructive text-destructive-foreground hover:bg-destructive/90` |
| `outline` | `border border-input bg-background hover:bg-accent` |
| `secondary` | `bg-secondary text-secondary-foreground hover:bg-secondary/80` |
| `ghost` | `hover:bg-accent hover:text-accent-foreground` |
| `link` | `text-primary underline-offset-4 hover:underline` |

| Tamano | Clases | Alto |
|---|---|---|
| `sm` | `h-9 rounded-md px-3` | 36 px |
| `default` | `h-10 px-4 py-2` | 40 px |
| `lg` | `h-11 rounded-md px-8` | 44 px |
| `icon` | `h-10 w-10` | 40 px |

Base comun: `rounded-md text-sm font-medium`, foco con `focus-visible:ring-2 ring-ring ring-offset-2`, `disabled:opacity-50`. Solo `lg` llega a 44 px: en movil los botones de accion principal usan `lg` o `min-h-11` (seccion 5).

## 5. Patron de tarjeta de metrica

Escritorio (`components/dashboard/overview-v2.tsx:351-370`):

- `Card` con `shadow-sm flex flex-col justify-between`; la tarjeta destacada anade `bg-gradient-to-br from-white to-slate-50 border-l-4 border-l-slate-900` (L353).
- Cabecera `pb-2`: titulo `text-sm font-medium text-muted-foreground` a la izquierda e icono `h-4 w-4` (`text-slate-700` o color de serie) a la derecha.
- Contenido: cifra `text-3xl font-bold text-slate-900 mb-1`; debajo una linea `text-xs text-muted-foreground` con variacion: flecha `h-4 w-4` y porcentaje `text-emerald-600` si sube, `text-rose-600` si baja (L364-368).
- Cabecera de tabla: fila `bg-slate-900 hover:bg-slate-900 border-none`, celdas `text-slate-50` (`components/dashboard/overview-v2.tsx:510-513`).

Movil: ver seccion 6.3. Hoy usa tarjetas tintadas `bg-indigo-100`, `bg-sky-100`, `bg-emerald-100`, `bg-amber-100` (`components/dashboard/overview-v2.tsx:285-318`), que la issue de alineacion debe sustituir por superficie `bg-white` con texto `slate-900` y etiqueta `text-muted-foreground`.

## 6. Movil

### 6.1 Modo movil

- `useMobileLayout()` (`hooks/use-mobile-layout.ts`) es verdadero en vertical y con menos de 1024 px (`(orientation: portrait) and (max-width: 1023px)`), o en telefono horizontal tactil con altura de 500 px o menos (`(orientation: landscape) and (max-width: 1023px) and (max-height: 500px) and (pointer: coarse)`, issue #562). Tablets y escritorio, tambien en horizontal, ven el escritorio.
- En horizontal el shell movil usa una barra inferior compacta (`landscape:min-h-12`, fila de icono y texto, boton "Añadir registro" de 44 px, barra de 64 px como maximo) y compensa las zonas seguras laterales de la muesca.
- Es un estado de cliente (`useState(false)` y efecto con `matchMedia`): el primer render es siempre escritorio. No usar `useMobileLayout` para decidir contenido critico en servidor.
- Un solo punto de entrada: `app/(app)/layout.tsx:62` decide el shell. Las pantallas llaman al hook para cambiar su contenido (`app/(app)/dashboard/page.tsx:46`, `components/dashboard/overview-v2.tsx:44`).

### 6.2 Estructura del shell

Origen: `app/(app)/layout.tsx:353-362`, `components/mobile/`.

- Contenedor: `flex min-h-screen flex-col bg-slate-50`; contenido con `p-4` y `pb-[calc(4rem+env(safe-area-inset-bottom))]` para no quedar tapado por la barra inferior.
- Cabecera (`components/mobile/mobile-header.tsx`): fija arriba (`sticky top-0 z-40`), fila `h-14 px-4`, relleno superior `pt-[env(safe-area-inset-top)]`. Color objetivo: `bg-slate-900 text-white` (hoy `bg-indigo-700`, L12, y avatar `bg-indigo-900`, L18).
- Volver atras (issue #532): en una aplicacion instalada no hay barra del navegador, asi que toda pantalla necesita una salida visible. La cabecera muestra `BackButton` (`components/mobile/back-button.tsx`, 44 px) en toda ruta que no sea exactamente una entrada de la barra inferior. Usa el historial propio y, si no lo hay, la ruta de reserva que calcula `app/(app)/layout.tsx`. En el layout de escritorio y tablet (issue #756) la pone tambien `app/(app)/layout.tsx`, encima del contenido y oculta al imprimir. Una pantalla de detalle no pinta otro boton de volver en ningun modo. Las pantallas fuera del shell (legales, autenticacion, invitacion) llevan su propia salida.
- Hojas inferiores (issue #532): `SheetContent side="bottom"` incluye el tirador y el cierre al deslizar hacia abajo (`hooks/use-swipe-to-close.ts`); no hay que anadir nada en cada hoja. El gesto solo empieza con el contenido arriba del todo y nunca desde un campo de texto. Los dialogos centrados no son hojas y no se deslizan.
- Barra inferior (`components/mobile/bottom-nav.tsx`): `fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)]` (L55); elementos `min-h-11` (L27); activo hoy `bg-indigo-100 text-indigo-700` (L28), objetivo `bg-slate-100 text-slate-900`; inactivo `text-slate-500`. Boton central elevado `h-14 w-14 rounded-full` (L65), hoy `bg-indigo-700`, objetivo `bg-slate-900`.
- Hoja inferior "Mas" (`components/mobile/more-sheet.tsx`): sin titulos de grupo ni filas de Cambiar contexto, Asistente, WhatsApp e Informacion legal (viven en el perfil y en la ayuda de la cabecera), para que quepa sin scroll a 390x844; `SheetContent side="bottom"` con `max-h-[85vh] overflow-y-auto pb-[calc(1.5rem+env(safe-area-inset-bottom))]` (L54); filas `min-h-11 rounded-md px-3 py-2 text-sm text-slate-700 hover:bg-slate-100` (L28); icono de empresa hoy `text-indigo-600` (L100), objetivo `text-slate-700`.
- Ayuda en movil: sin boton flotante. La cabecera lleva el enlace directo al asistente (`/help`, oculto en esa ruta) y el boton "?" con la ayuda de la pagina (`components/help/help-button.tsx`), ambos de 44 px. El boton flotante queda solo en escritorio.

### 6.3 Reglas de diseno movil

- Objetivos tactiles de al menos 44 px (`min-h-11` = 44 px). Aplica a filas, botones de icono y elementos de la barra. `Button size="icon"` mide 40 px: en movil anadir `min-h-11 min-w-11`.
- Area segura del iPhone: usar siempre `env(safe-area-inset-top)` en lo fijado arriba y `env(safe-area-inset-bottom)` en lo fijado abajo. Esas variables solo valen algo si el viewport declara `viewport-fit=cover`; hoy `app/layout.tsx:22-28` no lo declara (ver seccion 7).
- Tarjetas de turno en lugar de tablas: cada turno es una `WorkLogCard` (`components/work-log/work-log-card.tsx:62`): `min-h-[64px] rounded-[14px] bg-white p-3 shadow-sm`, cabecera con hora o fecha a la izquierda (`h-11 w-[52px] rounded-lg bg-slate-100 text-slate-700`), titulo `text-sm font-semibold text-slate-900` y subtitulo `text-xs text-muted-foreground` con `truncate`, chip de estado a la derecha (`rounded-full px-2 py-0.5 text-[11px] font-medium`). Estados de turno permitidos: "En curso", "Programada" y "Hecha" (`components/work-log/work-log-card.tsx:33-35`). "Programada" usa hoy chip `indigo` (L34): al alinear el movil pasa a `bg-slate-100 text-slate-700`.
- Cuando ocultar contenido denso: en movil no se muestran tablas ni graficas (`components/dashboard/overview-v2.tsx:243`); se sustituyen por tarjetas de turno y como mucho dos o cuatro cifras en rejilla. Todo lo que exija comparar columnas, filtrar por varios campos o editar en bloque se queda para el escritorio o se abre en hoja inferior a demanda.
- Texto minimo `text-xs` para informacion; `text-[10px]` solo en etiquetas de cifra y chips.

## 7. Prohibido

- Inventar estados o conceptos que el modelo no tiene. El turno (`WorkLog`) no tiene estado de cobro: no usar "Cobrado" ni "Pendiente" en tarjetas, chips ni cifras de turno. Hoy existen en `components/work-log/work-log-card.tsx:39-40` y en `components/dashboard/overview-v2.tsx:313,317`: es una desviacion vigente que corrige la issue de alineacion del movil, no un patron a copiar.
- `indigo` como color primario, de cabecera, de boton o de elemento activo. No es color de marca.
- Emojis en la interfaz (CLAUDE.md regla 6). Los iconos son `lucide-react`.
- Tablas con scroll horizontal en movil. En movil, tarjetas.
- Colores fuera de esta guia (hex sueltos, degradados decorativos, sombras de color).
- Anadir una libreria de iconos, fuentes o componentes para resolver un caso de estilo sin decidirlo antes en este documento.

## 8. Decisiones abiertas

| Tema | Estado |
|---|---|
| `#002845` (azul marino de marca) frente a `slate-900` | `#002845` solo aparece en el tema PWA (`app/layout.tsx:27`, `app/manifest.ts:12`) y en `public/brand/vesotel-mark.svg:2`. La interfaz usa `slate-900`. Sin decidir si la marca debe entrar en la interfaz o si el tema PWA debe pasar a `#0f172a`. |
| Fuente Geist | `--font-geist-sans` y `--font-geist-mono` no estan definidas (`app/globals.css:9-10`). Decidir entre cargarlas con `next/font` o quitar la referencia y fijar una pila de sistema explicita. |
| `--primary` neutro frente a `slate-900` | `--primary` es `oklch(0.205 0 0)`; el boton usa `slate-900` fijo. Alinear la variable al azul grisaceo o dejar el boton usando `bg-primary`. |
| `viewport-fit=cover` | `app/layout.tsx:22-28` fija `width`, `initialScale`, `maximumScale: 1`, `userScalable: false` y `themeColor`, pero no `viewportFit: "cover"`. Sin el, `env(safe-area-inset-*)` vale 0 en iPhone y las reglas de la seccion 6.3 no tienen efecto. Ademas `userScalable: false` impide ampliar (accesibilidad). |
| Radio `rounded-[14px]` del movil | Valor propio de la vista movil frente a `rounded-lg` (0.625rem = 10 px) del resto. Decidir si se unifica. |
| Enlaces `indigo` heredados | `text-indigo-600` (`app/(app)/layout.tsx:313`) y `text-indigo-400` (`components/ui/sidebar.tsx:220,340`) siguen como acento de enlace. Decidir el acento de enlace definitivo (`slate-900` subrayado, `blue-600` u otro). |
| Colores de serie de grafico | `COLOR_PALETTE` (`components/dashboard/overview-v2.tsx:18-27`) incluye `#6366f1` (indigo). Decidir si se mantiene como serie categorica. Las variables `--chart-1..5` no se usan. |
| Chip `indigo` en escritorio | `bg-indigo-100 text-indigo-700` marca el suplemento nocturno (`components/dashboard/overview-v2.tsx:608`). Decidir su color semantico. |
| Tema oscuro | Definido en `app/globals.css:81-112` sin selector ni uso. Decidir si se elimina o se soporta. |
| Cita en `CLAUDE.md` | Conviene que `CLAUDE.md` remita a este fichero para tareas de interfaz. No se edita en esta issue: se propone en el PR. |
