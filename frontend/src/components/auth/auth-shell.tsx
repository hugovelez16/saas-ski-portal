"use client"

import { useEffect, useRef } from "react"
import Image from "next/image"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { scrollFocusedFieldIntoView, useVisualViewport } from "@/hooks/use-visual-viewport"

interface AuthShellProps {
  title: React.ReactNode
  children: React.ReactNode
  footer?: React.ReactNode
  /** Descripcion opcional bajo el titulo (mismo estilo que CardDescription). */
  description?: React.ReactNode
}

/**
 * Contenedor comun de las paginas de autenticacion. Usa min-h-dvh (no min-h-screen)
 * y, con el teclado virtual abierto, reduce el logo y mantiene visible el campo enfocado.
 */
export function AuthShell({ title, children, footer, description }: AuthShellProps) {
  const rootRef = useRef<HTMLDivElement>(null)
  const { keyboardOpen, height } = useVisualViewport()

  useEffect(() => {
    if (!keyboardOpen) return
    const root = rootRef.current
    scrollFocusedFieldIntoView(root)
    const onFocusIn = (event: FocusEvent) => scrollFocusedFieldIntoView(root, event.target)
    root?.addEventListener("focusin", onFocusIn)
    return () => {
      root?.removeEventListener("focusin", onFocusIn)
    }
  }, [keyboardOpen, height])

  return (
    <div ref={rootRef} data-testid="auth-shell" className="flex min-h-dvh items-start justify-center px-4 py-8">
      <div
        data-testid="auth-background"
        aria-hidden
        className="fixed inset-x-0 top-0 -z-10 h-lvh bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/login-bg.png')" }}
      />
      <Card data-testid="auth-card" className="w-full max-w-md bg-white md:bg-white/95 md:backdrop-blur-sm shadow-xl border-slate-200">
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
  )
}
