import { useStore } from "../state/store";
import { go } from "./actions";
import { STEPS } from "./steps";

export function LeftRail() {
  const screen = useStore((s) => s.screen);
  const session = useStore((s) => s.session);
  return (
    <nav className="leftrail" aria-label="Analysis steps" data-testid="leftrail">
      <ol>
        {STEPS.map((step, i) => {
          const disabled = !session && step.id !== "load";
          return (
            <li key={step.id}>
              <button type="button" data-testid={`step-${step.id}`} data-tour-id={`step-${step.id}`}
                aria-current={screen === step.id ? "step" : undefined} disabled={disabled}
                onClick={() => go(step.id)}>
                <span className="step-num" aria-hidden="true">{i + 1}</span>
                <span>{step.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
