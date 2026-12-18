import { useEffect, useState } from "react";
import { Link } from "react-router";
import {
  guessSystem,
  INSTALL,
  METHODS,
  SYSTEMS,
  type Method,
  type System,
} from "../content/install";
import { LICENSE } from "../links";
import { href } from "../site-map";
import { CodeBlock } from "./docs/CodeBlock";
import { Tabs } from "./Tabs";

/** Two ways to start Tether.ai on each of the three systems. Every combination is in the page; one is shown. */
export function InstallSection() {
  const [method, setMethod] = useState<Method>("uvx");
  const [system, setSystem] = useState<System>("linux");
  useEffect(() => setSystem(guessSystem(navigator.userAgent)), []);

  return (
    <section
      id="install"
      aria-labelledby="install-title"
      className="relative z-2 mx-auto max-w-[1200px] px-5 pb-32 md:px-10"
    >
      <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between md:gap-10">
        <div className="flex max-w-[560px] flex-col gap-4">
          <h2
            id="install-title"
            className="m-0 text-[clamp(36px,4.5vw,52px)] leading-none"
          >
            Install Tether.ai
          </h2>
          <p className="m-0 text-lg leading-relaxed text-body">
            One command starts it on your own machine and opens it in your
            browser.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Tabs
            label="Install with"
            tabs={METHODS}
            value={method}
            onChange={setMethod}
            prefix="method"
            controls={`install-${method}-${system}`}
          />
          <Tabs
            label="Your system"
            tabs={SYSTEMS}
            value={system}
            onChange={setSystem}
            prefix="system"
            controls={`install-${method}-${system}`}
          />
        </div>
      </div>
      <div className="mt-8">
        {METHODS.flatMap((m) =>
          SYSTEMS.map((s) => (
            <div
              key={`${m.id}-${s.id}`}
              id={`install-${m.id}-${s.id}`}
              role="tabpanel"
              aria-labelledby={`method-${m.id}`}
              hidden={m.id !== method || s.id !== system}
              className="rounded-[20px] border border-line bg-surface p-6 text-left md:p-8"
            >
              <ol className="m-0 flex list-none flex-col gap-6 p-0">
                {INSTALL[m.id][s.id].map((step, i) => (
                  <li
                    key={step.title}
                    className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-4"
                  >
                    <span
                      aria-hidden="true"
                      className="flex size-7 items-center justify-center rounded-full bg-ink text-sm font-semibold text-surface"
                    >
                      {i + 1}
                    </span>
                    <div className="min-w-0">
                      <p className="m-0 mb-2.5 pt-0.5 font-semibold">
                        {step.title}
                      </p>
                      <CodeBlock code={step.code} lang={step.lang} />
                      {step.note && (
                        <p className="m-0 -mt-1 text-sm leading-relaxed text-quiet">
                          {step.note}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          )),
        )}
        <p className="m-0 mt-6 max-w-[620px] text-[15px] leading-relaxed text-quiet">
          Free and open source under the{" "}
          <a href={LICENSE} className="text-focus underline underline-offset-2">
            MIT license
          </a>
          . More ways to install, and what to do next, are in the{" "}
          <Link
            to={href("install")}
            className="text-focus underline underline-offset-2"
          >
            install guide
          </Link>
          .
        </p>
      </div>
    </section>
  );
}
