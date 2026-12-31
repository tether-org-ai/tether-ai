import { Link } from "react-router";
import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("docker");

export default function Docker() {
  return (
    <DocPage id="docker">
      <p>
        The container runs Tether.ai next to your agents' folders, which you mount into it. Start with the three steps
        on <Link to={href("install", "docker")}>the install page</Link>.
      </p>
      <Section id="compose" title="The Compose file">
        <CodeBlock
          lang="yaml"
          code={`services:
  init:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "0:0"
    entrypoint: ["sh", "-c", "chown \${TETHER_UID:-1000}:\${TETHER_GID:-1000} /data || true"]
    volumes:
      - \${HOME}/.tether:/data
    restart: "no"
  tether:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "\${TETHER_UID:-1000}:\${TETHER_GID:-1000}"
    depends_on:
      init:
        condition: service_completed_successfully
    ports:
      - "127.0.0.1:\${TETHER_PORT:-8765}:8765"
    environment:
      TETHER_HOME_MAP: "\${HOME}=/host-home"
    volumes:
      - \${HOME}/.tether:/data
      - \${HOME}:/host-home:ro
      - \${HOME}/.claude:/host-home/.claude
      - \${HOME}/.config/Claude:/host-home/.config/Claude
      - \${HOME}/.codex:/host-home/.codex
      # The other agents can be read without these lines, and changed only with them:
      # - \${HOME}/.local/share/opencode:/host-home/.local/share/opencode
      # - \${HOME}/.config/opencode:/host-home/.config/opencode
      # - \${HOME}/.grok:/host-home/.grok
      # - \${HOME}/.cursor:/host-home/.cursor
      # - \${HOME}/.gemini:/host-home/.gemini
    restart: unless-stopped`}
        />
        <p>
          Remove the mount of any agent you do not have: Docker would create the folder, owned by root. For the
          other agents you use, remove the <Code>#</Code> before their folders: OpenCode has two, Cursor CLI is{" "}
          <Path>.grok</Path>, both Cursors keep their settings in <Path>.cursor</Path>, and both Antigravities are in{" "}
          <Path>.gemini</Path>. See the <Link to={href("agents")}>agents pages</Link>.
        </p>
      </Section>
      <Section id="ids" title="Who owns the files">
        <p>
          The container runs with the user and group id you give it in <Code>TETHER_UID</Code> and{" "}
          <Code>TETHER_GID</Code>, so what it writes belongs to you. A small <Code>init</Code> service runs once before
          Tether.ai starts and hands <Path>~/.tether</Path> to that user, so there is no folder to create by hand.
        </p>
      </Section>
      <Section id="paths" title="Paths look like your machine's">
        <p>
          <Code>TETHER_HOME_MAP</Code> makes folders show as they are on your machine, so a resume command works when you
          paste it in your own terminal.
        </p>
      </Section>
      <Section id="changes" title="What it can see and change">
        <p>
          Your home folder is mounted read-only (<Code>:ro</Code>), so that a switch to another account is seen at once.
          The container can see every file in it, but Tether.ai opens only the agents' own folders and files. The agent
          folders are writable, and change only when you apply a change it has shown you.
        </p>
        <p>
          To allow no changes, set <Code>TETHER_READ_ONLY</Code> to <Code>"1"</Code> in the file. A container cannot see
          the programs on your computer, so close an agent before you change its settings.
        </p>
      </Section>
      <Section id="commands" title="Run commands in the container">
        <CodeBlock
          code={"docker compose exec tether tether doctor\ndocker compose exec tether tether admin reset-password"}
          lang="shell"
        />
      </Section>
    </DocPage>
  );
}
