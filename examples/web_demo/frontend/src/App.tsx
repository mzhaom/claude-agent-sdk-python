import {
  useCallback,
  useEffect,
  useReducer,
  useRef,
  useState,
  type FormEvent,
} from "react";
import ToolCallBlock from "./components/ToolCall";
import Markdown from "./components/Markdown";

// ─── Types ───────────────────────────────────────────────────────────────────

interface ToolCall {
  id: string;
  name: string;
  input: Record<string, unknown>;
  result?: string;
  isError?: boolean;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  toolCalls: ToolCall[];
  thinking: string;
}

interface QuestionOption {
  label: string;
  description?: string;
}

interface Question {
  question: string;
  options?: QuestionOption[];
  multiSelect?: boolean;
}

interface PendingQuestion {
  questionId: string;
  questions: Question[];
  toolUseId: string;
}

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

interface PendingForm {
  formId: string;
  title: string;
  description?: string;
  fields: FormField[];
  toolUseId: string;
}

interface AppState {
  messages: ChatMessage[];
  streamingText: string;
  streamingThinking: string;
  isAgentRunning: boolean;
  pendingQuestion: PendingQuestion | null;
  pendingForm: PendingForm | null;
  submittedData: Record<string, unknown>;
  connected: boolean;
  error: string | null;
}

// ─── Reducer ─────────────────────────────────────────────────────────────────

type Action =
  | { type: "WS_CONNECTED" }
  | { type: "WS_DISCONNECTED" }
  | { type: "USER_MESSAGE_SENT"; content: string }
  | { type: "STREAM_DELTA"; text: string }
  | { type: "THINKING_DELTA"; text: string }
  | { type: "ASSISTANT_TEXT"; text: string }
  | { type: "TOOL_USE"; id: string; name: string; input: Record<string, unknown> }
  | { type: "TOOL_RESULT"; toolUseId: string; content: string; isError: boolean }
  | { type: "THINKING"; text: string }
  | {
      type: "ASK_USER_QUESTION";
      questionId: string;
      questions: Question[];
    }
  | { type: "ASK_USER_ANSWERED"; toolUseId: string; answer: string }
  | {
      type: "SHOW_FORM";
      formId: string;
      title: string;
      description?: string;
      fields: FormField[];
    }
  | { type: "FORM_SUBMITTED"; toolUseId: string; data: Record<string, unknown> }
  | { type: "RESULT"; durationMs: number; cost: number | null; isError: boolean }
  | { type: "ERROR"; message: string };

const initialState: AppState = {
  messages: [],
  streamingText: "",
  streamingThinking: "",
  isAgentRunning: false,
  pendingQuestion: null,
  pendingForm: null,
  submittedData: {},
  connected: false,
  error: null,
};

function getOrCreateAssistantMsg(messages: ChatMessage[]): ChatMessage[] {
  const last = messages[messages.length - 1];
  // Reuse the current assistant message only if it has no completed tool calls.
  // Once a tool result arrives the "turn" is done; new content belongs in a fresh message.
  if (
    last &&
    last.role === "assistant" &&
    !last.toolCalls.some((tc) => tc.result !== undefined)
  ) {
    return [...messages];
  }
  return [
    ...messages,
    {
      id: crypto.randomUUID(),
      role: "assistant",
      text: "",
      toolCalls: [],
      thinking: "",
    },
  ];
}

function updateLast(
  messages: ChatMessage[],
  updater: (msg: ChatMessage) => ChatMessage
): ChatMessage[] {
  const updated = [...messages];
  updated[updated.length - 1] = updater(updated[updated.length - 1]);
  return updated;
}

