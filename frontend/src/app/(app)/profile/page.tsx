"use client";
export const dynamic = "force-dynamic";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2, Building2, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { TwoFactorCard } from "@/components/auth/two-factor-card";
import { CalendarFeedSettings } from "@/components/calendar-feed/calendar-feed-settings";
import { AdminNotificationPreferences } from "@/components/push/admin-notification-preferences";
import { PushPreferences } from "@/components/push/push-preferences";
import { PushSettings } from "@/components/push/push-settings";
import { ScopeSelectionDialog } from "@/components/auth/scope-selection-dialog";
import { LegalFooter } from "@/components/legal-footer";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";

import { useToast } from "@/hooks/use-toast";
import { guardedNavigate } from "@/components/unsaved-changes-guard";
import { useUnsavedChanges } from "@/hooks/use-unsaved-changes";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import { getCompany } from "@/lib/api/companies";
import { updateMe, changePassword, requestPasswordSetupEmail } from "@/lib/api/users";
import { useAuth } from "@/context/AuthContext";

// User Info Form
const userFormSchema = z.object({
  firstName: z.string().min(2, "El nombre debe tener al menos 2 caracteres."),
  lastName: z.string().min(2, "El apellido debe tener al menos 2 caracteres."),
});

const passwordSchema = z.object({
  current_password: z.string().min(1, "La contraseña actual es obligatoria."),
  new_password: z.string().min(6, "La nueva contraseña debe tener al menos 6 caracteres."),
  confirm_password: z.string().min(6, "La confirmación debe tener al menos 6 caracteres."),
}).refine((data) => data.new_password === data.confirm_password, {
  message: "Las contraseñas no coinciden.",
  path: ["confirm_password"],
});

