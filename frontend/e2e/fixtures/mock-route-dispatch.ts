import type { Request, Route } from "@playwright/test"

export type MockRouteContext = {
  route: Route
  request: Request
  method: string
  url: URL
  path: string
}

/** Returns true when the handler fulfilled or continued the route. */
export type MockRouteHandler = (ctx: MockRouteContext) => Promise<boolean>

export function buildMockRouteContext(route: Route): MockRouteContext {
  const request = route.request()
  const url = new URL(request.url())
  return {
    route,
    request,
    method: request.method(),
    url,
    path: url.pathname,
  }
}

/**
 * Run handlers in order until one handles the request.
 * Keeps cognitive complexity out of monolithic apiHandler if-chains.
 */
export async function dispatchMockRoutes(
  route: Route,
  handlers: readonly MockRouteHandler[]
): Promise<boolean> {
  const ctx = buildMockRouteContext(route)
  for (const handler of handlers) {
    if (await handler(ctx)) return true
  }
  return false
}
