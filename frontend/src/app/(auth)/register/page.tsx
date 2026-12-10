"use client"

import { useState, Suspense } from "react"
import Image from "next/image"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Loader2, MailCheck } from "lucide-react"
import { Button } from "@/components/ui/button"
import { GoogleIcon } from "@/components/auth/google-icon"
import { Input } from "@/components/ui/input"
import { PasswordInput } from "@/components/ui/password-input"
import { Card, CardContent, CardHeader, CardTitle, CardFooter } from "@/components/ui/card"
import { googleSignInUrl, registerV2 } from "@/lib/api/v2/auth"
import { LegalFooter } from "@/components/legal-footer"
import { isSafeInternalPath } from "@/lib/safe-internal-path"

const MIN_PASSWORD_LENGTH = 8
const MAX_PASSWORD_LENGTH = 128

// Solo se admiten rutas internas relativas para evitar redirecciones externas
function safeNextPath(raw: string | null): string | undefined {
  return isSafeInternalPath(raw) ? raw : undefined
}

// Errores que se muestran como alerta. Cualquier otro estado (409, 400, 2xx...) cae en el panel
// neutro "Revisa tu correo" para no revelar si el correo ya existe (R-ACC-84).
function registerErrorMessage(err: unknown): string | null {
  const response = (err as { response?: { status?: number; data?: { detail?: unknown } } })?.response
  const status = response?.status
  if (status === 429) return "Demasiados intentos. Inténtalo más tarde"
  // 422 cubre el rechazo generico de dominios desechables (R-ACC-92)
  if (status === 422) {
    const detail = response?.data?.detail
    return typeof detail === "string" ? detail : "Revisa los datos del formulario"
  }
  // Sin respuesta o error de servidor: el servicio no esta disponible (R-ACC-91)
  if (status === undefined || status >= 500) return "El servicio no está disponible. Inténtalo más tarde"
  return null
}

function RegisterForm() {
  const searchParams = useSearchParams()
  const nextPath = safeNextPath(searchParams.get("next"))

  const [firstName, setFirstName] = useState("")
  const [lastName, setLastName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState("")
  const [submitted, setSubmitted] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError("")

    if (!acceptTerms) {
      setError("Debes aceptar los términos de uso y la política de privacidad")
      return
    }
    if (password.length < MIN_PASSWORD_LENGTH || password.length > MAX_PASSWORD_LENGTH) {
      setError(`La contraseña debe tener entre ${MIN_PASSWORD_LENGTH} y ${MAX_PASSWORD_LENGTH} caracteres`)
      return
    }

    setIsLoading(true)
    try {
      await registerV2({
        email: email.trim(),
        password,
        first_name: firstName.trim(),
        last_name: lastName.trim(),
      })
      setSubmitted(true)
    } catch (err) {
      const message = registerErrorMessage(err)
      if (message) {
        setError(message)
      } else {
        // Mismo panel neutro que en exito (409 y resto de estados) para no revelar si el correo existe
        setSubmitted(true)
      }
    } finally {
      setIsLoading(false)
    }
  }

  const loginHref = nextPath ? `/login?next=${encodeURIComponent(nextPath)}` : "/login"

  if (submitted) {
    return (
      <div className="text-center py-4 space-y-4">
        <div className="flex justify-center">
          <div className="p-3 bg-emerald-100 rounded-full text-emerald-600">
            <MailCheck className="h-10 w-10" />
          </div>
        </div>
        <p className="text-sm text-slate-700">
          Revisa tu correo: si el correo es válido y no estaba registrado, te hemos enviado un enlace de confirmación.
        </p>
        <Button asChild variant="outline" className="w-full">
          <Link href={loginHref}>Ir a iniciar sesión</Link>
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <Button
        type="button"
        variant="outline"
        className="w-full"
        onClick={() => {
          window.location.href = googleSignInUrl(nextPath)
        }}
      >
        <GoogleIcon />
        Continuar con Google
      </Button>

      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span className="h-px flex-1 bg-slate-200" />
        <span>o con tu correo</span>
        <span className="h-px flex-1 bg-slate-200" />
      </div>

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-2">
            <label htmlFor="first_name" className="text-sm font-medium leading-none">
              Nombre
            </label>
            <Input
              id="first_name"
              value={firstName}
              autoComplete="given-name"
              onChange={(e) => setFirstName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="last_name" className="text-sm font-medium leading-none">
              Apellido
            </label>
            <Input
              id="last_name"
              value={lastName}
              autoComplete="family-name"
              onChange={(e) => setLastName(e.target.value)}
              required
            />
          </div>
        </div>

        <div className="space-y-2">
          <label htmlFor="email" className="text-sm font-medium leading-none">
            Email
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

        <div className="space-y-2">
          <label htmlFor="password" className="text-sm font-medium leading-none">
            Contraseña
          </label>
          <PasswordInput
            id="password"
            autoComplete="new-password"
            placeholder={`Entre ${MIN_PASSWORD_LENGTH} y ${MAX_PASSWORD_LENGTH} caracteres`}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>

        <div className="flex items-start gap-2">
          <input
            id="accept_terms"
            type="checkbox"
            checked={acceptTerms}
            onChange={(e) => setAcceptTerms(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 rounded-sm border border-primary accent-primary"
            required
          />
          <label htmlFor="accept_terms" className="text-xs text-slate-600 leading-snug">
            He leído y acepto los{" "}
            <Link href="/terminos" className="underline underline-offset-4 hover:text-foreground">términos de uso</Link>{" "}
            y la{" "}
            <Link href="/privacidad" className="underline underline-offset-4 hover:text-foreground">política de privacidad</Link>.
          </label>
        </div>

        {error && (
          <div role="alert" className="text-sm text-red-500 font-medium">
            {error}
          </div>
        )}

        <Button type="submit" className="w-full" disabled={isLoading}>
          {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          {isLoading ? "Creando cuenta..." : "Crear cuenta"}
        </Button>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        ¿Ya tienes cuenta?{" "}
        <Link href={loginHref} className="underline underline-offset-4 hover:text-foreground">Inicia sesión</Link>
      </p>
    </div>
  )
}

export default function RegisterPage() {
  return (
    <div
      className="flex min-h-screen items-center justify-center px-4 bg-cover bg-center bg-no-repeat"
      style={{ backgroundImage: "url('/login-bg.png')" }}
    >
      <Card className="w-full max-w-md bg-white/95 backdrop-blur-sm shadow-xl border-slate-200">
        <CardHeader className="text-center">
          <div className="flex justify-center mb-4">
            <Image
              src="/logo.webp"
              alt="Vesotel Logo"
              width={80}
              height={80}
              priority
              className="object-contain"
              style={{ width: "auto", height: "auto" }}
            />
          </div>
          <CardTitle className="text-2xl font-bold">Crear cuenta</CardTitle>
        </CardHeader>
        <CardContent>
          <Suspense
            fallback={
              <div className="flex justify-center py-6">
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
              </div>
            }
          >
            <RegisterForm />
          </Suspense>
        </CardContent>
        <CardFooter className="flex flex-col items-center gap-2 text-xs text-muted-foreground">
          <span>Vesotel Work Management © 2026</span>
          <LegalFooter />
        </CardFooter>
      </Card>
    </div>
  )
}
