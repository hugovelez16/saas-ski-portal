"use client"

import { useEffect } from "react"

import { setNavDirection } from "@/lib/nav-direction"

// Issue #645: los popstate (boton atras del navegador o del sistema) se animan como "back".
export function NavDirectionTracker() {
    useEffect(() => {
        const handlePopState = () => setNavDirection("back")
        window.addEventListener("popstate", handlePopState)
        return () => window.removeEventListener("popstate", handlePopState)
    }, [])

    return null
}
