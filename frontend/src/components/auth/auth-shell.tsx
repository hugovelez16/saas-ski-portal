"use client"

import { useEffect, useRef } from "react"
import Image from "next/image"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { scrollFocusedFieldIntoView, useVisualViewport } from "@/hooks/use-visual-viewport"
import { BackButton } from "@/components/mobile/back-button"

interface AuthShellProps {
  title: React.ReactNode
  children: React.ReactNode
  footer?: React.ReactNode
  /** Descripcion opcional bajo el titulo (mismo estilo que CardDescription). */
  description?: React.ReactNode
  /** Ruta de la flecha de volver de la tarjeta; sin ella no se pinta flecha. */
  backHref?: string
}

/**
 * Contenedor comun de las paginas de autenticacion (#565, #631).
 * El contenedor es fixed con scroll propio y ocupa el viewport visual; con el teclado
 * virtual abierto se ajusta a su altura y posicion, reduce el logo y desplaza el campo
 * enfocado a la vista. El documento no se desplaza mientras el shell esta montado.
 */
export function AuthShell({ title, children, footer, description, backHref }: AuthShellProps) {
  const rootRef = useRef<HTMLDivElement>(null)
  const { keyboardOpen, height, offsetTop } = useVisualViewport()
  // Estado anterior del teclado y de su altura, para detectar apertura y reduccion.
  const prevKeyboardOpenRef = useRef(false)
  const prevHeightRef = useRef<number | null>(null)
  const wasKeyboardOpenRef = useRef(false)

  // Bloquea el scroll del documento mientras el shell esta montado.
  useEffect(() => {
    const prevHtml = document.documentElement.style.overflow
    const prevBody = document.body.style.overflow
    document.documentElement.style.overflow = "hidden"
    document.body.style.overflow = "hidden"
    return () => {
      document.documentElement.style.overflow = prevHtml
      document.body.style.overflow = prevBody
    }
  }, [])

  // Vuelve al origen al abrirse o cerrarse el teclado.
  useEffect(() => {
    const wasOpen = wasKeyboardOpenRef.current
    wasKeyboardOpenRef.current = keyboardOpen
    if ((keyboardOpen || wasOpen) && typeof window.scrollTo === "function") {
      window.scrollTo(0, 0)
    }
  }, [keyboardOpen])

  // Desplaza el campo enfocado al abrirse el teclado o cuando el viewport se reduce.
  useEffect(() => {
    const root = rootRef.current
    const opened = keyboardOpen && !prevKeyboardOpenRef.current
    const shrank =
      keyboardOpen &&
      prevKeyboardOpenRef.current &&
      height !== null &&
      prevHeightRef.current !== null &&
      height < prevHeightRef.current
    prevKeyboardOpenRef.current = keyboardOpen
    prevHeightRef.current = keyboardOpen ? height : null
    if (opened || shrank) {
      scrollFocusedFieldIntoView(root)
    }
  }, [keyboardOpen, height])

  // Con el teclado abierto, cada cambio de foco desplaza el nuevo campo a la vista.
  useEffect(() => {
    if (!keyboardOpen) return
    const root = rootRef.current
    const onFocusIn = (event: FocusEvent) => scrollFocusedFieldIntoView(root, event.target)
    root?.addEventListener("focusin", onFocusIn)
    return () => {
      root?.removeEventListener("focusin", onFocusIn)
    }
  }, [keyboardOpen])

  return (
    <>
      <div
        data-testid="auth-background"
        aria-hidden
        className="fixed inset-x-0 top-0 -z-10 h-lvh bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/login-bg.png')" }}
      />
      <div
        ref={rootRef}
        data-testid="auth-shell"
        className="fixed inset-x-0 top-0 h-dvh overflow-y-auto overscroll-contain [&_input]:scroll-mb-20"
        style={keyboardOpen && height !== null ? { height: `${height}px`, top: `${offsetTop}px` } : undefined}
      >
        <div
          data-testid="auth-content"
          className={`flex items-start justify-center px-4 pt-[calc(2rem+env(safe-area-inset-top))] pb-[calc(2rem+env(safe-area-inset-bottom))] ${keyboardOpen ? "min-h-[calc(100%+1px)]" : "min-h-full"}`}
        >
          <Card data-testid="auth-card" className="relative w-full max-w-md bg-white md:bg-white/95 md:backdrop-blur-sm shadow-xl border-slate-200">
            {backHref && <BackButton fallbackHref={backHref} className="absolute left-2 top-2 hover:bg-slate-100" />}
            <CardHeader className="text-center">
              <div className="flex justify-center mb-4">
                <Image
                  src="/logo.webp"
                  alt="Logo de Vesotel"
                  width={80}
                  height={80}
                  priority
                  className={keyboardOpen ? "object-contain w-auto h-10" : "object-contain w-auto h-20"}
                />
              </div>
              <CardTitle className="text-2xl font-bold">{title}</CardTitle>
              {description && <CardDescription>{description}</CardDescription>}
            </CardHeader>
            <CardContent>{children}</CardContent>
            {footer && (
              <CardFooter className="flex flex-col items-center gap-2 text-xs text-muted-foreground">{footer}</CardFooter>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}
