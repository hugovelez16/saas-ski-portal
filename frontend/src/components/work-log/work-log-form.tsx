import React, { useState, useEffect } from 'react';
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar-rac";
import { RangeCalendar } from "@/components/ui/calendar-rac";
import { Calendar as CalendarIcon } from "lucide-react";
import { format, parseISO } from "date-fns";
import { es } from 'date-fns/locale';
import { cn } from "@/lib/utils";
import { parseDate } from "@internationalized/date";
import type { DateValue } from "react-aria-components";
import type { WorkLogCreate } from "@/lib/types";
import { useAuth } from "@/context/AuthContext";
import { defaultPlusQuantity, getActiveWorklogDefinitions, getWorklogTypeLabel, normalizeWorklogOptions } from "@/lib/worklog-definitions";
import type { WorkLogFormErrors } from "@/lib/work-log-form-validation";

import {
    Select,
    SelectContent,
    SelectItem,
    SelectTrigger,
    SelectValue,
} from "@/components/ui/select";

interface WorkLogFormProps {
    formData: Partial<WorkLogCreate>;
    setFormData: React.Dispatch<React.SetStateAction<Partial<WorkLogCreate>>>;
    logType: string;
    setLogType: (type: string) => void;
    companies: any[];
    hideCompanySelector?: boolean;
    editingType?: string;
    // Issue #554 (R-TAR-18): rates_config del miembro, por tipo: { base_rate, extras: { [plus]: { value } } }.
    // Sin dato (undefined o null) no se avisa de plus sin importe.
    ratesConfig?: Record<string, any> | null;
    // Issue #561: errores de obligatorios por campo (solo se muestran tras intentar guardar).
    errors?: WorkLogFormErrors;
    // Issue #561: se llama solo cuando el usuario elige tipo a mano, no con el tipo por defecto.
    onTypePicked?: () => void;
}

