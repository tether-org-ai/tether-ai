import type { Station as StationData } from "../content/stations";
import { FeatureDemo } from "./FeatureDemo";
import { Rich } from "./Rich";

type Props = { station: StationData; side: "right" | "left"; nodeRef?: (element: HTMLElement | null) => void };

/** One stop on the cord. The text comes first in the page, and the grid puts it left or right of the cord. */
export function Station({ station, side, nodeRef }: Props) {
  return (
    <div data-station={station.kind} data-side={side} className="cord-row">
      <div className="cord-text relative z-2 flex flex-col gap-3.5 py-14">
        <h3 className="m-0 text-4xl leading-[1.05]">{station.title}</h3>
        <p className="m-0 max-w-[420px] text-[17px] leading-[1.65] text-body"><Rich>{station.body}</Rich></p>
      </div>
      <div className="cord-gutter">
        <div ref={nodeRef} aria-hidden="true" className="cord-node" />
      </div>
      <div className="cord-demo relative z-2 flex py-14">
        <FeatureDemo kind={station.kind} />
      </div>
    </div>
  );
}
