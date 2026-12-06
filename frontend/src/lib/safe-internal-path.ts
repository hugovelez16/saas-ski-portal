// Ruta interna segura para el parametro next (retorno tras login, registro o Google).
// Espejo de backend/routers/v2/oauth.py `_safe_next`: solo rutas relativas del propio sitio,
// sin barras invertidas ni caracteres de control.
export function isSafeInternalPath(path: string | null | undefined): path is string {
  if (!path || !path.startsWith("/") || path.startsWith("//")) return false
  if (path.includes("\\")) return false
  for (let i = 0; i < path.length; i++) {
    const code = path.charCodeAt(i)
    if (code < 32 || code === 127) return false
  }
  return true
}