function reducer(state: AppState, action: Action): AppState {
  switch (action.type) {
    case "WS_CONNECTED":
      return { ...state, connected: true, error: null };

    case "WS_DISCONNECTED":
      return { ...state, connected: false, isAgentRunning: false };

    case "USER_MESSAGE_SENT":
      return {
        ...state,
        isAgentRunning: true,
        error: null,
        streamingText: "",
        streamingThinking: "",
        messages: [
          ...state.messages,
          {
            id: crypto.randomUUID(),
            role: "user",
            text: action.content,
            toolCalls: [],
            thinking: "",
          },
        ],
      };

    case "STREAM_DELTA":
      return { ...state, streamingText: state.streamingText + action.text };

    case "THINKING_DELTA":
      return {
        ...state,
        streamingThinking: state.streamingThinking + action.text,
      };

    case "ASSISTANT_TEXT": {
      const msgs = getOrCreateAssistantMsg(state.messages);
      return {
        ...state,
        streamingText: "",
        messages: updateLast(msgs, (m) => ({
          ...m,
          text: m.text + (m.text ? "\n\n" : "") + action.text,
        })),
      };
    }

    case "TOOL_USE": {
      const msgs = getOrCreateAssistantMsg(state.messages);
      return {
        ...state,
        streamingText: "",
        messages: updateLast(msgs, (m) => ({
          ...m,
          toolCalls: [
            ...m.toolCalls,
            { id: action.id, name: action.name, input: action.input },
          ],
        })),
      };
    }

    case "TOOL_RESULT": {
      // Find the tool call and set its result
      return {
        ...state,
        messages: state.messages.map((m) => ({
          ...m,
          toolCalls: m.toolCalls.map((tc) =>
            tc.id === action.toolUseId
              ? { ...tc, result: action.content, isError: action.isError }
              : tc
          ),
        })),
      };
    }

    case "THINKING": {
      const msgs = getOrCreateAssistantMsg(state.messages);
      return {
        ...state,
        streamingThinking: "",
        messages: updateLast(msgs, (m) => ({
          ...m,
          thinking: m.thinking + (m.thinking ? "\n" : "") + action.text,
        })),
      };
    }

    case "ASK_USER_QUESTION": {
      // Find the most recent AskUserQuestion tool call without a result
      let toolUseId = "";
      for (let i = state.messages.length - 1; i >= 0; i--) {
        const msg = state.messages[i];
        for (let j = msg.toolCalls.length - 1; j >= 0; j--) {
          const tc = msg.toolCalls[j];
          if (
            tc.name.replace(/^mcp__\w+__/, "") === "AskUserQuestion" &&
            tc.result === undefined
          ) {
            toolUseId = tc.id;
            break;
          }
        }
        if (toolUseId) break;
      }
      return {
        ...state,
        pendingQuestion: {
          questionId: action.questionId,
          questions: action.questions,
          toolUseId,
        },
      };
    }

    case "ASK_USER_ANSWERED":
      return {
        ...state,
        pendingQuestion: null,
        submittedData: {
          ...state.submittedData,
          [action.toolUseId]: action.answer,
        },
      };

    case "SHOW_FORM": {
      let toolUseId = "";
      for (let i = state.messages.length - 1; i >= 0; i--) {
        const msg = state.messages[i];
        for (let j = msg.toolCalls.length - 1; j >= 0; j--) {
          const tc = msg.toolCalls[j];
          if (
            tc.name.replace(/^mcp__\w+__/, "") === "ShowForm" &&
            tc.result === undefined
          ) {
            toolUseId = tc.id;
            break;
          }
        }
        if (toolUseId) break;
      }
      return {
        ...state,
        pendingForm: {
          formId: action.formId,
          title: action.title,
          description: action.description,
          fields: action.fields,
          toolUseId,
        },
      };
    }

    case "FORM_SUBMITTED":
      return {
        ...state,
        pendingForm: null,
        submittedData: {
          ...state.submittedData,
          [action.toolUseId]: action.data,
        },
      };

    case "RESULT":
      return {
        ...state,
        isAgentRunning: false,
        streamingText: "",
        streamingThinking: "",
      };

    case "ERROR":
      return { ...state, error: action.message, isAgentRunning: false };

    default:
      return state;
  }
}

// ─── WebSocket Hook ──────────────────────────────────────────────────────────

