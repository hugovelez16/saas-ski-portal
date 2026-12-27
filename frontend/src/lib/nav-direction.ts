// Issue #645: direccion de navegacion para las transiciones de ruta en movil.
// La direccion se publica en <html data-nav-direction="forward|back"> y el CSS elige la animacion.

export type NavDirection = 'forward' | 'back'

// Orden visual de las pestañas de la barra inferior; se registra desde BottomNav.
let tabOrder: string[] = []

export function registerTabOrder(hrefs: string[]): void {
    tabOrder = [...hrefs]
}

function pathOf(url: string): string {
    return url.split('#')[0].split('?')[0]
}

function depthOf(path: string): number {
    return path.split('/').filter(Boolean).length
}

// Devuelve el indice de la pestaña a la que pertenece la ruta (la mas especifica), o -1.
function tabIndexOf(path: string): number {
    let found = -1
    let foundLength = -1
    tabOrder.forEach((href, index) => {
        const matches = path === href || path.startsWith(href + '/')
        if (matches && href.length > foundLength) {
            found = index
            foundLength = href.length
        }
    })
    return found
}

export function getNavDirection(from: string, to: string): NavDirection {
    const fromPath = pathOf(from)
    const toPath = pathOf(to)
    const fromDepth = depthOf(fromPath)
    const toDepth = depthOf(toPath)

    if (toDepth > fromDepth) return 'forward'
    if (toDepth < fromDepth) return 'back'

    const fromIndex = tabIndexOf(fromPath)
    const toIndex = tabIndexOf(toPath)
    if (fromIndex !== -1 && toIndex !== -1 && fromIndex !== toIndex) {
        return toIndex > fromIndex ? 'forward' : 'back'
    }
    return 'forward'
}

export function setNavDirection(direction: NavDirection): void {
    if (typeof document === 'undefined') return
    document.documentElement.dataset.navDirection = direction
}
