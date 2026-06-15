import {
  adobeLaunchCredentialsComplete,
  isUsableLaunchPropertyId,
  resolveConfiguredLaunchPropertyId,
  selectAdobeHealAutotagConfiguration,
} from "../../lib/adobe-launch-setup"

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
})
