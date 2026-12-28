export type System = "linux" | "macos" | "windows";
export type Method = "uv" | "pip" | "docker";
export type Step = { title: string; code: string; lang: "shell" | "powershell"; note?: string };

export const SYSTEMS: readonly { id: System; label: string }[] = [
  { id: "linux", label: "Linux" },
  { id: "macos", label: "macOS" },
  { id: "windows", label: "Windows" },
];
export const METHODS: readonly { id: Method; label: string }[] = [
  { id: "uv", label: "uv" },
  { id: "pip", label: "pip" },
  { id: "docker", label: "Docker" },
];

const COMPOSE = "https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml";
const OPENS = "Your browser opens on http://127.0.0.1:8765. Create the admin account there.";

const unixUv: Step = { title: "Install uv, once", code: "curl -LsSf https://astral.sh/uv/install.sh | sh", lang: "shell", note: "Skip this if you already have uv." };
const windowsUv: Step = { title: "Install uv, once", code: 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"', lang: "powershell", note: "Run it in PowerShell. Skip it if you already have uv." };
const install: Step = { title: "Install Tether.ai", code: "uv tool install tether-hub", lang: "shell", note: "If the terminal does not find the tether command afterwards, the install guide below says what to run." };
const run: Step = { title: "Start Tether.ai", code: "tether", lang: "shell", note: OPENS };

// A virtual environment, because the Python of Ubuntu, Debian and Homebrew refuses a bare `pip install`. The commands
// name their full path, so there is nothing to activate.
const unixPip = (note: string): Step[] => [
  { title: "Create a virtual environment", code: "python3 -m venv ~/tether-env", lang: "shell", note },
  { title: "Install Tether.ai", code: "~/tether-env/bin/pip install tether-hub", lang: "shell" },
  { title: "Start Tether.ai", code: "~/tether-env/bin/tether", lang: "shell", note: OPENS },
];
const windowsPip: Step[] = [
  { title: "Create a virtual environment", code: 'py -m venv "$env:USERPROFILE\\tether-env"', lang: "powershell", note: "Run it in PowerShell. Needs Python 3.11 or later, from python.org." },
  { title: "Install Tether.ai", code: '& "$env:USERPROFILE\\tether-env\\Scripts\\pip" install tether-hub', lang: "powershell" },
  { title: "Start Tether.ai", code: '& "$env:USERPROFILE\\tether-env\\Scripts\\tether"', lang: "powershell", note: OPENS },
];

const unixDocker: Step[] = [
  { title: "Download the Compose file", code: `curl -fsSL ${COMPOSE} -o compose.yaml`, lang: "shell", note: "Remove from the file the mounts of agents you do not use." },
  { title: "Start it as your own user", code: "TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d", lang: "shell" },
  { title: "Read the setup link", code: "docker compose logs tether", lang: "shell", note: "Open http://127.0.0.1:8765 with the one-time code from the log." },
];

export const INSTALL: Record<Method, Record<System, Step[]>> = {
  uv: {
    linux: [unixUv, install, run],
    macos: [unixUv, install, run],
    windows: [windowsUv, { ...install, lang: "powershell" }, { ...run, lang: "powershell" }],
  },
  pip: {
    linux: unixPip("Needs Python 3.11 or later. On Ubuntu and Debian, install the python3-venv package first."),
    macos: unixPip("Needs Python 3.11 or later, from python.org or Homebrew. The Python that Apple ships is older."),
    windows: windowsPip,
  },
  docker: {
    linux: unixDocker,
    macos: [
      unixDocker[0]!,
      { ...unixDocker[1]!, note: "For Claude Desktop, use the macOS line in the file instead of the Linux one." },
      unixDocker[2]!,
    ],
    windows: [
      { title: "Download the Compose file", code: `$env:HOME = $env:USERPROFILE\ncurl.exe -fsSL ${COMPOSE} -o compose.yaml`, lang: "powershell", note: "Run it in PowerShell, with Docker Desktop running. Remove from the file the mounts of agents you do not use." },
      { title: "Start it", code: "docker compose up -d", lang: "powershell" },
      { title: "Read the setup link", code: "docker compose logs tether", lang: "powershell", note: "Open http://127.0.0.1:8765 with the one-time code from the log." },
    ],
  },
};

/** The system the visitor is most likely on, from the browser's own description of itself. */
export function guessSystem(userAgent: string): System {
  if (/Windows/i.test(userAgent)) return "windows";
  if (/Mac|iPhone|iPad/i.test(userAgent)) return "macos";
  return "linux";
}
