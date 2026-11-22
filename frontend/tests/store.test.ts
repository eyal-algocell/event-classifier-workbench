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
    expect((pending[0]?.body as { commit: boolean }).commit).toBe(true);
    pending[0]?.resolve(json(409, { error: { code: "stale_revision", message: "x", action: "Reload the page." } }));
    await expect(p).rejects.toBeInstanceOf(ApiError);
    expect(s.get().banner?.message).toBe("Session changed elsewhere. Reload to continue.");
    expect(s.get().banner?.kind).toBe("stale");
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
