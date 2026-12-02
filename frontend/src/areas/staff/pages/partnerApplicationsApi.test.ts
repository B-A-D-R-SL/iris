// AI contribution: 50% or more AI-generated
import { afterEach, describe, expect, it, vi } from "vitest";
import { logger } from "../../../shared/logger";
import { decide, listApplications, type Application } from "./partnerApplicationsApi";

const application = { id: "test-application" } as Application;

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.cookie = "django_language=; Max-Age=0; Path=/";
});

describe("partner application API failures", () => {
  it("returns the conflict status and a blank message for malformed response data", async () => {
    const warning = vi.spyOn(logger, "warning").mockImplementation(() => {});
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("invalid JSON", { status: 409 })),
    );

    await expect(decide(application, "approve", "", "en")).rejects.toMatchObject({
      name: "DecisionFailed",
      status: 409,
      message: "",
    });
    expect(warning).toHaveBeenCalledWith("partner_application_response_invalid");
  });

  it("does not expose a server failure's message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ message: "internal details" }, { status: 500 })),
    );

    await expect(decide(application, "approve", "", "en")).rejects.toMatchObject({
      name: "DecisionFailed",
      status: 500,
      message: "",
    });
  });

  it("rejects a failed application list request", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 503 })));

    await expect(listApplications("submitted", 1)).rejects.toThrow("Unable to load applications");
  });
});
