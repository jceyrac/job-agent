import { describe, expect, it, vi } from "vitest";
import { createTrackingLoader } from "./trackingLoader";

const env = (n: number) => ({ items: new Array(n).fill(0), total: n });

function setup() {
  const fetchRows = vi.fn(() => Promise.resolve(env(2)));
  const h = { start: vi.fn(), ok: vi.fn(), fail: vi.fn() };
  return { fetchRows, h, loader: createTrackingLoader(fetchRows as never, h) };
}

describe("tracking loader (PO E2: one fetch per filter change)", () => {
  it("fetches once however often the same query is requested (render loop guard)", async () => {
    const { fetchRows, h, loader } = setup();
    for (let i = 0; i < 6; i++) loader.request("sort=last_news");
    await Promise.resolve();
    expect(fetchRows).toHaveBeenCalledTimes(1);
    expect(h.start).toHaveBeenCalledTimes(1);
    await new Promise((r) => setTimeout(r, 0));
    expect(h.ok).toHaveBeenCalledTimes(1);
  });

  it("fetches once more for each changed query", async () => {
    const { fetchRows, loader } = setup();
    loader.request("sort=last_news");
    loader.request("status=applied&sort=last_news");
    loader.request("status=applied&sort=last_news");
    expect(fetchRows).toHaveBeenCalledTimes(2);
  });

  it("refetches the same query only when forced (after a batch or undo)", () => {
    const { fetchRows, loader } = setup();
    loader.request("q");
    loader.request("q", true);
    expect(fetchRows).toHaveBeenCalledTimes(2);
  });

  it("ignores a slow answer for an older query", async () => {
    let resolveFirst: (v: unknown) => void = () => {};
    const fetchRows = vi.fn()
      .mockImplementationOnce(() => new Promise((r) => { resolveFirst = r; }))
      .mockImplementationOnce(() => Promise.resolve(env(1)));
    const h = { start: vi.fn(), ok: vi.fn(), fail: vi.fn() };
    const loader = createTrackingLoader(fetchRows as never, h);
    loader.request("a");
    loader.request("b");
    await new Promise((r) => setTimeout(r, 0));
    resolveFirst(env(9));
    await new Promise((r) => setTimeout(r, 0));
    expect(h.ok).toHaveBeenCalledTimes(1);
    expect(h.ok.mock.calls[0][1]).toBe("b");
  });

  it("reports a failure once and lets the same query be retried", async () => {
    const fetchRows = vi.fn().mockRejectedValueOnce(new Error("x")).mockResolvedValueOnce(env(1));
    const h = { start: vi.fn(), ok: vi.fn(), fail: vi.fn() };
    const loader = createTrackingLoader(fetchRows as never, h);
    loader.request("q");
    await new Promise((r) => setTimeout(r, 0));
    expect(h.fail).toHaveBeenCalledTimes(1);
    loader.request("q", true);
    await new Promise((r) => setTimeout(r, 0));
    expect(h.ok).toHaveBeenCalledTimes(1);
  });
});
