import { Code, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import sessionPrune from "../../../assets/screens/session-prune.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("read-sessions");

export default function ReadSessions() {
  return (
    <DocPage id="read-sessions">
      <p>Open a session from the list or from a search result. Every agent's sessions read the same way.</p>
      <Screen
        src={sessionPrune}
        width={1183}
        height={701}
        alt="A session open in the viewer with prune mode on: tool output ticked to leave out, a bar showing the size before and after, and the resume command and details on the right"
        caption="A session as you read it, with the resume command and details on the right. Here prune mode is on: tick what to leave out, and the bar shows the size before and after."
      />
      <Section id="conversation" title="The conversation">
        <p>
          Your messages and the agent's answers are shown in order, formatted. A tool call is one line with the tool's
          name and a short summary; open it to see its input and output. Thinking is folded and read-only. Images appear
          where they were sent.
        </p>
      </Section>
      <Section id="branches" title="Branches">
        <p>
          When a conversation was rewound or retried, you read the latest path, and a marker shows that other branches
          exist at that point.
        </p>
      </Section>
      <Section id="header" title="What the header tells you">
        <p>
          The title, agent, account, project folder, token count and, for a session someone sent you, who shared it.
          Where an agent records no token counts, the number is marked as estimated.
        </p>
      </Section>
      <Section id="resume" title="Resume it">
        <p>
          <strong>Resume</strong> gives you the command that continues the session in its agent, ready to copy, such as{" "}
          <Code>claude --resume</Code> or <Code>codex resume</Code>. Agents without such a command reopen sessions from
          inside the app.
        </p>
      </Section>
      <Section id="export" title="Export it">
        <p>Save a session as Markdown, to read or paste elsewhere, or as JSON in Tether.ai's own format.</p>
        <CodeBlock code={"tether show 3f9a2c\ntether export 3f9a2c --format md --output session.md"} lang="shell" />
      </Section>
    </DocPage>
  );
}
