import { Code, Note, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("sign-in");

export default function SignIn() {
  return (
    <DocPage id="sign-in">
      <p>
        Any web page you visit can send requests to your own machine. The sign-in, with checks on where each request
        comes from, keeps other sites and other users of the machine out of your sessions.
      </p>
      <Section id="sessions" title="Staying signed in">
        <p>
          A sign-in ends after 12 hours without use, or 30 days in total. Both are settings. After five wrong passwords,
          each new attempt has to wait, longer every time.
        </p>
      </Section>
      <Section id="account" title="Password and sign-ins">
        <p>
          Under <strong>Settings</strong>, then <strong>Account</strong>, change your username or password, see where you
          are signed in, and sign out one or all of them. Changing the password signs out every other browser.
        </p>
      </Section>
      <Section id="forgot" title="A forgotten password">
        <p>Reset it on the machine Tether.ai runs on. Every browser is signed out.</p>
        <CodeBlock code={"tether admin reset-password\ntether admin reset-password --generate\ntether admin show"} lang="shell" />
        <p>
          The first command asks for the new password; <Code>--generate</Code> makes one and prints it.
        </p>
      </Section>
      <Section id="network" title="From another machine">
        <p>
          Tether.ai listens on <Code>127.0.0.1</Code> by default. To reach it from elsewhere, put a reverse proxy that handles
          HTTPS in front of it, such as Caddy, nginx or Traefik, keep Tether.ai on <Code>127.0.0.1</Code> behind it, and
          add the name you use and the proxy's address to <Path>config.toml</Path>:
        </p>
        <CodeBlock code={'[server]\nallowed_hosts = ["tether.home.lan"]\ntrusted_proxies = ["127.0.0.1"]'} lang="toml" />
        <Note>
          Listening on <Code>0.0.0.0</Code> without a proxy works, with a warning, but your password would cross the
          network in clear text.
        </Note>
      </Section>
    </DocPage>
  );
}
