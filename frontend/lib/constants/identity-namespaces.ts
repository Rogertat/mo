/** AEP-style identity namespaces for Define Goals (standard vs custom). */
export type IdentityNamespaceEntry = { code: string; name: string };

export type IdentityNamespaceGroupKey =
  | "standardNamespaces"
  | "customNamespaces";

export const IDENTITY_NAMESPACE_DATA: Record<
  IdentityNamespaceGroupKey,
  IdentityNamespaceEntry[]
> = {
  standardNamespaces: [
    { code: "CORE", name: "CORE" },
    { code: "ECID", name: "ECID" },
    { code: "Email", name: "Email" },
    { code: "Phone", name: "Phone" },
    { code: "WAID", name: "Windows AID" },
    { code: "TNTID", name: "TNTID" },
    { code: "AAID", name: "Adobe Analytics (Legacy ID)" },
    { code: "Email_LC_SHA256", name: "Emails (SHA256, lowercased)" },
    { code: "Phone_SHA256", name: "Phone (SHA256)" },
    { code: "Phone_E.164", name: "Phone (E.164)" },
    { code: "Phone_SHA256_E.164", name: "Phone (SHA256_E.164)" },
    { code: "MediaMath", name: "Media Math" },
    { code: "AppNexus", name: "AppNexus" },
    { code: "AdCloud", name: "AdCloud" },
    { code: "Google", name: "Google" },
    { code: "TradeDesk", name: "TradeDesk" },
    { code: "MicrosoftBing", name: "Microsoft Bing" },
    { code: "GAID", name: "Google Ad ID (GAID)" },
    { code: "IDFA", name: "Apple IDFA (ID for Advertisers)" },
    { code: "FCM", name: "Firebase Cloud Messaging" },
    { code: "APNS", name: "Apple Push Notification service" },
  ],
  customNamespaces: [
    { code: "joai", name: "journey inbound external segment namespace" },
    { code: "journey", name: "journey step event namespace" },
    { code: "joProfile", name: "journey step event profileID namespace" },
    { code: "B2BPerson", name: "B2B_Person_POC_Generic" },
    { code: "B2BAccount", name: "B2B_Account_POC_Generic" },
    { code: "B2BAccountPerson", name: "B2B_AccountPerson_POC_Generic" },
    { code: "customerID", name: "Customer ID" },
    { code: "productSKU", name: "Product SKU" },
    { code: "productID", name: "Product ID" },
    { code: "GA4_CID", name: "GA4_CID" },
    { code: "loyaltyId", name: "loyaltyId" },
    { code: "msisdn", name: "MSISDN" },
  ],
};
