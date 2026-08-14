import {
  generateLaunchPropertyName,
  isLaunchConfigurationComplete,
  parseReactorPropertiesResponse,
  propertyOptionLabel,
} from "@/lib/launch-connect-options";

describe("parseReactorPropertiesResponse", () => {
  it("parses property rows and sorts by name", () => {
    const parsed = parseReactorPropertiesResponse([
      { id: "PRbbb", attributes: { name: "Website B" } },
      { id: "PRaaa", attributes: { name: "Website A", domains: ["example.com"] } },
    ]);
    expect(parsed).toHaveLength(2);
    expect(parsed[0].id).toBe("PRaaa");
    expect(parsed[0].domains).toEqual(["example.com"]);
    expect(propertyOptionLabel(parsed[0])).toBe("Website A (example.com)");
  });

  it("tolerates garbage", () => {
    expect(parseReactorPropertiesResponse(null)).toEqual([]);
    expect(parseReactorPropertiesResponse({ id: "PRx" })).toEqual([]);
  });
});

describe("generateLaunchPropertyName", () => {
  it("builds the standard property name format", () => {
    expect(generateLaunchPropertyName("https://www.example.com/path", "web")).toBe(
      "01|example.com|web"
    );
  });
});

describe("isLaunchConfigurationComplete", () => {
  it("returns true when credentials, property, and report suites are present", () => {
    expect(
      isLaunchConfigurationComplete({
        client_id: "cid",
        organization_id: "org",
        company_id: "co",
        property_mode: "existing",
        property_id: "PR123",
        report_suite_dev: "dev",
        report_suite_staging: "stg",
        report_suite_prod: "prod",
      })
    ).toBe(true);
  });

  it("requires property name and domain for new property mode", () => {
    expect(
      isLaunchConfigurationComplete({
        client_id: "cid",
        organization_id: "org",
        company_id: "co",
        property_mode: "new",
        property_name: "01|example.com|web",
        domain: "example.com",
        report_suite_dev: "dev",
        report_suite_staging: "stg",
        report_suite_prod: "prod",
      })
    ).toBe(true);
  });
});
