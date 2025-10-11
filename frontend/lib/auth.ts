// Authentication and API key management utilities

export function getApiKey(): string | null {
  // Retrieve API key from local storage or authentication context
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
  // Check if user is authenticated based on API key presence
  return !!localStorage.getItem('apiKey');
}
