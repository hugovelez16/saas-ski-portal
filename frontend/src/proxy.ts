import { NextResponse, type NextRequest } from "next/server";
import { SESSION_HINT_COOKIE, hasSessionHint } from "@/lib/session-hint";

// Si hay pista de sesion, la raiz salta a la ruta puente /home antes de pintar la landing.
export function proxy(request: NextRequest) {
    if (request.nextUrl.pathname === "/" && hasSessionHint(request.cookies.get(SESSION_HINT_COOKIE)?.value)) {
        return NextResponse.redirect(new URL("/home", request.url), 307);
    }
    return NextResponse.next();
}

export const config = {
    matcher: "/",
};
