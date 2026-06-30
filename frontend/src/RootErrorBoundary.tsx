import React, { useEffect } from "react";
import { useRouteError, isRouteErrorResponse } from "react-router-dom";
import { isChunkLoadError, scheduleChunkErrorReload } from "@/src/chunk-load-error";

export function RootErrorBoundary() {
  const error = useRouteError();
  const chunkError = isChunkLoadError(error);

  useEffect(() => {
    if (!chunkError) return;
    console.warn("Chunk load error detected, reloading page...");
    scheduleChunkErrorReload(1000);
  }, [chunkError]);

  // Log for debugging, but keep UI minimal and user-friendly
  console.error("Route error:", error);

  let title = "Something went wrong";
  let message = "An unexpected error occurred. Please try again.";

  if (chunkError) {
    message = "The application was updated. Reloading...";
  } else if (isRouteErrorResponse(error)) {
    title = error.statusText || title;
    message = error.data || message;
  } else if (error instanceof Error) {
    message = error.message || message;
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 text-center">
      <h1 className="mb-2 text-xl font-semibold text-foreground">{title}</h1>
      <p className="mb-4 text-sm text-muted-foreground">{message}</p>
      {!chunkError && (
        <button
          type="button"
          onClick={() => globalThis.location.reload()}
          className="rounded bg-primary px-4 py-2 text-sm text-primary-foreground hover:opacity-90"
        >
          Reload page
        </button>
      )}
    </div>
  );
}

