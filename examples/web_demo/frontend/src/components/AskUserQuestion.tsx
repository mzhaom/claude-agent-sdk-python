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
  onAnswer: (answer: string) => void;
}

export default function AskUserQuestionForm({
  questions,
  onAnswer,
}: AskUserQuestionProps) {
  const [selections, setSelections] = useState<Record<number, Set<string>>>({});
  const [freeText, setFreeText] = useState<Record<number, string>>({});

  const handleOptionToggle = (qIdx: number, label: string, multi: boolean) => {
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
    // Build answer from all questions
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
    <div className="ask-user-overlay">
      <div className="ask-user-card">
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
          </div>
        ))}

        <button
          className="ask-user-submit"
          onClick={handleSubmit}
          disabled={!hasAnswer}
        >
          Submit Answer
        </button>
      </div>
    </div>
  );
}
