import { Code, Path, Section } from "../../../components/docs/blocks";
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
        agents has which skill.
      </p>
      <Section id="matrix" title="Compare">
        <p>
          Each row is a skill and each column a profile. A cell says installed, differs or not installed, so copies that
          have drifted apart stand out. Open a skill to read its <Path>SKILL.md</Path> and see its files.
        </p>
        <Screen
          src={skills}
          width={1198}
          height={671}
          alt="The Skills screen: a row per skill and a column per profile, showing installed, differs or not installed, with the selected skill's files on the right"
          caption="A row per skill and a column per profile. A filled dot is the same as the others, a ring means the contents differ, and a dashed dot means not installed."
        />
      </Section>
      <Section id="copy" title="Copy, edit and delete">
        <p>
          Copy a skill to one or more agents, for your whole account or one project, as a real copy or a link. A skill
          is copied as it is, never converted; if the target agent does not support something in it, you are told
          before anything is written. You can edit a skill in the built-in editor, create one, or delete it from one
          agent or all of them.
        </p>
      </Section>
      <Section id="terminal" title="In the terminal">
        <CodeBlock code={"tether skills list\ntether skills show code-review\ntether skills copy --help"} lang="shell" />
        <p>
          <Code>tether skills sync</Code> keeps a chosen group of skills the same across chosen agents.
        </p>
      </Section>
    </DocPage>
  );
}
