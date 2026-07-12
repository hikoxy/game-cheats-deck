import { describe, expect, it, vi } from "vitest";

import { withTimeout } from "../src/utils/promiseTimeout";

describe("withTimeout", () => {
  it("rejects with a readable message when an operation takes too long", async () => {
    vi.useFakeTimers();
    const pending = new Promise<string>(() => {});

    const result = withTimeout(pending, 20_000, "FLiNG search timed out after 20 seconds.");
    const expectation = expect(result).rejects.toThrow("FLiNG search timed out after 20 seconds.");
    await vi.advanceTimersByTimeAsync(20_000);

    await expectation;
    vi.useRealTimers();
  });

  it("returns the operation result before the timeout", async () => {
    await expect(withTimeout(Promise.resolve("ok"), 20_000, "timeout")).resolves.toBe("ok");
  });

  it("supports backend diagnostic timeout messages", async () => {
    vi.useFakeTimers();
    const result = withTimeout(
      new Promise<string>(() => {}),
      8_000,
      "Backend diagnostics timed out after 8 seconds.",
    );
    const expectation = expect(result).rejects.toThrow("Backend diagnostics timed out after 8 seconds.");

    await vi.advanceTimersByTimeAsync(8_000);

    await expectation;
    vi.useRealTimers();
  });
});
