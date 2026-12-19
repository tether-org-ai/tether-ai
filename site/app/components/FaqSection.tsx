import { Link } from "react-router";
import { agents } from "../content/agents";
import { href } from "../site-map";

const nine = agents.map((agent) => agent.name);

/** The four questions people ask first. The answer of each box is in the page; hovering or focusing the box unveils it. */
const questions = [
  [
    "Does it do the same thing as T3 Code?",
    "No. T3 Code is a front end for running agents. Tether.ai doesn't run agents: it manages the sessions, skills, MCP servers and accounts they leave on your computer. The two do different jobs and can be used together.",
  ],
  [
    "Which agents does it work with?",
    `Today it works with ${nine.slice(0, -1).join(", ")} and ${nine.at(-1)}. Their sessions, skills and MCP servers appear together.`,
  ],
  [
    "Does anything leave my machine?",
    "No. Tether.ai reads files that are already on your computer, has no analytics and loads nothing from the internet. The one exception is a handoff you ask a model to write, and it asks first.",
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
      <div className="mb-10 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <h2 id="faq-title" className="m-0 text-[clamp(36px,4.5vw,52px)] leading-none">
          Questions people ask
        </h2>
        <Link to={href("faq")} className="text-body underline underline-offset-2 hover:text-ink">
          More answers in the docs
        </Link>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {questions.map(([question, answer], i) => (
          // The slot keeps its small size in the page. The box inside it is the same size at rest, grows downwards over what
          // is below while it is hovered or focused, and is focusable so the keyboard does what a pointer does.
          <div key={question} className="faq-slot relative">
            <div aria-hidden="true" data-q={question} className="faq-sizer" />
            <div
              role="group"
              tabIndex={0}
              aria-labelledby={`faq-q-${i}`}
              className="faq-card rounded-2xl border border-line bg-surface"
            >
              <h3 id={`faq-q-${i}`} className="faq-q m-0">
                {question}
              </h3>
              <div className="faq-reveal">
                <p data-faq-answer className="faq-answer m-0 text-lg leading-relaxed text-body">
                  {answer}
                </p>
              </div>
              <svg className="faq-cue" width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                <circle cx="11" cy="11" r="9.5" />
                <path d="M11 6.5v9M6.5 11h9" />
              </svg>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
