import { go } from "./actions";
import { useSteps } from "./Stepper";

const MARK = { done: "✓", warning: "⚠" } as const;
const STATE_TEXT = { empty: "not done", done: "done", warning: "done, with warnings" } as const;

export function LeftRail() {
  const steps = useSteps();
  return (
    <nav className="leftrail" aria-label="Analysis steps" data-testid="leftrail">
      <ol>
        {steps.map((step) => (
          <li key={step.id}>
            <button type="button" data-testid={`step-${step.id}`} data-tour-id={`step-${step.id}`}
              data-state={step.state} className={`step step-${step.state}`}
              aria-current={step.current ? "step" : undefined} disabled={!step.enabled}
              onClick={() => go(step.id)}>
              <span className="step-num" aria-hidden="true">{step.state === "empty" ? step.index + 1 : MARK[step.state]}</span>
              <span>{step.label}</span>
              <span className="visually-hidden">, {STATE_TEXT[step.state]}</span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}
