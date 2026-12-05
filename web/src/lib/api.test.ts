import { afterEach, describe, expect, it, vi } from "vitest";
import { api, UndoPayload } from "./api";

const undo: UndoPayload = {
  history_id: 123,
  interaction_id: null,
  previous: {
    status: "new",
    notes: "old note",
    had_row: true,
    changed_at: "2026-12-05T00:00:00+00:00",
  },
};

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("api.undo (T014)", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("echoes the full undo payload including previous", async () => {
    const fn = mockFetch(200, { status: "new" });
    await api.undo("job-1", undo);
    const [url, init] = fn.mock.calls[0];
    expect(url).toBe("/api/v1/me/jobs/job-1/undo");
    expect(JSON.parse(init!.body as string)).toEqual(undo);
  });

  it("throws on 409 so the UI can show the message", async () => {
    mockFetch(409, { error: "conflict" });
    await expect(api.undo("job-1", undo)).rejects.toThrow();
  });
});
