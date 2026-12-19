import { useLocale, useMessages } from "../i18n";

export function NotFoundContent() {
  const m = useMessages().notFound;
  const ar = useLocale() === "ar";
  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4 px-5 py-24 md:px-10">
      <title>{m.title}</title>
      <meta name="description" content={m.description} />
      <h1 className="m-0 text-5xl">{m.heading}</h1>
      <p className="m-0 text-lg text-body">
        <a href={ar ? "/tether-ai/ar/" : "/tether-ai/"} className="text-focus">{m.home}</a> {m.or}{" "}
        <a href="/tether-ai/docs/" className="text-focus">{m.docs}</a>.
      </p>
    </div>
  );
}
