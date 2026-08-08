import { asString } from "@/lib/as-string"
const CHUNK_RELOAD_KEY = "chunkReloadAttempts";
const MAX_CHUNK_RELOAD_ATTEMPTS = 3;

export function isChunkLoadError(error: unknown): boolean {
  if (!error) return false;

  const name = error instanceof Error ? error.name : "";
  const message =
    error instanceof Error
      ? `${error.message}\n${error.stack ?? ""}`
      : asString(error);

  if (name === "ChunkLoadError") return true;

  return /Failed to fetch dynamically imported module/i.test(message)
    || /Loading chunk .* failed/i.test(message)
    || /Loading CSS chunk .* failed/i.test(message)
    || /ChunkLoadError/i.test(message);
}

export function scheduleChunkErrorReload(delayMs = 1000): boolean {
  let attempt = 0;
  try {
    attempt = Number.parseInt(sessionStorage.getItem(CHUNK_RELOAD_KEY) ?? "0", 10);
  } catch {
    // ignore
  }

  if (attempt >= MAX_CHUNK_RELOAD_ATTEMPTS) {
    return false;
  }

  try {
    sessionStorage.setItem(CHUNK_RELOAD_KEY, String(attempt + 1));
  } catch {
    // ignore
  }

  setTimeout(() => {
    if ("caches" in globalThis) {
      caches
        .keys()
        .then((names) => {
          for (const name of names) {
            caches.delete(name).catch(() => {});
          }
        })
        .catch(() => {});
    }
    globalThis.location.reload();
  }, delayMs);

  return true;
}

export function clearChunkReloadAttempts(): void {
  try {
    sessionStorage.removeItem(CHUNK_RELOAD_KEY);
  } catch {
    // ignore
  }
}
