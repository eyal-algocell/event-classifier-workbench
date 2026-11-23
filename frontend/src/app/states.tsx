import { Component, type ErrorInfo, type ReactNode } from "react";
import type { Envelope } from "../api/client";

export function EmptyState({ title, text, action, testId = "empty-state" }: {
  title: string; text: string; action?: { label: string; onClick: () => void; testId?: string }; testId?: string;
}) {
  return (
    <div className="panel empty-state" data-testid={testId}>
      <h2>{title}</h2>
      <p className="muted">{text}</p>
      {action && (
        <button type="button" className="primary" data-testid={action.testId ?? "empty-action"} onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}

/** Inline progress (never a modal): spec §10.4. */
export function InlineProgress({ label, value, onCancel }: { label: string; value?: number | null; onCancel?: () => void }) {
  return (
    <span className="progress" role="status" aria-live="polite" data-testid="inline-progress">
      <progress max={1} value={value ?? undefined} aria-label={label} />
      <span>{label}{typeof value === "number" ? ` ${Math.round(value * 100)}%` : "…"}</span>
      {onCancel && <button type="button" data-testid="progress-cancel" onClick={onCancel}>Cancel</button>}
    </span>
  );
}

export function ErrorState({ error, onRetry }: { error: Envelope; onRetry?: (() => void) | undefined }) {
  return (
    <div className="note error" role="alert" data-testid="error-state">
      <strong>{error.message}</strong>
      <p>{error.action}</p>
      {onRetry && <button type="button" data-testid="error-retry" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  override state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  override componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("ECW view error", error, info.componentStack);
  }
  override render() {
    if (this.state.error) {
      // inside the canvas, so the top bar, steps, drawer and status strip stay usable
      return (
        <section className="stack" data-testid="error-boundary">
          <ErrorState
            error={{ code: "render", message: "This view could not be shown.", action: "Retry; if it keeps failing, save your session and reload the page." }}
            onRetry={() => this.setState({ error: null })}
          />
        </section>
      );
    }
    return this.props.children;
  }
}
