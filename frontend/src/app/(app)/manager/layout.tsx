"use client";

// Issue #307: guard comun de /manager/*. El backend decide el acceso (R-ACC-23, R-ACC-24);
// este layout solo evita pintar la zona y redirige con aviso a quien no tiene rol de responsable.
import { useEffect, useRef } from "react";
import { useNavRouter } from "@/hooks/use-nav-router";
import { toast } from "sonner";
import { isPlatformAdminUser, useAuth } from "@/context/AuthContext";
import { NO_ACCESS_MESSAGE } from "@/lib/api";

export default function ManagerLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useNavRouter();
  const redirected = useRef(false);

  const allowed = Boolean(
    user && (user.activeRole === "manager" || isPlatformAdminUser(user)),
  );

  useEffect(() => {
    if (loading || !user || allowed || redirected.current) return;
    redirected.current = true;
    toast(NO_ACCESS_MESSAGE);
    router.replace("/dashboard");
  }, [loading, user, allowed, router]);

  if (loading || !user || !allowed) return null;

  return <>{children}</>;
}
