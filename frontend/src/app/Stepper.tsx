/**
 * The analysis stepper (spec §2, §10.1). Guided mode walks the six steps in order: a
 * step opens once the one before it is done, and "Next" waits until every warning on
 * the screen is acknowledged. Expert mode allows any step, and warnings are badges only.
 */
import type { AcknowledgedWarning, SessionSummary } from "../api/types";
import { markCompleted, useStore, type AppState, type Screen, type UiWarning } from "../state/store";
import { go } from "./actions";
import { STEPS, type Step } from "./steps";

export type StepState = "empty" | "done" | "warning";

export interface StepView extends Step {
  index: number;
  state: StepState;
  enabled: boolean;
  current: boolean;
}

const ackId = (key: string, about: string) => `${key}\u0000${about}`;

export function isAcknowledged(w: UiWarning, acked: AcknowledgedWarning[] | undefined): boolean {
  return (acked ?? []).some((a) => ackId(a.key, a.about) === ackId(w.key, w.about));
}

/** Every warning the visible views registered, once each. */
export function visibleWarnings(all: AppState["warnings"]): UiWarning[] {
  const seen = new Set<string>();
  return Object.values(all).flat().filter((w) => {
    const id = ackId(w.key, w.about);
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}

export function useUnacknowledged(): UiWarning[] {
  const all = useStore((s) => s.warnings);
  const acked = useStore((s) => s.session?.acknowledged);
  return visibleWarnings(all).filter((w) => !isAcknowledged(w, acked));
}

/** Done means the step's result exists (mapping, split, model) or it was finished with Next. */
function isDone(id: Step["id"], session: SessionSummary, completed: Screen[]): boolean {
  switch (id) {
    case "load":
      return session.has_mapping;
    case "split":
      return session.split_version !== null;
    case "combine":
      return session.n_models > 0 || completed.includes("combine");
    case "report":
      return false;
    default:
      return completed.includes(id);
  }
}

/** What "Next" needs besides acknowledged warnings: the step's result must exist. */
export function nextRequirement(id: Screen, session: SessionSummary | null): string | null {
  if (id === "load" && !session?.has_mapping) return "Confirm the column mapping first.";
  if (id === "split" && session?.split_version === null) return "Confirm a split first.";
  return null;
}

export function useSteps(): StepView[] {
  const screen = useStore((s) => s.screen);
  const session = useStore((s) => s.session);
  const mode = useStore((s) => s.mode);
  const completed = useStore((s) => (s.session ? s.completed[s.session.session_id] : undefined));
  const unacked = useUnacknowledged().length;
  const done = STEPS.map((st) => (session ? isDone(st.id, session, completed ?? []) : false));
  return STEPS.map((st, i) => {
    const current = screen === st.id;
    const enabled = !session
      ? st.id === "load"
      : mode === "expert" || current || i === 0 || done[i] === true || done.slice(0, i).every(Boolean);
    const warned = (session?.acknowledged ?? []).some((a) => a.step === st.id) || (current && unacked > 0);
    return { ...st, index: i, current, enabled, state: warned ? "warning" : done[i] ? "done" : "empty" };
  });
}

/** The requests whose answers carry warnings (threshold cards, ranking, band, test log):
 * Next waits for these only, so unrelated panels loading do not make it flicker. */
const WARNING_KINDS = ["threshold", "ranking", "band", "test-log"];

/** "Next" at the foot of each step. */
export function StepFooter() {
  const screen = useStore((s) => s.screen);
  const session = useStore((s) => s.session);
  const mode = useStore((s) => s.mode);
  const unacked = useUnacknowledged();
  // warnings arrive with the results: in guided, wait for them before allowing Next
  const settling = useStore((s) => WARNING_KINDS.some((k) => s.loading[k]) || (s.screen === "single" && !s.threshold));
  const i = STEPS.findIndex((st) => st.id === screen);
  const next = STEPS[i + 1];
  if (!session || i < 0 || !next) return null;
  const requirement = mode === "guided" ? nextRequirement(screen, session) : null;
  const blocked = mode === "guided" && unacked.length > 0;
  return (
    <div className="step-footer row" data-testid="step-footer">
      {requirement && <span className="muted" data-testid="next-requirement">{requirement}</span>}
      {blocked && !requirement && (
        <span className="note warn" data-testid="next-blocked">
          Acknowledge {unacked.length === 1 ? "the warning" : `the ${unacked.length} warnings`} in the panel on the right to continue.
        </span>
      )}
      {mode === "guided" && settling && !blocked && !requirement && (
        <span className="muted" data-testid="next-settling">Checking for warnings…</span>
      )}
      <button type="button" className="primary" data-testid="btn-next" data-tour-id="next"
        disabled={blocked || requirement !== null || (mode === "guided" && settling)}
        onClick={() => {
          markCompleted(screen);
          go(next.id);
        }}>
        Next: {next.label}
      </button>
    </div>
  );
}
