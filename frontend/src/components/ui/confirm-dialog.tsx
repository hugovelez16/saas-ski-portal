"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";

export interface ConfirmOptions {
    title: string;
    description?: string;
    confirmLabel?: string;
    destructive?: boolean;
}

/** Sustituye a window.confirm por un dialogo propio (#644). */
export function useConfirm(): {
    confirm: (options: ConfirmOptions) => Promise<boolean>;
    confirmDialog: React.ReactNode;
} {
    const [options, setOptions] = React.useState<ConfirmOptions | null>(null);
    const [open, setOpen] = React.useState(false);
    const resolverRef = React.useRef<((value: boolean) => void) | null>(null);

    const settle = React.useCallback((value: boolean) => {
        const resolve = resolverRef.current;
        resolverRef.current = null;
        resolve?.(value);
    }, []);

    const confirm = React.useCallback(
        (next: ConfirmOptions) => {
            settle(false);
            setOptions(next);
            setOpen(true);
            return new Promise<boolean>((resolve) => {
                resolverRef.current = resolve;
            });
        },
        [settle],
    );

    React.useEffect(() => () => settle(false), [settle]);

    const answer = (value: boolean) => {
        setOpen(false);
        settle(value);
    };

    // Las opciones se conservan al cerrar para que la animacion de salida no quede vacia.
    const confirmDialog = options ? (
        <Dialog open={open} onOpenChange={(next) => !next && answer(false)}>
            <DialogContent
                variant="alert"
                {...(options.description ? {} : { "aria-describedby": undefined })}
            >
                <DialogHeader>
                    <DialogTitle>{options.title}</DialogTitle>
                    {options.description && <DialogDescription>{options.description}</DialogDescription>}
                </DialogHeader>
                <DialogFooter className="gap-2 sm:gap-0">
                    <Button type="button" variant="outline" onClick={() => answer(false)}>
                        Cancelar
                    </Button>
                    <Button
                        type="button"
                        variant={options.destructive ?? true ? "destructive" : "default"}
                        onClick={() => answer(true)}
                    >
                        {options.confirmLabel ?? "Eliminar"}
                    </Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    ) : null;

    return { confirm, confirmDialog };
}
