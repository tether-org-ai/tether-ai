import mark from "./tether-mark.svg";

export function App() {
  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 48 }}>
      <h1 style={{ display: "flex", alignItems: "center", gap: 12, margin: 0 }}>
        <img src={mark} alt="" width={40} height={40} />
        Tether.ai
      </h1>
      <p>The web app is being built. See the implementation map in docs/.</p>
    </main>
  );
}
