import { useEffect, useState } from "react";

const icon = { width: "0.72em", height: "0.72em", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2.2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };

const WORDS = [
  {
    text: "sessions",
    color: "text-word-a",
    icon: (
      <svg {...icon}>
        <path d="M4 5h16v11H9l-5 4z" />
        <path d="M8 9.5h8M8 12.5h5" />
      </svg>
    ),
  },
  {
    text: "MCPs",
    color: "text-word-b",
    icon: (
      <svg {...icon}>
        <path d="M9 3v5M15 3v5M6 8h12v4a6 6 0 01-12 0zM12 18v3" />
      </svg>
    ),
  },
  {
    text: "Skills",
    color: "text-word-c",
    icon: (
      <svg {...icon}>
        <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7z" />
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
      className="m-0 text-[clamp(40px,4.7vw,68px)] leading-[1.04] tracking-[-0.015em]"
    >
      <span className="sr-only">Manage sessions, MCPs and skills for the agent you like in one place</span>
      <span aria-hidden="true">
        Manage{" "}
        <span className="inline-grid align-baseline" data-rotating>
          {WORDS.map((word, i) => (
            <span
              key={word.text}
              data-word={word.text}
              data-active={i === index ? "" : undefined}
              className={`${word.color} col-start-1 row-start-1 inline-flex items-center gap-[0.16em] transition-[opacity,translate] duration-300 motion-reduce:transition-none ${
                i === index ? "translate-y-0 opacity-100" : "translate-y-[0.25em] opacity-0"
              }`}
            >
              {word.icon}
              {word.text}
            </span>
          ))}
        </span>{" "}
        for the agent you like
        <span className="mt-2 block text-[0.62em] leading-[1.1] text-quiet">in one place</span>
      </span>
    </h1>
  );
}