function useAgentWebSocket(dispatch: React.Dispatch<Action>) {
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws`);
    wsRef.current = ws;

    ws.onopen = () => dispatch({ type: "WS_CONNECTED" });
    ws.onclose = () => dispatch({ type: "WS_DISCONNECTED" });
    ws.onerror = () =>
      dispatch({ type: "ERROR", message: "WebSocket connection error" });

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      switch (data.type) {
        case "stream_delta":
          dispatch({ type: "STREAM_DELTA", text: data.text });
          break;
        case "thinking_delta":
          dispatch({ type: "THINKING_DELTA", text: data.text });
          break;
        case "assistant_text":
          dispatch({ type: "ASSISTANT_TEXT", text: data.text });
          break;
        case "tool_use":
          dispatch({
            type: "TOOL_USE",
            id: data.id,
            name: data.name,
            input: data.input,
          });
          break;
        case "tool_result":
          dispatch({
            type: "TOOL_RESULT",
            toolUseId: data.tool_use_id,
            content: data.content,
            isError: data.is_error,
          });
          break;
        case "thinking":
          dispatch({ type: "THINKING", text: data.text });
          break;
        case "ask_user_question":
          dispatch({
            type: "ASK_USER_QUESTION",
            questionId: data.question_id,
            questions: data.questions,
          });
          break;
        case "show_form":
          dispatch({
            type: "SHOW_FORM",
            formId: data.form_id,
            title: data.title,
            description: data.description,
            fields: data.fields,
          });
          break;
        case "result":
          dispatch({
            type: "RESULT",
            durationMs: data.duration_ms,
            cost: data.cost,
            isError: data.is_error,
          });
          break;
        case "error":
          dispatch({ type: "ERROR", message: data.message });
          break;
      }
    };

    return () => ws.close();
  }, [dispatch]);

  const send = useCallback((data: Record<string, unknown>) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  return { send };
}

// ─── App Component ───────────────────────────────────────────────────────────

export default function App() {
  const [state, dispatch] = useReducer(reducer, initialState);
  const { send } = useAgentWebSocket(dispatch);
  const [input, setInput] = useState("");
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [state.messages, state.streamingText, state.streamingThinking]);

  const handleSend = (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || state.isAgentRunning || !state.connected) return;
    dispatch({ type: "USER_MESSAGE_SENT", content: text });
    send({ type: "user_message", content: text });
    setInput("");
  };

  const handleAskUserResponse = (toolUseId: string, answer: string) => {
    if (state.pendingQuestion) {
      send({
        type: "ask_user_response",
        question_id: state.pendingQuestion.questionId,
        answer,
      });
      dispatch({ type: "ASK_USER_ANSWERED", toolUseId, answer });
    }
  };

  const handleFormSubmit = (toolUseId: string, data: Record<string, unknown>) => {
    if (state.pendingForm) {
      send({
        type: "show_form_response",
        form_id: state.pendingForm.formId,
        data,
      });
      dispatch({ type: "FORM_SUBMITTED", toolUseId, data });
    }
  };

  const inputDisabled =
    !state.connected || state.isAgentRunning || !!state.pendingQuestion || !!state.pendingForm;

  return (
    <div className="app">
      <header className="app-header">
        <h1>Claude Agent SDK Demo</h1>
        <div className="connection-status">
          <span
            className={`status-dot ${state.connected ? "connected" : "disconnected"}`}
          />
          {state.connected ? "Connected" : "Disconnected"}
        </div>
      </header>

      <div className="message-list">
        {state.messages.map((msg) => (
          <div key={msg.id} className={`message message-${msg.role}`}>
            <div className="message-label">
              {msg.role === "user" ? "You" : "Claude"}
            </div>

            {msg.thinking && (
              <ThinkingBlock content={msg.thinking} />
            )}

            {msg.text && (
              <div className="message-bubble">
                {msg.role === "assistant" ? (
                  <Markdown content={msg.text} />
                ) : (
                  <pre className="message-text">{msg.text}</pre>
                )}
              </div>
            )}

            {msg.toolCalls.map((tc) => (
              <ToolCallBlock
                key={tc.id}
                id={tc.id}
                name={tc.name}
                input={tc.input}
                result={tc.result}
                isError={tc.isError}
                pendingQuestionId={
                  state.pendingQuestion?.toolUseId === tc.id
                    ? state.pendingQuestion.questionId
                    : undefined
                }
                pendingFormId={
                  state.pendingForm?.toolUseId === tc.id
                    ? state.pendingForm.formId
                    : undefined
                }
                submittedData={state.submittedData[tc.id]}
                onQuestionAnswer={handleAskUserResponse}
                onFormSubmit={handleFormSubmit}
              />
            ))}
          </div>
        ))}

        {/* Streaming indicators */}
        {state.streamingThinking && (
          <div className="message message-assistant">
            <div className="message-label">Claude</div>
            <ThinkingBlock content={state.streamingThinking} isStreaming />
          </div>
        )}

        {state.streamingText && (
          <div className="message message-assistant">
            <div className="message-label">Claude</div>
            <div className="message-bubble streaming">
              <Markdown content={state.streamingText} streaming />
            </div>
          </div>
        )}

        {state.isAgentRunning && !state.streamingText && !state.streamingThinking && (
          <div className="message message-assistant">
            <div className="typing-indicator">
              <span /><span /><span />
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {state.error && <div className="error-banner">{state.error}</div>}

      <form className="input-bar" onSubmit={handleSend}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            !state.connected
              ? "Connecting..."
              : state.isAgentRunning
                ? "Agent is working..."
                : "Send a message..."
          }
          disabled={inputDisabled}
        />
        <button type="submit" disabled={inputDisabled || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}

// ─── Thinking Block ──────────────────────────────────────────────────────────

function ThinkingBlock({
  content,
  isStreaming,
}: {
  content: string;
  isStreaming?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="thinking-block">
      <div className="thinking-header" onClick={() => setExpanded(!expanded)}>
        <span className="thinking-icon">
          {isStreaming ? "..." : expanded ? "v" : ">"}
        </span>
        <span>Thinking{isStreaming ? "..." : ""}</span>
      </div>
      {(expanded || isStreaming) && (
        <pre className="thinking-content">
          {content}
          {isStreaming && <span className="streaming-cursor" />}
        </pre>
      )}
    </div>
  );
}
