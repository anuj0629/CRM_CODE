import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { api, ApiError, errorMessage, setUnauthorizedHandler } from "../../src/lib/api";
import { formatMoney, initials, relativeTime } from "../../src/lib/format";
import { API } from "../msw/handlers";
import { server } from "../msw/server";

describe("api client", () => {
  it("sends the CSRF header and JSON body, and drops empty query params", async () => {
    let seen: Request | undefined;
    server.use(http.post(`${API}/things`, ({ request }) => { seen = request; return HttpResponse.json({ ok: true }); }));
    await api.post("/things", { a: 1 }, { q: "", page: 2, x: undefined });
    expect(seen?.headers.get("x-requested-with")).toBe("StoreLinkCRM");
    expect(new URL(seen!.url).search).toBe("?page=2");
    expect(await seen!.json()).toEqual({ a: 1 });
  });

  it("normalises backend errors into ApiError", async () => {
    server.use(http.get(`${API}/broken`, () => HttpResponse.json(
      { error: { code: "duplicate_email", message: "Exists", details: { existing_customer_id: 4 }, request_id: "r1" } },
      { status: 409 })));
    const err = await api.get("/broken").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "duplicate_email", message: "Exists", requestId: "r1" });
  });

  it("calls the unauthorized handler on 401", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    server.use(http.get(`${API}/secret`, () => HttpResponse.json({ error: { code: "unauthorized", message: "Sign in" } }, { status: 401 })));
    await expect(api.get("/secret")).rejects.toThrow("Sign in");
    expect(handler).toHaveBeenCalledOnce();
    setUnauthorizedHandler(null);
  });

  it("reports network failures clearly", async () => {
    server.use(http.get(`${API}/down`, () => HttpResponse.error()));
    await expect(api.get("/down")).rejects.toMatchObject({ code: "network_error" });
  });

  it("formats validation errors with the field name", () => {
    const err = new ApiError(422, "validation_error", "Some fields are invalid.", [{ field: "email", message: "Invalid" }]);
    expect(errorMessage(err)).toBe("email: Invalid");
    expect(errorMessage(new Error("boom"))).toBe("boom");
  });
});

describe("formatting", () => {
  it("formats money from cents", () => {
    expect(formatMoney(2935)).toBe("$29.35");
    expect(formatMoney(1_250_000, "USD", true)).toBe("$12.5K");
  });

  it("formats relative times", () => {
    const now = new Date("2026-12-01T12:00:00Z");
    expect(relativeTime("2026-11-28T12:00:00Z", now)).toBe("3 days ago");
    expect(relativeTime("2026-12-01T11:30:00Z", now)).toBe("30 minutes ago");
    expect(relativeTime(null, now)).toBe("never");
  });

  it("builds initials", () => {
    expect(initials("Emma Walker")).toBe("EW");
    expect(initials("Cher")).toBe("C");
  });
});
