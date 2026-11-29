import { describe, expect, it } from "vitest";
import { ApiError, createClient } from "../src/api/client";
import { createStore, initialState, setThreshold } from "../src/state/store";

interface Pending {
  url: string;
  body: unknown;
  resolve: (r: Response) => void;
}

function controlledFetch() {
  const pending: Pending[] = [];
  const fetchImpl = (url: string, init?: RequestInit) =>
    new Promise<Response>((resolve) => {
      pending.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined, resolve });
    });
  return { pending, client: createClient(fetchImpl) };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

const result = (index: number) => ({ index, rule: `x >= ${index}`, revision: 0, metrics: [] });

describe("session store", () => {
  it("a threshold change sends exactly one request and every reader sees the same object", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const seen: unknown[] = [];
    s.subscribe(() => seen.push(s.get().threshold));
    const p = setThreshold({ feature: "f", criterion: "manual", index: 3 }, {}, s);
    expect(pending).toHaveLength(1);
    expect(pending[0]?.url).toBe("/api/threshold");
    pending[0]?.resolve(json(200, result(3)));
    await p;
    const a = s.get().threshold;
    const b = s.get().threshold;
    expect(a).toBe(b);
    expect(a?.index).toBe(3);
    expect(pending).toHaveLength(1);
  });

  it("drops an older response that arrives after a newer one", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const first = setThreshold({ feature: "f", criterion: "manual", index: 1 }, {}, s);
    const second = setThreshold({ feature: "f", criterion: "manual", index: 2 }, {}, s);
    pending[1]?.resolve(json(200, result(2)));
    await second;
    pending[0]?.resolve(json(200, result(1)));
    expect(await first).toBeUndefined();
    expect(s.get().threshold?.index).toBe(2);
  });

  it("a 409 stale revision shows the changed-elsewhere banner", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const p = setThreshold({ feature: "f", criterion: "youden" }, { commit: true }, s);
    await new Promise((r) => setTimeout(r, 0)); // commits are queued, one at a time
    expect((pending[0]?.body as { commit: boolean }).commit).toBe(true);
    pending[0]?.resolve(json(409, { error: { code: "stale_revision", message: "x", action: "Reload the page." } }));
    await expect(p).rejects.toBeInstanceOf(ApiError);
    expect(s.get().banner?.message).toBe("Session changed elsewhere. Reload to continue.");
    expect(s.get().banner?.kind).toBe("stale");
  });

  it("a commit records the new revision even when a newer move superseded it", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, { ...initialState(), session: { session_id: "s", dataset_name: "d", rows: 1, split_version: null, seed: 1, mode: "guided", revision: 4, can_undo: false, can_redo: false, has_mapping: true, n_models: 0, acknowledged: [] } });
    const commit = setThreshold({ feature: "f", criterion: "manual", index: 2 }, { commit: true }, s);
    await new Promise((r) => setTimeout(r, 0));
    const move = setThreshold({ feature: "f", criterion: "manual", index: 3 }, {}, s);
    expect((pending[0]?.body as { revision: number }).revision).toBe(4);
    pending[0]?.resolve(json(200, { ...result(2), revision: 5 }));
    await commit;
    expect(s.get().session?.revision).toBe(5);
    expect(s.get().threshold).toBeNull(); // the commit's result is older than the move
    pending[1]?.resolve(json(200, result(3)));
    await move;
    expect(s.get().threshold?.index).toBe(3);
  });

  it("queued commits each send the revision current when they go out", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, { ...initialState(), session: { session_id: "s", dataset_name: "d", rows: 1, split_version: null, seed: 1, mode: "guided", revision: 0, can_undo: false, can_redo: false, has_mapping: true, n_models: 0, acknowledged: [] } });
    const a = setThreshold({ feature: "f", criterion: "manual", index: 1 }, { commit: true }, s);
    const b = setThreshold({ feature: "f", criterion: "manual", index: 2 }, { commit: true }, s);
    await new Promise((r) => setTimeout(r, 0));
    expect(pending).toHaveLength(1);
    pending[0]?.resolve(json(200, { ...result(1), revision: 1 }));
    await a;
    await new Promise((r) => setTimeout(r, 0));
    expect((pending[1]?.body as { revision: number }).revision).toBe(1);
    pending[1]?.resolve(json(200, { ...result(2), revision: 2 }));
    await b;
    expect(s.get().session?.revision).toBe(2);
  });

  it("other errors are kept per request kind with message and action", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const p = s.latest("roc", () => client.post("/api/roc", { feature: "f" }));
    pending[0]?.resolve(json(422, { error: { code: "bad", message: "Bad feature.", action: "Pick one." } }));
    await expect(p).rejects.toBeInstanceOf(ApiError);
    expect(s.get().errors.roc).toEqual({ code: "bad", message: "Bad feature.", action: "Pick one." });
    expect(s.get().banner).toBeNull();
  });
});

describe("autosave indicator (M9-T21, REQ-10.4-04 UI)", () => {
  const env = { code: "save_failed", message: "The change is kept but could not be saved.", action: "Check the disk." };

  it("shows Saving while a commit is in flight and Saved after it", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const p = client.put("/api/settings", { target_fpr: 0.1, revision: 0 });
    expect(s.get().save.status).toBe("saving");
    pending[0]?.resolve(json(200, { revision: 1 }));
    await p;
    expect(s.get().save).toEqual({ status: "saved" });
  });

  it("shows Not saved with the action when the server reports a failed write", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const p = client.post("/api/session/undo", { revision: 3 });
    pending[0]?.resolve(json(200, { revision: 4, save_failed: env }));
    await p;
    expect(s.get().save).toEqual({ status: "failed", action: "Check the disk." });
  });

  it("ignores reads and previews, and a refused commit leaves the status as it was", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    void client.get("/api/session");
    void client.post("/api/threshold", { feature: "f", criterion: "youden" });
    expect(s.get().save.status).toBe("saved");
    const p = client.post("/api/split", { revision: 9 });
    expect(s.get().save.status).toBe("saving");
    pending[2]?.resolve(json(409, { error: { code: "stale_revision", message: "m", action: "a" } }));
    await expect(p).rejects.toBeInstanceOf(ApiError);
    expect(s.get().save.status).toBe("saved");
  });
});

describe("autosave indicator, non-commit report", () => {
  it("a failure reported on a preview does not end a commit still in flight", async () => {
    const { pending, client } = controlledFetch();
    const s = createStore(client, initialState());
    const commit = client.post("/api/split", { revision: 1 });
    const preview = client.post("/api/threshold", { feature: "f" });
    pending[1]?.resolve(json(200, { save_failed: { code: "save_failed", message: "m", action: "Check the disk." } }));
    await preview;
    expect(s.get().save.status).toBe("failed");
    pending[0]?.resolve(json(200, { revision: 2 }));
    await commit;
    expect(s.get().save.status).toBe("saved"); // this write reached the disk
  });
});

describe("session change", () => {
  it("a new session never inherits the previous dataset's feature, even after no session", async () => {
    const { refreshSession } = await import("../src/state/store");
    const summary = { session_id: "s2", mode: "guided", revision: 0 };
    const fetchImpl = () => Promise.resolve(json(200, summary));
    const s = createStore(createClient(fetchImpl), { ...initialState(), session: null, feature: "f_d30" });
    await refreshSession(s);
    expect(s.get().session?.session_id).toBe("s2");
    expect(s.get().feature).toBeNull();
  });
});
