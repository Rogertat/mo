import {
  adobeLaunchCredentialsComplete,
  fetchLaunchSetupSummary,
  isUsableLaunchPropertyId,
  resolveConfiguredLaunchPropertyId,
  selectAdobeHealAutotagConfiguration,
} from "../../lib/adobe-launch-setup"

describe("fetchLaunchSetupSummary", () => {
  beforeEach(() => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        property_id: "PRabc",
        extensions: [],
        extensions_installed_count: 0,
        extensions_required_count: 0,
        environments: [],
        analytics_integration: {
          report_suite_dev: "",
          report_suite_staging: "",
          report_suite_prod: "",
          environment_mapping: [],
        },
        deploy_catalog: {
          data_elements: [],
          rules: [],
          data_element_count: 0,
          rule_count: 0,
          source: "define_goals",
        },
      }),
    }) as jest.Mock
  })

  it("sends the app JWT bearer token with the request", async () => {
    await fetchLaunchSetupSummary({
      propertyId: "PRabc",
      accessToken: "adobe-access-token",
      apiKey: "adobe-api-key",
      imsOrg: "org@AdobeOrg",
      projectId: 559,
    })

    const [, requestInit] = (global.fetch as jest.Mock).mock.calls[0]
    expect(requestInit).toEqual(
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: expect.stringMatching(/^Bearer .+/),
          "Content-Type": "application/json",
        }),
      })
    )
  })
})

describe("adobe launch property resolution", () => {
  it("rejects placeholder and empty property ids", () => {
    expect(isUsableLaunchPropertyId("")).toBe(false)
    expect(isUsableLaunchPropertyId("mock_property_123")).toBe(false)
  })

  it("accepts reactor property ids from any instance", () => {
    expect(isUsableLaunchPropertyId("PR08543f33ca8f4617b3442d8df4472363")).toBe(true)
    expect(isUsableLaunchPropertyId("PR36f1d508309b43f685c1b71cea5a22eb")).toBe(true)
  })

  it("prefers selected_existing_property in existing mode", () => {
    const schema = {
      property_mode: "existing",
      selected_existing_property: "PRabc",
      property_id: "mock_property_999",
    }
    expect(resolveConfiguredLaunchPropertyId(schema)).toBe("PRabc")
  })

  it("selects the newest healable configuration", () => {
    const selected = selectAdobeHealAutotagConfiguration([
      {
        id: 21,
        auto_tag_schema_details: {
          property_mode: "new",
          property_id: "mock_property_1781260766060",
          client_id: "x",
          client_secret: "y",
          organization_id: "org",
          company_id: "co",
          report_suite_dev: "dev",
          report_suite_staging: "stg",
          report_suite_prod: "prod",
        },
      },
      {
        id: 20,
        auto_tag_schema_details: {
          property_mode: "existing",
          selected_existing_property: "PR08543f33ca8f4617b3442d8df4472363",
          property_id: "PR08543f33ca8f4617b3442d8df4472363",
          client_id: "x",
          client_secret: "y",
          organization_id: "org",
          company_id: "co",
          report_suite_dev: "dev",
          report_suite_staging: "stg",
          report_suite_prod: "prod",
        },
      },
    ])

    expect(selected).toEqual({
      id: 20,
      propertyId: "PR08543f33ca8f4617b3442d8df4472363",
      schema: expect.objectContaining({
        property_mode: "existing",
      }),
    })
    expect(adobeLaunchCredentialsComplete(selected!.schema)).toBe(true)
  })

  it("uses App Integrations property when project schema has none", () => {
    const selected = selectAdobeHealAutotagConfiguration(
      [
        {
          id: 30,
          auto_tag_schema_details: {
            property_mode: "existing",
            property_id: "",
          },
        },
      ],
      {
        appIntegrationConnected: true,
        integrationPropertyId: "PR08543f33ca8f4617b3442d8df4472363",
      }
    )
    expect(selected).toEqual({
      id: 30,
      propertyId: "PR08543f33ca8f4617b3442d8df4472363",
      schema: expect.objectContaining({ property_mode: "existing" }),
    })
  })

  it("falls back to any config when App Integrations is connected", () => {
    const selected = selectAdobeHealAutotagConfiguration(
      [{ id: 31, auto_tag_schema_details: { notes: "no property yet" } }],
      { appIntegrationConnected: true }
    )
    expect(selected).toEqual({
      id: 31,
      propertyId: "",
      schema: { notes: "no property yet" },
    })
  })
})
