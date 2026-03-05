import React from "react";
import { useRouteError, isRouteErrorResponse } from "react-router-dom";

export function RootErrorBoundary() {
  const error = useRouteError();

  // Log for debugging, but keep UI minimal and user-friendly
  console.error("Route error:", error);

  let title = "Something went wrong";
  let message = "An unexpected error occurred. Please try again.";

  if (isRouteErrorResponse(error)) {
    title = error.statusText || title;
    message = error.data || message;
  } else if (error instanceof Error) {
    // In dev we can show a bit more detail, but keep it concise
    message = error.message || message;
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 text-center">
      <h1 className="mb-2 text-xl font-semibold text-foreground">{title}</h1>
      <p className="mb-4 text-sm text-muted-foreground">{message}</p>
    </div>
  );
}

