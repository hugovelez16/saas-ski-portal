"use client"

import * as React from "react"
import * as DialogPrimitive from "@radix-ui/react-dialog"
import { X } from "lucide-react"

import { cn } from "@/lib/utils"
import { ignoreToastInteraction } from "@/components/ui/toast"
import { useCloseOnBack } from "@/hooks/use-close-on-back"
import { useIsSmallScreen } from "@/hooks/use-is-small-screen"
import { useSwipeToClose } from "@/hooks/use-swipe-to-close"
import { scrollFocusedFieldIntoView, useVisualViewport } from "@/hooks/use-visual-viewport"

const Dialog = DialogPrimitive.Root

const DialogTrigger = DialogPrimitive.Trigger

const DialogPortal = DialogPrimitive.Portal

const DialogClose = DialogPrimitive.Close

const DialogOverlay = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Overlay>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Overlay>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Overlay
    ref={ref}
    className={cn(
      "fixed inset-0 z-[100] bg-black/80 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0",
      className
    )}
    {...props}
  />
))
DialogOverlay.displayName = DialogPrimitive.Overlay.displayName

const DIALOG_ANIMATION_CLASSES = {
  default:
    "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%]",
  centered:
    "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95",
} as const

// Hoja inferior en pantalla pequena (#644): solo fundido con movimiento reducido.
const DIALOG_SHEET_ANIMATION_CLASSES =
  "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=open]:motion-safe:slide-in-from-bottom data-[state=closed]:motion-safe:slide-out-to-bottom"

const DIALOG_SHEET_CLASSES =
  "bottom-0 left-0 top-auto translate-x-0 translate-y-0 flex flex-col w-full max-w-none max-h-[calc(100dvh-2rem)] gap-0 overflow-hidden p-0 rounded-none rounded-t-2xl border-b-0"

// Controles que cambian datos sin emitir input/change. Los propios se marcan con data-dirty-control.
const TOUCH_CONTROL_SELECTOR =
  "[role=option],[role=switch],[role=checkbox],[role=radio],[role=gridcell],[role=menuitemcheckbox],[data-dirty-control]"

interface DialogContentProps
  extends React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> {
  animation?: keyof typeof DIALOG_ANIMATION_CLASSES
  /** "alert" se queda centrado tambien en pantalla pequena. */
  variant?: "sheet" | "alert"
  /** Solo en hoja: si tocar fuera o deslizar la cierra. Escape siempre cierra. */
  dismissOutside?: boolean | "if-untouched"
  /** Solo en hoja: clases del cuerpo desplazable. */
  bodyClassName?: string
  /** false si el dialogo gestiona por su cuenta el atras del sistema. */
  closeOnBack?: boolean
}

