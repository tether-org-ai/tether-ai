import { Button, type ButtonProps } from "../ui/button";

/** Why nothing on the Skills and MCP servers screens can be changed: both are a read-only beta. */
export const READ_ONLY = "Read-only while this section is in beta";

/** A button that changes something: shown as the design has it, disabled, with the reason as its tip. */
export function ReadOnlyButton(props: Omit<ButtonProps, "disabled" | "title" | "onClick">) {
  return <Button {...props} disabled title={READ_ONLY} />;
}

/** Says which plugin brings the skill or server that is open. */
export function PluginNote({ plugin }: { plugin: string | null }) {
  return plugin === null ? null : <p className="text-[13px] text-quiet">It comes from the {plugin} plugin.</p>;
}
