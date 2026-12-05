import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { linkClaims } from "./format";

/** The Copilot's answer, written in markdown, shown formatted. */
export function Markdown({ text }: Readonly<{ text: string }>) {
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>
        {linkClaims(text)}
      </ReactMarkdown>
    </div>
  );
}
