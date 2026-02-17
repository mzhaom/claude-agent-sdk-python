import { useState } from "react";

interface QuestionOption {
  label: string;
  description?: string;
}

interface Question {
  question: string;
  options?: QuestionOption[];
  multiSelect?: boolean;
}

interface AskUserQuestionProps {
  questions: Question[];
  disabled?: boolean;
  submittedAnswer?: string;
  onAnswer?: (answer: string) => void;
}

export default function AskUserQuestionForm({
  questions,
  disabled,
  submittedAnswer,
  onAnswer,
}: AskUserQuestionProps) {
  const [selections, setSelections] = useState<Record<number, Set<string>>>(() => {
    if (!submittedAnswer) return {};
    // Parse submitted answer back into selections for display
    return parseSubmittedSelections(questions, submittedAnswer);
  });
  const [freeText, setFreeText] = useState<Record<number, string>>(() => {
    if (!submittedAnswer) return {};
    return parseSubmittedFreeText(questions, submittedAnswer);
  });

  const handleOptionToggle = (qIdx: number, label: string, multi: boolean) => {
    if (disabled) return;
    setSelections((prev) => {
      const current = prev[qIdx] ?? new Set<string>();
      const next = new Set(current);
      if (multi) {
        if (next.has(label)) next.delete(label);
        else next.add(label);
      } else {
        next.clear();
        next.add(label);
      }
      return { ...prev, [qIdx]: next };
    });
  };

  const handleSubmit = () => {
    if (disabled || !onAnswer) return;
    const answers = questions.map((q, idx) => {
      const selected = selections[idx];
      const text = freeText[idx]?.trim();

      if (text) return `${q.question}: ${text}`;
      if (selected && selected.size > 0)
        return `${q.question}: ${Array.from(selected).join(", ")}`;
      return `${q.question}: (no answer)`;
    });

    onAnswer(answers.join("\n"));
  };

  const hasAnswer = questions.some((_, idx) => {
    return (selections[idx] && selections[idx].size > 0) || freeText[idx]?.trim();
  });

  return (
    <div className={`inline-question-card ${disabled ? "disabled" : ""}`}>
      <h3>Claude has a question</h3>

      {questions.map((q, qIdx) => (
        <div key={qIdx} style={{ marginBottom: 16 }}>
          <p className="ask-user-question">{q.question}</p>

          {q.options && q.options.length > 0 && (
            <div className="ask-user-options">
              {q.options.map((opt, oIdx) => {
                const isSelected = selections[qIdx]?.has(opt.label) ?? false;
                return (
                  <div
                    key={oIdx}
                    className={`ask-user-option ${isSelected ? "selected" : ""}`}
                    onClick={() =>
                      handleOptionToggle(qIdx, opt.label, q.multiSelect ?? false)
                    }
                  >
                    <input
                      type={q.multiSelect ? "checkbox" : "radio"}
                      name={`q-${qIdx}`}
                      checked={isSelected}
                      readOnly
                      disabled={disabled}
                    />
                    <div>
                      <div className="ask-user-option-label">{opt.label}</div>
                      {opt.description && (
                        <div className="ask-user-option-desc">
                          {opt.description}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {!disabled && (
            <textarea
              className="ask-user-text"
              placeholder={
                q.options?.length ? "Or type a custom answer..." : "Type your answer..."
              }
              value={freeText[qIdx] ?? ""}
              onChange={(e) =>
                setFreeText((prev) => ({ ...prev, [qIdx]: e.target.value }))
              }
            />
          )}

          {disabled && freeText[qIdx]?.trim() && (
            <div className="ask-user-submitted-text">{freeText[qIdx]}</div>
          )}
        </div>
      ))}

      {!disabled && onAnswer && (
        <button
          className="ask-user-submit"
          onClick={handleSubmit}
          disabled={!hasAnswer}
        >
          Submit Answer
        </button>
      )}
    </div>
  );
}

/** Parse "Question: answer1, answer2" lines back into selection sets */
function parseSubmittedSelections(
  questions: Question[],
  answer: string
): Record<number, Set<string>> {
  const lines = answer.split("\n");
  const result: Record<number, Set<string>> = {};
  for (let i = 0; i < questions.length && i < lines.length; i++) {
    const q = questions[i];
    if (!q.options?.length) continue;
    const prefix = `${q.question}: `;
    if (!lines[i].startsWith(prefix)) continue;
    const value = lines[i].slice(prefix.length);
    if (value === "(no answer)") continue;
    const optionLabels = new Set(q.options.map((o) => o.label));
    const parts = value.split(", ");
    const matched = new Set(parts.filter((p) => optionLabels.has(p)));
    if (matched.size > 0) result[i] = matched;
  }
  return result;
}

/** Parse free text from submitted answers (for questions where no option matched) */
function parseSubmittedFreeText(
  questions: Question[],
  answer: string
): Record<number, string> {
  const lines = answer.split("\n");
  const result: Record<number, string> = {};
  for (let i = 0; i < questions.length && i < lines.length; i++) {
    const q = questions[i];
    const prefix = `${q.question}: `;
    if (!lines[i].startsWith(prefix)) continue;
    const value = lines[i].slice(prefix.length);
    if (value === "(no answer)") continue;
    // If this question has options, check if the answer was from options
    if (q.options?.length) {
      const optionLabels = new Set(q.options.map((o) => o.label));
      const parts = value.split(", ");
      if (parts.every((p) => optionLabels.has(p))) continue; // All parts are options
    }
    result[i] = value;
  }
  return result;
}
