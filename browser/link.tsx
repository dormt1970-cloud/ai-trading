import type { ReactNode } from "react";
import { toHash } from "./nav";
export default function Link({ href, children, ...p }: { href: string; children: ReactNode }) { return <a href={toHash(href)} {...p}>{children}</a>; }
