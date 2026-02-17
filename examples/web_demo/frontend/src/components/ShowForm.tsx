import { useState } from "react";

interface FormFieldOption {
  label: string;
  value: string;
  description?: string;
}

interface FormField {
  name: string;
  label: string;
  type: "text" | "textarea" | "number" | "select" | "radio" | "checkbox";
  placeholder?: string;
  required?: boolean;
  options?: FormFieldOption[];
  defaultValue?: unknown;
}

interface ShowFormProps {
  title: string;
  description?: string;
  fields: FormField[];
  onSubmit: (data: Record<string, unknown>) => void;
}

export default function ShowFormOverlay({
  title,
  description,
  fields,
  onSubmit,
}: ShowFormProps) {
  const [values, setValues] = useState<Record<string, unknown>>(() => {
    const init: Record<string, unknown> = {};
    for (const f of fields) {
      if (f.defaultValue !== undefined) {
        init[f.name] = f.defaultValue;
      } else if (f.type === "checkbox") {
        init[f.name] = [];
      } else {
        init[f.name] = "";
      }
    }
    return init;
  });

  const setValue = (name: string, value: unknown) => {
    setValues((prev) => ({ ...prev, [name]: value }));
  };

  const toggleCheckbox = (name: string, optionValue: string) => {
    setValues((prev) => {
      const current = (prev[name] as string[]) || [];
      const next = current.includes(optionValue)
        ? current.filter((v) => v !== optionValue)
        : [...current, optionValue];
      return { ...prev, [name]: next };
    });
  };

  const allRequiredFilled = fields.every((f) => {
    if (!f.required) return true;
    const v = values[f.name];
    if (f.type === "checkbox") return Array.isArray(v) && v.length > 0;
    return v !== "" && v !== undefined && v !== null;
  });

  const handleSubmit = () => {
    onSubmit(values);
  };

  return (
    <div className="ask-user-overlay">
      <div className="show-form-card">
        <h3>{title}</h3>
        {description && <p className="show-form-description">{description}</p>}

        <div className="show-form-fields">
          {fields.map((field) => (
            <div key={field.name} className="show-form-field">
              <label className="show-form-label">
                {field.label}
                {field.required && <span style={{ color: "var(--error)" }}> *</span>}
              </label>

              {field.type === "text" && (
                <input
                  className="show-form-input"
                  type="text"
                  placeholder={field.placeholder}
                  value={(values[field.name] as string) || ""}
                  onChange={(e) => setValue(field.name, e.target.value)}
                />
              )}

              {field.type === "number" && (
                <input
                  className="show-form-input"
                  type="number"
                  placeholder={field.placeholder}
                  value={(values[field.name] as string) || ""}
                  onChange={(e) => setValue(field.name, e.target.value)}
                />
              )}

              {field.type === "textarea" && (
                <textarea
                  className="show-form-textarea"
                  placeholder={field.placeholder}
                  value={(values[field.name] as string) || ""}
                  onChange={(e) => setValue(field.name, e.target.value)}
                />
              )}

              {field.type === "select" && (
                <select
                  className="show-form-select"
                  value={(values[field.name] as string) || ""}
                  onChange={(e) => setValue(field.name, e.target.value)}
                >
                  <option value="">Select...</option>
                  {field.options?.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              )}

              {field.type === "radio" && field.options && (
                <div className="show-form-options">
                  {field.options.map((opt) => {
                    const isSelected = values[field.name] === opt.value;
                    return (
                      <div
                        key={opt.value}
                        className={`show-form-option ${isSelected ? "selected" : ""}`}
                        onClick={() => setValue(field.name, opt.value)}
                      >
                        <input
                          type="radio"
                          name={field.name}
                          checked={isSelected}
                          readOnly
                        />
                        <div>
                          <div className="ask-user-option-label">{opt.label}</div>
                          {opt.description && (
                            <div className="ask-user-option-desc">{opt.description}</div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {field.type === "checkbox" && field.options && (
                <div className="show-form-options">
                  {field.options.map((opt) => {
                    const current = (values[field.name] as string[]) || [];
                    const isSelected = current.includes(opt.value);
                    return (
                      <div
                        key={opt.value}
                        className={`show-form-option ${isSelected ? "selected" : ""}`}
                        onClick={() => toggleCheckbox(field.name, opt.value)}
                      >
                        <input
                          type="checkbox"
                          checked={isSelected}
                          readOnly
                        />
                        <div>
                          <div className="ask-user-option-label">{opt.label}</div>
                          {opt.description && (
                            <div className="ask-user-option-desc">{opt.description}</div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ))}
        </div>

        <button
          className="ask-user-submit"
          onClick={handleSubmit}
          disabled={!allRequiredFilled}
        >
          Submit
        </button>
      </div>
    </div>
  );
}
