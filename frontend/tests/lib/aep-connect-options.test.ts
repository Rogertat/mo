/** Tests for the AEP connect-form auto-fetch helpers (parse/label/auto-select). */
import {
  autoSelectDatastreamId,
  autoSelectEnvironmentId,
  datastreamOptionLabel,
  environmentOptionLabel,
  extractPropertyNameTokens,
  matchDatastreamForPropertyName,
  parseAepDatastreamsResponse,
  parseAepSandboxesResponse,
  parseAepSchemasResponse,
  parseAepSetupResponse,
  resolveDatastreamForProperty,
  resolvePropertyDatastreamForEnvironment,
} from "@/lib/aep-connect-options"

describe("parseAepSandboxesResponse", () => {
  it("parses sandbox rows and defaults missing titles", () => {
    const parsed = parseAepSandboxesResponse({
      sandboxes: [
        { name: "prod", title: "Production", state: "active", type: "production" },
        { name: "xerago3", title: "" },
      ],
    })
    expect(parsed.sandboxes).toHaveLength(2)
    expect(parsed.sandboxes[0].name).toBe("prod")
    expect(parsed.sandboxes[1].title).toBe("xerago3")
  })
})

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

describe("parseAepDatastreamsResponse", () => {
  it("parses sandbox + datastream rows and defaults missing names", () => {
    const parsed = parseAepDatastreamsResponse({
      sandbox_name: "xerago3",
      datastreams: [
        { id: "9a341bf7-c215-4e44-9818-caea13c70e36", name: "Telecom - Datastream" },
        { id: "c015ad57-f769-4bbc-9583-073cc37a05a4", name: "" },
        { title: "dropped (no id)" },
      ],
    })
    expect(parsed.sandboxName).toBe("xerago3")
    expect(parsed.datastreams).toHaveLength(2)
    expect(parsed.datastreams[0].name).toBe("Telecom - Datastream")
    expect(parsed.datastreams[1].name).toBe(parsed.datastreams[1].id)
  })

  it("tolerates garbage", () => {
    expect(parseAepDatastreamsResponse(null).datastreams).toEqual([])
    expect(parseAepDatastreamsResponse({ datastreams: "nope" }).datastreams).toEqual([])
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
          { scope: "development", id: "ds-dev-1" },
          { scope: "production", id: "ds-prod-1" },
        ],
      },
    })
    expect(parsed.environments).toHaveLength(2)
    expect(parsed.websdkInstalled).toBe(true)
    expect(parsed.instanceName).toBe("alloy")
    expect(parsed.propertyDatastreams).toEqual([
      { scope: "development", id: "ds-dev-1" },
      { scope: "production", id: "ds-prod-1" },
    ])
  })

  it("defaults on garbage", () => {
    const parsed = parseAepSetupResponse(undefined)
    expect(parsed.environments).toEqual([])
    expect(parsed.websdkInstalled).toBe(false)
    expect(parsed.instanceName).toBe("alloy")
    expect(parsed.propertyDatastreams).toEqual([])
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

  it("datastream label shows friendly name and id", () => {
    expect(
      datastreamOptionLabel({
        id: "9a341bf7-c215-4e44-9818-caea13c70e36",
        name: "Telecom - Datastream",
      })
    ).toBe("Telecom - Datastream — 9a341bf7-c215-4e44-9818-caea13c70e36")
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
    expect(autoSelectEnvironmentId([dev, dev2, stg])).toBe("")
  })

  it("falls back to a single environment of any stage", () => {
    expect(autoSelectEnvironmentId([stg])).toBe("ENs")
  })

  it("selects a datastream only when there is exactly one", () => {
    expect(
      autoSelectDatastreamId([{ id: "ds-1", name: "Only DS" }])
    ).toBe("ds-1")
    expect(
      autoSelectDatastreamId([
        { id: "ds-1", name: "DS One" },
        { id: "ds-2", name: "DS Two" },
      ])
    ).toBe("")
  })

  it("resolves property datastream by publish environment stage", () => {
    const dev = { id: "ENd", stage: "development", name: "", archive: "" }
    const streams = [
      { scope: "development", id: "ds-dev" },
      { scope: "production", id: "ds-prod" },
    ]
    expect(resolvePropertyDatastreamForEnvironment(dev, streams)).toBe("ds-dev")
    expect(
      resolvePropertyDatastreamForEnvironment(
        { id: "ENp", stage: "production", name: "", archive: "" },
        streams
      )
    ).toBe("ds-prod")
    expect(resolvePropertyDatastreamForEnvironment(undefined, streams)).toBe("ds-prod")
    expect(resolvePropertyDatastreamForEnvironment(dev, [])).toBe("")
  })
})

describe("matchDatastreamForPropertyName", () => {
  const streams = [
    { id: "ds-1", name: "Xerago - Web Property 4" },
    { id: "ds-2", name: "Telecom - Datastream" },
    { id: "ds-3", name: "example.com - Datastream" },
  ]

  it("matches an exact property name", () => {
    expect(matchDatastreamForPropertyName("Xerago - Web Property 4", streams)).toBe("ds-1")
  })

  it("matches using generated property tokens", () => {
    expect(matchDatastreamForPropertyName("01|example.com|web", streams)).toBe("ds-3")
  })

  it("returns empty when multiple streams match ambiguously", () => {
    expect(
      matchDatastreamForPropertyName("Property", [
        { id: "ds-a", name: "Property A" },
        { id: "ds-b", name: "Property B" },
      ])
    ).toBe("")
  })

  it("extracts property tokens from pipe-delimited names", () => {
    expect(extractPropertyNameTokens("01|example.com|web")).toEqual(
      expect.arrayContaining(["example.com", "web"])
    )
  })
})

describe("resolveDatastreamForProperty", () => {
  const streams = [
    { id: "ds-1", name: "Xerago - Web Property 4" },
    { id: "ds-2", name: "Other stream" },
  ]

  it("prefers the property-bound datastream when present in the sandbox list", () => {
    expect(
      resolveDatastreamForProperty({
        propertyName: "Unrelated",
        datastreams: streams,
        propertyBoundId: "ds-2",
      })
    ).toBe("ds-2")
  })

  it("falls back to property-name matching", () => {
    expect(
      resolveDatastreamForProperty({
        propertyName: "Xerago - Web Property 4",
        datastreams: streams,
      })
    ).toBe("ds-1")
  })

  it("keeps a valid current selection", () => {
    expect(
      resolveDatastreamForProperty({
        propertyName: "Xerago - Web Property 4",
        datastreams: streams,
        currentSelection: "ds-2",
      })
    ).toBe("ds-2")
  })
})
