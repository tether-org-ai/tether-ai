import { useEffect, useRef, useState } from "react";

import { formatCount } from "../../lib/format";
import { askModel, checkModel, type ModelCheck, type ModelOffer } from "../../lib/handoff";
import { describeError } from "../../lib/problem";
import { hiddenTextProblem, textsOf } from "../../lib/sharing";
import { Button } from "../ui/button";
import { AreaField } from "../ui/field";

/** A ref that is the same at every render, so the focus moves only when the element appears. */
function focusOnce(node: HTMLElement | null) {
  node?.focus();
}

/**
 * Let the model that is set up write the brief (FR-SES-12). The person first types what must not be sent, then sees the
 * address, the size and what was hidden, and only the button there sends it. Each time asks again. When the model writes
 * nothing, the brief stays as it is, with the person's own changes, and the reason is shown.
 */
export function ModelBrief({
  sessionKey,
  offer,
  onWritten,
}: {
  sessionKey: string;
  offer: ModelOffer;
  onWritten: (text: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [check, setCheck] = useState<ModelCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const waiting = useRef<AbortController | null>(null);
  useEffect(() => () => waiting.current?.abort(), []); // an answer that comes after the dialog closed is dropped

  const texts = textsOf(typed);
  const problem = hiddenTextProblem(texts);

  async function run(work: (signal: AbortSignal) => Promise<void>) {
    const mine = new AbortController();
    waiting.current = mine;
    setBusy(true);
    setError(null);
    try {
      await work(mine.signal);
    } catch (reason) {
      if (!mine.signal.aborted) {
        setError(describeError(reason));
        setCheck(null);
      }
    } finally {
      if (!mine.signal.aborted) setBusy(false);
    }
  }

  const look = () =>
    run(async (signal) => {
      const found = await checkModel(sessionKey, texts);
      if (!signal.aborted) setCheck(found);
    });
  const send = (confirm: string) =>
    run(async (signal) => {
      const written = await askModel(sessionKey, texts, confirm, signal);
      setCheck(null);
      if (written.problem === null) {
        setOpen(false);
        onWritten(written.text);
      } else {
        setError(`${written.problem} The brief is still the one from before.`);
      }
    });

  if (offer.problem !== null)
    return <p className="text-label text-quiet">A model cannot write it yet. {offer.problem}</p>;
  if (!open)
    return (
      <Button
        onClick={() => {
          setOpen(true);
        }}
      >
        Let {offer.model} write it
      </Button>
    );
  return (
    <section aria-label="Let a model write it" className="rounded-button border border-control-edge p-3">
      {check === null ? (
        <>
          <AreaField
            label="Text that must not be sent (optional)"
            value={typed}
            rows={3}
            placeholder={"A password\nA customer's name"}
            // A browser may send what it checks the spelling of to a server.
            spellCheck={false}
            autoComplete="off"
            className="font-mono text-code"
            hint="One on each line, exactly as it is in the session. Tether.ai hides nothing else."
            error={problem}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
          <div className="mt-3 flex gap-2">
            <Button busy={busy} disabled={problem !== undefined} onClick={() => void look()}>
              See what would be sent
            </Button>
            <Button
              variant="quiet"
              onClick={() => {
                setOpen(false);
                setError(null);
              }}
            >
              Keep the rules
            </Button>
          </div>
        </>
      ) : (
        <>
          <h3 ref={focusOnce} tabIndex={-1} className="text-meta font-medium outline-none">
            This session will be sent to {check.is_local ? "a model on this computer" : "another company or computer"}
          </h3>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-meta">
            <dt className="text-quiet">Address</dt>
            <dd className="font-mono text-code break-all">{check.url}</dd>
            <dt className="text-quiet">Model</dt>
            <dd className="font-mono text-code break-all">{check.model}</dd>
            <dt className="text-quiet">Size</dt>
            <dd>
              {formatCount(check.characters)} characters
              {check.left_out > 0 && `, without ${formatCount(check.left_out)} messages in the middle that do not fit`}
            </dd>
          </dl>
          <p className="mt-2 text-label text-quiet">
            It has the messages, the tool calls and their output. Thinking and pictures are not sent.
          </p>
          {!check.is_encrypted && !check.is_local && (
            <p className="mt-2 text-caution-fg">
              The address starts with http, so others on the network can read it on the way.
            </p>
          )}
          {texts.length === 0 ? (
            <p className="mt-2 text-caution-fg">Nothing in it is hidden.</p>
          ) : (
            <ul aria-label="Text that is hidden" className="mt-2 flex max-h-40 flex-col gap-1 overflow-auto">
              {texts.map((text, index) => (
                <li key={text}>
                  <span className="font-mono text-code break-all">{text}</span> <Found count={check.found[index]} />
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3 flex gap-2">
            <Button variant="primary" busy={busy} onClick={() => void send(check.confirm)}>
              Send it
            </Button>
            <Button
              variant="quiet"
              disabled={busy}
              onClick={() => {
                setCheck(null);
              }}
            >
              Back
            </Button>
          </div>
          {busy && (
            <p role="status" className="mt-2 text-quiet">
              Waiting for the model. This can take a few minutes.
            </p>
          )}
        </>
      )}
      {error !== null && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
    </section>
  );
}

function Found({ count }: { count: ModelCheck["found"][number] | undefined }) {
  if (count === undefined) return null;
  if (count.conversation === 0)
    return <span className="text-caution-fg">Not found, so nothing is hidden for it. Check capitals and spaces.</span>;
  return (
    <span className="text-quiet">
      hidden {count.conversation === 1 ? "1 time" : `${formatCount(count.conversation)} times`}
      {count.left > 0 && `, and left in ${formatCount(count.left)} pictures or signatures`}
    </span>
  );
}
