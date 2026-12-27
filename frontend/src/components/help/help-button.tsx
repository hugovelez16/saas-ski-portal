"use client"

import { useEffect, useState } from "react"
import { TransitionLink as Link } from "@/components/transition-link"
import { usePathname } from "next/navigation"
import { BotMessageSquare, HelpCircle, MessageCircle } from "lucide-react"

import { useAuth } from "@/context/AuthContext"
import { getHelpContent, resolveHelpRole } from "@/lib/help"
import { useSupportWhatsAppUrl } from "@/hooks/use-support-whatsapp-url"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { useMobileLayout } from "@/hooks/use-mobile-layout"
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
    const whatsAppUrl = useSupportWhatsAppUrl()
    // Issue #327: con otro dialogo abierto (p. ej. la hoja "Más") el boton flotante se oculta.
    // Issue #559: en movil el boton vive en la cabecera y no se oculta ni con dialogos ni con el teclado.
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

    // Issue #559: el ocultado por dialogo (#327) solo aplica en escritorio.
    const hideButton = !isMobileLayout && overlayOpen && !open
    const role = resolveHelpRole(user)
    const content = getHelpContent(pathname, role)
    // En /help ya estamos en el asistente: no se ofrece el enlace.
    const isHelpPath = pathname === "/help" || pathname.startsWith("/help/")

    const openButton = (
        <Button
            type="button"
            variant={isMobileLayout ? "ghost" : "outline"}
            size="icon"
            aria-label="Ayuda de esta página"
            data-tutorial="help-button"
            aria-hidden={hideButton ? "true" : undefined}
            tabIndex={hideButton ? -1 : undefined}
            onClick={() => setOpenedPath(pathname)}
            className={cn(
                isMobileLayout
                    // Issue #559: en linea dentro de la cabecera oscura (bg-slate-900).
                    ? "min-h-11 min-w-11 text-slate-50 hover:bg-slate-800 hover:text-slate-50 focus-visible:ring-slate-300 focus-visible:ring-offset-slate-900"
                    : "fixed right-4 z-40 rounded-full bg-background shadow-md sm:right-6 bottom-24 sm:bottom-6",
                hideButton && "invisible pointer-events-none"
            )}
        >
            <HelpCircle className="h-5 w-5" />
        </Button>
    )

    const sheet = (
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
    )

    if (isMobileLayout) {
        // Issue #559: en movil se dibuja en linea para vivir en la cabecera (MobileHeader), sin posicion fija.
        return (
            <>
                <div className="flex shrink-0 items-center gap-1">
                    {!isHelpPath && (
                        <Link
                            href="/help"
                            aria-label="Asistente de ayuda"
                            className="flex min-h-11 min-w-11 items-center justify-center rounded-full text-slate-50 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-300"
                        >
                            <BotMessageSquare className="h-5 w-5" aria-hidden="true" />
                        </Link>
                    )}
                    {openButton}
                </div>
                {sheet}
            </>
        )
    }

    return (
        <>
            {openButton}
            {sheet}
        </>
    )
}
