"use client";

import React, { useState, useMemo } from 'react';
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
import { PlusCircle, Loader2 } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import { APP_ID } from "@/lib/config";
import type { UserProfile, UserSettings, WorkLog, WorkLogCreate } from "@/lib/types";
import { createWorkLog } from "@/lib/api/v2/work-logs";
import { WorkLogForm } from "./work-log-form";

interface AdminCreateWorkLogDialogProps {
    users: UserProfile[];
    allUserSettings: UserSettings[];
    onLogUpdate?: () => void;
    children?: React.ReactNode;
}

export function AdminCreateWorkLogDialog({ users, allUserSettings, onLogUpdate, children }: AdminCreateWorkLogDialogProps) {
    const [open, setOpen] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [logType, setLogType] = useState<string>('particular');
    const [selectedUserId, setSelectedUserId] = useState<string | undefined>(undefined);
    const [formData, setFormData] = useState<Partial<WorkLogCreate>>({
        hasCoordination: false,
        hasNight: false,
        arrivesPrior: false,
    });
    const { toast } = useToast();

    const resetForm = () => {
        setFormData({ hasCoordination: false, hasNight: false, arrivesPrior: false });
        setSelectedUserId(undefined);
        setLogType('particular');
    };

    const handleSubmit = async () => {
        if (!selectedUserId) {
            toast({ title: "Error", description: "Por favor, selecciona un usuario.", variant: "destructive" });
            return;
        };
        setIsLoading(true);

        const userSetting = allUserSettings.find(s => s.userId === selectedUserId);
        if (!userSetting) {
            toast({ title: "Error", description: "No se encontraron los ajustes para este usuario.", variant: "destructive" });
            setIsLoading(false);
            return;
        }

        if (!formData.description) {
            toast({ title: "Error", description: "La descripción es obligatoria.", variant: "destructive" });
            setIsLoading(false);
            return;
        }
        if (logType === 'particular' && (!formData.date || !formData.startTime || !formData.endTime)) {
            toast({ title: "Error", description: "Fecha, hora de inicio y fin son obligatorias para el tipo 'Particular'.", variant: "destructive" });
            setIsLoading(false);
            return;
        }
        if (logType === 'tutorial' && (!formData.startDate || !formData.endDate)) {
            toast({ title: "Error", description: "Fecha de inicio y fin son obligatorias para el tipo 'Tutorial'.", variant: "destructive" });
            setIsLoading(false);
            return;
        }

        let logData: any = {
            ...formData,
            userId: selectedUserId,
            type: logType,
        };

        // SaaS Logic: Ensure startDate/endDate are present for all types
        // In 'particular' (single day) mode, they should match 'date'
        if (logType === 'particular' || !logData.startDate) {
            logData.startDate = logData.date;
            logData.endDate = logData.date;
        }

        // Remove redundant frontend-only fields
        delete logData.date;

        // Calculations are done in the backend now

        try {
            await createWorkLog(logData);
            toast({ title: "Éxito", description: "Registro de trabajo añadido correctamente." });
            setOpen(false);
            resetForm();
            onLogUpdate?.();

        } catch (error: any) {
            console.error("Error creating work log:", error);
            let msg = "No se pudo crear el registro.";
            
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
        } finally {
            setIsLoading(false);
        }
    }

    const selectedUserName = useMemo(() => {
        if (!selectedUserId) return null;
        const user = users.find(u => u.id === selectedUserId);
        return user ? `${user.firstName} ${user.lastName}` : null;
    }, [selectedUserId, users]);

    return (
        <Dialog open={open} onOpenChange={(isOpen) => { setOpen(isOpen); if (!isOpen) resetForm(); }}>
            <DialogTrigger asChild>
                {children ?? (
                    <Button>
                        <PlusCircle className="mr-2 h-4 w-4" />
                        Crear Nuevo Registro
                    </Button>
                )}
            </DialogTrigger>
            <DialogContent dismissOutside="if-untouched" className="sm:max-w-[600px] max-h-[90vh] overflow-y-auto">
                <DialogHeader>
                    <DialogTitle>Crear Nuevo Registro de Jornada (Admin)</DialogTitle>
                    <DialogDescription>
                        Añade un nuevo registro de trabajo para un usuario.
                    </DialogDescription>
                </DialogHeader>

                <div className="grid gap-4 py-4">
                    <div className="grid grid-cols-4 items-center gap-4">
                        <Label htmlFor="user" className="text-right">
                            Usuario
                        </Label>
                        <Select onValueChange={setSelectedUserId} value={selectedUserId}>
                            <SelectTrigger className="col-span-3">
                                <SelectValue placeholder="Selecciona un usuario">
                                    {selectedUserName}
                                </SelectValue>
                            </SelectTrigger>
                            <SelectContent>
                                {users.map((user: any) => (
                                    <SelectItem key={user.id} value={user.id}>
                                        {user.firstName} {user.lastName}
                                    </SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>

                    <WorkLogForm
                        formData={formData}
                        setFormData={setFormData}
                        logType={logType}
                        setLogType={setLogType}
                        companies={[]}
                    />
                </div>

                <DialogFooter>
                    <DialogClose asChild>
                        <Button variant="ghost">Cancelar</Button>
                    </DialogClose>
                    <Button type="submit" disabled={isLoading} onClick={handleSubmit}>
                        {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                        Guardar Registro
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    )
}
