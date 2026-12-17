import png from "../assets/screens/sessions.png";
import webp from "../assets/screens/sessions.webp";

/** Where the screen's first row sits, as a share of the image's height: the cord starts there. */
export const START_ROW = 0.434;

export function SessionsScreen({ startRef }: { startRef?: (element: HTMLElement | null) => void }) {
  return (
    <figure className="relative z-2 m-0 ml-11">
      {/* No overflow clipping: the start node sticks out to the left of the picture. */}
      <div className="rounded-[18px] border border-track bg-surface">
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
          {/* The start node, level with the first row, tied to the screen. */}
          <div aria-hidden="true" style={{ top: `${START_ROW * 100}%` }} className="pointer-events-none absolute -left-11 h-1 w-11 -translate-y-1/2 bg-ink" />
          <div
            ref={startRef}
            aria-hidden="true"
            style={{ top: `${START_ROW * 100}%` }}
            className="pointer-events-none absolute -left-[62px] size-[26px] -translate-y-1/2 rounded-full bg-blue"
          />
        </div>
      </div>
      <figcaption className="mt-4 text-sm text-quiet min-[861px]:text-right">
        Every conversation on your computer in one list, whichever agent and account it came from.
      </figcaption>
    </figure>
  );
}
