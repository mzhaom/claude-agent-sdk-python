import { useState } from "react";
import ShowTableView from "./ShowTable";

interface ToolCallProps {
  name: string;
  input: Record<string, unknown>;
  result?: string;
  isError?: boolean;
}

export default function ToolCallBlock({
  name,
  input,
  result,
  isError,
}: ToolCallProps) {
  const [expanded, setExpanded] = useState(false);

  // Format tool name: strip MCP prefix for display
  const displayName = name.replace(/^mcp__\w+__/, "");

  if (displayName === "ShowTable") {
    return (
      <ShowTableView
        title={input.title as string | undefined}
        headers={(input.headers as string[]) || []}
        rows={(input.rows as string[][]) || []}
      />
    );
  }

  return (
    <div className={`tool-call ${isError ? "tool-error" : ""}`}>
      <div className="tool-header" onClick={() => setExpanded(!expanded)}>
        <span className="tool-status">
          {result === undefined ? "\u23F3" : isError ? "\u2718" : "\u2714"}
        </span>
        <span className="tool-name">{displayName}</span>
        {!expanded && typeof input.command === "string" && (
          <span
            style={{
              fontSize: 12,
              color: "var(--text-secondary)",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              maxWidth: 300,
            }}
          >
            {input.command}
          </span>
        )}
        <span className="tool-expand">{expanded ? "\u25BC" : "\u25B6"}</span>
      </div>
      {expanded && (
        <div className="tool-details">
          <div className="tool-result-label">Input</div>
          <pre>{formatInput(input)}</pre>
          {result !== undefined && (
            <>
              <div
                className={`tool-result-label ${isError ? "tool-result-error" : ""}`}
              >
                {isError ? "Error" : "Result"}
              </div>
              <pre>{truncate(result, 2000)}</pre>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function formatInput(input: Record<string, unknown>): string {
  // For common tools, show a cleaner format
  if ("command" in input) return String(input.command);
  if ("file_path" in input && "content" in input)
    return `${input.file_path}\n---\n${String(input.content).slice(0, 500)}`;
  if ("file_path" in input) return String(input.file_path);
  if ("pattern" in input) return String(input.pattern);
  return JSON.stringify(input, null, 2);
}

function truncate(text: string, max: number): string {
  if (text.length <= max) return text;
  return text.slice(0, max) + `\n... (${text.length - max} more characters)`;
}
