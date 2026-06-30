import { describe, expect, it } from "vitest"
import { ApiError } from "@/lib/api-config"
import {
  duplicateDomainToolExistingProjectId,
  isDuplicateDomainToolConflict,
} from "@/lib/duplicate-project-tool-error"

describe("duplicate-project-tool-error", () => {
  it("detects backend 409 domain+tool conflicts", () => {
    const error = new ApiError(
      "A project with this URL and analytics tool already exists (project_id=2, tool='Adobe Analytics').",
      409
    )
    expect(isDuplicateDomainToolConflict(error)).toBe(true)
    expect(duplicateDomainToolExistingProjectId(error)).toBe(2)
  })

  it("ignores unrelated errors", () => {
    expect(isDuplicateDomainToolConflict(new ApiError("Not found", 404))).toBe(false)
    expect(isDuplicateDomainToolConflict(new Error("network"))).toBe(false)
  })
})
