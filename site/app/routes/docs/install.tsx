import { Link } from "react-router";
import { Code, Path, Section, Steps } from "../../components/docs/blocks";
import { CodeBlock } from "../../components/docs/CodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { pageMeta } from "../../meta";
import { href } from "../../site-map";

export const meta = () => pageMeta("install");

export default function Install() {
  return (
    <DocPage id="install">
      <p>
        Tether.ai runs on Linux, macOS and Windows. Start it with <a href="https://docs.astral.sh/uv/">uv</a> or pipx,
        or run it in Docker.
      </p>
      <Section id="try" title="Try it with one command">
        <CodeBlock code="uvx tether-hub" lang="shell" />
        <p>
          <Code>uvx</Code> downloads Tether.ai into a cached environment and starts it. The server listens on{" "}
          <Code>http://127.0.0.1:8765</Code> and your browser opens on it. Stop it with <Code>Ctrl+C</Code>.
        </p>
      </Section>
      <Section id="install" title="Install it">
        <CodeBlock code={"uv tool install tether-hub\ntether"} lang="shell" />
        <p>
          <Code>pipx install tether-hub</Code> works too. Either one puts the <Code>tether</Code> command on your path.
          With no arguments it starts the server and opens the browser, like <Code>tether serve</Code>. Upgrade with{" "}
          <Code>uv tool upgrade tether-hub</Code>.
        </p>
      </Section>
      <Section id="docker" title="Run it with Docker">
        <p>
          The image is <Code>ghcr.io/tether-org-ai/tether-ai</Code>, for Intel and ARM. The sample Compose file runs it
          as your user, mounts your agent folders read-only, and publishes the port on <Code>127.0.0.1</Code> only.
        </p>
        <Steps>
          <li>
            Create the data folder, so that it belongs to you, and fetch the Compose file.
            <CodeBlock
              code={
                "mkdir -p ~/.tether\ncurl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml"
              }
              lang="shell"
            />
          </li>
          <li>
            Start it as your own user.
            <CodeBlock code="TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d" lang="shell" />
          </li>
          <li>
            Read the setup link and its one-time code in the log.
            <CodeBlock code="docker compose logs tether" lang="shell" />
          </li>
        </Steps>
        <p>
          On macOS, edit <Path>compose.yaml</Path> to mount <Path>~/Library/Application Support/Claude</Path> instead of{" "}
          <Path>~/.config/Claude</Path>: the line is there, commented out. The <Link to={href("docker")}>Docker guide</Link>{" "}
          covers the rest.
        </p>
      </Section>
      <Section id="next" title="Next">
        <p>
          <Link to={href("first-run")}>Create the admin account</Link>. If something looks wrong, run{" "}
          <Code>tether doctor</Code>: it shows the version, where Tether.ai looks for agents and what it found.
        </p>
      </Section>
    </DocPage>
  );
}
