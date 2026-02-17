import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { type Components } from "react-markdown";

const components: Components = {
  // Render fenced code blocks with language label
  pre({ children }) {
    return <pre className="md-pre">{children}</pre>;
  },
  code({ className, children, ...rest }) {
    const language = className?.replace("language-", "");
    const isBlock =
      typeof children === "string" && children.includes("\n");
    if (isBlock || language) {
      return (
        <div className="md-code-block">
          {language && <div className="md-code-lang">{language}</div>}
          <code className={className} {...rest}>
            {children}
          </code>
        </div>
      );
    }
    return (
      <code className="md-inline-code" {...rest}>
        {children}
      </code>
    );
  },
  // Open links in new tab
  a({ children, href, ...rest }) {
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" {...rest}>
        {children}
      </a>
    );
  },
};

interface MarkdownProps {
  content: string;
  streaming?: boolean;
}

export default function Markdown({ content, streaming }: MarkdownProps) {
  return (
    <div className={`md-content ${streaming ? "md-streaming" : ""}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
      {streaming && <span className="streaming-cursor" />}
    </div>
  );
}
