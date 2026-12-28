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
        Tether.ai runs on Linux, macOS and Windows. Install it with <a href="https://docs.astral.sh/uv/">uv</a>, pip or
        pipx, or run it in Docker.
      </p>
      <Section id="install" title="Install it">
        <CodeBlock code={"uv tool install tether-hub\ntether"} lang="shell" />
        <p>
          The first command puts <Code>tether</Code> on your path; <Code>pipx install tether-hub</Code> works too. With no
          arguments, <Code>tether</Code> starts the server on <Code>http://127.0.0.1:8765</Code> and opens the browser,
          like <Code>tether serve</Code>. Stop it with <Code>Ctrl+C</Code>.
        </p>
        <p>
          If the terminal says that <Code>tether</Code> is not found, run <Code>uv tool update-shell</Code> and open a new
          terminal. Upgrade with <Code>uv tool upgrade tether-hub</Code>.
        </p>
      </Section>
      <Section id="try" title="Just want to try it?">
        <CodeBlock code="uvx tether-hub" lang="shell" />
        <p>
          <Code>uvx</Code> downloads Tether.ai into a cached environment and starts it, without adding a{" "}
          <Code>tether</Code> command to your machine. Your admin account and your history are kept in{" "}
          <Path>~/.tether</Path>, so they are still there if you install it later.
        </p>
      </Section>
      <Section id="pip" title="Install it with pip">
        <p>
          You need Python 3.11 or later. On Ubuntu and Debian, install the <Code>python3-venv</Code> package first. On
          macOS, get Python from python.org or Homebrew: the one that Apple ships is older.
        </p>
        <CodeBlock
          code={"python3 -m venv ~/tether-env\n~/tether-env/bin/pip install tether-hub\n~/tether-env/bin/tether"}
          lang="shell"
        />
        <p>
          The first command creates a virtual environment, a folder that keeps Tether.ai apart from your system's Python.
          Without it, many systems refuse <Code>pip install</Code>. The last command starts Tether.ai, now and every
          time after.
        </p>
        <p>On Windows, in PowerShell:</p>
        <CodeBlock
          code={
            'py -m venv "$env:USERPROFILE\\tether-env"\n& "$env:USERPROFILE\\tether-env\\Scripts\\pip" install tether-hub\n& "$env:USERPROFILE\\tether-env\\Scripts\\tether"'
          }
          lang="powershell"
        />
        <p>
          Upgrade with <Code>~/tether-env/bin/pip install --upgrade tether-hub</Code>.
        </p>
      </Section>
      <Section id="docker" title="Run it with Docker">
        <p>
          The image is <Code>ghcr.io/tether-org-ai/tether-ai</Code>, for Intel and ARM. The sample Compose file runs it
          as your user, mounts your agent folders read-only, and publishes the port on <Code>127.0.0.1</Code> only.
        </p>
        <Steps>
          <li>
            Fetch the Compose file.
            <CodeBlock
              code={
                "curl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml"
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
