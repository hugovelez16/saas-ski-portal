"use client";

import React, { useState, useMemo, useEffect, useRef } from 'react';
import { format } from "date-fns";
import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
    DialogClose
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { PlusCircle, Loader2, RefreshCw } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import type { WorkLog, WorkLogCreate, WorkLogBulkCreate, WorkLogRecalculatePreview } from "@/lib/types";
import { notifyWorkLogWarnings } from "@/lib/work-log-warnings";
import { hasActiveWorklogTypes } from "@/lib/worklog-definitions";
import { createWorkLog, createWorkLogBulk, previewWorkLogRecalculation, updateWorkLog } from "@/lib/api/v2/work-logs";
import { WorkLogForm } from "./work-log-form";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { X } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Input } from "@/components/ui/input";
import { RecalculateConfirmDialog } from "./recalculate-confirm-dialog";
import { validateWorkLogForm, type WorkLogFormErrors } from "@/lib/work-log-form-validation";
import { useWorkLogDefaults, type UseWorkLogDefaultsParams } from "@/hooks/use-work-log-defaults";

// Issue #561: sugerencias del alta (tipo y horas). Componente sin salida, montado solo con el diálogo abierto.
function ManagerLogDefaults(props: UseWorkLogDefaultsParams) {
    useWorkLogDefaults(props);
    return null;
}

interface ManagerAddWorkLogDialogProps {
    companyId: string;
    companyName: string;
    users: any[];
    worklogDefinitions?: Record<string, any>;
    onSuccess?: () => void;
    children?: React.ReactNode;
    open?: boolean;
    onOpenChange?: (open: boolean) => void;
    initialData?: Partial<WorkLog>;
}

