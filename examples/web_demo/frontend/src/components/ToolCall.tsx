import { useState } from "react";
import ShowTableView from "./ShowTable";
import ShowChartView from "./ShowChart";
import AskUserQuestionForm from "./AskUserQuestion";
import ShowFormInline from "./ShowForm";

interface ToolCallProps {
  id: string;
  name: string;
  input: Record<string, unknown>;
  result?: string;
  isError?: boolean;
  pendingQuestionId?: string;
  pendingFormId?: string;
  submittedData?: unknown;
  onQuestionAnswer?: (toolUseId: string, answer: string) => void;
  onFormSubmit?: (toolUseId: string, data: Record<string, unknown>) => void;
}

export default function ToolCallBlock({
  id,
  name,
  input,
  result,
  isError,
  pendingQuestionId,
  pendingFormId,
  submittedData,
  onQuestionAnswer,
  onFormSubmit,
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

  if (displayName === "ShowChart") {
    return (
      <ShowChartView
        chartType={(input.chartType as "bar" | "line" | "pie" | "area") || "bar"}
        title={input.title as string | undefined}
        xLabel={input.xLabel as string | undefined}
        yLabel={input.yLabel as string | undefined}
        data={(input.data as Array<Record<string, unknown>>) || []}
        series={(input.series as string[]) || []}
        colors={input.colors as string[] | undefined}
      />
    );
  }

  if (displayName === "AskUserQuestion") {
    const disabled = !!submittedData || result !== undefined;
    return (
      <AskUserQuestionForm
        questions={input.questions as Array<{ question: string; options?: Array<{ label: string; description?: string }>; multiSelect?: boolean }>}
        disabled={disabled}
        submittedAnswer={submittedData as string | undefined}
        onAnswer={
          pendingQuestionId
            ? (answer: string) => onQuestionAnswer?.(id, answer)
            : undefined
        }
      />
    );
  }

  if (displayName === "ShowForm") {
    const disabled = !!submittedData || result !== undefined;
    return (
      <ShowFormInline
        title={input.title as string}
        description={input.description as string | undefined}
        fields={input.fields as Array<{ name: string; label: string; type: "text" | "textarea" | "number" | "select" | "radio" | "checkbox"; placeholder?: string; required?: boolean; options?: Array<{ label: string; value: string; description?: string }>; defaultValue?: unknown }>}
        disabled={disabled}
        submittedData={submittedData as Record<string, unknown> | undefined}
        onSubmit={
          pendingFormId
            ? (data: Record<string, unknown>) => onFormSubmit?.(id, data)
            : undefined
        }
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
