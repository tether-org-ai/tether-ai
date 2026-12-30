import { Code, Note, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import skills from "../../../assets/screens/skills.webp";
import { Screen } from "../../../components/docs/Screen";

export const meta = () => pageMeta("skills");

export default function Skills() {
  return (
    <DocPage id="skills">
      <p>
        A skill is a folder with a <Path>SKILL.md</Path> file. The <strong>Skills</strong> screen shows which of your
        agents has which skill, including the ones that come with Claude and Codex plugins.
      </p>
      <Note>This screen is a beta, and read-only for now. Only a sync group (below) changes files from it.</Note>
      <Section id="matrix" title="Compare">
        <p>
          Each row is a skill and each column a profile. A cell says installed, differs or not installed, so copies that
          have drifted apart stand out. Open a skill to read its <Path>SKILL.md</Path> and see its files.
        </p>
        <Screen
          src={skills}
          width={1440}
          height={810}
          alt="The Skills screen, marked Beta and read-only: a row per skill and a column per profile, showing installed, differs or not installed, with the selected skill's files on the right"
          caption="A row per skill and a column per profile. A filled dot is the same as the others, a ring means the contents differ, and a dashed dot means not installed."
        />
      </Section>
      <Section id="sync" title="Keep them the same">
        <p>
          A sync group is a list of skills that should be the same in several places, with one place as the source. Choose{" "}
          <strong>Add a group</strong> to make one. The screen then shows what differs, and <strong>Fix drift</strong> shows
          the change before you apply it. Nothing runs by itself and nothing is deleted.
        </p>
        <CodeBlock code="tether skills sync --dry-run" lang="shell" />
      </Section>
      <Section id="terminal" title="Copy and delete, in the terminal">
        <CodeBlock
          code={"tether skills list\ntether skills show code-review\ntether skills copy code-review --to codex\ntether skills delete code-review"}
          lang="shell"
        />
        <p>
          Copy a skill to one or more agents, for your whole account or one project, as a real copy or, with{" "}
          <Code>--link</Code>, a link. It is copied as it is, never converted; if the target agent does not support
          something in it, you are told before anything is written. The skills of a plugin can only be viewed.
        </p>
      </Section>
    </DocPage>
  );
}