const DialogContent = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  DialogContentProps
>(({
  className,
  children,
  style,
  onFocusCapture,
  onInteractOutside,
  onInputCapture,
  onChangeCapture,
  onClickCapture,
  animation = "default",
  variant = "sheet",
  dismissOutside = true,
  bodyClassName,
  closeOnBack = true,
  ...props
}, ref) => {
  // Con el teclado virtual abierto (#326) el dialogo se ajusta al viewport visual.
  const contentRef = React.useRef<HTMLDivElement | null>(null)
  const lastNodeRef = React.useRef<HTMLDivElement | null>(null)
  const closeRef = React.useRef<HTMLButtonElement | null>(null)
  const touchedRef = React.useRef(false)
  // El contenido solo se monta al abrir: el nodo va en estado para suscribir el gesto.
  const [contentNode, setContentNode] = React.useState<HTMLDivElement | null>(null)
  const { keyboardOpen, height: viewportHeight, offsetTop } = useVisualViewport()
  const isSmallScreen = useIsSmallScreen()
  const isSheet = isSmallScreen && variant === "sheet"

  const canDismiss = () =>
    dismissOutside === true || (dismissOutside === "if-untouched" && !touchedRef.current)

  // Cerrar con click sobre Close sirve para dialogos controlados y no controlados.
  useSwipeToClose(contentNode, isSheet, () => closeRef.current?.click(), canDismiss)
  // El atras del sistema cierra el dialogo antes de cambiar de pantalla (#743).
  useCloseOnBack(
    closeOnBack && contentNode !== null,
    () => closeRef.current?.click(),
    () => contentNode?.dataset.state === "open",
  )

  const setRefs = React.useCallback(
    (node: HTMLDivElement | null) => {
      contentRef.current = node
      if (node && node !== lastNodeRef.current) {
        lastNodeRef.current = node
        touchedRef.current = false
      }
      setContentNode(node)
      if (typeof ref === "function") {
        ref(node)
      } else if (ref) {
        ref.current = node
      }
    },
    [ref]
  )

  React.useEffect(() => {
    if (keyboardOpen && offsetTop > 0 && typeof window.scrollTo === "function") {
      window.scrollTo(0, 0)
    }
  }, [keyboardOpen, offsetTop])

  React.useEffect(() => {
    if (keyboardOpen) {
      scrollFocusedFieldIntoView(contentRef.current)
    }
  }, [keyboardOpen, viewportHeight])

  let viewportStyle: React.CSSProperties | undefined
  if (keyboardOpen && viewportHeight !== null) {
    const maxHeight = `${Math.max(0, viewportHeight - 32)}px`
    viewportStyle = isSheet
      ? { maxHeight, bottom: `${Math.max(0, window.innerHeight - viewportHeight - offsetTop)}px` }
      : { maxHeight, top: `${offsetTop + viewportHeight / 2}px` }
  }

  return (
    <DialogPortal>
      <DialogOverlay />
      <DialogPrimitive.Content
        ref={setRefs}
        className={cn(
          "fixed left-[50%] top-[50%] z-[100] grid w-[90vw] sm:max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 rounded-lg max-h-[calc(100dvh-2rem)] overflow-y-auto overscroll-contain",
          !isSheet && DIALOG_ANIMATION_CLASSES[variant === "alert" ? "centered" : animation],
          className,
          isSheet && [DIALOG_SHEET_CLASSES, DIALOG_SHEET_ANIMATION_CLASSES]
        )}
        style={{ ...viewportStyle, ...style }}
        onFocusCapture={(event) => {
          onFocusCapture?.(event)
          if (keyboardOpen) {
            scrollFocusedFieldIntoView(contentRef.current, event.target)
          }
        }}
        onInputCapture={(event) => {
          touchedRef.current = true
          onInputCapture?.(event)
        }}
        onChangeCapture={(event) => {
          touchedRef.current = true
          onChangeCapture?.(event)
        }}
        onClickCapture={(event) => {
          if (event.target instanceof Element && event.target.closest(TOUCH_CONTROL_SELECTOR)) {
            touchedRef.current = true
          }
          onClickCapture?.(event)
        }}
        onInteractOutside={(event) => {
          ignoreToastInteraction(event)
          onInteractOutside?.(event)
          if (isSheet && !canDismiss()) {
            event.preventDefault()
          }
        }}
        {...props}
      >
        {isSheet && (
          <div
            aria-hidden="true"
            data-testid="dialog-handle"
            className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-slate-300"
          />
        )}
        {/* El envoltorio existe siempre para que girar el movil no remonte el formulario;
            en escritorio "contents" lo deja fuera del layout. */}
        <div
          key="body"
          data-testid={isSheet ? "dialog-body" : undefined}
          className={
            isSheet
              ? cn(
                  "grid min-h-0 grid-cols-1 auto-rows-max gap-4 overflow-y-auto overscroll-contain p-6 pb-[calc(1.5rem+env(safe-area-inset-bottom))] [&_h2]:px-7",
                  bodyClassName
                )
              : "contents"
          }
        >
          {children}
        </div>
        <DialogPrimitive.Close
          ref={closeRef}
          className={cn(
            "absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:pointer-events-none data-[state=open]:bg-accent data-[state=open]:text-muted-foreground",
            isSheet && "right-2 top-2 flex min-h-11 min-w-11 items-center justify-center"
          )}
        >
          <X className="h-4 w-4" />
          <span className="sr-only">Cerrar</span>
        </DialogPrimitive.Close>
      </DialogPrimitive.Content>
    </DialogPortal>
  )
})
DialogContent.displayName = DialogPrimitive.Content.displayName

const DialogHeader = ({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) => (
  <div
    className={cn(
      "flex flex-col space-y-1.5 text-center sm:text-left",
      className
    )}
    {...props}
  />
)
DialogHeader.displayName = "DialogHeader"

const DialogFooter = ({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) => (
  <div
    className={cn(
      "flex flex-col-reverse gap-2 sm:flex-row sm:justify-end sm:gap-0 sm:space-x-2",
      className
    )}
    {...props}
  />
)
DialogFooter.displayName = "DialogFooter"

const DialogTitle = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Title>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Title>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Title
    ref={ref}
    className={cn(
      "text-lg font-semibold leading-none tracking-tight",
      className
    )}
    {...props}
  />
))
DialogTitle.displayName = DialogPrimitive.Title.displayName

const DialogDescription = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Description>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Description>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Description
    ref={ref}
    className={cn("text-sm text-muted-foreground", className)}
    {...props}
  />
))
DialogDescription.displayName = DialogPrimitive.Description.displayName

export {
  Dialog,
  DialogPortal,
  DialogOverlay,
  DialogClose,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogFooter,
  DialogTitle,
  DialogDescription,
}
