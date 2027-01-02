"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { AuthShell } from "@/components/auth/auth-shell"
import { Loader2, MailCheck } from "lucide-react"
import Link from "next/link"
import { forgotPassword } from "@/lib/api/users"
import { formatErrorDetail } from "@/lib/api"
import { LegalFooter } from "@/components/legal-footer"

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("")
  const [isLoading, setIsLoading] = useState(false)
  const [isSubmitted, setIsSubmitted] = useState(false)
  const [error, setError] = useState("")

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsLoading(true)
    setError("")

    try {
      await forgotPassword(email)
      setIsSubmitted(true)
    } catch (err: any) {
      setError(formatErrorDetail(err.response?.data?.detail) || "Ha ocurrido un error al procesar tu solicitud.")
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <AuthShell
      title="Recuperar Contraseña"
      description="Introduce tu correo electrónico y te enviaremos un enlace para restablecer tu contraseña."
      backHref="/login"
      footer={
        <>
          <Link href="/login" className="inline-flex min-h-11 items-center underline underline-offset-4 hover:text-foreground">
            Volver a iniciar sesión
          </Link>
          <LegalFooter />
        </>
      }
    >
          {!isSubmitted ? (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-2">
                <label htmlFor="email" className="text-sm font-medium leading-none">
                  Correo Electrónico
                </label>
                <Input
                  id="email"
                  type="email"
                  placeholder="ejemplo@vesotel.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              {error && (
                <div className="text-sm text-red-500 font-medium">
                  {error}
                </div>
              )}
              <Button type="submit" className="w-full" disabled={isLoading}>
                {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {isLoading ? "Enviando..." : "Enviar enlace de recuperación"}
              </Button>
            </form>
          ) : (
            <div className="text-center py-6 space-y-4">
              <div className="flex justify-center">
                <div className="p-3 bg-green-100 rounded-full text-green-600">
                  <MailCheck className="h-10 w-10" />
                </div>
              </div>
              <h3 className="text-lg font-semibold text-slate-900">Enlace Enviado</h3>
              <p className="text-sm text-muted-foreground">
                Si el correo electrónico <strong data-selectable>{email}</strong> está registrado, habrás recibido un enlace para restablecer tu contraseña en unos minutos.
              </p>
            </div>
          )}
    </AuthShell>
  )
}
