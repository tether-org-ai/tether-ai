import type { ReactNode } from "react";

import mark from "../assets/tether-mark-on-dark.svg";

/**
 * The frame of the full-page screens outside the shell (/setup and /login): the first-run board's ink page with its
 * mark and name, and a white card of 14 px corners and 28 px padding for the form.
 */
export function AuthCard({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <main className="flex min-h-full items-center justify-center bg-night px-8 py-14">
      <div className="flex w-full max-w-[420px] flex-col gap-7">
        <div className="flex items-center gap-[10px]">
          <img src={mark} alt="" width={45} height={45} className="m-[-4.5px] block flex-none" />
          <span className="font-display text-[22px] font-semibold text-white">tether.ai</span>
        </div>
        <div className="rounded-dialog bg-surface p-7 text-ink">
          <h1 className="text-[20px] font-semibold">{title}</h1>
          {intro === undefined ? null : <p className="mt-1.5 leading-5 text-quiet">{intro}</p>}
          <div className="mt-[18px]">{children}</div>
        </div>
      </div>
    </main>
  );
}
