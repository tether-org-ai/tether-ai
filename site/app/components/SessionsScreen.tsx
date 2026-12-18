import png from "../assets/screens/sessions.png";
import webp from "../assets/screens/sessions.webp";

export function SessionsScreen({ startRef }: { startRef?: (element: HTMLElement | null) => void }) {
  return (
    <figure className="relative z-2 mx-auto flex w-full max-w-[880px] flex-col gap-4">
      {/* No overflow clipping: the start node sits on the lower edge of the frame, and the cord leaves from there. */}
      <div className="relative rounded-[18px] border border-track bg-surface">
        <div
          aria-hidden="true"
          className="flex h-11 items-center gap-2 rounded-t-[17px] border-b border-line bg-[#ebeef2] px-4"
        >
          <span className="size-[11px] rounded-full bg-track" />
          <span className="size-[11px] rounded-full bg-track" />
          <span className="size-[11px] rounded-full bg-track" />
          <span className="mx-auto rounded-lg bg-surface px-3.5 py-1 text-[13px] text-quiet">127.0.0.1:8765/sessions</span>
          <span className="w-12" />
        </div>
        <div className="relative">
          <picture>
            <source type="image/webp" srcSet={webp} />
            <img
              src={png}
              width={1183}
              height={717}
              fetchPriority="high"
              alt="The Tether.ai Sessions screen: 1,476 conversations from 9 agents in one table, with each conversation's agent, account, project, tokens and last update"
              className="block h-auto w-full rounded-b-[17px]"
            />
          </picture>
        </div>
        <div
          ref={startRef}
          aria-hidden="true"
          className="pointer-events-none absolute bottom-0 left-1/2 size-[26px] -translate-x-1/2 translate-y-1/2 rounded-full bg-blue"
        />
      </div>
      <figcaption className="order-first text-sm text-quiet min-[861px]:order-last min-[861px]:max-w-[calc(50%-32px)]">
        Every conversation on your computer in one list, whichever agent and account it came from.
      </figcaption>
    </figure>
  );
}
