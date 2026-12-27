"use client";
export const dynamic = "force-dynamic";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Building2 } from "lucide-react";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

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
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { RateModeField } from "@/components/rate-mode-field";

import { useToast } from "@/hooks/use-toast";
import { usePermissions } from "@/hooks/use-permissions";
import { getUserRates, updateUserRates } from "@/lib/api/settings";
import { getCompany } from "@/lib/api/companies";
import { useAuth } from "@/context/AuthContext";
import { CompanyMember } from "@/lib/types";
import { TaxOverridesFields, compactTaxOverrides, exceedsMaxTaxSum } from "@/components/admin/tax-overrides-fields";
import { parseRateInputValue, normalizeTaxOverridesChange, buildExtrasFormValues, buildRateEntry, findExtrasWithoutAmount } from "@/lib/utils/rate-form";
import { ExtrasFields } from "@/components/rates/extras-fields";
import { MissingExtrasRecalcDialog } from "@/components/rates/missing-extras-recalc-dialog";
import { WorklogDefinitionsCard } from "@/components/profile/worklog-definitions-card";

const rateFormSchema = z.object({
  rates: z.record(z.coerce.number().min(0)).default({}),
  isGross: z.boolean().default(true),
  // Fracciones 0..1 o null (sin override); NaN = entrada invalida en pantalla
  taxOverrides: z.record(z.number().min(0).max(1).nullable()).default({}),
  extras: z.record(z.record(z.object({ value: z.union([z.number().min(0), z.literal("")]) }))).default({}),
});

type RateFormValues = z.infer<typeof rateFormSchema>;

