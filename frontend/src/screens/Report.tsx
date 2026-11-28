import { useEffect, useRef, useState } from "react";
import { ApiError, type Envelope } from "../api/client";
import { go } from "../app/actions";
import { EmptyState, ErrorState, InlineProgress } from "../app/states";
import { store, useStore } from "../state/store";

/** Report screen (spec §10.2, §11): a preview of exactly the exported HTML, section
 * toggles (only 4, 6, 7 and 9 can be dropped), a note per section, and the exports. */

const SECTIONS: { key: string; title: string; optional: boolean }[] = [
  { key: "summary", title: "1. Summary", optional: false },
  { key: "data", title: "2. Data", optional: false },
  { key: "split", title: "3. Split", optional: false },
  { key: "screening", title: "4. Feature screening", optional: true },
  { key: "operating_point", title: "5. Operating point", optional: false },
  { key: "models", title: "6. Combined models", optional: true },
  { key: "errors", title: "7. Errors", optional: true },
  { key: "test_log", title: "8. Test evaluation log", optional: false },
  { key: "glossary", title: "9. Glossary", optional: true },
  { key: "reproducibility", title: "10. Reproducibility", optional: false },
];

interface TaskState {
  status: string;
  progress: number;
  result?: { images?: string[]; file?: string; filename?: string; pages?: number };
  error?: string;
  action?: string;
}

const envelope = (e: unknown): Envelope =>
  e instanceof ApiError ? { code: e.code, message: e.message, action: e.action }
    : { code: "network", message: "The ECW server did not answer.", action: "Check that ecw serve is still running, then retry." };

/** Run a report task to the end, reporting its progress. */
async function runTask(body: unknown, onProgress: (p: number) => void): Promise<TaskState> {
  const { task_id } = await store.api.post<{ task_id: string }>("/api/report", body);
  for (;;) {
    const t = await store.api.get<TaskState>(`/api/tasks/${task_id}`);
    onProgress(t.progress);
    if (t.status === "done") return t;
    if (t.status === "cancelled") {
      throw new ApiError(409, { code: "cancelled", message: "A newer request replaced this one.", action: "Wait for the newer result." });
    }
    if (t.status === "failed") {
      throw new ApiError(500, { code: "report_failed", message: t.error ?? "The report could not be made.", action: t.action ?? "Try again." });
    }
    await new Promise((r) => setTimeout(r, 400));
  }
}

