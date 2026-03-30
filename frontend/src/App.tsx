import React from "react"
import { createBrowserRouter, RouterProvider, Outlet } from "react-router-dom"
import ConditionalProviders from "@/components/conditional-layout"
import { RootErrorBoundary } from "@/src/RootErrorBoundary"

const RootLayout = () => (
  <ConditionalProviders>
    <Outlet />
  </ConditionalProviders>
)

const router = createBrowserRouter([
  {
    element: <RootLayout />,
    errorElement: <RootErrorBoundary />,
    children: [
      { index: true, lazy: () => import("@/app/page").then((m) => ({ Component: m.default })) },
      { path: "login", lazy: () => import("@/app/login/page").then((m) => ({ Component: m.default })) },
      { path: "audit", lazy: () => import("@/app/audit/page").then((m) => ({ Component: m.default })) },
      { path: "audit/environments", lazy: () => import("@/app/audit/environments/page").then((m) => ({ Component: m.default })) },
      { path: "auto-tag", lazy: () => import("@/app/auto-tag/page").then((m) => ({ Component: m.default })) },
      { path: "auto-tag/gtm-oauth-callback", lazy: () => import("@/app/auto-tag/gtm-oauth-callback/page").then((m) => ({ Component: m.default })) },
      { path: "auto-tag/configure/:id", lazy: () => import("@/app/auto-tag/configure/[id]/page").then((m) => ({ Component: m.default })) },
      { path: "auto-tag/process/:id", lazy: () => import("@/app/auto-tag/process/[id]/page").then((m) => ({ Component: m.default })) },
      { path: "xdr", lazy: () => import("@/app/xdr/page").then((m) => ({ Component: m.default })) },
      { path: "xdr/goals/:id", lazy: () => import("@/app/xdr/goals/[id]/page").then((m) => ({ Component: m.default })) },
      { path: "xrapper", lazy: () => import("@/app/xrapper/page").then((m) => ({ Component: m.default })) },
      { path: "xrapper/process/:id", lazy: () => import("@/app/xrapper/process/[id]/page").then((m) => ({ Component: m.default })) },
      { path: "xrapper/results", lazy: () => import("@/app/xrapper/results/page").then((m) => ({ Component: m.default })) },
      { path: "settings", lazy: () => import("@/app/settings/page").then((m) => ({ Component: m.default })) },
      { path: "debug", lazy: () => import("@/app/debug/page").then((m) => ({ Component: m.default })) },
      { path: "*", lazy: () => import("@/app/not-found/page").then((m) => ({ Component: m.default })) },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
