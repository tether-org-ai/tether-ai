import type { ReactNode } from "react";

import mark from "../tether-mark.svg";

/** The frame of the full-page screens outside the shell (/setup and /login). */
export function AuthCard({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <main className="flex min-h-full items-center justify-center p-6">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-3">
          <img src={mark} alt="" width={32} height={32} />
          <span className="text-lg font-semibold">Tether.ai</span>
        </div>
        <h1 className="text-xl font-semibold">{title}</h1>
        {intro === undefined ? null : <p className="mt-1 text-sm text-muted">{intro}</p>}
        <div className="mt-5">{children}</div>
      </div>
    </main>
  );
}
