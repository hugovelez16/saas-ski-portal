import { useEffect, useState } from 'react';

// Issue #301: el shell movil se activa en orientacion vertical y ancho menor de 1024 px.
// Issue #562: tambien en telefono horizontal (puntero tactil, altura <= 500 px). Tablets y escritorio sin cambios.
export const MOBILE_LAYOUT_QUERY =
    '(orientation: portrait) and (max-width: 1023px), (orientation: landscape) and (max-width: 1023px) and (max-height: 500px) and (pointer: coarse)';

export function useMobileLayout(): boolean {
    const [isMobile, setIsMobile] = useState(false);

    useEffect(() => {
        if (typeof window.matchMedia !== 'function') return;

        const media = window.matchMedia(MOBILE_LAYOUT_QUERY);
        setIsMobile(media.matches);

        const handleChange = (event: { matches: boolean }) => setIsMobile(event.matches);
        media.addEventListener('change', handleChange);
        return () => media.removeEventListener('change', handleChange);
    }, []);

    return isMobile;
}
