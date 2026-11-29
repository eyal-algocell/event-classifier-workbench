import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "../src/api/client";
import { useApi } from "../src/state/useApi";

const superseded = () =>
  new ApiError(409, { code: "superseded", message: "A newer request replaced this one.", action: "Nothing to do." });

describe("useApi", () => {
  it("retries a request another client superseded instead of showing an error", async () => {
    let calls = 0;
    const run = () => {
      calls += 1;
      return calls === 1 ? Promise.reject(superseded()) : Promise.resolve({ ok: calls });
    };
    const { result } = renderHook(() => useApi("superseded-retry", run, ["f1"]));
    await waitFor(() => expect(result.current.data).toEqual({ ok: 2 }));
    expect(result.current.error).toBeNull();
  });

  it("shows the error once the retries are used up", async () => {
    let calls = 0;
    const run = () => {
      calls += 1;
      return Promise.reject(superseded());
    };
    const { result } = renderHook(() => useApi("superseded-give-up", run, ["f1"]));
    await waitFor(() => expect(result.current.error?.code).toBe("superseded"), { timeout: 5000 });
    expect(calls).toBe(4); // the request and three retries
  });

  it("does not retry other errors", async () => {
    let calls = 0;
    const run = () => {
      calls += 1;
      return Promise.reject(new ApiError(422, { code: "invalid_target", message: "No.", action: "Pick one." }));
    };
    const { result } = renderHook(() => useApi("other-error", run, ["f1"]));
    await waitFor(() => expect(result.current.error?.code).toBe("invalid_target"));
    expect(calls).toBe(1);
  });
});