export function ManagerAddWorkLogDialog({
    companyId,
    companyName,
    users,
    worklogDefinitions,
    onSuccess,
    children,
    open: externalOpen,
    onOpenChange: setExternalOpen,
    initialData
}: ManagerAddWorkLogDialogProps) {
    const [internalOpen, setInternalOpen] = useState(false);

    // Use external state if provided, otherwise internal
    const isControlled = externalOpen !== undefined;
    const open = isControlled ? externalOpen : internalOpen;
    const setOpen = isControlled ? setExternalOpen! : setInternalOpen;

    const [isLoading, setIsLoading] = useState(false);
    const [logType, setLogType] = useState<string>('');
    const [selectedUserIds, setSelectedUserIds] = useState<string[]>([]);
    const [searchQuery, setSearchQuery] = useState('');

    // Form data - pre-fill companyId
    const [formData, setFormData] = useState<Partial<WorkLogCreate>>({
        companyId: companyId,
        hasCoordination: false,
        hasNight: false,
        arrivesPrior: false,
    });
    const { user } = useAuth(); // Need auth context for some user lookups or safety

    const { toast } = useToast();

    // Confirmacion previa con comparativa de importes al cambiar de tipo o recalcular (R-TUR-20, R-TUR-21).
    const [pendingConfirm, setPendingConfirm] = useState<{
        mode: 'recalculate' | 'type_change';
        preview: WorkLogRecalculatePreview;
        body: any;
        recalculateWithCurrentRates: boolean;
    } | null>(null);
    const [isPreviewLoading, setIsPreviewLoading] = useState(false);

    // Issue #561: obligatorios por campo. Solo se muestran tras pulsar Guardar/Recalcular.
    const [submitted, setSubmitted] = useState(false);
    const [focusRequest, setFocusRequest] = useState(0);
    const formRef = useRef<HTMLDivElement>(null);

    // Reset or Initialize when opening
    useEffect(() => {
        if (open) {
            setSearchQuery('');
            setSubmitted(false);
            const isAlta = !initialData?.id;
            const hoy = format(new Date(), 'yyyy-MM-dd');
            setFormData(prev => ({
                // Alta: formulario limpio (sin arrastrar el estado anterior); edicion: se conserva prev
                ...(isAlta ? {} : prev),
                companyId: companyId,
                hasCoordination: false,
                hasNight: false,
                arrivesPrior: false,
                // Merge initial data if present (filter out nulls if necessary)
                ...(initialData ? {
                    ...initialData,
                    startTime: initialData.startTime || undefined,
                    endTime: initialData.endTime || undefined,
                    date: initialData.date ?? initialData.startDate,
                } : {}),
                // Issue #561: en alta la fecha por defecto es hoy (local), salvo initialData.date
                ...(isAlta ? {
                    date: initialData?.date || hoy,
                    startDate: initialData?.startDate || hoy,
                    endDate: initialData?.endDate || hoy,
                } : {}),
            }));

            if (initialData?.userId) {
                setSelectedUserIds([initialData.userId]);
            } else {
                setSelectedUserIds([]);
            }

            if (isAlta) {
                setLogType(initialData?.type ?? '');
            } else if (initialData?.type) {
                setLogType(initialData.type);
            }
        } else {
            // Issue #561: al cerrar se vacian usuarios, tipo y busqueda, tambien en modo controlado;
            // si no, al reabrir las sugerencias se calculan con el usuario anterior.
            setSelectedUserIds([]);
            setLogType('');
            setSearchQuery('');
            if (!isControlled) { // If controlled, parent might handle reset, but safe to do here.
                setFormData({ companyId: companyId, hasCoordination: false, hasNight: false, arrivesPrior: false });
            }
        }
    }, [open, companyId, initialData, isControlled]);

    // Mock company object for WorkLogForm (passing worklogDefinitions)
    const companies = useMemo(() => [{
        id: companyId,
        name: companyName,
        settings: {},
        worklogDefinitions: worklogDefinitions || {}
    }], [companyId, companyName, worklogDefinitions]);

    // Issue #338: en creacion no se da de alta si la empresa no tiene tipos de turno activos
    const blockCreate = !initialData?.id && !hasActiveWorklogTypes(worklogDefinitions);

    // Issue #561: unidad del tipo elegido y obligatorios por campo (derivados del estado actual)
    const currentDef = (worklogDefinitions || {})[logType] || null;
    const validationUnit = currentDef?.unit;
    const validationErrors = (): WorkLogFormErrors => validateWorkLogForm({
        unit: validationUnit,
        date: formData.date,
        startDate: formData.startDate,
        endDate: formData.endDate,
        startTime: formData.startTime,
        endTime: formData.endTime,
        userCount: selectedUserIds.length,
    });
    const fieldErrors: WorkLogFormErrors = submitted ? validationErrors() : {};

    // Issue #561: el foco va al primer campo invalido en orden DOM (el buscador de usuarios va antes).
    useEffect(() => {
        if (focusRequest === 0) return;
        formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
    }, [focusRequest]);

    // Devuelve true si hay obligatorios vacios: marca el envio y enfoca, sin toast.
    const rejectIncompleteFields = (): boolean => {
        const hayErrores = Object.keys(validationErrors()).length > 0;
        if (hayErrores) {
            setSubmitted(true);
            setFocusRequest((n) => n + 1);
        }
        return hayErrores;
    };

    // Issue #561: sugerencias de tipo y horas desde el ultimo turno; solo con un unico usuario.
    // Se montan aparte (ManagerLogDefaults) solo con el diálogo abierto: la consulta necesita QueryClient.
    const singleUserId = selectedUserIds.length === 1 ? selectedUserIds[0] : null;
    const typePickedRef = useRef(false);

    const buildSharedData = (): any | null => {
        if (blockCreate) {
            toast({ title: "Error", description: "Tu empresa aún no tiene tipos de turno activos.", variant: "destructive" });
            return null;
        }

        const isRange = validationUnit === "days";

        const sharedData: any = {
            ...formData,
            companyId: companyId,
            type: logType,
        };

        if (!isRange) {
            sharedData.startDate = sharedData.date;
            sharedData.endDate = sharedData.date;
        }

        if (sharedData.startTime === "") sharedData.startTime = null;
        if (sharedData.endTime === "") sharedData.endTime = null;

        delete sharedData.date;

        if (initialData?.id) {
            delete sharedData.amount;
            delete sharedData.rateApplied;
            delete sharedData.grossAmount;
            delete sharedData.isGrossCalculation;
            delete sharedData.netAmount;
        }

        return sharedData;
    };

    const persistEdit = async (body: any, recalculateWithCurrentRates: boolean) => {
        if (!initialData?.id) return;
        setIsLoading(true);
        try {
            const updated = await updateWorkLog(initialData.id, body, false, {
                recalculateWithCurrentRates,
            });
            toast({ title: "Éxito", description: "Registro actualizado correctamente." });
            notifyWorkLogWarnings(toast, updated);
            setPendingConfirm(null);
            setOpen(false);
            onSuccess?.();
        } catch (error: any) {
            showSaveError(error);
        } finally {
            setIsLoading(false);
        }
    };

    const handleRequestRecalculate = async () => {
        if (!initialData?.id) return;
        if (rejectIncompleteFields()) return;
        const sharedData = buildSharedData();
        if (!sharedData) return;

        const body = { ...sharedData, userId: selectedUserIds[0] };
        setIsPreviewLoading(true);
        try {
            const preview = await previewWorkLogRecalculation(initialData.id, body, false, {
                recalculateWithCurrentRates: true,
            });
            setPendingConfirm({
                mode: 'recalculate',
                preview,
                body,
                recalculateWithCurrentRates: true,
            });
        } catch (error: any) {
            showSaveError(error);
        } finally {
            setIsPreviewLoading(false);
        }
    };

    const handleSubmit = async () => {
        if (rejectIncompleteFields()) return;
        const sharedData = buildSharedData();
        if (!sharedData) return;

        if (initialData?.id) {
            const body = { ...sharedData, userId: selectedUserIds[0] };
            if (initialData.type && logType !== initialData.type) {
                setIsPreviewLoading(true);
                try {
                    const preview = await previewWorkLogRecalculation(initialData.id, body, false, {
                        recalculateWithCurrentRates: false,
                    });
                    setPendingConfirm({
                        mode: 'type_change',
                        preview,
                        body,
                        recalculateWithCurrentRates: false,
                    });
                } catch (error: any) {
                    showSaveError(error);
                } finally {
                    setIsPreviewLoading(false);
                }
                return;
            }
            await persistEdit(body, false);
            return;
        }

        setIsLoading(true);
        try {
            if (selectedUserIds.length === 1) {
                const created = await createWorkLog({ ...sharedData, userId: selectedUserIds[0] });
                toast({ title: "Éxito", description: "Registro añadido correctamente." });
                notifyWorkLogWarnings(toast, created);
            } else {
                const bulkData: WorkLogBulkCreate = {
                    ...sharedData,
                    userIds: selectedUserIds,
                } as any;
                const created = await createWorkLogBulk(bulkData);
                toast({ title: "Éxito", description: `${selectedUserIds.length} registros añadidos correctamente.` });
                notifyWorkLogWarnings(toast, created);
            }

            setOpen(false);
            onSuccess?.();

        } catch (error: any) {
            showSaveError(error);
        } finally {
            setIsLoading(false);
        }
    }

    const showSaveError = (error: any) => {
        console.error("Error saving work log:", error);
        let msg = "No se pudo guardar el registro.";

        if (error.response?.data?.detail) {
            const detail = error.response.data.detail;
            if (typeof detail === 'string') {
                msg = detail;
            } else if (Array.isArray(detail)) {
                msg = detail.map((d: any) => d.msg || JSON.stringify(d)).join(", ");
            } else if (typeof detail === 'object') {
                msg = detail.message || JSON.stringify(detail);
            }
        } else if (error.message) {
            msg = error.message;
        }

        // Check if it's a rate/pricing related validation error and make it friendly
        const lowercaseMsg = msg.toLowerCase();
        if (lowercaseMsg.includes("precio") || lowercaseMsg.includes("rate") || lowercaseMsg.includes("tarifa")) {
            msg = "No se puede guardar: El usuario no tiene tarifas configuradas para este tipo de turno. Por favor, configura sus tarifas primero.";
        }

        toast({ title: "Error al guardar", description: msg, variant: "destructive" });
    };


    const toggleUser = (userId: string) => {
        setSelectedUserIds(prev =>
            prev.includes(userId)
                ? prev.filter(id => id !== userId)
                : [...prev, userId]
        );
    };

    const filteredUsers = useMemo(() => {
        if (!searchQuery.trim()) return users;
        const query = searchQuery.toLowerCase();
        return users.filter(u =>
            (u.firstName || '').toLowerCase().includes(query) ||
            (u.lastName || '').toLowerCase().includes(query) ||
            (u.email || '').toLowerCase().includes(query)
        );
    }, [users, searchQuery]);

    return (
        <>
        <Dialog open={open} onOpenChange={(isOpen) => {
            if (!isOpen) setSubmitted(false);
            setOpen(isOpen);
        }}>
            <DialogTrigger asChild>
                {children ?? (
                    <Button>
                        <PlusCircle className="mr-2 h-4 w-4" />
                        Añadir Registro
                    </Button>
                )}
            </DialogTrigger>
            <DialogContent dismissOutside="if-untouched" animation="centered" className="sm:max-w-[600px] max-h-[90vh] overflow-y-auto bg-white dark:bg-slate-950" onOpenAutoFocus={(e) => e.preventDefault()}>
                <DialogHeader>
                    <DialogTitle>Añadir Registro - <span data-sensitive>{companyName}</span></DialogTitle>
                    <DialogDescription>
                        Crea un nuevo registro para un miembro del equipo.
                    </DialogDescription>
                </DialogHeader>

                <div className="grid gap-4 py-4" ref={formRef}>
                    <div className="grid gap-2">
                        <Label>Usuarios seleccionados ({selectedUserIds.length})</Label>
                        <div className="flex flex-wrap gap-2 border p-2 rounded-md min-h-[40px] bg-slate-50 dark:bg-slate-900">
                            {selectedUserIds.length > 0 ? (
                                selectedUserIds.map((userId) => {
                                    const u = users.find(u => u.id === userId);
                                    const name = u ? `${u.firstName} ${u.lastName}` : `Usuario ${userId}`;
                                    return (
                                        <Badge key={userId} variant="secondary" className="flex items-center gap-1 py-1">
                                            <span data-sensitive>{name}</span>
                                            <X
                                                data-dirty-control
                                                className="h-3 w-3 cursor-pointer hover:text-destructive"
                                                onClick={() => toggleUser(userId)}
                                            />
                                        </Badge>
                                    );
                                })
                            ) : (
                                <span className="text-muted-foreground text-sm italic">Ningún usuario seleccionado</span>
                            )}
                        </div>

                        <Label className="mt-2">Seleccionar miembros</Label>
                        <Input
                            placeholder="Buscar usuario por nombre o email..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="h-8 text-xs my-1"
                            aria-invalid={fieldErrors.users ? true : undefined}
                            aria-describedby={fieldErrors.users ? "users-error" : undefined}
                        />
                        <div className="h-[120px] w-full border rounded-md p-2 overflow-y-auto bg-white dark:bg-slate-950">
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                {filteredUsers.map((u: any) => (
                                    <div key={u.id} className="flex items-center space-x-2 p-1 hover:bg-slate-100 dark:hover:bg-slate-900 rounded transition-colors">
                                        <Checkbox
                                            id={`user-${u.id}`}
                                            checked={selectedUserIds.includes(u.id)}
                                            onCheckedChange={() => toggleUser(u.id)}
                                        />
                                        <Label
                                            htmlFor={`user-${u.id}`}
                                            className="text-xs cursor-pointer flex-1 truncate"
                                            title={`${u.firstName} ${u.lastName}`}
                                            data-sensitive
                                        >
                                            {u.firstName} {u.lastName}
                                        </Label>
                                    </div>
                                ))}
                                {filteredUsers.length === 0 && (
                                    <span className="col-span-full text-center text-xs text-muted-foreground py-4 italic">
                                        No se encontraron usuarios
                                    </span>
                                )}
                            </div>
                        </div>
                        {fieldErrors.users && (
                            <p id="users-error" role="alert" className="text-xs text-destructive">{fieldErrors.users}</p>
                        )}
                    </div>

                    {/* Shared Form */}
                    <WorkLogForm
                        formData={formData}
                        setFormData={setFormData}
                        logType={logType}
                        setLogType={setLogType as any}
                        companies={companies}
                        hideCompanySelector={true}
                        editingType={initialData?.id ? initialData.type : undefined}
                        errors={fieldErrors}
                        onTypePicked={() => { typePickedRef.current = true; }}
                    />
                </div>

                <DialogFooter className="gap-2 sm:gap-2">
                    {initialData?.id && (
                        <Button
                            type="button"
                            variant="outline"
                            className="sm:mr-auto"
                            disabled={isLoading || isPreviewLoading}
                            onClick={handleRequestRecalculate}
                        >
                            {isPreviewLoading ? (
                                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                            ) : (
                                <RefreshCw className="mr-2 h-4 w-4" />
                            )}
                            Recalcular con tarifa vigente
                        </Button>
                    )}
                    <DialogClose asChild>
                        <Button variant="ghost">Cancelar</Button>
                    </DialogClose>
                    <Button type="submit" disabled={isLoading || isPreviewLoading || blockCreate} onClick={handleSubmit}>
                        {(isLoading || isPreviewLoading) && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                        Guardar
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
        {open && (
            <ManagerLogDefaults
                open={open}
                enabled={!initialData?.id}
                companyId={companyId}
                userId={singleUserId}
                definitions={worklogDefinitions}
                logType={logType}
                setLogType={setLogType}
                setFormData={setFormData}
                initialType={initialData?.type ?? null}
                typePickedRef={typePickedRef}
            />
        )}
        <RecalculateConfirmDialog
            open={pendingConfirm !== null}
            preview={pendingConfirm?.preview ?? null}
            mode={pendingConfirm?.mode ?? 'recalculate'}
            isSubmitting={isLoading}
            onConfirm={() =>
                pendingConfirm && persistEdit(pendingConfirm.body, pendingConfirm.recalculateWithCurrentRates)
            }
            onCancel={() => setPendingConfirm(null)}
        />
        </>
    )
}