export default function MyRatesPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  // Queries
  const activeCompanyId = user?.activeCompanyId;
  const { data: currentCompany } = useQuery({
    queryKey: ["company", activeCompanyId],
    queryFn: () => getCompany(activeCompanyId as string),
    enabled: Boolean(activeCompanyId),
  });
  const worklogDefinitions = currentCompany?.worklogDefinitions || {};

  const isCompanyManaged = Boolean(currentCompany?.isManaged);
  const permissions = usePermissions(currentCompany ?? null);
  const canEditRatesFor = permissions.canEditRates;
  // Manager/PA editan siempre; el worker solo si la empresa es autonoma confirmada (isManaged === false).
  // Sin empresa cargada (currentCompany undefined) el formulario es de solo lectura.
  const canEditRates =
    currentCompany !== undefined &&
    (user ? canEditRatesFor(user.id) : false) &&
    (permissions.role !== "worker" || currentCompany.isManaged === false);

  const { data: rates, isLoading: isLoadingRates } = useQuery({
    queryKey: ["rates", activeCompanyId],
    queryFn: () => getUserRates(activeCompanyId as string),
    enabled: !!activeCompanyId,
  });

  // Forms
  const rateForm = useForm<RateFormValues>({
    resolver: zodResolver(rateFormSchema),
    defaultValues: {
      rates: {},
      isGross: false,
      taxOverrides: {},
      extras: {},
    }
  });
  const { isDirty: isRateFormDirty } = rateForm.formState;
  // Issue #563 (R-TAR-17): pluses sin importe, solo aviso; no bloquea el guardado.
  const extrasWithoutAmount = findExtrasWithoutAmount(worklogDefinitions, rateForm.watch("extras"));

  // Sync rate form
  useEffect(() => {
    if (rates && rates.length > 0) {
      const member = rates[0] as CompanyMember;
      const ratesConfig = member.ratesConfig || {};

      const isGross = member.isGross === true;
      let taxOverrides: Record<string, number | null> = {};

      const shiftKeys = Object.keys(worklogDefinitions || {});
      const shiftRates: Record<string, number> = {};

      let foundTaxes = false;

      for (const key of shiftKeys) {
         const shiftData = ratesConfig[key] as any;
         if (shiftData && typeof shiftData === 'object') {
             shiftRates[key] = Number(shiftData.base_rate) || 0;
             if (!foundTaxes) {
                 if (shiftData.tax_overrides) {
                     taxOverrides = compactTaxOverrides(shiftData.tax_overrides);
                     foundTaxes = true;
                 }
             }
         } else {
             shiftRates[key] = 0;
         }
      }

      rateForm.reset({
        rates: shiftRates,
        isGross,
        taxOverrides,
        extras: buildExtrasFormValues(worklogDefinitions, ratesConfig),
      });
    } else {
      rateForm.reset({
        rates: {},
        isGross: false,
        taxOverrides: {},
      });
    }
  }, [rates, rateForm, JSON.stringify(worklogDefinitions)]);

  // Mutations
  const rateMutation = useMutation({
    mutationFn: (payload: {
      companyId: string;
      ratesConfig: Record<string, any>;
      isGross: boolean;
      existingSettings?: unknown;
      savedFormValues: RateFormValues;
    }) => {
      const { companyId, savedFormValues: _savedFormValues, ...data } = payload;
      return updateUserRates(companyId, user!.id, data);
    },
    onSuccess: (_data, variables) => {
      rateForm.reset(variables.savedFormValues);
      const pendingAfterSave = findExtrasWithoutAmount(worklogDefinitions, variables.savedFormValues.extras);
      toast({
        title: "Tarifas actualizadas correctamente",
        ...(pendingAfterSave.length > 0 && { description: `Pluses sin importe: ${pendingAfterSave.join(", ")}` }),
      });
      queryClient.invalidateQueries({ queryKey: ["rates", activeCompanyId] });
      queryClient.invalidateQueries({ queryKey: ["myCompanies"] });
    },
    onError: (error: any) => {
      toast({
        title: "Error al actualizar las tarifas",
        description: error.response?.data?.detail || "Asegúrate de que todos los valores son correctos.",
        variant: "destructive"
      });
    },
  });

  function onRateSubmit(data: RateFormValues) {
    if (!activeCompanyId) {
      toast({ title: "Por favor, selecciona una empresa activa en el menú principal primero", variant: "destructive" });
      return;
    }

    if (!canEditRates) {
      toast({
        title: "Acción no permitida",
        description: "Esta empresa está en modo gestionado. Las tarifas son administradas por la dirección.",
        variant: "destructive"
      });
      return;
    }

    if (exceedsMaxTaxSum(currentCompany?.taxConfig, data.taxOverrides)) {
      toast({
        title: "Error de validación",
        description: "La suma efectiva de impuestos no puede superar el 100%.",
        variant: "destructive"
      });
      return;
    }

    const member = rates && rates.length > 0 ? (rates[0] as CompanyMember) : null;
    const existingRatesConfig = member?.ratesConfig ? { ...member.ratesConfig } : {};

    const ratesConfig: Record<string, any> = { ...existingRatesConfig };
    const normalizedRates: Record<string, number> = {};
    const normalizedTaxOverrides = compactTaxOverrides(data.taxOverrides ?? {});
    const shiftKeys = Object.keys(worklogDefinitions || {});

    for (const key of shiftKeys) {
        const baseRate = Number(data.rates[key]) || 0;
        normalizedRates[key] = baseRate;
        ratesConfig[key] = buildRateEntry({
            existingEntry: existingRatesConfig[key],
            baseRate,
            taxOverrides: normalizedTaxOverrides,
            formExtras: data.extras?.[key],
        });
    }

    const payload = {
      companyId: activeCompanyId,
      ratesConfig,
      isGross: data.isGross,
      existingSettings: member?.settings,
      savedFormValues: {
        rates: normalizedRates,
        isGross: data.isGross,
        taxOverrides: normalizedTaxOverrides,
        extras: buildExtrasFormValues(worklogDefinitions, ratesConfig),
      },
    };

    rateMutation.mutate(payload);
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-4 md:gap-8 md:p-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="min-w-0 font-semibold text-lg md:text-2xl">Mis tarifas</h1>
      </div>

      {!activeCompanyId ? (
        <p className="text-sm text-muted-foreground">Selecciona una empresa para ver tus tarifas.</p>
      ) : isLoadingRates ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-8 w-8 animate-spin" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6">
          {/* Rates Section */}
          <Card>
            <CardHeader>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <CardTitle>Tarifas de la empresa</CardTitle>
                  <CardDescription>
                    {canEditRates
                      ? "Gestiona tus tarifas para la empresa activa."
                      : "Consulta las tarifas fijadas por la dirección (Modo gestionado)."}
                  </CardDescription>
                </div>
                {isCompanyManaged && (
                  <Badge variant="secondary" className="bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                    Modo gestionado
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent>
              {currentCompany && (
                <div className="mb-6 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                  <div className="flex min-w-0 items-center gap-2">
                    <Building2 className="h-5 w-5 shrink-0 text-slate-700" />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-600">Empresa activa:</p>
                      <p className="break-words text-lg font-bold text-slate-900">{currentCompany.name}</p>
                    </div>
                  </div>
                  {isCompanyManaged && (
                    <Badge variant="outline" className="border-amber-300 text-amber-700 dark:text-amber-300">
                      Tarifas fijadas por empresa
                    </Badge>
                  )}
                </div>
              )}

              {isCompanyManaged && !canEditRates && (
                <div className="mb-6 p-4 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-lg text-sm text-amber-800 dark:text-amber-200">
                  La administración de esta empresa gestiona directamente los convenios y tarifas. Los valores mostrados a continuación son exclusivamente de consulta.
                </div>
              )}

              {canEditRates && extrasWithoutAmount.length > 0 && (
                <div role="alert" data-testid="extras-missing-warning" className="mb-6 p-4 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-lg text-sm text-amber-800 dark:text-amber-200">
                  {`Pluses sin importe: ${extrasWithoutAmount.join(", ")}`}
                </div>
              )}

              {canEditRates && user && activeCompanyId && (
                <div className="mb-6">
                  <MissingExtrasRecalcDialog
                    companyId={activeCompanyId}
                    userId={user.id}
                    worklogDefinitions={worklogDefinitions}
                  />
                </div>
              )}

              <Form {...rateForm}>
                <form className="space-y-8" onSubmit={rateForm.handleSubmit(onRateSubmit)}>
                  <fieldset disabled={!canEditRates} className="min-w-0 space-y-8">
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      {Object.entries(worklogDefinitions || {}).map(([key, def]: [string, any]) => (
                        <FormField
                          key={key}
                          control={rateForm.control}
                          name={`rates.${key}`}
                          render={({ field }) => (
                            <FormItem>
                              <FormLabel>Tarifa para {def.label} (€)</FormLabel>
                              <FormControl>
                                <Input
                                  type="number"
                                  step="0.01"
                                  disabled={!canEditRates}
                                  {...field}
                                  value={field.value ?? ""}
                                  onChange={e => field.onChange(parseRateInputValue(e.target.value, undefined))}
                                />
                              </FormControl>
                              {def.unit === "days" ? (
                                <FormDescription>Se calculará por día</FormDescription>
                              ) : def.unit === "fixed" ? (
                                <FormDescription>Se calculará por evento fijo</FormDescription>
                              ) : (
                                <FormDescription>Se calculará por hora</FormDescription>
                              )}
                              <FormMessage />
                            </FormItem>
                          )}
                        />
                      ))}
                      {Object.entries(worklogDefinitions || {}).filter(([, def]: [string, any]) => def.options?.length).map(([key, def]: [string, any]) => (
                        <FormField
                          key={`extras-${key}`}
                          control={rateForm.control}
                          name={`extras.${key}`}
                          render={({ field }) => (
                            def.options?.length ? (
                              <div className="md:col-span-2 space-y-1">
                                <p className="text-sm font-medium">Pluses de {def.label}</p>
                                <ExtrasFields
                                  idPrefix={key}
                                  options={def.options}
                                  unit={def.unit}
                                  value={field.value}
                                  onChange={field.onChange}
                                  disabled={!canEditRates}
                                />
                              </div>
                            ) : <></>
                          )}
                        />
                      ))}
                      {Object.keys(worklogDefinitions || {}).length === 0 && (
                        <div className="md:col-span-2 text-center p-4 text-muted-foreground border rounded-md">
                          La empresa no ha definido tipos de turnos todavía.
                        </div>
                      )}
                    </div>

                    <div className="space-y-4 border-t pt-4">
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0 space-y-0.5">
                          <h3 className="text-base font-semibold">Configuración de Impuestos</h3>
                          <p className="text-sm text-muted-foreground">Configura las retenciones para tus tarifas.</p>
                        </div>
                        <FormField
                          control={rateForm.control}
                          name="isGross"
                          render={({ field }) => (
                            <FormItem className="min-w-0 space-y-0">
                              <RateModeField
                                isGross={field.value}
                                onChange={field.onChange}
                                disabled={!canEditRates}
                              />
                            </FormItem>
                          )}
                        />
                      </div>

                      {rateForm.watch("isGross") && (
                        <FormField
                          control={rateForm.control}
                          name="taxOverrides"
                          render={({ field }) => (
                            <FormItem>
                              <TaxOverridesFields
                                companyTaxConfig={currentCompany?.taxConfig || {}}
                                value={field.value || {}}
                                onChange={(next) => field.onChange(normalizeTaxOverridesChange(next, currentCompany?.taxConfig))}
                                disabled={!canEditRates}
                                isManaged={isCompanyManaged}
                                allowAddCustom={!isCompanyManaged && canEditRates}
                              />
                              <FormMessage />
                            </FormItem>
                          )}
                        />

                      )}
                    </div>
                  </fieldset>

                  {canEditRates && (
                    <Button className="min-h-11" disabled={rateMutation.isPending || !isRateFormDirty} type="submit">
                      {rateMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      Guardar tarifas
                    </Button>
                  )}
                </form>
              </Form>
            </CardContent>
          </Card>

          {/* Tipos de turno y pluses (#466, #556): despues de las tarifas, en un desplegable */}
          {currentCompany && permissions.canEditWorklogDefinitions && (
            <WorklogDefinitionsCard
              key={currentCompany.id}
              companyId={currentCompany.id}
              worklogDefinitions={worklogDefinitions}
            />
          )}
        </div>
      )}
    </div>
  );
}
