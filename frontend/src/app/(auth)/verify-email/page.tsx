"use client"

import { useEffect, useRef, useState, Suspense } from "react"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { CheckCircle2, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { AuthShell } from "@/components/auth/auth-shell"
import { resendVerificationV2, verifyEmailV2 } from "@/lib/api/v2/auth"
import { LegalFooter } from "@/components/legal-footer"

type VerifyState = "verifying" | "verified" | "failed" | "missing-token"

function BackToLogin() {
  return (
    <div className="text-center">
      <Link href="/login" className="inline-flex min-h-11 items-center text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground">
        Volver a iniciar sesión
      </Link>
    </div>
  )
}

function VerifyEmailContent() {
  const searchParams = useSearchParams()
  const token = searchParams.get("token")

  const [state, setState] = useState<VerifyState>(token ? "verifying" : "missing-token")
  const [email, setEmail] = useState("")
  const [isResending, setIsResending] = useState(false)
  const [resent, setResent] = useState(false)
  // Evita consumir el token dos veces (StrictMode ejecuta el efecto dos veces en desarrollo)
  const requestedRef = useRef(false)

  useEffect(() => {
    if (!token || requestedRef.current) return
    requestedRef.current = true
    verifyEmailV2(token)
      .then(() => setState("verified"))
      .catch(() => setState("failed"))
  }, [token])

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = email.trim()
    if (!trimmed) return
    setIsResending(true)
    try {
      await resendVerificationV2(trimmed)
    } catch {
      // Respuesta neutra: no se revela si el correo esta pendiente de verificacion
    } finally {
      setIsResending(false)
      setResent(true)
    }
  }

  if (state === "verifying") {
    return (
      <div className="flex flex-col items-center justify-center py-8 gap-3 text-sm text-muted-foreground">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <span>Verificando tu correo...</span>
        <BackToLogin />
      </div>
    )
  }

  if (state === "missing-token") {
    return (
      <div className="text-center py-4 space-y-4">
        <p className="text-sm text-red-500 font-medium">Enlace no válido.</p>
        <Button asChild variant="outline" className="w-full">
          <Link href="/login">Ir a iniciar sesión</Link>
        </Button>
      </div>
    )
  }

  if (state === "verified") {
    return (
      <div className="text-center py-4 space-y-4">
        <div className="flex justify-center">
          <div className="p-3 bg-green-100 rounded-full text-green-600">
            <CheckCircle2 className="h-10 w-10" />
          </div>
        </div>
        <p className="text-sm text-slate-700">Correo verificado. Ya puedes iniciar sesión.</p>
        <Button asChild className="w-full">
          <Link href="/login">Iniciar sesión</Link>
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <p className="text-sm text-center text-red-500 font-medium">
        El enlace ha caducado o ya se ha usado.
      </p>
      {resent ? (
        <p className="text-sm text-center text-slate-700">
          Si el correo está pendiente de verificación, te hemos enviado un nuevo enlace.
        </p>
      ) : (
        <form onSubmit={handleResend} className="space-y-4">
          <div className="space-y-2">
            <label htmlFor="email" className="text-sm font-medium leading-none">
              Correo electrónico
            </label>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <Button type="submit" className="w-full" disabled={isResending}>
            {isResending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            Reenviar enlace
          </Button>
        </form>
      )}
      <BackToLogin />
    </div>
  )
}

export default function VerifyEmailPage() {
  return (
    <AuthShell
      title="Verificación de correo"
      backHref="/login"
      footer={
        <>
          <span>Vesotel Jornadas © 2026</span>
          <LegalFooter />
        </>
      }
    >
      <Suspense
        fallback={
          <div className="flex justify-center py-6">
            <Loader2 className="h-8 w-8 animate-spin text-primary" />
          </div>
        }
      >
        <VerifyEmailContent />
      </Suspense>
    </AuthShell>
  )
}
