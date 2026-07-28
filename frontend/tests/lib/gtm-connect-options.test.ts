import {
  autoSelectAccountId,
  parseGtmAccountsResponse,
  parseGtmContainersResponse,
  parseGtmWorkspacesResponse,
} from "@/lib/gtm-connect-options";

describe("gtm-connect-options", () => {
  it("parses accounts and auto-selects when only one", () => {
    const accounts = parseGtmAccountsResponse({
      accounts: [
        { account_id: "123", name: "Main" },
        { account_id: "456", name: "Other" },
      ],
    });
    expect(accounts).toHaveLength(2);
    expect(autoSelectAccountId(accounts)).toBe("");
    expect(
      autoSelectAccountId(parseGtmAccountsResponse({ accounts: [{ account_id: "9", name: "Solo" }] }))
    ).toBe("9");
  });

  it("parses containers with public id labels", () => {
    const containers = parseGtmContainersResponse({
      containers: [
        {
          container_id: "1",
          name: "Web",
          public_id: "GTM-ABC",
          label: "Web (GTM-ABC)",
        },
      ],
    });
    expect(containers[0]?.public_id).toBe("GTM-ABC");
    expect(containers[0]?.label).toBe("Web (GTM-ABC)");
  });

  it("parses workspaces", () => {
    const workspaces = parseGtmWorkspacesResponse({
      workspaces: [{ workspace_id: "2", name: "Default", label: "Default (2)" }],
    });
    expect(workspaces[0]?.workspace_id).toBe("2");
  });
});
