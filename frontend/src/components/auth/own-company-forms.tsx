"use client";

import { useId, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/context/AuthContext";
import { createOwnCompany, renameCompany } from "@/lib/api/companies";
import { usePermissions } from "@/hooks/use-permissions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const NOMBRE_MAX_LENGTH = 120;

interface NombreTrabajoFormProps {
    valorInicial: string;
    textoEnvio: string;
    pendiente: boolean;
    onEnviar: (nombre: string) => void;
    onCancelar: () => void;
}

/** Formulario comun de nombre de empresa: crear (vacio) o renombrar (precargado). */
function NombreTrabajoForm({ valorInicial, textoEnvio, pendiente, onEnviar, onCancelar }: NombreTrabajoFormProps) {
    const inputId = useId();
    const [nombre, setNombre] = useState(valorInicial);
    const recortado = nombre.trim();
    const puedeEnviar = recortado.length > 0 && recortado !== valorInicial.trim() && !pendiente;

    const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (!puedeEnviar) return;
        onEnviar(recortado);
    };

    return (
        <form onSubmit={handleSubmit} className="space-y-3">
            <div className="space-y-1.5">
                <Label htmlFor={inputId}>Nombre de la empresa</Label>
                <Input
                    id={inputId}
                    data-sensitive
                    placeholder="Nombre de la empresa"
                    value={nombre}
                    maxLength={NOMBRE_MAX_LENGTH}
                    autoComplete="off"
                    className="w-full min-w-0"
                    onChange={(event) => setNombre(event.target.value)}
                />
            </div>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <Button type="button" variant="outline" size="sm" className="w-full sm:w-auto" disabled={pendiente} onClick={onCancelar}>
                    Cancelar
                </Button>
                <Button type="submit" size="sm" className="w-full sm:w-auto" disabled={!puedeEnviar}>
                    {textoEnvio}
                </Button>
            </div>
        </form>
    );
}

interface NewOwnCompanyProps {
    onCreada: () => void;
}

/** Crea una empresa propia (#495) y cambia a ella. Visible para usuarios no PA fuera de vista de solo lectura. */
export function NewOwnCompany({ onCreada }: NewOwnCompanyProps) {
    const { switchScope } = useAuth();
    const queryClient = useQueryClient();
    const [abierto, setAbierto] = useState(false);

    const mutation = useMutation({
        mutationFn: (nombre: string) => createOwnCompany(nombre),
        onSuccess: async (empresa) => {
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ["scopeCompanies"] }),
                queryClient.invalidateQueries({ queryKey: ["myCompanies"] }),
            ]);
            await switchScope(empresa.id);
            onCreada();
        },
    });

    if (!abierto) {
        return (
            <Button type="button" variant="outline" size="sm" className="w-full sm:w-auto" onClick={() => setAbierto(true)}>
                Nueva empresa
            </Button>
        );
    }

    return (
        <NombreTrabajoForm
            valorInicial=""
            textoEnvio="Crear"
            pendiente={mutation.isPending}
            onEnviar={(nombre) => {
                if (!mutation.isPending) mutation.mutate(nombre);
            }}
            onCancelar={() => setAbierto(false)}
        />
    );
}

interface RenameActiveCompanyProps {
    companyId: string;
    nombreActual: string;
}

/** Renombra la empresa activa (#495). Se monta solo en la tarjeta de la empresa activa de usuarios no PA. */
export function RenameActiveCompany({ companyId, nombreActual }: RenameActiveCompanyProps) {
    const { canRenameCompany } = usePermissions();
    const queryClient = useQueryClient();
    const [editando, setEditando] = useState(false);

    const mutation = useMutation({
        mutationFn: (nombre: string) => renameCompany(companyId, nombre),
        onSuccess: async () => {
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ["scopeCompanies"] }),
                queryClient.invalidateQueries({ queryKey: ["myCompanies"] }),
                queryClient.invalidateQueries({ queryKey: ["company", companyId] }),
            ]);
            setEditando(false);
        },
    });

    if (!canRenameCompany) return null;

    if (!editando) {
        return (
            <Button type="button" variant="outline" size="sm" className="w-full" onClick={() => setEditando(true)}>
                Cambiar nombre
            </Button>
        );
    }

    return (
        <NombreTrabajoForm
            valorInicial={nombreActual}
            textoEnvio="Guardar"
            pendiente={mutation.isPending}
            onEnviar={(nombre) => {
                if (!mutation.isPending) mutation.mutate(nombre);
            }}
            onCancelar={() => setEditando(false)}
        />
    );
}
