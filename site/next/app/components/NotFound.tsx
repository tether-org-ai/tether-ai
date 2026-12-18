export function NotFoundContent() {
  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4 px-5 py-24 md:px-10">
      <title>Page not found | Tether.ai</title>
      <meta name="description" content="This address has no page on the Tether.ai website." />
      <h1 className="m-0 text-5xl">This page isn't here</h1>
      <p className="m-0 text-lg text-body">
        <a href="/tether-ai/" className="text-focus">Go to the home page</a> or{" "}
        <a href="/tether-ai/docs/" className="text-focus">read the docs</a>.
      </p>
    </div>
  );
}