function save(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function Report() {
  const session = useStore((s) => s.session);
  const [included, setIncluded] = useState<Set<string>>(new Set(SECTIONS.map((s) => s.key)));
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [author, setAuthor] = useState("");
  const [images, setImages] = useState<string[] | null>(null);
  const [previewing, setPreviewing] = useState<number | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setErrorState] = useState<Envelope | null>(null);
  const retry = useRef<() => void>(() => undefined); // what Retry repeats
  const setError = (e: Envelope | null, again?: () => void) => {
    if (again) retry.current = again;
    setErrorState(e);
  };
  const [missing, setMissing] = useState<Envelope | null>(null);
  const live = useRef(true);
  useEffect(() => () => { live.current = false; }, []);

  const body = (format: string) => ({ format, sections: SECTIONS.filter((s) => included.has(s.key)).map((s) => s.key), notes, author });

  const latest = useRef(0); // only the newest preview may change the screen

  const preview = async () => {
    const mine = ++latest.current;
    const current = () => live.current && mine === latest.current;
    setPreviewing(0);
    setError(null);
    try {
      const t = await runTask(body("preview"), (p) => current() && setPreviewing(p));
      if (current()) {
        setImages(t.result?.images ?? []);
        setMissing(null);
      }
    } catch (e) {
      if (!current()) return; // superseded: the newer preview reports
      if (e instanceof ApiError && e.code === "no_operating_point") setMissing(envelope(e));
      else if (!(e instanceof ApiError && e.code === "cancelled")) setError(envelope(e), () => void preview());
    } finally {
      if (current()) setPreviewing(null);
    }
  };

  useEffect(() => {
    if (!session) return; // a new session's first preview clears or sets `missing`
    const t = setTimeout(() => void preview(), 0); // the first preview, once the session is known
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per session
  }, [session?.session_id]);

  const exportFile = async (format: "html" | "json" | "pdf") => {
    setBusy(format);
    setError(null);
    try {
      if (format === "pdf") {
        const t = await runTask(body("pdf"), () => undefined);
        const { blob } = await store.api.download("GET", `/api/report/file/${t.result?.file ?? ""}`);
        save(blob, t.result?.filename ?? "ecw_report.pdf");
      } else {
        const { blob, filename } = await store.api.download("POST", "/api/report", body(format));
        save(blob, filename);
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === "no_operating_point") setMissing(envelope(e));
      else setError(envelope(e), () => void exportFile(format));
    } finally {
      setBusy(null);
    }
  };

  if (!session) {
    return <EmptyState title="No dataset yet" text="Load a dataset and choose an operating point before making a report."
      action={{ label: "Load a file", onClick: () => go("load") }} />;
  }
  if (missing) {
    return (
      <section className="stack" data-testid="screen-report" aria-labelledby="report-title">
        <h1 id="report-title">Report</h1>
        <EmptyState testId="report-needs-threshold" title="Set an operating point first"
          text="The report recommends a rule and states how well it performs. Choose a threshold on Single feature (and fit a model on Combine if you want one compared)."
          action={{ label: "Go to Single feature", onClick: () => go("single"), testId: "goto-single" }} />
      </section>
    );
  }
  const toggle = (key: string) => {
    const next = new Set(included);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setIncluded(next);
  };
  return (
    <section className="stack" data-testid="screen-report" aria-labelledby="report-title">
      <h1 id="report-title">Report</h1>
      <div className="report-layout">
        <div className="panel stack" data-testid="report-options">
          <label className="stack">Author
            <input type="text" data-testid="report-author" value={author} onChange={(e) => setAuthor(e.target.value)} />
          </label>
          <h2>Sections</h2>
          <ul className="plain-list stack">
            {SECTIONS.map((s) => (
              <li key={s.key} className="stack report-section-option">
                <label className="row">
                  <input type="checkbox" data-testid={`report-toggle-${s.key}`} checked={included.has(s.key)}
                    disabled={!s.optional} onChange={() => toggle(s.key)} />
                  {s.title}{!s.optional && <span className="muted"> (always included)</span>}
                </label>
                {included.has(s.key) && (
                  <textarea data-testid={`report-note-${s.key}`} rows={2} placeholder="Author note (optional)"
                    aria-label={`Author note for ${s.title}`} value={notes[s.key] ?? ""}
                    onChange={(e) => setNotes({ ...notes, [s.key]: e.target.value })} />
                )}
              </li>
            ))}
          </ul>
          <div className="row">
            <button type="button" data-testid="report-preview" disabled={previewing !== null} onClick={() => void preview()}>Update preview</button>
          </div>
          <div className="row">
            <button type="button" className="primary" data-testid="export-html" disabled={busy !== null} onClick={() => void exportFile("html")}>Export HTML</button>
            <button type="button" data-testid="export-pdf" disabled={busy !== null} onClick={() => void exportFile("pdf")}>Export PDF</button>
            <button type="button" data-testid="export-json" disabled={busy !== null} onClick={() => void exportFile("json")}>Export JSON</button>
          </div>
          {busy && <InlineProgress label={busy === "pdf" ? "Printing the PDF" : `Writing the ${busy.toUpperCase()} file`} />}
          {error && <ErrorState error={error} onRetry={() => { setError(null); retry.current(); }} />}
        </div>
        <div className="panel stack report-preview" data-testid="report-preview-pane" aria-live="polite">
          <h2>Preview</h2>
          {previewing !== null && <InlineProgress label="Rendering the preview" value={previewing} />}
          {images?.map((src, i) => (
            <img key={i} src={src} data-testid="report-preview-image" alt={i === 0 ? "Report preview, page 1" : `Report preview, part ${i + 1}`} />
          ))}
        </div>
      </div>
    </section>
  );
}
