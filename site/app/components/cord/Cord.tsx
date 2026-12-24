// The cord over the home page and the dot that follows the reader's scroll. Scrolling writes to the DOM directly;
// React renders again only when the dot's logo changes.
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { LogoId } from "../../content/agents";
import { AgentLogo } from "../AgentLogo";
import { atHeight, buildCordPath, logoAfter, sampleCord, stationsPassed, type Point, type Sample } from "./path";
import type { HomeAnchors } from "./types";

/** How far down the viewport the dot rides. */
const RIDE = 0.55;

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

type Props = { anchors: RefObject<HomeAnchors>; root: RefObject<HTMLElement | null> };

export function Cord(props: Props) {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted ? <CordOverlay {...props} /> : null;
}

function CordOverlay({ anchors, root }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const clip = useRef<SVGRectElement>(null);
  const dot = useRef<HTMLDivElement>(null);
  const [logo, setLogo] = useState<LogoId>("claude");
  const [pop, setPop] = useState(false);

  // Before the browser paints, so the dot is never seen at the corner.
  useLayoutEffect(() => {
    const page = root.current;
    const overlay = svg.current;
    // Without ResizeObserver the cord could drift off its stations, so it is not drawn at all.
    if (!page || !overlay || !("ResizeObserver" in window)) return;
    const paths = [...overlay.querySelectorAll<SVGPathElement>("path")];
    const travelled = paths.filter((p) => p.hasAttribute("data-cord-travelled"));
    let samples: Sample[] = [];
    let length = 0;
    let stationYs: number[] = [];
    let ringY = 0;
    let shown: LogoId = "claude";
    let scrollFrame = 0;
    let measureFrame = 0;
    let popTimer = 0;

    function update() {
      if (!length || !dot.current) return;
      const scroller = document.documentElement;
      const max = scroller.scrollHeight - window.innerHeight;
      const top = page!.getBoundingClientRect().top;
      let point = samples[samples.length - 1]!;
      if (max > 8) {
        const view = window.innerHeight;
        // On a tall screen the ring can still be below the riding line at full scroll: close the gap over the last screen.
        const pageTop = top + window.scrollY;
        const short = Math.max(0, ringY - (max + view * RIDE - pageTop));
        const lastStretch = Math.min(1, Math.max(0, (window.scrollY - (max - view)) / view));
        point = atHeight(samples, view * RIDE - top + short * lastStretch);
      }
      const { s } = point;
      for (const path of travelled) path.setAttribute("stroke-dashoffset", String(Math.max(0, length - s)));
      dot.current.style.transform = `translate(${point.x}px, ${point.y}px)`;
      page!.style.setProperty("--q", (s / length).toFixed(3));
      anchors.current.stations.forEach((node, i) => node?.toggleAttribute("data-passed", stationYs[i]! <= point.y + 2));
      const next = logoAfter(stationsPassed(stationYs, point.y));
      if (next !== shown) {
        shown = next;
        setLogo(next);
        if (!reduced()) {
          window.clearTimeout(popTimer);
          setPop(true);
          popTimer = window.setTimeout(() => setPop(false), 240);
        }
      }
    }

    function measure() {
      const a = anchors.current;
      const elements = [a.start, a.featuresTop, ...a.stations, a.notRunning, a.privacyTop, a.privacyBottom, a.ring];
      if (elements.some((el) => !el) || !a.privacy) return;
      const origin = page!.getBoundingClientRect();
      const points: Point[] = elements.map((el) => {
        const box = el!.getBoundingClientRect();
        return { x: box.left - origin.left + box.width / 2, y: box.top - origin.top + box.height / 2 };
      });
      const d = buildCordPath(points);
      overlay!.setAttribute("width", String(origin.width));
      overlay!.setAttribute("height", String(origin.height));
      const band = a.privacy.getBoundingClientRect();
      clip.current!.setAttribute("y", String(band.top - origin.top));
      clip.current!.setAttribute("height", String(band.height));
      clip.current!.setAttribute("width", String(origin.width));
      for (const path of paths) path.setAttribute("d", d);
      samples = sampleCord(points);
      length = samples[samples.length - 1]!.s;
      // Dashes are counted in the table's units, whatever length the browser measures.
      for (const path of travelled) {
        path.setAttribute("pathLength", String(length));
        path.setAttribute("stroke-dasharray", `${length} ${length}`);
      }
      stationYs = points.slice(2, 2 + a.stations.length).map((p) => p.y);
      ringY = points.at(-1)!.y;
      overlay!.setAttribute("data-cord-ready", "true");
      update();
    }

    const onScroll = () => {
      scrollFrame ||= requestAnimationFrame(() => {
        scrollFrame = 0;
        update();
      });
    };
    const onLayout = () => {
      cancelAnimationFrame(measureFrame);
      measureFrame = requestAnimationFrame(measure);
    };

    measure();
    const observer = new ResizeObserver(onLayout);
    observer.observe(page);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onLayout);
    void document.fonts.ready.then(onLayout);
    const images = [...page.querySelectorAll("img")];
    images.forEach((img) => img.addEventListener("load", onLayout));
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onLayout);
      images.forEach((img) => img.removeEventListener("load", onLayout));
      cancelAnimationFrame(scrollFrame);
      cancelAnimationFrame(measureFrame);
      window.clearTimeout(popTimer);
    };
  }, [anchors, root]);

  const stroke = { fill: "none", strokeLinecap: "round" as const };
  return (
    <>
      <svg ref={svg} aria-hidden="true" className="pointer-events-none absolute top-0 left-0 z-1">
        <defs>
          <clipPath id="cord-night">
            <rect ref={clip} x="0" />
          </clipPath>
        </defs>
        <path data-cord-track {...stroke} className="stroke-track" strokeWidth="2" />
        <path data-cord-travelled {...stroke} className="stroke-ink" strokeWidth="4" />
        <g clipPath="url(#cord-night)">
          <path {...stroke} className="stroke-night-line" strokeWidth="2" />
          <path data-cord-travelled {...stroke} className="stroke-on-night" strokeWidth="4" />
        </g>
      </svg>
      <div ref={dot} data-cord-dot data-logo={logo} aria-hidden="true" className="pointer-events-none absolute top-0 left-0 z-2">
        <div
          className={`cord-dot ${pop ? "scale-[1.22]" : ""} -mt-[23px] -ml-[23px] flex size-[46px] items-center justify-center rounded-full border-2 border-ink bg-surface`}
        >
          <AgentLogo id={logo} size={22} />
        </div>
      </div>
    </>
  );
}