export default function ProfilePage() {
  const { user, checkAuth } = useAuth();
  const router = useRouter();
  const { toast } = useToast();
  // Issue #327: en el shell movil el cierre de sesion vive en la hoja "Más".
  const isMobileLayout = useMobileLayout();
  // Issue #557: "Cambiar de empresa" sale de la hoja "Más" y vive aqui en el movil.
  const [isScopeDialogOpen, setIsScopeDialogOpen] = useState(false);
  const hasPassword = user?.hasPassword !== false;
  const [passwordSetupSent, setPasswordSetupSent] = useState(false);
  // Queries
  const activeCompanyId = user?.activeCompanyId;
  const { data: currentCompany } = useQuery({
    queryKey: ["company", activeCompanyId],
    queryFn: () => getCompany(activeCompanyId as string),
    enabled: Boolean(activeCompanyId),
  });
  const activeCompanyName = currentCompany?.name?.trim() || "esta empresa";

  // Forms
  const userForm = useForm({
    resolver: zodResolver(userFormSchema),
    defaultValues: {
      firstName: user?.firstName || "",
      lastName: user?.lastName || "",
    }
  });

  const passwordForm = useForm({
    resolver: zodResolver(passwordSchema),
    defaultValues: {
      current_password: "",
      new_password: "",
      confirm_password: "",
    }
  });

  // Issue #547: leer isDirty en el render suscribe el formState de react-hook-form.
  const userDirty = userForm.formState.isDirty;
  const passwordDirty = passwordForm.formState.isDirty;
  useUnsavedChanges(userDirty || passwordDirty);

  // Sync user form
  useEffect(() => {
    if (user) {
      userForm.reset({
        firstName: user.firstName || "",
        lastName: user.lastName || "",
      });
    }
    setPasswordSetupSent(false);
  }, [user?.id, userForm]);

  // Mutations
  const userMutation = useMutation({
    mutationFn: (values: { firstName: string; lastName: string }) => updateMe(values),
    onSuccess: async (_data, values) => {
      userForm.reset(values, { keepValues: true });
      await checkAuth();
      toast({ title: "Perfil actualizado" });
    },
    onError: () => toast({ title: "No se pudo actualizar el perfil", variant: "destructive" }),
  });

  const passwordMutation = useMutation({
    mutationFn: (values: any) => changePassword({
      current_password: values.current_password,
      new_password: values.new_password
    }),
    onSuccess: () => {
      toast({ title: "Contraseña actualizada correctamente" });
      passwordForm.reset();
    },
    onError: (error: any) => {
      toast({
        title: "No se pudo actualizar la contraseña",
        description: error.response?.data?.detail || "Revisa que la contraseña actual sea correcta.",
        variant: "destructive"
      });
    },
  });

  const passwordSetupMutation = useMutation({
    mutationFn: () => requestPasswordSetupEmail(),
    onSuccess: () => {
      setPasswordSetupSent(true);
      toast({
        title: "Enlace enviado",
        description: "Revisa tu correo para crear tu primera contraseña.",
      });
    },
    onError: (error: any) => {
      toast({
        title: "No se pudo enviar el enlace",
        description: error.response?.data?.detail || "Inténtalo de nuevo más tarde.",
        variant: "destructive",
      });
    },
  });

  function onUserSubmit(data: { firstName: string; lastName: string }) {
    userMutation.mutate(data);
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-4 md:gap-8 md:p-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="min-w-0 font-semibold text-lg md:text-2xl">Perfil</h1>
        {!isMobileLayout && (
          <Button variant="outline" className="min-h-11 w-full sm:w-auto" onClick={() => guardedNavigate(router, "/login")}>
            Cerrar sesión
          </Button>
        )}
        {isMobileLayout && (
          <Button
            variant="outline"
            className="min-h-11 w-full"
            title="Cambiar de empresa"
            aria-label="Cambiar de empresa"
            onClick={() => setIsScopeDialogOpen(true)}
          >
            <Building2 className="mr-2 h-4 w-4" aria-hidden="true" />
            Cambiar de empresa
          </Button>
        )}
      </div>
      {isMobileLayout && <ScopeSelectionDialog open={isScopeDialogOpen} onOpenChange={setIsScopeDialogOpen} />}

      <div className="min-w-0 space-y-8 md:space-y-10">
        <section aria-labelledby="profile-account-heading" className="min-w-0 space-y-4">
          <div className="min-w-0 space-y-1 border-b border-slate-200 pb-3">
            <div className="flex flex-wrap items-center gap-2">
              <User className="h-5 w-5 shrink-0 text-slate-700" aria-hidden="true" />
              <h2
                id="profile-account-heading"
                className="min-w-0 break-words text-lg font-semibold text-slate-900 md:text-xl"
              >
                Mi cuenta
              </h2>
              <Badge variant="secondary" className="bg-slate-100 text-slate-700">
                Todas tus empresas
              </Badge>
            </div>
            <p className="text-sm text-muted-foreground">
              Tus datos personales, tu contraseña y los dispositivos con avisos. Son los mismos en todas tus empresas.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-6">
            {/* User Info Section */}
            <Card>
              <CardHeader>
                <CardTitle>Datos personales</CardTitle>
                <CardDescription>Actualiza tus datos personales.</CardDescription>
              </CardHeader>
              <CardContent>
                <Form {...userForm}>
                  <form onSubmit={userForm.handleSubmit(onUserSubmit)} className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <FormField
                  control={userForm.control}
                  name="firstName"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Nombre</FormLabel>
                      <FormControl>
                        <Input {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <FormField
                  control={userForm.control}
                  name="lastName"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Apellidos</FormLabel>
                      <FormControl>
                        <Input {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <div className="md:col-span-2">
                  <Button type="submit" className="min-h-11" disabled={!userDirty || userMutation.isPending}>
                    {userMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Guardar datos
                  </Button>
                </div>
              </form>
            </Form>
          </CardContent>
        </Card>

        {/* Password Change / First Password Setup Section */}
        <Card>
          <CardHeader>
            <CardTitle>{hasPassword ? "Cambiar contraseña" : "Crear contraseña"}</CardTitle>
            <CardDescription>
              {hasPassword
                ? "Usa una contraseña larga y aleatoria para mantener tu cuenta segura."
                : "Actualmente inicias sesión con Google y no tienes una contraseña propia. Para crear tu primera contraseña de forma segura, te enviaremos un enlace de confirmación a tu correo."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {hasPassword ? (
              <Form {...passwordForm}>
                <form onSubmit={passwordForm.handleSubmit((data) => passwordMutation.mutate(data))} className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <FormField
                    control={passwordForm.control}
                    name="current_password"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Contraseña actual</FormLabel>
                        <FormControl>
                          <Input type="password" placeholder="******" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <div className="hidden md:block"></div> {/* Spacer */}

                  <FormField
                    control={passwordForm.control}
                    name="new_password"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Nueva contraseña</FormLabel>
                        <FormControl>
                          <Input type="password" placeholder="******" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={passwordForm.control}
                    name="confirm_password"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Confirmar nueva contraseña</FormLabel>
                        <FormControl>
                          <Input type="password" placeholder="******" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <div className="md:col-span-2">
                    <Button type="submit" className="min-h-11" disabled={!passwordDirty || passwordMutation.isPending} variant="outline">
                      {passwordMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      Actualizar contraseña
                    </Button>
                  </div>
                </form>
              </Form>
            ) : (
              <div className="space-y-4">
                {user?.email && (
                  <p className="text-sm text-muted-foreground">
                    Cuenta: <span className="font-medium text-foreground" data-selectable>{user.email}</span>
                  </p>
                )}
                {passwordSetupSent && (
                  <div data-selectable className="rounded-md border border-green-200 bg-green-50 p-3 text-sm text-green-800">
                    Te hemos enviado un enlace a {user?.email}. Ábrelo para elegir tu contraseña (caduca en 30 minutos).
                  </div>
                )}
                <Button
                  type="button"
                  variant="outline"
                  className="min-h-11"
                  disabled={passwordSetupMutation.isPending || Boolean(user?.isReadOnlyView)}
                  onClick={() => passwordSetupMutation.mutate()}
                >
                  {passwordSetupMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                  {passwordSetupSent ? "Reenviar enlace" : "Enviar enlace para crear contraseña"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

            {/* Two-Factor Authentication Section */}
            <TwoFactorCard />

            {/* Notificaciones push (issue #96); sin escritura en suplantacion (#517, R-ACC-66, R-ACC-101) */}
            {!user?.isReadOnlyView && (
              <Card>
                <CardHeader>
                  <CardTitle>Notificaciones</CardTitle>
                  <CardDescription>
                    Este dispositivo recibe avisos de tu cuenta.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <PushSettings />
                </CardContent>
              </Card>
            )}

            {/* Avisos de plataforma del administrador (issue #468); se oculta para el resto de roles */}
            <AdminNotificationPreferences />
          </div>
        </section>

        {activeCompanyId && (
          <section
            aria-labelledby="profile-company-heading"
            className="min-w-0 space-y-4 border-t border-slate-200 pt-6 md:pt-8"
          >
            <div className="min-w-0 space-y-1 rounded-lg border border-slate-200 border-l-4 border-l-slate-900 bg-white px-4 py-3 shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Building2 className="h-5 w-5 shrink-0 text-slate-900" aria-hidden="true" />
                <h2
                  id="profile-company-heading"
                  className="min-w-0 break-words text-lg font-semibold text-slate-900 md:text-xl"
                >
                  En {activeCompanyName}
                </h2>
                <Badge variant="secondary" className="bg-slate-100 text-slate-700">
                  Solo esta empresa
                </Badge>
              </div>
              <p className="text-sm text-muted-foreground">
                Solo se aplica a esta empresa. Estos ajustes cambian al cambiar de empresa.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-6">
              {/* Preferencias de avisos push (issue #99) */}
              {user && !user.isReadOnlyView && (
                <Card>
                  <CardHeader>
                    <CardTitle>Preferencias de avisos</CardTitle>
                    <CardDescription>
                      Elige qué avisos recibes de {activeCompanyName}.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <PushPreferences companyId={activeCompanyId} userId={user.id} />
                  </CardContent>
                </Card>
              )}

              <CalendarFeedSettings companyName={currentCompany?.name} />
            </div>
          </section>
        )}
      </div>

      <div className="border-t border-slate-200 pt-4">
        <LegalFooter />
      </div>
    </div>
  );
}
