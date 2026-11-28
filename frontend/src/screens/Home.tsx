import { useRef, useState } from "react";
import type { SessionSummary } from "../api/types";
import { go, loadActive, openSynthetic } from "../app/actions";
import { ErrorState, InlineProgress } from "../app/states";
import { formatCount } from "../format/format";
import { setMode, store, useStore } from "../state/store";
import { endTourLocally, resumeTour, startTour } from "../tour/TourRunner";
import type { TutorialList } from "../tour/types";
import { useApi } from "../state/useApi";
import { uploadFile } from "./load/DropZone";

interface Recent {
  id: string;
  dataset_name: string;
  rows: number | null;
  updated: string;
}

interface Synthetic {
  id: string;
  name: string;
  demonstrates: string;
}

export function Home() {
  const recent = useApi("sessions", () => store.api.get<{ sessions: Recent[] }>("/api/sessions"), []);
  const synth = useApi("synthetic-list", () => store.api.get<{ datasets: Synthetic[] }>("/api/synthetic"), []);
  const tour = useStore((s) => s.tour);
  const tutorials = useApi("tutorials", () => store.api.get<TutorialList>("/api/tutorials"), [tour === null]);
  const [showSynth, setShowSynth] = useState(false);
  const [showTours, setShowTours] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const loadSynthetic = async (id: string) => {
    setBusy(`Loading ${id}`);
    try {
      await openSynthetic(id);
    } finally {
      setBusy(null);
    }
  };
  const open = async (id: string) => {
    setBusy("Opening session");
    try {
      const opened = await store.api.post<{ session: SessionSummary }>(`/api/sessions/${id}/open`);
      endTourLocally(); // the user's own session: the server has ended any walkthrough
      setMode(opened.session.mode); // a saved session brings its own mode (spec §2)
      await loadActive();
      go("profile");
    } finally {
      setBusy(null);
    }
  };
  const run = async (label: string, act: () => Promise<void>) => {
    setBusy(label);
    try {
      await act();
    } finally {
      setBusy(null);
    }
  };
  const sessions = recent.data?.sessions ?? [];
  return (
    <section className="stack home" data-testid="screen-home" aria-labelledby="home-title">
      <h1 id="home-title">Event Classifier Workbench</h1>
      <p className="muted">Find the threshold or small model that best separates true from false events. Your data stays on this computer.</p>
      <div className="row">
        <button type="button" className="primary" data-testid="home-load" data-tour-id="home-load"
          onClick={() => fileRef.current?.click()}>
          Load file
        </button>
        <input ref={fileRef} type="file" className="visually-hidden" data-testid="home-file" aria-label="Data file to load"
          accept=".csv,.tsv,.txt,.xlsx,.xls"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            setBusy("Reading the file");
            void uploadFile(f)
              .catch(() => undefined)
              .finally(() => {
                setBusy(null);
                go("load");
              });
          }} />
        <button type="button" data-testid="home-synthetic" aria-expanded={showSynth} onClick={() => setShowSynth(!showSynth)}>
          Try a synthetic dataset
        </button>
        {tutorials.data?.progress ? (
          <button type="button" data-testid="home-resume" onClick={() => void run("Resuming the walkthrough", () => resumeTour())}>
            Resume walkthrough
          </button>
        ) : null}
        <button type="button" data-testid="home-walkthrough" data-tour-id="home-walkthrough" aria-expanded={showTours}
          onClick={() => setShowTours(!showTours)}>
          Start walkthrough
        </button>
        {busy && <InlineProgress label={busy} />}
      </div>
      {showTours && (
        <div className="panel" data-testid="tutorial-list">
          <h2>Walkthrough</h2>
          <p className="muted">Practice on synthetic data in a separate session; your own sessions are not touched. Tutorials marked core make up the main path.</p>
          <ul className="plain-list">
            {(tutorials.data?.tutorials ?? []).map((t) => (
              <li key={t.id} className="row">
                <button type="button" className="link" data-testid={`tutorial-${t.id}`}
                  onClick={() => void run(`Starting ${t.title}`, () => startTour(t.id))}>
                  {t.id} — {t.title}
                </button>
                <span className="muted">{t.minutes} min</span>
                {t.core && <span className="badge">core</span>}
                {t.completed && <span className="badge ok" data-testid={`tutorial-done-${t.id}`}>✓ done</span>}
              </li>
            ))}
          </ul>
          {tutorials.error && <ErrorState error={tutorials.error} onRetry={tutorials.reload} />}
        </div>
      )}
      {showSynth && (
        <div className="panel" data-testid="synthetic-list">
          <h2>Synthetic datasets</h2>
          <ul className="plain-list">
            {(synth.data?.datasets ?? []).map((d) => (
              <li key={d.id}>
                <button type="button" className="link" data-testid={`synthetic-${d.id}`} onClick={() => void loadSynthetic(d.id)}>
                  {d.id} — {d.name.replace(/_/g, " ")}
                </button>{" "}
                <span className="muted">{d.demonstrates}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {recent.loading && <InlineProgress label="Looking for recent sessions" />}
      {recent.error && <ErrorState error={recent.error} onRetry={recent.reload} />}
      {sessions.length > 0 && (
        <div className="panel" data-testid="home-recent">
          <h2>Recent sessions</h2>
          <table>
            <thead>
              <tr><th>Dataset</th><th className="num">Rows</th><th>Last change</th></tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td>
                    <button type="button" className="link" data-testid={`recent-${s.id}`} onClick={() => void open(s.id)}>
                      {s.dataset_name}
                    </button>
                  </td>
                  <td className="num">{formatCount(s.rows)}</td>
                  <td>{s.updated ? new Date(s.updated).toLocaleString() : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