export function WorkLogForm({ formData, setFormData, logType, setLogType, companies, hideCompanySelector, editingType, ratesConfig, errors, onTypePicked }: WorkLogFormProps) {
    const [isCalendarOpen, setIsCalendarOpen] = useState(false);
    const { user } = useAuth();

    const selectedCompany = companies.find(c => c.id === formData.companyId);

    const worklogDefinitions: Record<string, any> = React.useMemo(
        () => getActiveWorklogDefinitions(selectedCompany?.worklogDefinitions, editingType),
        [selectedCompany?.worklogDefinitions, editingType],
    );
    const hasTypes = Object.keys(worklogDefinitions).length > 0;

    const currentDefinition = worklogDefinitions[logType] || null;

    useEffect(() => {
        if (companies.length > 0 && !formData.companyId) {
            // SaaS Context Driven: Always prefer active company from JWT context
            const targetId = user?.activeCompanyId || companies[0].id;

            if (targetId) {
                setFormData(prev => ({ ...prev, companyId: targetId }));
            }
        }
    }, [companies, formData.companyId, user?.activeCompanyId, setFormData]);

    // Ensure valid logType when company changes or mounts
    useEffect(() => {
        const availableKeys = Object.keys(worklogDefinitions);
        if (availableKeys.length > 0 && (!logType || !availableKeys.includes(logType))) {
            // Antes el estado inicial era "particular": se conserva como preseleccion si existe
            setLogType(availableKeys.includes('particular') ? 'particular' : availableKeys[0]);
        }
    }, [worklogDefinitions, logType, setLogType]);

    // Reset extra boolean fields when type changes so we don't bleed options between shift types
    useEffect(() => {
        setFormData(prev => {
            const next = { ...prev, arrivesPrior: false, hasNight: false, hasCoordination: false };
            if (currentDefinition?.unit === 'fixed') {
                next.startTime = null;
                next.endTime = null;
            }
            return next;
        });
    }, [logType, setFormData, currentDefinition]);

    const handleCompanyChange = (value: string) => {
        setFormData(prev => ({ ...prev, companyId: value }));
    };

    const handleDateChange = (field: 'date' | 'startDate' | 'endDate', value: DateValue) => {
        if (value) {
            setFormData(prev => ({ ...prev, [field]: value.toString() }));
        }
    };

    const handleRangeChange = (range: { start: DateValue, end: DateValue } | null) => {
        if (range) {
            setFormData(prev => ({
                ...prev,
                startDate: range.start.toString(),
                endDate: range.end.toString()
            }));
            if (range.end) {
                setIsCalendarOpen(false);
            }
        }
    };

    const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
        const { name, value } = e.target;
        setFormData(prev => ({ ...prev, [name]: value }));
    };

    const handleSwitchChange = (name: keyof WorkLogCreate, checked: boolean) => {
        setFormData(prev => ({ ...prev, [name]: checked }));
    };

    // Pluses del tipo de turno; la API puede devolver cadenas u objetos { name, per_unit }.
    const pluses = normalizeWorklogOptions(currentDefinition?.options);

    const isRange = currentDefinition?.unit === "days"; // unidad en dias: el turno es un rango de fechas
    const isFixed = currentDefinition?.unit === "fixed";

    return (
        <div className="grid gap-4 py-4">
            {!hideCompanySelector && (!user?.activeCompanyId || user?.isPlatformAdmin) && (
                <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                    <Label className="text-left sm:text-right">Empresa</Label>
                    <Select value={formData.companyId} onValueChange={handleCompanyChange}>
                        <SelectTrigger className="w-full sm:col-span-3">
                            <SelectValue placeholder="Selecciona una empresa" />
                        </SelectTrigger>
                        <SelectContent>
                            {companies.filter(c => c.id).map((c) => (
                                <SelectItem key={c.id} value={c.id}>
                                    <span data-sensitive>{c.name}</span>
                                </SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                </div>
            )}

            {!hasTypes && (
                <p className="text-sm text-muted-foreground">Tu empresa aún no tiene tipos de turno</p>
            )}

            {hasTypes && (
            <>
                <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                    <Label className="text-left sm:text-right">Tipo</Label>
                    <RadioGroup
                        value={logType}
                        className="sm:col-span-3 flex gap-4"
                        onValueChange={(value) => {
                            setLogType(value);
                            onTypePicked?.();
                        }}
                    >
                        {Object.entries(worklogDefinitions).map(([key, def]: [string, any]) => (
                            <div key={key} className="flex items-center space-x-2">
                                <RadioGroupItem value={key} id={`type_${key}`} />
                                <Label htmlFor={`type_${key}`}>{getWorklogTypeLabel(worklogDefinitions, key)}</Label>
                            </div>
                        ))}
                    </RadioGroup>
                </div>

            {!isRange ? (
                <>
                    <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                        <Label htmlFor="date" className="text-left sm:text-right">Fecha</Label>
                        <Popover open={isCalendarOpen} onOpenChange={setIsCalendarOpen}>
                            <PopoverTrigger asChild>
                                <Button
                                    variant={"outline"}
                                    aria-invalid={errors?.date ? true : undefined}
                                    aria-describedby={errors?.date ? "date-error" : undefined}
                                    className={cn("w-full sm:col-span-3 justify-start text-left font-normal truncate", !formData.date && "text-muted-foreground")}
                                >
                                    <CalendarIcon className="mr-2 h-4 w-4 flex-shrink-0" />
                                    {formData.date ? format(new Date(formData.date), "PPP", { locale: es }) : <span>Elige una fecha</span>}
                                </Button>
                            </PopoverTrigger>
                            <PopoverContent className="w-auto p-0">
                                <Calendar
                                    value={formData.date ? parseDate(formData.date) : undefined as any}
                                    onChange={(d: any) => { handleDateChange('date', d); setIsCalendarOpen(false); }}
                                />
                            </PopoverContent>
                        </Popover>
                        {errors?.date && (
                            <p id="date-error" role="alert" className="text-xs text-destructive sm:col-span-3 sm:col-start-2">{errors.date}</p>
                        )}
                    </div>
                    {!isFixed && (
                        <>
                            <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                                <Label htmlFor="startTime" className="text-left sm:text-right">Hora de inicio</Label>
                                <Input
                                    id="startTime"
                                    name="startTime"
                                    type="time"
                                    className="w-full sm:col-span-3"
                                    value={formData.startTime || ''}
                                    onChange={handleInputChange}
                                    aria-invalid={errors?.startTime ? true : undefined}
                                    aria-describedby={errors?.startTime ? "startTime-error" : undefined}
                                />
                                {errors?.startTime && (
                                    <p id="startTime-error" role="alert" className="text-xs text-destructive sm:col-span-3 sm:col-start-2">{errors.startTime}</p>
                                )}
                            </div>
                            <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                                <Label htmlFor="endTime" className="text-left sm:text-right">Hora de fin</Label>
                                <Input
                                    id="endTime"
                                    name="endTime"
                                    type="time"
                                    className="w-full sm:col-span-3"
                                    value={formData.endTime || ''}
                                    onChange={handleInputChange}
                                    aria-invalid={errors?.endTime ? true : undefined}
                                    aria-describedby={errors?.endTime ? "endTime-error" : undefined}
                                />
                                {errors?.endTime && (
                                    <p id="endTime-error" role="alert" className="text-xs text-destructive sm:col-span-3 sm:col-start-2">{errors.endTime}</p>
                                )}
                            </div>
                        </>
                    )}
                </>
            ) : (
                <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                    <Label className="text-left sm:text-right">Rango de fechas</Label>
                    <Popover open={isCalendarOpen} onOpenChange={setIsCalendarOpen}>
                        <PopoverTrigger asChild>
                            <Button
                                variant={"outline"}
                                aria-invalid={errors?.range ? true : undefined}
                                aria-describedby={errors?.range ? "range-error" : undefined}
                                className={cn("w-full sm:col-span-3 justify-start text-left font-normal truncate", (!formData.startDate || !formData.endDate) && "text-muted-foreground")}
                            >
                                <CalendarIcon className="mr-2 h-4 w-4 flex-shrink-0" />
                                {formData.startDate && formData.endDate ? (
                                    <>
                                        {format(parseISO(formData.startDate), "PPP", { locale: es })} -{" "}
                                        {format(parseISO(formData.endDate), "PPP", { locale: es })}
                                    </>
                                ) : (
                                    <span>Selecciona un rango</span>
                                )}
                            </Button>
                        </PopoverTrigger>
                        <PopoverContent className="w-auto p-0" align="start">
                            <RangeCalendar
                                value={formData.startDate && formData.endDate ? { start: parseDate(formData.startDate), end: parseDate(formData.endDate) } : null as any}
                                onChange={(range: any) => handleRangeChange(range)}
                            />
                        </PopoverContent>
                    </Popover>
                    {errors?.range && (
                        <p id="range-error" role="alert" className="text-xs text-destructive sm:col-span-3 sm:col-start-2">{errors.range}</p>
                    )}
                </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-4 items-center gap-2 sm:gap-4">
                <Label htmlFor="description" className="text-left sm:text-right">Descripción</Label>
                <Input
                    id="description"
                    name="description"
                    className="w-full sm:col-span-3"
                    value={formData.description || ''}
                    onChange={handleInputChange}
                    placeholder="Descripción general"
                />
            </div>

            {pluses.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-4 items-start gap-2 sm:gap-4">
                    <Label className="text-left sm:text-right pt-0 sm:pt-2">Pluses</Label>
                    <div className="sm:col-span-3 space-y-2">
                        {pluses.map(({ name: optionName, per_unit: perUnit }) => {
                            // Issue #554 (R-TAR-18): plus marcado sin importe en la tarifa del tipo; no se suma al turno.
                            const sinImporte = ratesConfig != null
                                && formData.extraData?.opciones?.[optionName] === true
                                && ratesConfig[logType]?.extras?.[optionName]?.value == null;
                            // Issue #548: los pluses por unidad activados tienen cantidad editable.
                            const muestraCantidad = perUnit && formData.extraData?.opciones?.[optionName] === true;
                            return (
                                <div key={optionName} className="flex items-center space-x-2">
                                    <Switch
                                        id={`opt_${optionName}`}
                                        checked={formData.extraData?.opciones?.[optionName] || false}
                                        onCheckedChange={(checked) => {
                                            setFormData(prev => {
                                                const cantidades = { ...(prev.extraData?.cantidades || {}) };
                                                if (!checked) delete cantidades[optionName];
                                                return {
                                                    ...prev,
                                                    extraData: {
                                                        ...(prev.extraData || {}),
                                                        opciones: {
                                                            ...(prev.extraData?.opciones || {}),
                                                            [optionName]: checked
                                                        },
                                                        cantidades
                                                    }
                                                };
                                            });
                                        }}
                                    />
                                    <div className="flex flex-wrap items-baseline gap-x-2">
                                        <Label htmlFor={`opt_${optionName}`}>{optionName}</Label>
                                        {sinImporte && (
                                            <p className="text-xs text-amber-700">este plus no tiene importe en tu tarifa</p>
                                        )}
                                    </div>
                                    {muestraCantidad && (
                                        <Input
                                            type="number"
                                            min={0}
                                            max={1000}
                                            step="any"
                                            inputMode="decimal"
                                            aria-label={`Cantidad de ${optionName}`}
                                            className="ml-auto h-8 w-24"
                                            value={formData.extraData?.cantidades?.[optionName]
                                                ?? defaultPlusQuantity(currentDefinition?.unit, formData)}
                                            onChange={(e) => {
                                                const raw = e.target.value;
                                                const numero = Number(raw);
                                                setFormData(prev => {
                                                    const cantidades = { ...(prev.extraData?.cantidades || {}) };
                                                    if (raw === "") {
                                                        delete cantidades[optionName];
                                                    } else if (Number.isFinite(numero)) {
                                                        cantidades[optionName] = numero;
                                                    }
                                                    return {
                                                        ...prev,
                                                        extraData: { ...(prev.extraData || {}), cantidades }
                                                    };
                                                });
                                            }}
                                        />
                                    )}
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}
            </>
            )}
        </div>
    );
}

