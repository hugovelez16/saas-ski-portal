"use client"

import { useEffect, useState } from "react"
import { usePathname } from "next/navigation"
import { HelpCircle } from "lucide-react"

import { useAuth } from "@/context/AuthContext"
import { getHelpContent, resolveHelpRole } from "@/lib/help"
import { Button } from "@/components/ui/button"
import {
    Sheet,
    SheetContent,
    SheetDescription,
    SheetHeader,
    SheetTitle,
} from "@/components/ui/sheet"

const DESKTOP_QUERY = "(min-width: 640px)"

export function HelpButton() {
    const { user } = useAuth()
    const pathname = usePathname()
    // Guarda la ruta en la que se abrió el panel: al cambiar pathname deja de coincidir y el panel se cierra.
    const [openedPath, setOpenedPath] = useState<string | null>(null)
    const open = openedPath !== null && openedPath === pathname
    const [isDesktop, setIsDesktop] = useState(false)

    useEffect(() => {
        // Entornos sin matchMedia (jsdom): se queda la hoja inferior.
        if (typeof window.matchMedia !== "function") return
        const media = window.matchMedia(DESKTOP_QUERY)
        const update = () => setIsDesktop(media.matches)
        update()
        media.addEventListener("change", update)
        return () => media.removeEventListener("change", update)
    }, [])

    if (!user) return null

    const role = resolveHelpRole(user)
    const content = getHelpContent(pathname, role)

    return (
        <>
            <Button
                type="button"
                variant="outline"
                size="icon"
                aria-label="Ayuda de esta página"
                onClick={() => setOpenedPath(pathname)}
                className="fixed bottom-24 right-4 z-40 rounded-full bg-background shadow-md sm:bottom-6 sm:right-6"
            >
                <HelpCircle className="h-5 w-5" />
            </Button>

            <Sheet
                open={open}
                onOpenChange={(next) => setOpenedPath(next ? pathname : null)}
            >
                <SheetContent
                    side={isDesktop ? "right" : "bottom"}
                    className={isDesktop ? undefined : "max-h-[80vh] overflow-y-auto"}
                >
                    <SheetHeader>
                        <SheetTitle>{content.title}</SheetTitle>
                        <SheetDescription>
                            {content.summary ?? "En esta página puedes:"}
                        </SheetDescription>
                    </SheetHeader>
                    {content.summary && (
                        <h3 className="text-sm font-medium">En esta página puedes:</h3>
                    )}
                    <ul className="list-disc space-y-2 pl-5 text-sm text-foreground">
                        {content.actions.map((action) => (
                            <li key={action}>{action}</li>
                        ))}
                    </ul>
                    {content.notes && content.notes.length > 0 && (
                        <>
                            <h3 className="text-sm font-medium">Ten en cuenta:</h3>
                            <ul className="list-disc space-y-2 pl-5 text-sm text-muted-foreground">
                                {content.notes.map((note) => (
                                    <li key={note}>{note}</li>
                                ))}
                            </ul>
                        </>
                    )}
                    {/* Reservado para el botón "Ver tutorial". Lo rellena la issue #192. */}
                    <div data-slot="help-tutorial" />
                </SheetContent>
            </Sheet>
        </>
    )
}
