import { endTourLocally } from "../../tour/TourRunner";
import { useRef, useState } from "react";
import { ApiError } from "../../api/client";
import type { DatasetResponse } from "../../api/types";
import { loadActive } from "../../app/actions";
import { ErrorState, InlineProgress } from "../../app/states";
import { store } from "../../state/store";

export async function uploadFile(file: File): Promise<DatasetResponse> {
  const dataset = await store.api.upload<DatasetResponse>("/api/dataset", file, { name: file.name });
  endTourLocally(); // the user's own file: the server has ended any walkthrough
  store.set({ dataset });
  await loadActive();
  store.set({ dataset });
  return dataset;
}

export function DropZone() {
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const take = async (f: File | undefined) => {
    if (!f) return;
    setBusy(true);
    setError(null);
    try {
      await uploadFile(f);
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="stack">
      <div className={`dropzone panel ${over ? "over" : ""}`} data-testid="dropzone"
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); void take(e.dataTransfer.files[0]); }}>
        <p>Drop a CSV, TSV or Excel file here, or</p>
        <button type="button" className="primary" data-testid="choose-file" onClick={() => input.current?.click()}>
          Choose file
        </button>
        <input ref={input} type="file" className="visually-hidden" data-testid="file-input" aria-label="Data file to load"
          accept=".csv,.tsv,.txt,.xlsx,.xls" onChange={(e) => void take(e.target.files?.[0])} />
        <p className="muted">The file is read on this computer and never leaves it.</p>
        {busy && <InlineProgress label="Reading the file" />}
      </div>
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />}
    </div>
  );
}
