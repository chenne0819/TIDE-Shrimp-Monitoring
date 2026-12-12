/** Resolve return paths against a fixed origin, including after dot-segment normalization. */
export function loginNext(value?: string) {
  const fallback = "/dashboard";
  if (!value?.startsWith("/") || value.startsWith("//") || value.includes("\\")) return fallback;
  if (!URL.canParse(value, "http://tide.local")) return fallback;
  const url = new URL(value, "http://tide.local");
  if (url.origin !== "http://tide.local" || url.pathname.startsWith("//") || url.pathname === "/login") return fallback;
  return url.pathname + url.search + url.hash;
}
