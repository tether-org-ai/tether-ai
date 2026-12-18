import { describe, expect, it } from "vitest";

import { ApiError, describeError, toApiError, unwrap, unwrapEmpty } from "./problem";

function answered(status: number, body?: unknown, headers: Record<string, string> = {}) {
  const response = new Response(null, { status, headers });
  return body === undefined || status < 400 ? { data: body, response } : { error: body, response };
}

describe("toApiError", () => {
  it("reads a problem document", () => {
    const error = toApiError(
      429,
      { code: "TOO_MANY_ATTEMPTS", detail: "Wait 30 seconds.", request_id: "abc123" },
      new Response(null, { headers: { "retry-after": "30" } }),
    );
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(429);
    expect(error.code).toBe("TOO_MANY_ATTEMPTS");
    expect(error.message).toBe("Wait 30 seconds.");
    expect(error.requestId).toBe("abc123");
    expect(error.retryAfter).toBe(30);
  });

  it("falls back to the title, then to a plain sentence", () => {
    expect(toApiError(404, { title: "Not found" }).message).toBe("Not found");
    expect(toApiError(502, "<html>bad gateway</html>").message).toBe("The server answered 502.");
    expect(toApiError(502, undefined).code).toBe("INTERNAL_ERROR");
    expect(toApiError(418, null).code).toBe("REQUEST_FAILED");
  });

  it("reads the error of each field", () => {
    const error = toApiError(422, {
      code: "INVALID_REQUEST",
      errors: [
        { loc: ["body", "password"], message: "Use at least 12 characters." },
        { loc: ["body", "password"], message: "a second message for the same field is ignored" },
        { loc: ["body", "username"], message: "Too long." },
        { loc: [], message: "no field" },
        "not an object",
      ],
    });
    expect(error.fieldErrors).toEqual({ password: "Use at least 12 characters.", username: "Too long." });
    expect(toApiError(500, {}).fieldErrors).toEqual({});
  });

  it("reads the files a refused change names, and ignores anything else in errors", () => {
    const error = toApiError(409, {
      code: "HASH_CONFLICT",
      errors: [{ path: "/a/one" }, { loc: ["body", "x"], message: "no" }, null, { path: 7 }, { path: "/a/two" }],
    });
    expect(error.files).toEqual(["/a/one", "/a/two"]);
    expect(toApiError(500, "nope").files).toEqual([]);
  });

  it("ignores a Retry-After that is not a positive number", () => {
    expect(toApiError(429, {}, new Response(null, { headers: { "retry-after": "soon" } })).retryAfter).toBeUndefined();
    expect(toApiError(429, {}, new Response(null, { headers: { "retry-after": "0" } })).retryAfter).toBeUndefined();
  });
});

describe("unwrap", () => {
  it("returns the data of a successful answer", () => {
    expect(unwrap(answered(200, { ok: true }))).toEqual({ ok: true });
  });

  it("throws an ApiError for a failed one", () => {
    expect(() => unwrap(answered(401, { code: "UNAUTHENTICATED" }))).toThrow(ApiError);
    try {
      unwrap(answered(401, { code: "UNAUTHENTICATED" }));
    } catch (error) {
      expect((error as ApiError).code).toBe("UNAUTHENTICATED");
    }
  });

  it("treats a failed answer with no body as an error too", () => {
    expect(() => unwrap(answered(500))).toThrow(ApiError);
  });

  it("unwrapEmpty accepts 204 and throws otherwise", () => {
    expect(() => {
      unwrapEmpty({ response: new Response(null, { status: 204 }) });
    }).not.toThrow();
    expect(() => {
      unwrapEmpty(answered(403, { code: "BAD_ORIGIN" }));
    }).toThrow(ApiError);
  });
});

describe("describeError", () => {
  it("says what the person can understand", () => {
    expect(describeError(new ApiError({ status: 400, code: "X", message: "Bad value." }))).toBe("Bad value.");
    expect(describeError(new TypeError("Failed to fetch"))).toMatch(/could not be reached/);
    expect(describeError("nope")).toBe("Something went wrong.");
  });
});
