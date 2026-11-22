import { formatRate } from "../format/format";
import { useStore } from "../state/store";

export function StatusStrip() {
  const t = useStore((s) => s.threshold);
  const mode = useStore((s) => s.mode);
  if (!t) return null;
  const card = (k: string) => t.metrics.find((m) => m.key === k)?.value ?? null;
  return (
    <footer className="status-strip" data-testid="status-strip" role="status">
      <span data-testid="status-feature">{t.feature}</span>
      <span data-testid="status-rule">{t.rule}</span>
      <span data-testid="status-tpr">TPR {formatRate(card("tpr"), mode)}</span>
      <span data-testid="status-fpr">FPR {formatRate(card("fpr"), mode)}</span>
      <span data-testid="status-part" className="muted">{t.part}</span>
    </footer>
  );
}
