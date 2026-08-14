/** Vite-only env access — mocked under Jest (see jest.config.js). */
export function getViteApprovalEnabledRaw(): string | undefined {
  return (import.meta.env as Record<string, string | undefined>).VITE_APPROVAL_ENABLED
}
