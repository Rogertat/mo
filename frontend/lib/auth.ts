// Authentication token utilities

export function getAuthToken(): string | null {
  try {
    const raw =
      sessionStorage.getItem('authToken') ||
      localStorage.getItem('authToken') ||
      '';
    const token = raw.replace(/^Bearer\s+/i, '').trim();
    return token || null;
  } catch {
    return null;
  }
}

/** @deprecated Use getAuthToken — retained for legacy callers */
export function getApiKey(): string | null {
  return localStorage.getItem('apiKey');
}

export function setApiKey(apiKey: string): void {
  // Store API key securely
  localStorage.setItem('apiKey', apiKey);
}

export function clearApiKey(): void {
  // Remove API key on logout
  localStorage.removeItem('apiKey');
}

export function isAuthenticated(): boolean {
  return !!getAuthToken();
}
