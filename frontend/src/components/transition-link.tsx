"use client"

import type { ComponentProps, MouseEvent } from "react"
import { Link } from "next-view-transitions"

import { getNavDirection, setNavDirection } from "@/lib/nav-direction"

type TransitionLinkProps = ComponentProps<typeof Link>

// Issue #645: Link con transicion de ruta. Fija la direccion antes de que Next navegue.
export function TransitionLink({ href, onClick, ...rest }: TransitionLinkProps) {
    const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
        const target = typeof href === "string" ? href : href.pathname
        // Los enlaces externos (esquema o protocolo relativo) no cambian la direccion de navegacion.
        if (target && !/^([a-z][a-z0-9+.-]*:|\/\/)/i.test(target)) {
            setNavDirection(getNavDirection(window.location.pathname, target))
        }
        onClick?.(event)
    }

    return <Link href={href} onClick={handleClick} {...rest} />
}
