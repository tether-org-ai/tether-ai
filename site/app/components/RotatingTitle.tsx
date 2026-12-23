import { useEffect, useState } from "react";
import { useMessages } from "../i18n";
import { BetaBadge } from "./BetaBadge";

const SIZE = { height: "0.78em", "aria-hidden": true, className: "shrink-0" };

// The three icons are drawn with currentColor, so each takes its word's colour in the light and in the dark theme.
const WORDS = [
  {
    text: "sessions",
    beta: false,
    color: "text-word-a",
    // Two sparks. Noun Project, by emiliolonardo_design (credited in the footer).
    icon: (
      <svg {...SIZE} width="0.78em" viewBox="0 0 96 100" fill="currentColor">
        <path d="m72.97,56.78l-15.81-6.9c-3.82-1.67-6.87-4.72-8.54-8.54l-6.9-15.81c-.54-1.23-2.27-1.23-2.81,0l-6.9,15.81c-1.67,3.82-4.72,6.87-8.54,8.54l-15.84,6.91c-1.22.53-1.23,2.27,0,2.81l16.11,7.12c3.81,1.69,6.85,4.75,8.5,8.58l6.68,15.51c.53,1.23,2.28,1.24,2.81,0l6.89-15.79c1.67-3.82,4.72-6.87,8.54-8.54l15.81-6.9c1.23-.54,1.23-2.27,0-2.81Z" />
        <path d="m92.76,26.84l-9.14-3.99c-2.21-.96-3.97-2.73-4.93-4.93l-3.99-9.14c-.31-.71-1.31-.71-1.62,0l-3.99,9.14c-.96,2.21-2.73,3.97-4.93,4.93l-9.15,3.99c-.71.31-.71,1.31,0,1.62l9.31,4.12c2.2.97,3.96,2.75,4.91,4.96l3.86,8.96c.31.71,1.32.71,1.63,0l3.98-9.12c.96-2.21,2.73-3.97,4.93-4.93l9.14-3.99c.71-.31.71-1.31,0-1.62Z" />
      </svg>
    ),
  },
  {
    text: "MCPs",
    beta: true,
    color: "text-word-b",
    icon: (
      <svg {...SIZE} width="0.78em" viewBox="0 0 180 180" fill="none" stroke="currentColor" strokeWidth="12" strokeLinecap="round">
        <path d="M18 84.8528L85.8822 16.9706C95.2548 7.59798 110.451 7.59798 119.823 16.9706V16.9706C129.196 26.3431 129.196 41.5391 119.823 50.9117L68.5581 102.177" />
        <path d="M69.2652 101.47L119.823 50.9117C129.196 41.5391 144.392 41.5391 153.765 50.9117L154.118 51.2652C163.491 60.6378 163.491 75.8338 154.118 85.2063L92.7248 146.6C89.6006 149.724 89.6006 154.789 92.7248 157.913L105.331 170.52" />
        <path d="M102.853 33.9411L52.6482 84.1457C43.2756 93.5183 43.2756 108.714 52.6482 118.087V118.087C62.0208 127.459 77.2167 127.459 86.5893 118.087L136.794 67.8822" />
      </svg>
    ),
  },
  {
    text: "Skills",
    beta: true,
    color: "text-word-c",
    // A scroll with a line of writing, redrawn as outlines from the picture the maintainer chose.
    icon: (
      <svg {...SIZE} width="0.78em" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M2.5 8V6.5A2.5 2.5 0 015 4h12.5A1.5 1.5 0 0119 5.5V14" />
        <path d="M6.5 4v14A2.5 2.5 0 009 20.5h11a2.5 2.5 0 002.5-2.5v-1.5a1.5 1.5 0 00-1.5-1.5H10" />
        <path d="M9.5 9c.8-1.7 1.7-1.7 2.5 0s1.7 1.7 2.5 0" />
      </svg>
    ),
  },
] as const;

export const ROTATE_MS = 2000;

/**
 * The home page's h1. The word after "Manage" changes every two seconds, each with its own icon and colour. The words
 * share one grid cell, so the line never changes width. It stops while the pointer is over the title or focus is in
 * the hero, and it stays on the first word when the visitor asks for less motion. A screen reader reads the whole
 * sentence once.
 */
export function RotatingTitle({ paused = false }: { paused?: boolean }) {
  const m = useMessages().hero;
  const [index, setIndex] = useState(0);
  const [hover, setHover] = useState(false);
  const [still, setStill] = useState(false);

  useEffect(() => {
    const query = matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setStill(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const stopped = paused || hover || still;
  useEffect(() => {
    if (stopped) return;
    const timer = window.setInterval(() => setIndex((i) => (i + 1) % WORDS.length), ROTATE_MS);
    return () => window.clearInterval(timer);
  }, [stopped]);

  return (
    <h1
      onPointerEnter={() => setHover(true)}
      onPointerLeave={() => setHover(false)}
      className="m-0 text-[clamp(34px,3.9vw,56px)] leading-[1.06] tracking-[-0.015em]"
    >
      <span className="sr-only">{m.srTitle}</span>
      <span aria-hidden="true">
        <span className="block whitespace-nowrap">
          {m.lead}{" "}
          <span className="inline-grid align-baseline" data-rotating>
          {WORDS.map((word, i) => (
            <span
              key={word.text}
              data-word={word.text}
              data-active={i === index ? "" : undefined}
              className={`${word.color} relative col-start-1 row-start-1 inline-flex justify-self-start items-center gap-[0.16em] transition-[opacity,translate] duration-300 motion-reduce:transition-none ${
                i === index ? "translate-y-0 opacity-100" : "translate-y-[0.25em] opacity-0"
              }`}
            >
              {word.icon}
              {m.words[i]}
              {/* On a phone the label sits above the word's end: beside it, the line would be wider than the screen. */}
              {word.beta && <BetaBadge className="self-start text-[clamp(11px,0.26em,14px)] max-sm:absolute max-sm:end-0 max-sm:bottom-full" />}
            </span>
          ))}
          </span>
        </span>
        <span className="block">{m.line2}</span>
        <span className="mt-2 block text-[0.62em] leading-[1.1] text-quiet">{m.line3}</span>
      </span>
    </h1>
  );
}
