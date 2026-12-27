// Issue #645: esqueletos de carga para listas y tarjetas. Sustituyen pantallas vacias o spinners mientras cargan los datos.
import { cn } from "@/lib/utils"
import { Skeleton } from "@/components/ui/skeleton"

interface ListSkeletonProps {
    rows?: number
    className?: string
}

export function ListSkeleton({ rows = 5, className }: ListSkeletonProps) {
    return (
        <div
            role="status"
            aria-busy="true"
            aria-label="Cargando"
            data-testid="list-skeleton"
            className={cn("flex flex-col gap-3", className)}
        >
            {Array.from({ length: rows }, (_, index) => (
                <div
                    key={index}
                    data-testid="skeleton-row"
                    className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4"
                >
                    <Skeleton className="h-10 w-10 shrink-0 rounded-full" />
                    <div className="flex flex-1 flex-col gap-2">
                        <Skeleton className="h-4 w-3/5" />
                        <Skeleton className="h-3 w-2/5" />
                    </div>
                </div>
            ))}
        </div>
    )
}

interface CardSkeletonProps {
    className?: string
}

export function CardSkeleton({ className }: CardSkeletonProps) {
    return (
        <div
            role="status"
            aria-busy="true"
            aria-label="Cargando"
            data-testid="card-skeleton"
            className={cn("flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4", className)}
        >
            <Skeleton className="h-5 w-1/2" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
        </div>
    )
}
