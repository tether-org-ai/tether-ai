import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { briefQuery } from "../../lib/handoff";
import { describeError } from "../../lib/problem";
import { ModelBrief } from "./model-brief";
import { Button } from "../ui/button";
import { CopyButton } from "../ui/copy-button";
import { AreaField } from "../ui/field";
import { Spinner } from "../ui/spinner";

/** The brief of a session (FR-SES-12), which the person can change before it goes anywhere. */
export function BriefField({
  sessionKey,
  text,
  onChange,
}: {
  sessionKey: string;
  /** The brief as it is now, or null until it is here. */
  text: string | null;
  onChange: (text: string) => void;
}) {
  const made = useQuery(briefQuery(sessionKey));
  const [by, setBy] = useState<"rules" | "model">("rules");
  useEffect(() => {
    if (text === null && made.data !== undefined) onChange(made.data.text);
  }, [text, made.data, onChange]);

  if (made.isError)
    return (
      <div role="alert" className="mt-3 flex flex-col items-start gap-2 text-danger">
        {describeError(made.error)}
        <Button
          onClick={() => {
            void made.refetch();
          }}
        >
          Try again
        </Button>
      </div>
    );
  if (text === null)
    return (
      <div className="mt-3">
        <Spinner label="Writing the brief" />
      </div>
    );
  return (
    <div className="mt-3 flex flex-col items-start gap-2 [&>div]:w-full">
      <AreaField
        label="Brief"
        rows={10}
        value={text}
        className="font-mono text-meta"
        hint={`${text.length.toLocaleString("en-US")} characters, ${by === "model" ? "written by the model. Check it, and change" : "made by rules on this computer. Change"} what you like.`}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      <CopyButton text={text} label="Copy the brief" />
      {made.data?.model && (
        <ModelBrief
          sessionKey={sessionKey}
          offer={made.data.model}
          onWritten={(written) => {
            setBy("model");
            onChange(written);
          }}
        />
      )}
    </div>
  );
}
