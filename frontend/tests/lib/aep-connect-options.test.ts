/** Tests for the AEP connect-form auto-fetch helpers (parse/label/auto-select). */
import {
  autoSelectDatastreamId,
  autoSelectEnvironmentId,
  datastreamOptionLabel,
  dedupeDatastreams,
  environmentOptionLabel,
  parseAepSchemasResponse,
  parseAepSetupResponse,
} from "@/lib/aep-connect-options"

describe("parseAepSchemasResponse", () => {
  it("parses tenant + schema rows and defaults missing fields", () => {
    const res = {
      tenant_id: "aeppsemea",
      sandbox_name: "xerago3",
      schemas: [
        { id: "https://ns.adobe.com/aeppsemea/schemas/d1ec", title: "Web Events Schema", version: "1.0" },
        { id: "https://ns.adobe.com/aeppsemea/schemas/x", title: "" },
        { title: "dropped (no id)" },
      ],
    }
    const parsed = parseAepSchemasResponse(res)
    expect(parsed.tenantId).toBe("aeppsemea")
    expect(parsed.sandboxName).toBe("xerago3")
    expect(parsed.schemas).toHaveLength(2)
    expect(parsed.schemas[1].title).toBe(parsed.schemas[1].id)
    expect(parsed.schemas[0].version).toBe("1.0")
  })

  it("tolerates garbage", () => {
    expect(parseAepSchemasResponse(null).schemas).toEqual([])
    expect(parseAepSchemasResponse({ schemas: "nope" }).schemas).toEqual([])
  })
})

describe("dedupeDatastreams", () => {
  it("merges same-id scopes into one option", () => {
    const merged = dedupeDatastreams([
      { scope: "development", id: "ds-1" },
      { scope: "staging", id: "ds-1" },
      { scope: "production", id: "ds-2" },
      { scope: "x", id: "" },
    ])
    expect(merged).toEqual([
      { id: "ds-1", scopes: ["development", "staging"] },
      { id: "ds-2", scopes: ["production"] },
    ])
  })
})

describe("parseAepSetupResponse", () => {
  it("parses environments and the alloy websdk block", () => {
    const parsed = parseAepSetupResponse({
      environments: [
        { id: "ENdev", stage: "development", name: "", archive: "launch-a-development.min.js" },
        { id: "ENprod", stage: "production", name: "Prod", archive: "launch-b.min.js" },
      ],
      websdk: {
        installed: true,
        instance_name: "alloy",
        datastreams: [
          { scope: "development", id: "dev-ds" },
          { scope: "staging", id: "dev-ds" },
        ],
      },
    })
    expect(parsed.environments).toHaveLength(2)
    expect(parsed.websdkInstalled).toBe(true)
    expect(parsed.instanceName).toBe("alloy")
    expect(parsed.datastreams).toEqual([{ id: "dev-ds", scopes: ["development", "staging"] }])
  })

  it("defaults on garbage", () => {
    const parsed = parseAepSetupResponse(undefined)
    expect(parsed.environments).toEqual([])
    expect(parsed.websdkInstalled).toBe(false)
    expect(parsed.instanceName).toBe("alloy")
  })
})

describe("labels", () => {
  it("environment label leads with stage and shows the archive users can match", () => {
    expect(
      environmentOptionLabel({ id: "EN1", stage: "development", name: "", archive: "launch-x-development.min.js" })
    ).toBe("development — launch-x-development.min.js")
    expect(environmentOptionLabel({ id: "EN2", stage: "staging", name: "Stage A", archive: "" })).toBe(
      "staging — Stage A"
    )
    expect(environmentOptionLabel({ id: "EN3", stage: "", name: "", archive: "" })).toBe("EN3")
  })

  it("datastream label joins scopes", () => {
    expect(datastreamOptionLabel({ id: "ds-1", scopes: ["development", "staging"] })).toBe(
      "development/staging — ds-1"
    )
    expect(datastreamOptionLabel({ id: "ds-2", scopes: [] })).toBe("all — ds-2")
  })
})

describe("auto-select", () => {
  const dev = { id: "ENd", stage: "development", name: "", archive: "" }
  const dev2 = { id: "ENd2", stage: "development", name: "", archive: "" }
  const stg = { id: "ENs", stage: "staging", name: "", archive: "" }

  it("picks the single development environment", () => {
    expect(autoSelectEnvironmentId([dev, stg])).toBe("ENd")
  })

  it("refuses to guess between several same-stage environments", () => {
    // The live test property has THREE dev environments — guessing publishes where
    // the site never looks, so ambiguity must leave the choice to the user.
    expect(autoSelectEnvironmentId([dev, dev2, stg])).toBe("")
  })

  it("falls back to a single environment of any stage", () => {
    expect(autoSelectEnvironmentId([stg])).toBe("ENs")
  })

  it("selects a datastream only when there is exactly one", () => {
    expect(autoSelectDatastreamId([{ id: "ds-1", scopes: ["development"] }])).toBe("ds-1")
    expect(
      autoSelectDatastreamId([
        { id: "ds-1", scopes: ["development"] },
        { id: "ds-2", scopes: ["production"] },
      ])
    ).toBe("")
  })
})
