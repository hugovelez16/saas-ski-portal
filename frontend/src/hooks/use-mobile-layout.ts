import { useEffect, useState } from 'react';

// Issue #301: el shell movil se activa solo en orientacion vertical y ancho menor de 1024 px.
export const MOBILE_LAYOUT_QUERY = '(orientation: portrait) and (max-width: 1023px)';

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
