// Runs before anything is drawn: a theme chosen in the app is set here, so the page never flashes the other one.
// Without a choice the stylesheet follows the system by itself. The app's side of this is src/lib/theme.ts.
try {
  const theme = localStorage.getItem("tether.theme");
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
} catch {
  // The browser refuses storage: the page follows the system.
}
