import { asString, firstString } from "@/lib/as-string"
/** Release 6 — unified re-check result helpers (presence vs interaction proof). */

export type RecheckMethod = "presence_scan" | "interaction_proof";

export interface DeployRecheckResult {
  id?: number;
  deploy_request_id: number;
  status: "passed" | "failed" | "error" | string;
  summary?: string | null;
  url?: string | null;
  recheck_method?: RecheckMethod | null;
  verification_status?: string | null;
  regression_detected?: boolean;
  last_verified_at?: string | null;
  presence_label?: string | null;
  detected?: Record<string, unknown> | null;
  completed_at?: string | null;
}

export function recheckMethodLabel(method?: RecheckMethod | string | null): string {
  if (method === "interaction_proof") return "Interaction proof re-check";
  if (method === "presence_scan") return "Presence-only re-check";
  return "Re-check";
}

export function recheckStatusLabel(result: DeployRecheckResult): string {
  if (result.regression_detected) return "Regression detected";
  const method = result.recheck_method;
  const status = asString(result.status).toLowerCase();
  if (method === "presence_scan") {
    if (status === "passed") return "Platform tag present (presence-only)";
    if (status === "failed") return "Platform tag missing (presence-only)";
    return "Presence-only re-check inconclusive";
  }
  const verification = asString(result.verification_status).toUpperCase();
  if (verification === "VERIFIED" || status === "passed") return "Interaction still verified";
  if (verification === "PROOF_FAILED" || status === "failed") return "Interaction proof failed";
  if (verification === "PROOF_INCONCLUSIVE" || status === "error") return "Interaction proof inconclusive";
  return "Re-check completed";
}

export function formatRecheckSummary(result: DeployRecheckResult): string {
  const headline = recheckStatusLabel(result);
  const method = recheckMethodLabel(result.recheck_method);
  const summary = asString(result.summary);
  if (result.presence_label) {
    return `${headline} · ${result.presence_label}`;
  }
  if (summary) {
    return `${headline} · ${summary}`;
  }
  return `${headline} (${method})`;
}

export function mapCanonicalVerificationStatus(
  raw?: string | null
):
  | "verified"
  | "failed"
  | "inconclusive"
  | "partial"
  | "verifying"
  | "published_unverified"
  | undefined {
  const value = asString(raw)
    .trim()
    .toUpperCase()
    .replace(/-/g, "_");
  if (!value) return undefined;
  if (value === "VERIFIED") return "verified";
  if (value === "PROOF_FAILED" || value === "FAILED" || value === "FAIL") return "failed";
  if (value === "PROOF_INCONCLUSIVE" || value === "INCONCLUSIVE" || value === "LOW_CONFIDENCE") {
    return "inconclusive";
  }
  if (value === "PARTIAL") return "partial";
  if (value === "VERIFYING") return "verifying";
  if (value === "PUBLISHED_UNVERIFIED") return "published_unverified";
  return undefined;
}

/** Map completion_details proof payload to UI verification status. */
export function resolveCompletionVerificationStatus(
  completion?: Record<string, unknown> | null
): ReturnType<typeof mapCanonicalVerificationStatus> {
  if (!completion || typeof completion !== "object") return undefined;
  const proof =
    completion.proof && typeof completion.proof === "object"
      ? (completion.proof as Record<string, unknown>)
      : {};
  const proofStatus = firstString(proof.status, proof.result)
    .trim()
    .toLowerCase();
  if (proofStatus === "passed" || proofStatus === "pass") return "verified";
  if (proofStatus === "failed" || proofStatus === "fail") return "failed";
  const raw = proof.verification_status || completion.verification_status;
  return mapCanonicalVerificationStatus(asString(raw));
}

export type ProofHistoryEntry = {
  verification_status?: string;
  completed_at?: string;
  source?: string;
  regression_detected?: boolean;
};

export function extractProofHistory(completion: Record<string, unknown> | undefined): ProofHistoryEntry[] {
  const raw = completion?.proof_history;
  if (!Array.isArray(raw)) return [];
  return raw.filter((entry): entry is ProofHistoryEntry => !!entry && typeof entry === "object");
}

export function latestProofHistoryEntry(
  completion: Record<string, unknown> | undefined
): ProofHistoryEntry | undefined {
  const history = extractProofHistory(completion);
  if (!history.length) return undefined;
  return history[history.length - 1];
}
