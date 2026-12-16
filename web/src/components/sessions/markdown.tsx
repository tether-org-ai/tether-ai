import type { ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Message text is Markdown from an agent, so it is not trusted (SDD 15): raw HTML in it is shown as text (the
 * renderer does not parse it), `javascript:` and similar addresses are dropped, links open in a new tab without
 * handing it this page, and images are not fetched. An image shows its description, so a message cannot make the
 * page load something from another site.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children: label }: { href?: string; children?: ReactNode }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {label}
            </a>
          ),
          img: ({ alt }: { alt?: string }) => <span className="text-quiet">[image{alt ? `: ${alt}` : ""}]</span>,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
