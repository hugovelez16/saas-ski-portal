# Identidad visual de la aplicacion

Guia unica de interfaz para escritorio y movil. Se extrajo del escritorio ya hecho y de los componentes `ui/` en la rama `develop` (issue #316) y se contrasto con el codigo en la issue #772. Toda pantalla nueva se rige por este fichero.

Convenciones del documento:

- Cada valor cita su fichero de origen (ruta desde `frontend/src/`) y, cuando ayuda a localizarlo, el simbolo o la clase. No se citan numeros de linea.
- Los hex son los de la paleta por defecto de Tailwind (v4, `tailwindcss ^4` en `frontend/package.json`). No se comprobaron contra `node_modules`: estan marcados como "paleta Tailwind", no como "verificado en codigo". La clase Tailwind y su uso si se comprobaron.
- Decision del usuario: el color principal del movil es `slate-900`, igual que el escritorio. `indigo` no es color de marca.
- Donde el codigo contradice una regla de este fichero, la regla se mantiene y la diferencia queda anotada en [preguntas abiertas](../preguntas-abiertas.md).

## 1. Color

### 1.1 Tokens de marca y estructura

| Rol | Clase Tailwind | Hex (paleta Tailwind) | Origen |
|---|---|---|---|
| Primario (botones, cabeceras, barra lateral, cabecera de tabla) | `bg-slate-900` | `#0f172a` | variante `default` de `buttonVariants` (`components/ui/button.tsx`), `Sidebar` (`components/ui/sidebar.tsx`), `MobileHeader` (`components/mobile/mobile-header.tsx`), `TableRow` de cabecera (`components/dashboard/overview-v2.tsx`) |
| Texto sobre primario | `text-slate-50` / `text-white` | `#f8fafc` / `#ffffff` | `components/ui/button.tsx`, `components/ui/sidebar.tsx` |
| Primario al pasar el raton y al pulsar | `hover:bg-slate-800`, `active:bg-slate-700` | `#1e293b`, `#334155` | variante `default` (`components/ui/button.tsx`) |
| Fondo de pagina | `bg-slate-50` | `#f8fafc` | contenedores del shell movil y de escritorio (`app/(app)/layout.tsx`) |
| Superficie (tarjeta, panel, hoja) | `bg-white` (`bg-card`) | `#ffffff` | `Card` (`components/ui/card.tsx`), panel de usuario sin empresa (`app/(app)/layout.tsx`) |
| Borde de tarjeta y de campo | `border` (`--border`) | oklch(0.922 0 0), ver 1.3 | `--border` (`app/globals.css`), `Card` (`components/ui/card.tsx`) |
| Borde de panel suelto | `border-slate-200` | `#e2e8f0` | `app/(app)/layout.tsx`, `BottomNav` (`components/mobile/bottom-nav.tsx`) |
| Borde dentro de barra lateral | `border-slate-800` | `#1e293b` | `components/ui/sidebar.tsx` |
| Texto principal | `text-slate-900` | `#0f172a` | `components/dashboard/overview-v2.tsx`, `components/work-log/work-log-card.tsx` |
| Texto secundario | `text-muted-foreground` | oklch(0.556 0 0), ver 1.3 | `CardDescription` (`components/ui/card.tsx`), `--muted-foreground` (`app/globals.css`) |
| Texto secundario sobre fondo oscuro | `text-slate-400` | `#94a3b8` | `components/ui/sidebar.tsx` |
| Foco | `ring-ring` (`--ring`) | oklch(0.708 0 0) | `buttonVariants` (`components/ui/button.tsx`), `--ring` (`app/globals.css`) |

### 1.2 Acento de enlace y semanticos

| Rol | Clase Tailwind | Hex (paleta Tailwind) | Origen |
|---|---|---|---|
| Enlace en pagina clara | `text-indigo-600` | `#4f46e5` | correo de contacto (`app/(app)/layout.tsx`), enlaces de las paginas legales (`app/(legal)/layout.tsx`), miga "Empresas" (`app/(app)/admin/companies/[companyId]/page.tsx`) |
| Enlace en barra lateral (selector de empresa) | `text-indigo-400` | `#818cf8` | `components/ui/sidebar.tsx` |
| Exito y turno en curso o hecho | `bg-emerald-100 text-emerald-800` (chip); `text-emerald-600` (cifra o icono) | `#d1fae5` / `#065f46`; `#059669` | `CHIP` (`components/work-log/work-log-card.tsx`), `components/dashboard/overview-v2.tsx` |
| Turno programado | `bg-slate-100 text-slate-700` | `#f1f5f9` / `#334155` | `CHIP` (`components/work-log/work-log-card.tsx`) |
| Aviso | `bg-amber-100` (circulo), `text-amber-600` (icono); `bg-amber-50 text-amber-700` (fila) | `#fef3c7`, `#d97706`; `#fffbeb` / `#b45309` | `app/(app)/layout.tsx`, `components/mobile/more-sheet.tsx` |
| Error o bajada | `text-destructive` / `bg-destructive`; en cifras `text-rose-600`; en la hoja "Mas" `text-red-600` | oklch(0.577 0.245 27.325); `#e11d48`; `#dc2626` | `components/ui/alert.tsx`, `components/ui/button.tsx`, `components/dashboard/overview-v2.tsx`, `components/mobile/more-sheet.tsx` |
| Error en barra lateral oscura | `text-red-400` | `#f87171` | `components/ui/sidebar.tsx` |

`indigo` no es color de marca y no debe extenderse a mas elementos. El codigo de escritorio y varias pantallas compartidas lo usan todavia en botones, iconos y bordes (pregunta O38).

### 1.3 Variables CSS (`app/globals.css`)

Tema claro (`:root`): `--radius: 0.625rem`, `--background: oklch(1 0 0)`, `--foreground: oklch(0.145 0 0)`, `--primary: oklch(0.205 0 0)`, `--primary-foreground: oklch(0.985 0 0)`, `--muted-foreground: oklch(0.556 0 0)`, `--border: oklch(0.922 0 0)`, `--input: oklch(0.922 0 0)`, `--destructive: oklch(0.577 0.245 27.325)`.

Dos hechos que conviene conocer:

- `--primary` es un gris neutro (`oklch(0.205 0 0)`, aprox. `neutral-900`), no `slate-900` (azulado). El boton por defecto no usa `bg-primary` sino `bg-slate-900` fijo (`components/ui/button.tsx`), asi que en pantalla el primario efectivo es `slate-900`. Los elementos que usan `bg-primary` (por ejemplo el enlace activo de la barra lateral, `components/ui/sidebar.tsx`) salen en el gris neutro. Es una inconsistencia vigente (seccion 8).
- Existe tema oscuro (`.dark`), pero ningun fichero de `src` ni `package.json` referencia `next-themes` ni `ThemeProvider`: no hay selector de tema y no se aplica. No disenar pantallas nuevas para oscuro.

### 1.4 Color de grafico

| Uso | Valor | Origen |
|---|---|---|
| Serie principal (area de ingresos): trazo y degradado | `#1e293b` (`slate-800`), opacidad del degradado 0.3 a 0 | `components/dashboard/overview-v2.tsx` |
| Texto de tooltip y etiquetas | `#1e293b` y `#64748b` (`slate-500`) | `components/dashboard/overview-v2.tsx` |
| Series categoricas (actividad por tipo) | `COLOR_PALETTE`: `#3b82f6`, `#10b981`, `#8b5cf6`, `#f59e0b`, `#06b6d4`, `#ec4899`, `#6366f1`, `#14b8a6` | `COLOR_PALETTE` (`components/dashboard/overview-v2.tsx`) |
| Variables `--chart-1..5` de shadcn | definidas en `app/globals.css`, no se referencian en ningun otro fichero de `src` |

## 2. Tipografia

- Fuente efectiva: la del sistema. `app/globals.css` apunta `--font-sans` y `--font-mono` a `--font-geist-sans` y `--font-geist-mono`, pero esas variables no se definen en ningun sitio de `src` (`app/layout.tsx` no importa `next/font`). Resultado: la fuente real es el valor por defecto del navegador y del sistema operativo. Decision abierta (seccion 8).
- Escala de tamanos: `text-sm` (cuerpo y controles), `text-xs` (secundario y etiquetas), `text-2xl` (titulos de pagina y `CardTitle`), `text-lg`, `text-3xl` (cifra de tarjeta de metrica), `text-base`, `text-xl`. En movil aparecen ademas `text-[10px]` y `text-[11px]` en chips y etiquetas minimas (`components/work-log/work-log-card.tsx`).
- Campos de formulario: `font-size: max(16px, 1em)` en `input:not(.text-2xl)`, `select` y `textarea` (`app/globals.css`), para que iOS no amplie la pagina al enfocar (#742); `text-2xl` queda fuera.
- Pesos: `font-medium` en controles y etiquetas, `font-semibold` en titulos de tarjeta (`CardTitle`), `font-bold` en cifras (`components/dashboard/overview-v2.tsx`).
- Titulo de tarjeta: `text-2xl font-semibold leading-none tracking-tight` por defecto (`CardTitle` en `components/ui/card.tsx`); en las tarjetas de metrica del dashboard se reduce a `text-sm font-medium text-muted-foreground` (`components/dashboard/overview-v2.tsx`).

## 3. Radios, sombras y espaciado

- Radio base: `--radius: 0.625rem` (`app/globals.css`); `rounded-lg` = 0.625rem, `rounded-md` = 0.625rem - 2px, `rounded-sm` = 0.625rem - 4px, `rounded-xl` = 0.625rem + 4px como utilidades de tema (`@theme` en `app/globals.css`).
- Uso: `rounded-md` en botones y campos (`components/ui/button.tsx`, `components/ui/input.tsx`), `rounded-lg` en tarjetas (`components/ui/card.tsx`), `rounded-xl` en paneles de pantalla completa (`app/(app)/layout.tsx`), `rounded-full` en avatares, chips y puntos. En el movil la tarjeta de turno y las de cifra usan `rounded-[14px]` (`components/work-log/work-log-card.tsx`, `components/dashboard/overview-v2.tsx`): es un valor propio del movil, ver seccion 8.
- Sombras: `shadow-sm` en tarjetas (`components/ui/card.tsx`), `shadow-md` en cabeceras fijas (`components/mobile/mobile-header.tsx`, `components/ui/sidebar.tsx`), `shadow-lg`/`shadow-xl` en paneles y menus laterales. Nada de sombras de color.
- Espaciado de tarjeta: `p-6` en cabecera y contenido (`CardHeader`, `CardContent`), `pt-0` en contenido y pie para encadenar con la cabecera, `space-y-1.5` en la cabecera. Rejilla de tarjetas del dashboard: `grid gap-4 md:grid-cols-2 lg:grid-cols-4` (`components/dashboard/overview-v2.tsx`). Relleno de pagina: `p-4 md:p-8` en escritorio (`app/(app)/layout.tsx`).

## 4. Botones

`buttonVariants` en `components/ui/button.tsx`:

| Variante | Clases |
|---|---|
| `default` | `bg-slate-900 text-slate-50 hover:bg-slate-800 active:bg-slate-700` |
| `destructive` | `bg-destructive text-destructive-foreground hover:bg-destructive/90 active:bg-destructive/80` |
| `outline` | `border border-input bg-background hover:bg-accent hover:text-accent-foreground active:bg-accent` |
| `secondary` | `bg-secondary text-secondary-foreground hover:bg-secondary/80 active:bg-secondary/70` |
| `ghost` | `hover:bg-accent hover:text-accent-foreground active:bg-accent` |
| `link` | `text-primary underline-offset-4 hover:underline` |

| Tamano | Clases | Alto |
|---|---|---|
| `sm` | `h-9 rounded-md px-3` | 36 px |
| `default` | `h-10 px-4 py-2` | 40 px |
| `lg` | `h-11 rounded-md px-8` | 44 px |
| `icon` | `h-10 w-10` | 40 px |

Base comun: `tap-feedback rounded-md text-sm font-medium`, transicion `transition-[color,background-color,border-color,transform]`, foco con `focus-visible:ring-2 ring-ring ring-offset-2`, `disabled:opacity-50`. Solo `lg` llega a 44 px: en movil los botones de accion principal usan `lg` o `min-h-11` (seccion 6.3).

## 5. Patron de tarjeta de metrica

Escritorio (`components/dashboard/overview-v2.tsx`):

- `Card` con `shadow-sm flex flex-col justify-between`; la tarjeta destacada anade `bg-gradient-to-br from-white to-slate-50 border-l-4 border-l-slate-900`.
- Cabecera `pb-2`: titulo `text-sm font-medium text-muted-foreground` a la izquierda e icono `h-4 w-4` (`text-slate-700` o color de serie) a la derecha.
- Contenido: cifra `text-3xl font-bold text-slate-900 mb-1`; debajo una linea `text-xs text-muted-foreground` con variacion: flecha `h-4 w-4` y porcentaje `text-emerald-600` si sube, `text-rose-600` si baja.
- Cabecera de tabla: fila `bg-slate-900 hover:bg-slate-900 border-none`, celdas `text-slate-50`.

Movil (mismo fichero): tarjetas `rounded-[14px] bg-white p-3 shadow-sm` en rejilla de dos columnas, etiqueta `text-xs text-muted-foreground` y cifra `text-lg` o `text-xl font-bold text-slate-900`.

## 6. Movil

### 6.1 Modo movil

- `useMobileLayout()` (`hooks/use-mobile-layout.ts`) es verdadero en vertical y con menos de 1024 px (`(orientation: portrait) and (max-width: 1023px)`), o en telefono horizontal tactil con altura de 500 px o menos (`(orientation: landscape) and (max-width: 1023px) and (max-height: 500px) and (pointer: coarse)`, issue #562). Tablets y escritorio, tambien en horizontal, ven el escritorio.
- En horizontal el shell movil usa una barra inferior compacta (`landscape:min-h-12`, fila de icono y texto, boton "Añadir registro" de 44 px, barra de 64 px como maximo) y compensa las zonas seguras laterales de la muesca.
- Es un estado de cliente (`useState(false)` y efecto con `matchMedia`): el primer render es siempre escritorio. No usar `useMobileLayout` para decidir contenido critico en servidor.
- El shell lo decide un solo punto: `app/(app)/layout.tsx`. Las pantallas llaman al hook para cambiar su contenido (`app/(app)/dashboard/page.tsx`, `components/dashboard/overview-v2.tsx`).

### 6.2 Estructura del shell

Origen: rama `isMobileLayout` de `app/(app)/layout.tsx` y `components/mobile/`.

- Contenedor (`data-mobile-shell`): `fixed inset-0 flex h-dvh flex-col overflow-hidden bg-slate-50`. El que se desplaza es `main`, con `pb-[calc(5rem+env(safe-area-inset-bottom))]` (`3.5rem` en horizontal) para no quedar tapado por la barra inferior, y `pb-0` con el teclado abierto. El contenido lleva `p-4`.
- Cabecera (`components/mobile/mobile-header.tsx`): fija arriba (`sticky top-0 z-40`), `bg-slate-900 text-slate-50`, fila `h-14 px-4`, relleno superior `pt-[env(safe-area-inset-top)]`. Avatar `h-9 w-9 rounded-full bg-slate-700` (mide menos de 44 px, pregunta O40).
- Volver atras (issue #532): en una aplicacion instalada no hay barra del navegador, asi que toda pantalla necesita una salida visible. La cabecera muestra `BackButton` (`components/mobile/back-button.tsx`, 44 px) en toda ruta que no sea exactamente una entrada de la barra inferior. Usa el historial propio y, si no lo hay, la ruta de reserva que calcula `app/(app)/layout.tsx`. En el layout de escritorio y tablet (issue #756) la pone tambien `app/(app)/layout.tsx`, encima del contenido y oculta al imprimir. Una pantalla de detalle no pinta otro boton de volver en ningun modo. Las pantallas fuera del shell (legales, autenticacion, invitacion) llevan su propia salida.
- Hojas inferiores (issue #532): `SheetContent side="bottom"` (`components/ui/sheet.tsx`) incluye el tirador y el cierre al deslizar hacia abajo (`hooks/use-swipe-to-close.ts`); no hay que anadir nada en cada hoja. El gesto solo empieza con el contenido arriba del todo y nunca desde un campo de texto. Por debajo de 640 px `DialogContent` (`components/ui/dialog.tsx`) tambien es una hoja inferior (#644).
- Barra inferior (`components/mobile/bottom-nav.tsx`): `fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)]`; elementos `min-h-16` (`landscape:min-h-12`); activo `bg-slate-100 text-slate-900`; inactivo `text-slate-500`; pulsado `active:bg-slate-200`. Boton central elevado `h-14 w-14 rounded-full bg-slate-900 text-slate-50`. Se oculta con el teclado abierto.
- Hoja inferior "Mas" (`components/mobile/more-sheet.tsx`): sin titulos de grupo ni filas de Cambiar contexto, Asistente, WhatsApp e Informacion legal (viven en el perfil y en la ayuda de la cabecera), para que quepa sin scroll a 390x844; `SheetContent side="bottom"` con `max-h-[85vh] overflow-y-auto pb-[calc(1.5rem+env(safe-area-inset-bottom))]`; filas `min-h-11 rounded-md px-3 py-2 text-sm text-slate-700 hover:bg-slate-100`.
- Ayuda en movil: sin boton flotante. La cabecera lleva el enlace directo al asistente (`/help`, oculto en esa ruta) y el boton "?" con la ayuda de la pagina (`components/help/help-button.tsx`), ambos de 44 px. El boton flotante queda solo en escritorio.

### 6.3 Reglas de diseno movil

- Objetivos tactiles de al menos 44 px (`min-h-11` = 44 px). Aplica a filas, botones de icono y elementos de la barra. `Button size="icon"` mide 40 px: en movil anadir `min-h-11 min-w-11`.
- Area segura del iPhone: usar siempre `env(safe-area-inset-top)` en lo fijado arriba y `env(safe-area-inset-bottom)` en lo fijado abajo. Esas variables solo valen algo si el viewport declara `viewport-fit=cover`: lo declara `viewport` en `app/layout.tsx` (`viewportFit: "cover"`).
- Tarjetas de turno en lugar de tablas: cada turno es una `WorkLogCard` (`components/work-log/work-log-card.tsx`): `min-h-[64px] rounded-[14px] bg-white p-3 shadow-sm`, cabecera con hora o fecha a la izquierda (`h-11 w-[52px] rounded-lg`; con hora, el color sigue el estado segun `TILE_CLASSES`; con fecha, `bg-slate-100 text-slate-700`), titulo `text-sm font-semibold text-slate-900` y subtitulo `text-xs text-muted-foreground` con `truncate`, chip de estado a la derecha (`rounded-full px-2 py-0.5 text-[11px] font-medium`). Estados de turno: "En curso", "Programado" y "Hecho" (`CHIP`).
- Cuando ocultar contenido denso: en movil no se muestran tablas ni graficas en el dashboard (`components/dashboard/overview-v2.tsx`); se sustituyen por tarjetas de turno y cifras en rejilla de dos columnas. Todo lo que exija comparar columnas, filtrar por varios campos o editar en bloque se queda para el escritorio o se abre en hoja inferior a demanda.
- Texto minimo `text-xs` para informacion; `text-[10px]` solo en etiquetas de cifra y chips.

### 6.4 Movimiento

- Sin transiciones entre pantallas: las de `next-view-transitions` se retiraron porque se veian rotas en iPhone (#705). No reintroducirlas.
- Se mantienen la respuesta al toque (`.tap-feedback`: escala `0.97` en `:active`, `touch-action: manipulation`, en `app/globals.css`), los esqueletos de carga (`components/ui/skeletons.tsx`) y la restauracion del scroll al volver a una lista (`hooks/use-scroll-restoration.ts`) (#645).
- Movimiento reducido (#645): con `prefers-reduced-motion: reduce`, Dialog, Sheet y `tailwindcss-animate` quedan en un fundido de 150 ms sin desplazamiento ni escala, y `.tap-feedback` no escala. La regla vive al final de `app/globals.css`, sin capa. Una animacion nueva debe respetarla.

## 7. Prohibido

- Inventar estados o conceptos que el modelo no tiene. El turno (`WorkLog`) no tiene estado de cobro: no usar "Cobrado" ni "Pendiente" en tarjetas, chips ni cifras de turno.
- `indigo` como color primario, de cabecera, de boton o de elemento activo. No es color de marca.
- Emojis en la interfaz (CLAUDE.md regla 6). Los iconos son `lucide-react`.
- Tablas con scroll horizontal en movil. En movil, tarjetas.
- Colores fuera de esta guia (hex sueltos, degradados decorativos, sombras de color).
- Anadir una libreria de iconos, fuentes o componentes para resolver un caso de estilo sin decidirlo antes en este documento.

## 8. Decisiones abiertas

| Tema | Estado |
|---|---|
| `#002845` (azul marino de marca) frente a `slate-900` | `#002845` queda solo en `frontend/public/brand/vesotel-mark.svg`. El tema PWA usa `#0f172a` (`app/layout.tsx`, `app/manifest.ts`) con `statusBarStyle: "black"` (#768). Sin decidir si la marca debe entrar en la interfaz. |
| Fuente Geist | `--font-geist-sans` y `--font-geist-mono` no estan definidas (`app/globals.css`). Decidir entre cargarlas con `next/font` o quitar la referencia y fijar una pila de sistema explicita. |
| `--primary` neutro frente a `slate-900` | `--primary` es `oklch(0.205 0 0)`; el boton usa `slate-900` fijo. Alinear la variable al azul grisaceo o dejar el boton usando `bg-primary`. |
| Zoom deshabilitado | `viewport` (`app/layout.tsx`) fija `maximumScale: 1` y `userScalable: false`, que impiden ampliar (accesibilidad). |
| Radio `rounded-[14px]` del movil | Valor propio de la vista movil frente a `rounded-lg` (0.625rem = 10 px) del resto. Decidir si se unifica. |
| Enlaces `indigo` heredados | `text-indigo-600` (`app/(app)/layout.tsx`, `app/(legal)/layout.tsx`, `app/(app)/admin/companies/[companyId]/page.tsx`) y `text-indigo-400` (`components/ui/sidebar.tsx`) siguen como acento de enlace. Decidir el acento de enlace definitivo (`slate-900` subrayado, `blue-600` u otro). |
| Colores de serie de grafico | `COLOR_PALETTE` (`components/dashboard/overview-v2.tsx`) incluye `#6366f1` (indigo). Decidir si se mantiene como serie categorica. Las variables `--chart-1..5` no se usan. |
| Chip `indigo` en escritorio | `bg-indigo-100 text-indigo-700` marca el suplemento nocturno (`components/dashboard/overview-v2.tsx`, `app/(app)/list/page.tsx`). Decidir su color semantico. |
| Tema oscuro | Definido en `app/globals.css` sin selector ni uso. Decidir si se elimina o se soporta. |
| Cita en `CLAUDE.md` | Conviene que `CLAUDE.md` remita a este fichero para tareas de interfaz. |
