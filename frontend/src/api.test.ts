import { afterEach, describe, expect, it, vi } from "vitest";
import { api, request, validateImage } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("image admission", () => {
  it("accepts only supported, non-empty files no larger than 10 MiB", () => {
    expect(
      validateImage({ type: "image/png", size: 10 * 1024 * 1024 }),
    ).toBeNull();
    expect(validateImage({ type: "image/webp", size: 1 })).toBeNull();
    expect(validateImage({ type: "image/svg+xml", size: 20 })).toContain("PNG");
    expect(
      validateImage({ type: "image/jpeg", size: 10 * 1024 * 1024 + 1 }),
    ).toContain("10 MiB");
    expect(validateImage({ type: "image/png", size: 0 })).toContain("为空");
  });
});

describe("API contract", () => {
  it("preserves a server error instead of producing a placeholder answer", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ detail: "Provider is not configured" }),
            { status: 503 },
          ),
        ),
    );
    await expect(request("/questions")).rejects.toThrow(
      "Provider is not configured",
    );
  });
  it("explains a network failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Network failed")),
    );
    await expect(request("/health")).rejects.toThrow("无法连接业务服务");
  });
  it("submits test evaluation with its explicit validation selection", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ id: "run-1", status: "queued" })),
      );
    vi.stubGlobal("fetch", fetchMock);
    await api.start("test", ["staged_agent"], 20, "selection-1");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/experiments",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          split: "test",
          strategies: ["staged_agent"],
          limit: 20,
          selection_id: "selection-1",
        }),
      }),
    );
  });
});
