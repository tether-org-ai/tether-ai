type Props = { src: string; alt: string; width: number; height: number; caption?: string };

/** A screenshot of the app. */
export function Screen({ src, alt, width, height, caption }: Props) {
  return (
    <figure>
      <img src={src} alt={alt} width={width} height={height} loading="lazy" className="h-auto w-full rounded-xl border border-line" />
      {caption && <figcaption className="mt-2 text-sm text-quiet">{caption}</figcaption>}
    </figure>
  );
}
