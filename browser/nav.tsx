import { useSyncExternalStore } from "react";
const MAP: Record<string, string> = { "/": "#home", "/settings": "#limits" };
export const toHash = (p: string) => MAP[p] ?? "#" + p.slice(1);
const paths = ["/", "/market", "/positions", "/news", "/history", "/settings"];
const read = () => paths.find((p) => toHash(p) === location.hash) ?? "/";
export const usePathname = () => useSyncExternalStore((f) => { addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, read);
