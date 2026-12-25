"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { HelpCircle, MessageCircle } from "lucide-react"

import { useAuth } from "@/context/AuthContext"
import { getHelpContent, resolveHelpRole } from "@/lib/help"
import { useSupportWhatsAppUrl } from "@/hooks/use-support-whatsapp-url"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { useMobileLayout } from "@/hooks/use-mobile-layout"
import { useVisualViewport } from "@/hooks/use-visual-viewport"
import { useTutorial } from "@/components/help/tutorial"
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
    const { start } = useTutorial()
    const isMobileLayout = useMobileLayout()
    const { keyboardOpen } = useVisualViewport()
    const whatsAppUrl = useSupportWhatsAppUrl()
    // Issue #327: con otro dialogo abierto (p. ej. la hoja "Más") el boton flotante se oculta.
    const [overlayOpen, setOverlayOpen] = useState(false)

    useEffect(() => {
        const selector =
            '[role="dialog"][data-state="open"], [role="alertdialog"][data-state="open"]'
        const sync = () => setOverlayOpen(!!document.querySelector(selector))
        sync()
        const observer = new MutationObserver(sync)
        observer.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["data-state", "role"],
        })
        return () => observer.disconnect()
    }, [])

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

    const hideButton = (overlayOpen || (isMobileLayout && keyboardOpen)) && !open
    const role = resolveHelpRole(user)
    const content = getHelpContent(pathname, role)
    // En /help ya estamos en el asistente: no se ofrece el enlace.
    const isHelpPath = pathname === "/help" || pathname.startsWith("/help/")

    return (
        <>
            <Button
                type="button"
                variant="outline"
                size="icon"
                aria-label="Ayuda de esta página"
                data-tutorial="help-button"
                aria-hidden={hideButton ? "true" : undefined}
                tabIndex={hideButton ? -1 : undefined}
                onClick={() => setOpenedPath(pathname)}
                className={cn(
                    "fixed right-4 z-40 rounded-full bg-background shadow-md sm:right-6",
                    isMobileLayout
                        ? "min-h-11 min-w-11 bottom-[calc(5rem+env(safe-area-inset-bottom)+0.5rem)]"
                        : "bottom-24 sm:bottom-6",
                    hideButton && "invisible pointer-events-none"
                )}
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
                    <div className="flex flex-col gap-3 pt-4">
                        {!isHelpPath && (
                            <Button asChild variant="default">
                                <Link href="/help" onClick={() => setOpenedPath(null)}>
                                    Preguntar al asistente
                                </Link>
                            </Button>
                        )}
                        <Button asChild variant="outline">
                            <a
                                href={whatsAppUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="ph-no-capture"
                            >
                                <MessageCircle className="h-4 w-4" aria-hidden="true" />
                                Escribir por WhatsApp
                            </a>
                        </Button>
                        <Button
                            type="button"
                            variant="outline"
                            onClick={() => {
                                setOpenedPath(null)
                                // Tras cerrar el Sheet, Radix devuelve el foco al disparador; se abre el tutorial despues.
                                setTimeout(start, 0)
                            }}
                        >
                            Ver tutorial
                        </Button>
                    </div>
                </SheetContent>
            </Sheet>
        </>
    )
}
