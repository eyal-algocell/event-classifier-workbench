import "@testing-library/jest-dom/vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createClient } from "../src/api/client";
import { createStore, initialState, store as globalStore } from "../src/state/store";
import { TourOverlay } from "../src/tour/TourOverlay";
import { checkStep, letMeDoIt, showMe } from "../src/tour/TourRunner";
import type { CheckResult, TourState, Tutorial } from "../src/tour/types";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

const tutorial: Tutorial = {
  id: "FX",
  title: "Fixture",
  minutes: 2,
  datasets: ["D02"],
  takeaway: "Done.",
  core: false,
  steps: [
    { target: "go", instruction: "Press Go.", action: { type: "click" }, expect: [{ path: "screen" }], checkpoint: null },
    { target: "go", instruction: "Answer.", action: null, expect: [], checkpoint: { question: "Which feature?", hint: "Look at the top row." } },
  ],
};

const tour = (step = 0): TourState => ({
  tutorial,
  progress: { id: "FX", step, mode: "show_me", session_id: "s1", screen: "load" },
  busy: false,
  feedback: null,
});

const result = (passed: boolean, step: number, extra: Partial<CheckResult> = {}): CheckResult => ({
  passed,
  expect: [{ path: "screen", ok: passed }],
  checkpoint: null,
  progress: { id: "FX", step, mode: "show_me", session_id: "s1", screen: "load" },
  completed: false,
  ...extra,
});

/** A fetch that answers every check with `answers` in turn and records the bodies. */
function scripted(answers: CheckResult[]) {
  const sent: { url: string; body: Record<string, unknown> }[] = [];
  const fetchImpl = (url: string, init?: RequestInit) => {
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    sent.push({ url, body });
    if (url === "/api/tutorials/check") return Promise.resolve(json(200, answers.shift() ?? result(false, 0)));
    return Promise.resolve(json(200, {}));
  };
  return { sent, client: createClient(fetchImpl) };
}

afterEach(() => {
  document.body.innerHTML = "";
  globalStore.set({ tour: null });
});

describe("tour runner", () => {
  it("advances only when the API says the step's expectations pass", async () => {
    const { sent, client } = scripted([result(false, 0), result(true, 1)]);
    const s = createStore(client, { ...initialState(), tour: tour(0), screen: "single", feature: "f1" });
    expect(await checkStep(s)).toBe(false);
    expect(s.get().tour?.progress.step).toBe(0);
    expect(s.get().tour?.feedback?.failed).toEqual(["screen"]);
    expect(await checkStep(s)).toBe(true);
    expect(s.get().tour?.progress.step).toBe(1);
    expect(sent[0]?.body).toMatchObject({ step: 0, ui: { screen: "single", feature: "f1" } });
  });

  it("Show me dispatches the step's action through the element's own event path", async () => {
    const clicked = vi.fn();
    document.body.innerHTML = '<button data-tour-id="go">Go</button>';
    document.querySelector("button")?.addEventListener("click", clicked);
    const { sent, client } = scripted([result(true, 1)]);
    const s = createStore(client, { ...initialState(), tour: tour(0) });
    expect(await showMe(s)).toBe(true);
    expect(clicked).toHaveBeenCalledTimes(1);
    expect(sent.filter((r) => r.url === "/api/tutorials/check")[0]?.body.show_me).toBe(true);
    expect(s.get().tour?.progress.step).toBe(1);
  });

  it("Show me keeps checking until the screen has caught up", async () => {
    document.body.innerHTML = '<button data-tour-id="go">Go</button>';
    const { client } = scripted([result(false, 0), result(false, 0), result(true, 1)]);
    const s = createStore(client, { ...initialState(), tour: tour(0) });
    expect(await showMe(s, undefined, 5, 1)).toBe(true);
    expect(s.get().tour?.progress.step).toBe(1);
  });

  it("Let me do it performs no action and sends nothing", () => {
    const clicked = vi.fn();
    document.body.innerHTML = '<button data-tour-id="go">Go</button>';
    document.querySelector("button")?.addEventListener("click", clicked);
    const { sent, client } = scripted([]);
    const s = createStore(client, { ...initialState(), tour: tour(0) });
    letMeDoIt(s);
    expect(clicked).not.toHaveBeenCalled();
    expect(sent).toHaveLength(0);
    expect(s.get().tour?.progress.mode).toBe("let_me");
  });

  it("Show me on a checkpoint shows the answer it gave", async () => {
    const { client } = scripted([
      result(true, 2, { checkpoint: { correct: true, hint: null, answer: "f_d30" }, completed: false }),
    ]);
    const s = createStore(client, { ...initialState(), tour: tour(1) });
    await showMe(s);
    expect(s.get().tour?.feedback?.revealed).toEqual({ question: "Which feature?", answer: "f_d30" });
  });
});

describe("tour overlay", () => {
  it("shows the step next to its target, and a wrong answer gets the hint, not a block", async () => {
    const { sent, client } = scripted([
      result(false, 1, { checkpoint: { correct: false, hint: "Look at the top row." } }),
    ]);
    globalStore.api = client;
    globalStore.set({ tour: tour(1) });
    render(<><button data-tour-id="go">Go</button><TourOverlay /></>);
    expect(screen.getByTestId("tour-card")).toHaveTextContent("Step 2 of 2");
    expect(screen.getByTestId("tour-instruction")).toHaveTextContent("Answer.");
    fireEvent.change(screen.getByTestId("tour-answer-input"), { target: { value: "wrong" } });
    await act(async () => {
      fireEvent.click(screen.getByTestId("tour-answer-submit"));
    });
    expect(sent.at(-1)?.body.answer).toBe("wrong");
    expect(await screen.findByTestId("tour-hint")).toHaveTextContent("Look at the top row.");
    expect(screen.getByTestId("tour-answer-input")).toBeEnabled();
    expect(screen.getByTestId("tour-answer-submit")).toBeEnabled();
  });

  it("Esc in the answer field belongs to the field, not the walkthrough", async () => {
    const { sent, client } = scripted([]);
    globalStore.api = client;
    globalStore.set({ tour: tour(1) });
    render(<><button data-tour-id="go">Go</button><TourOverlay /></>);
    await act(async () => {
      fireEvent.keyDown(screen.getByTestId("tour-answer-input"), { key: "Escape" });
    });
    expect(sent.some((r) => r.url === "/api/tutorials/pause")).toBe(false);
    expect(globalStore.get().tour).not.toBeNull();
  });

  it("Esc pauses the walkthrough", async () => {
    const { sent, client } = scripted([]);
    globalStore.api = client;
    globalStore.set({ tour: tour(0) });
    render(<><button data-tour-id="go">Go</button><TourOverlay /></>);
    await act(async () => {
      fireEvent.keyDown(document, { key: "Escape" });
    });
    expect(sent.some((r) => r.url === "/api/tutorials/pause")).toBe(true);
    expect(globalStore.get().tour).toBeNull();
  });
});
