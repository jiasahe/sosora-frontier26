"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { codeFromUrl } from "@/lib/exercise";

const LINKS = [["/command", "Command"], ["/after-action", "After-action"], ["/evaluation", "Evaluation"], ["/radio", "Radio desk"]] as const;

export function TopBar({ here, code, children }: { here: string; code?: string; children?: React.ReactNode }) {
  const [fromUrl, setFromUrl] = useState<string | null>(null);
  useEffect(() => setFromUrl(codeFromUrl()), []);
  const x = code ?? fromUrl;
  return (
    <header className="fx-top">
      <Link href="/" className="fx-brand">SOS<span>ora</span></Link>
      <nav aria-label="SOSora">
        {x ? <a href={`/community?x=${x}`} target="_blank" rel="noreferrer">Community</a> : null}
        {LINKS.map(([href, label]) => <Link key={href} href={x ? `${href}?x=${x}` : href} aria-current={here === href ? "page" : undefined}>{label}</Link>)}
      </nav>
      <div className="fx-top-end">{children}<span className="fx-tag">Simulated exercise</span></div>
    </header>
  );
}
