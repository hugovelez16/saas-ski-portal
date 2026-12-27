"use client"

import {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
    useSyncExternalStore,
    type CSSProperties,
} from "react"

import { useAuth } from "@/context/AuthContext"
import {
    getTutorialSteps,
    INSTALL_IPHONE_STEP_ID,
    markInstallGuideSeen,
    markTutorialSeen,
    resolveHelpRole,
    resolveIphoneInstallVariant,
    shouldAutoStartInstallGuide,
    shouldAutoStartTutorial,
    type IphoneInstallVariant,
} from "@/lib/help"
import { detectPushEnvironment } from "@/lib/push-platform"
import { Button } from "@/components/ui/button"
import { useMobileLayout } from "@/hooks/use-mobile-layout"
import { isPasswordChangePending } from "@/lib/password-change-pending"

interface TutorialContextValue {
    start: () => void
    startAtStep: (stepId: string) => void
}

const TutorialContext = createContext<TutorialContextValue>({
    start: () => {},
    startAtStep: () => {},
})

const subscribeNoop = () => () => {}
const getServerInstallVariant = (): IphoneInstallVariant | null => null
const getClientInstallVariant = (): IphoneInstallVariant | null =>
    resolveIphoneInstallVariant(detectPushEnvironment())

export function useTutorial(): TutorialContextValue {
    return useContext(TutorialContext)
}

interface TargetRect {
    top: number
    left: number
    width: number
    height: number
}

const CARD_WIDTH = 360
const MARGIN = 16
const GAP = 12
const NARROW_VIEWPORT = 640
const ESTIMATED_CARD_HEIGHT = 240

function readTargetRect(target: string | null): TargetRect | null {
    if (!target) return null
    const element = document.querySelector(target)
    if (!element) return null
    const rect = element.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) return null
    return { top: rect.top, left: rect.left, width: rect.width, height: rect.height }
}

function clamp(value: number, min: number, max: number): number {
    return Math.max(min, Math.min(value, max))
}

function computeCardStyle(rect: TargetRect): CSSProperties {
    const vw = window.innerWidth
    const vh = window.innerHeight

    if (vw < NARROW_VIEWPORT) {
        if (rect.top > vh / 2) {
            return { left: MARGIN, right: MARGIN, top: MARGIN }
        }
        return { left: MARGIN, right: MARGIN, bottom: MARGIN }
    }

    const width = Math.min(CARD_WIDTH, vw - 2 * MARGIN)
    const maxLeft = vw - width - MARGIN
    const maxTop = vh - ESTIMATED_CARD_HEIGHT - MARGIN
    const alignedLeft = clamp(rect.left, MARGIN, maxLeft)

    // Debajo del elemento.
    if (rect.top + rect.height + GAP + ESTIMATED_CARD_HEIGHT + MARGIN <= vh) {
        return { width, left: alignedLeft, top: rect.top + rect.height + GAP }
    }
    // Encima del elemento.
    if (rect.top - GAP - ESTIMATED_CARD_HEIGHT >= MARGIN) {
        return { width, left: alignedLeft, top: rect.top - GAP - ESTIMATED_CARD_HEIGHT }
    }
    // A la derecha del elemento.
    if (rect.left + rect.width + GAP + width + MARGIN <= vw) {
        return {
            width,
            left: rect.left + rect.width + GAP,
            top: clamp(rect.top, MARGIN, Math.max(MARGIN, maxTop)),
        }
    }
    // A la izquierda del elemento.
    if (rect.left - GAP - width >= MARGIN) {
        return {
            width,
            left: rect.left - GAP - width,
            top: clamp(rect.top, MARGIN, Math.max(MARGIN, maxTop)),
        }
    }
    // Sin hueco: pegada abajo.
    return { width, left: clamp(alignedLeft, MARGIN, maxLeft), bottom: MARGIN }
}

