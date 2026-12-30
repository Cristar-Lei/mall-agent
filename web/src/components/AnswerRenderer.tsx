import ReactMarkdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

function normalizeAnswer(content: string) {
  return content
    .replace(/\r\n?/g, "\n")
    .replace(/^\s*```(?:markdown|md)\s*\n([\s\S]*?)\n```\s*$/i, "$1")
    .trim();
}

export default function AnswerRenderer({ content }: { content: string }) {
  return (
    <div className="answer-copy answer-markdown">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm, remarkBreaks]}
        components={{
          a: ({ children, ...props }) => (
            <a {...props} target="_blank" rel="noreferrer noopener">
              {children}
            </a>
          ),
        }}
      >
        {normalizeAnswer(content)}
      </ReactMarkdown>
    </div>
  );
}
