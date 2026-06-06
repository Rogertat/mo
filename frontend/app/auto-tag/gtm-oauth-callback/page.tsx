"use client";

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { API_CONFIG } from "@/lib/api-config";
import { appendGtmConnectResumeParam } from "@/lib/audit-gtm-connection";

const GTM_OAUTH_REDIRECT_PATH = "/deploy/gtm-oauth-callback";
const STORAGE_RETURN_PROJECT = "gtm_oauth_return_project_id";
const STORAGE_RETURN_AUDIT = "gtm_oauth_return_audit_url";
/** Populated after exchange; configure page reads and clears. */
const STORAGE_PENDING_OAUTH = "gtm_oauth_pending_result";

/** Prevents duplicate /gtm/oauth/exchange (React Strict Mode double mount, effect re-run). */
let gtmOAuthExchangeInflight: Promise<void> | null = null;

export default function GtmOAuthCallbackPage() {
  const navigate = useNavigate();
  const [message, setMessage] = useState("Completing Google sign-in…");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const error = params.get("error");

    const returnProjectRaw = sessionStorage.getItem(STORAGE_RETURN_PROJECT);
    const returnProjectId = returnProjectRaw ? Number.parseInt(returnProjectRaw, 10) : NaN;
    const returnAuditUrl = sessionStorage.getItem(STORAGE_RETURN_AUDIT);

    const navigateAfterOAuth = () => {
      if (returnAuditUrl?.trim()) {
        sessionStorage.removeItem(STORAGE_RETURN_AUDIT);
        navigate(appendGtmConnectResumeParam(returnAuditUrl.trim()), { replace: true });
        return;
      }
      navigate(`/deploy/configure/${returnProjectId}`, { replace: true });
    };

    if (error) {
      const desc = params.get("error_description") || error;
      setMessage(`Google OAuth error: ${desc}`);
      sessionStorage.removeItem(STORAGE_RETURN_PROJECT);
      return;
    }

    if (!code || !state || !Number.isFinite(returnProjectId)) {
      setMessage("Missing OAuth data or session. Return to configure and try again.");
      sessionStorage.removeItem(STORAGE_RETURN_PROJECT);
      return;
    }

    const existingPending = sessionStorage.getItem(STORAGE_PENDING_OAUTH);
    if (existingPending) {
      try {
        const p = JSON.parse(existingPending) as { project_id?: number; refresh_token?: string };
        if (Number(p.project_id) === returnProjectId && p.refresh_token) {
          sessionStorage.removeItem(STORAGE_RETURN_PROJECT);
          window.history.replaceState({}, document.title, window.location.pathname);
          navigateAfterOAuth();
          return;
        }
      } catch {
        /* continue */
      }
    }

    const redirectUri = `${window.location.origin}${GTM_OAUTH_REDIRECT_PATH}`;

    const run = async () => {
      try {
        const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/oauth/exchange`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, state, redirect_uri: redirectUri }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.refresh_token) {
          const detail =
            typeof data.detail === "string"
              ? data.detail
              : "Failed to complete OAuth.";
          throw new Error(detail);
        }

        sessionStorage.setItem(
          STORAGE_PENDING_OAUTH,
          JSON.stringify({
            project_id: returnProjectId,
            refresh_token: data.refresh_token,
          })
        );
        sessionStorage.removeItem(STORAGE_RETURN_PROJECT);
        window.history.replaceState({}, document.title, window.location.pathname);
        navigateAfterOAuth();
      } catch (e) {
        setMessage(e instanceof Error ? e.message : "OAuth exchange failed.");
        sessionStorage.removeItem(STORAGE_RETURN_PROJECT);
      }
    };

    if (!gtmOAuthExchangeInflight) {
      gtmOAuthExchangeInflight = run().finally(() => {
        gtmOAuthExchangeInflight = null;
      });
    }
  }, [navigate]);

  return (
    <div className="flex min-h-[40vh] items-center justify-center p-8">
      <p className="text-muted-foreground">{message}</p>
    </div>
  );
}