export function TutorialProvider({ children }: { children: React.ReactNode }) {
    const { user } = useAuth()
    const isMobile = useMobileLayout()
    const [open, setOpen] = useState(false)
    const [index, setIndex] = useState(0)
    // El rect se guarda junto a su selector: al cambiar de paso no se muestra el del anterior.
    const [measured, setMeasured] = useState<{ target: string | null; rect: TargetRect | null }>({
        target: null,
        rect: null,
    })
    const autoStartedFor = useRef<string | null>(null)
    const cardRef = useRef<HTMLDivElement>(null)
    const primaryRef = useRef<HTMLButtonElement>(null)
    const previousFocus = useRef<HTMLElement | null>(null)

    const userId = user?.id ?? null
    const blocked = isPasswordChangePending(user)
    const soloLectura = !!user?.isReadOnlyView
    const installVariant = useSyncExternalStore(
        subscribeNoop,
        getClientInstallVariant,
        getServerInstallVariant,
    )
    const installEnv = useMemo(
        () => (installVariant ? { platform: installVariant, installed: false } : null),
        [installVariant],
    )
    const steps = useMemo(
        () => getTutorialSteps(resolveHelpRole(user), isMobile, installEnv),
        [user, isMobile, installEnv],
    )
    const hasInstallStep = steps.some((s) => s.id === INSTALL_IPHONE_STEP_ID)
    const step = steps[Math.min(index, steps.length - 1)]
    const isFirst = index === 0
    const isLast = index >= steps.length - 1

    const rememberFocus = () => {
        const active = document.activeElement
        previousFocus.current = active instanceof HTMLElement && active !== document.body ? active : null
    }

    const start = useCallback(() => {
        if (!userId || blocked) return
        rememberFocus()
        setIndex(0)
        setOpen(true)
    }, [userId, blocked])

    const startAtStep = useCallback(
        (stepId: string) => {
            if (!userId || blocked) return
            const targetIndex = steps.findIndex((s) => s.id === stepId)
            rememberFocus()
            setIndex(targetIndex >= 0 ? targetIndex : 0)
            setOpen(true)
        },
        [userId, blocked, steps],
    )

    const close = useCallback(() => {
        if (userId) {
            markTutorialSeen(userId)
            if (hasInstallStep) markInstallGuideSeen(userId)
        }
        setOpen(false)
        const previous = previousFocus.current
        previousFocus.current = null
        if (previous && previous.isConnected) previous.focus()
    }, [userId, hasInstallStep])

    // Arranque automatico una sola vez por usuario.
    useEffect(() => {
        if (!userId || blocked || soloLectura) return
        if (autoStartedFor.current === userId) return
        autoStartedFor.current = userId
        if (shouldAutoStartTutorial(userId)) {
            rememberFocus()
            setIndex(0)
            setOpen(true)
        } else if (shouldAutoStartInstallGuide(userId, installEnv)) {
            const installIndex = steps.findIndex((s) => s.id === INSTALL_IPHONE_STEP_ID)
            if (installIndex >= 0) {
                rememberFocus()
                setIndex(installIndex)
                setOpen(true)
            }
        }
    }, [userId, blocked, soloLectura, installEnv, steps])

    // Posicion del elemento resaltado.
    useEffect(() => {
        if (!open) return
        const target = step.target

        const element = target ? document.querySelector(target) : null
        if (element && typeof element.scrollIntoView === "function") {
            element.scrollIntoView({ block: "nearest" })
        }

        const update = () => setMeasured({ target, rect: readTargetRect(target) })
        update()
        window.addEventListener("resize", update)
        window.addEventListener("scroll", update, true)
        return () => {
            window.removeEventListener("resize", update)
            window.removeEventListener("scroll", update, true)
        }
    }, [open, step.target])

    // Foco inicial en el boton principal al abrir.
    useEffect(() => {
        if (open) primaryRef.current?.focus()
    }, [open])

    // Escape cierra y marca como visto; Tab queda atrapado dentro de la tarjeta.
    useEffect(() => {
        if (!open) return
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                close()
                return
            }
            if (event.key !== "Tab") return
            const card = cardRef.current
            if (!card) return
            const focusables = Array.from(card.querySelectorAll<HTMLElement>("button:not([disabled])"))
            if (focusables.length === 0) {
                event.preventDefault()
                return
            }
            const first = focusables[0]
            const last = focusables[focusables.length - 1]
            const active = document.activeElement
            if (!card.contains(active)) {
                event.preventDefault()
                ;(event.shiftKey ? last : first).focus()
            } else if (event.shiftKey && active === first) {
                event.preventDefault()
                last.focus()
            } else if (!event.shiftKey && active === last) {
                event.preventDefault()
                first.focus()
            }
        }
        document.addEventListener("keydown", onKeyDown)
        return () => document.removeEventListener("keydown", onKeyDown)
    }, [open, close])

    const value = useMemo(() => ({ start, startAtStep }), [start, startAtStep])

    const rect = measured.target === step.target ? measured.rect : null
    const highlighted = open && rect !== null
    const cardStyle: CSSProperties = highlighted
        ? computeCardStyle(rect)
        : { width: CARD_WIDTH, maxWidth: `calc(100vw - ${2 * MARGIN}px)` }

    return (
        <TutorialContext.Provider value={value}>
            {children}
            {open && (
                <div
                    role="dialog"
                    aria-modal="true"
                    aria-label="Tutorial de bienvenida"
                    className="fixed inset-0 z-[70]"
                >
                    {highlighted ? (
                        <div
                            aria-hidden="true"
                            className="pointer-events-none fixed rounded-md ring-2 ring-white"
                            style={{
                                top: rect.top - 4,
                                left: rect.left - 4,
                                width: rect.width + 8,
                                height: rect.height + 8,
                                boxShadow: "0 0 0 9999px rgba(0,0,0,0.55)",
                            }}
                        />
                    ) : (
                        <div aria-hidden="true" className="fixed inset-0 bg-black/55" />
                    )}
                    <div
                        className={
                            highlighted
                                ? "fixed rounded-lg border bg-background p-4 shadow-lg"
                                : "fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-lg border bg-background p-4 shadow-lg"
                        }
                        style={cardStyle}
                        ref={cardRef}
                    >
                        <p className="text-xs text-muted-foreground">
                            Paso {index + 1} de {steps.length}
                        </p>
                        <h2 className="mt-1 text-lg font-semibold">{step.title}</h2>
                        <p className="mt-2 text-sm text-muted-foreground">{step.description}</p>
                        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                            <Button type="button" variant="ghost" size="sm" onClick={close}>
                                Saltar tutorial
                            </Button>
                            <div className="flex gap-2">
                                {!isFirst && (
                                    <Button
                                        type="button"
                                        variant="outline"
                                        size="sm"
                                        onClick={() => setIndex((i) => Math.max(0, i - 1))}
                                    >
                                        Anterior
                                    </Button>
                                )}
                                <Button
                                    type="button"
                                    size="sm"
                                    ref={primaryRef}
                                    onClick={() => {
                                        if (isLast) close()
                                        else setIndex((i) => i + 1)
                                    }}
                                >
                                    {isLast ? "Finalizar" : "Siguiente"}
                                </Button>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </TutorialContext.Provider>
    )
}
