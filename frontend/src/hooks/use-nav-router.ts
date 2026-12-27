"use client"

import { useMemo } from "react"
import { useTransitionRouter } from "next-view-transitions"

import { getNavDirection, setNavDirection } from "@/lib/nav-direction"

type TransitionRouter = ReturnType<typeof useTransitionRouter>
type NavOptions = Parameters<TransitionRouter["push"]>[1]

// Issue #645: router con transicion de ruta y direccion de navegacion.
// push y replace calculan la direccion frente a la ruta actual; back siempre es "back".
export function useNavRouter(): TransitionRouter {
    const router = useTransitionRouter()

    return useMemo<TransitionRouter>(
        () => ({
            ...router,
            push: (...args: [string, NavOptions?]) => {
                setNavDirection(getNavDirection(window.location.pathname, args[0]))
                router.push(...args)
            },
            replace: (...args: [string, NavOptions?]) => {
                setNavDirection(getNavDirection(window.location.pathname, args[0]))
                router.replace(...args)
            },
            back: () => {
                setNavDirection("back")
                router.back()
            },
        }),
        [router],
    )
}
