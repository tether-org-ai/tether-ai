// The Tether.ai docs site. Pages come from the repository's docs/ (scripts/sync-docs.mjs); see
// docs/engineering-handbook.md section 11.
import starlight from "@astrojs/starlight";
import { defineConfig } from "astro/config";
import mermaid from "astro-mermaid";
import starlightLinksValidator from "starlight-links-validator";

const repo = "https://github.com/tether-org-ai/tether-ai";

export default defineConfig({
  site: "https://tether-org-ai.github.io",
  base: "/tether-ai",
  trailingSlash: "always",
  integrations: [
    mermaid({ autoTheme: true }),
    starlight({
      title: "Tether.ai",
      description: "One place to see and search your AI coding agents' sessions, skills and MCP servers.",
      logo: { light: "./src/assets/tether-mark.svg", dark: "./src/assets/tether-mark-on-dark.svg" },
      favicon: "/favicon.svg",
      social: [{ icon: "github", label: "GitHub", href: repo }],
      plugins: [starlightLinksValidator()],
      sidebar: [
        { label: "Start here", items: [{ slug: "quick-start" }, { slug: "faq" }] },
        { label: "Reference", items: [{ slug: "srs" }, { slug: "sdd" }] },
        { label: "Agent formats", items: [{ autogenerate: { directory: "formats" } }] },
        {
          label: "Contributing",
          items: [
            { slug: "contributing" },
            { slug: "adapter-guide" },
            { slug: "engineering-handbook" },
            { slug: "implementation-map" },
            { slug: "setup-roadmap" },
            { slug: "security" },
          ],
        },
      ],
    }),
  ],
});
