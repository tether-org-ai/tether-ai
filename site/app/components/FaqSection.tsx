import { Link } from "react-router";
import { agents } from "../content/agents";
import { href } from "../site-map";

const nine = agents.map((agent) => agent.name);

/** The four questions people ask first. The answer of each box is in the page; hovering or focusing the box unveils it. */
const questions = [
  [
    "Does anything leave my machine?",
    "No. Tether.ai reads files that are already on your computer, has no analytics and loads nothing from the internet. The one exception is a handoff you ask a model to write, and it asks first.",
  ],
  [
    "Can it break my agents' files?",
    "Every change is shown to you first, copied before it is written and read back after. If anything looks wrong it rolls back, and you can undo it later.",
  ],
  [
    "Which agents does it work with?",
    `Today it works with ${nine.slice(0, -1).join(", ")} and ${nine.at(-1)}. Their sessions, skills and MCP servers appear together.`,
  ],
  [
    "Does it cost anything?",
    "No. It is open source under the MIT license, runs on your own machine and needs no account with us.",
  ],
] as const;

export function FaqSection() {
  return (
    <section
      id="faq"
      aria-labelledby="faq-title"
      className="faq relative z-2 mx-auto max-w-[1200px] px-5 pb-32 md:px-10"
    >
      <h2 id="faq-title" className="m-0 mb-10 text-[clamp(36px,4.5vw,52px)] leading-none">
        Questions people ask
      </h2>
      <div className="grid gap-5 md:grid-cols-2">
        {questions.map(([question, answer], i) => (
          // The box is focusable so the keyboard unveils the answer the way a pointer does.
          <div
            key={question}
            role="group"
            tabIndex={0}
            aria-labelledby={`faq-q-${i}`}
            className="faq-card relative flex min-h-[210px] flex-col gap-4 rounded-2xl border border-line bg-surface p-7"
          >
            <h3 id={`faq-q-${i}`} className="m-0 text-[26px] leading-tight">
              {question}
            </h3>
            <p data-faq-answer className="faq-answer m-0 text-lg leading-relaxed text-body">
              {answer}
            </p>
            <svg className="faq-cue" width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
              <circle cx="11" cy="11" r="9.5" />
              <path d="M11 6.5v9M6.5 11h9" />
            </svg>
          </div>
        ))}
      </div>
      <p className="m-0 mt-8 text-body">
        <Link to={href("faq")} className="text-ink underline underline-offset-2">
          More answers in the docs
        </Link>
      </p>
    </section>
  );
}
