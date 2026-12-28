import { isRouteErrorResponse, Links, Meta, Outlet, Scripts, ScrollRestoration } from "react-router";
import { useLocale, useMessages, useRememberedLanguage } from "./i18n";
import { dirOf } from "./i18n/locale";
import type { Route } from "./+types/root";
import { NotFoundContent } from "./components/NotFound";
import { SiteFooter } from "./components/SiteFooter";
import { SiteHeader } from "./components/SiteHeader";
import { PRE_PAINT } from "./theme";
import "./styles.css";

export function Layout({ children }: { children: React.ReactNode }) {
  const locale = useLocale();
  const m = useMessages();
  return (
    <html lang={locale} dir={dirOf(locale)} suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="color-scheme" content="light dark" />
        <script dangerouslySetInnerHTML={{ __html: PRE_PAINT }} />
        {/* The site lives in a subfolder, so a browser finds no icon by itself. The .ico is for those that cannot show an SVG. */}
        <link rel="icon" href={`${import.meta.env.BASE_URL}favicon.ico`} sizes="32x32" />
        <link rel="icon" href={`${import.meta.env.BASE_URL}favicon.svg`} type="image/svg+xml" />
        <link rel="apple-touch-icon" href={`${import.meta.env.BASE_URL}apple-touch-icon.png`} />
        <Meta />
        <Links />
      </head>
      <body>
        <a
          href="#main"
          className="sr-only rounded-[10px] bg-ink px-4 py-3 text-surface focus:not-sr-only focus:absolute focus:top-2 focus:start-2 focus:z-50"
        >
          {m.skip}
        </a>
        <SiteHeader />
        <main id="main" tabIndex={-1} className="outline-none">
          {children}
        </main>
        <SiteFooter />
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

// Shown only by 404.html (the SPA fallback) until the router starts, and without JavaScript.
export function HydrateFallback() {
  return <NotFoundContent />;
}

export default function App() {
  useRememberedLanguage();
  return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundContent />;
  return (
    <>
      <title>Something went wrong | Tether.ai</title>
      <h1 className="mx-auto max-w-[1200px] px-5 py-16 text-4xl">This page didn't load. Reload it to try again.</h1>
    </>
  );
}
