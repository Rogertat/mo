import React from "react"
import {
  createBrowserRouter,
  RouterProvider,
  Outlet,
  Navigate,
  useParams,
  useLocation,
} from "react-router-dom"
import ConditionalProviders from "@/components/conditional-layout"
import { RootErrorBoundary } from "@/src/RootErrorBoundary"
import { retryDynamicImport } from "@/utils/retry-dynamic-import"

function lazyPage(importFn: () => Promise<{ default: React.ComponentType }>) {
  return () =>
    retryDynamicImport(() => importFn().then((m) => ({ Component: m.default })))
}

function RedirectPreserveSearch({ to }: Readonly<{ to: string }>) {
  const { search, hash } = useLocation()
  return <Navigate to={`${to}${search}${hash}`} replace />
}

function LegacyDefineGoalGoalsRedirect() {
  const { id } = useParams()
  return <Navigate to={`/audit?projectId=${id}`} replace />
}

function LegacyDeployConfigureRedirect() {
  const { id } = useParams()
  return <Navigate to={`/deploy/configure/${id}`} replace />
}

function LegacyDeployProcessRedirect() {
  const { id } = useParams()
  const { search, hash } = useLocation()
  return <Navigate to={`/deploy/process/${id}${search}${hash}`} replace />
}

function LegacyValidateProcessRedirect() {
  const { id } = useParams()
  const { search, hash } = useLocation()
  return <Navigate to={`/validate/process/${id}${search}${hash}`} replace />
}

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
      { index: true, lazy: lazyPage(() => import("@/app/page")) },
      { path: "login", lazy: lazyPage(() => import("@/app/login/page")) },
      { path: "signup", lazy: lazyPage(() => import("@/app/signup/page")) },
      { path: "onboarding", lazy: lazyPage(() => import("@/app/onboarding/page")) },
      { path: "dashboard", lazy: lazyPage(() => import("@/app/dashboard/page")) },
      { path: "audit", lazy: lazyPage(() => import("@/app/audit/page")) },
      { path: "audit/environments", lazy: lazyPage(() => import("@/app/audit/environments/page")) },
      { path: "audit/controller", element: <Navigate to="/schedule" replace /> },
      { path: "schedule", lazy: lazyPage(() => import("@/app/schedule/page")) },
      {
        path: "audit-trends",
        lazy: lazyPage(() => import("@/app/audit-trends/page")),
      },
      {
        path: "audit-trends/:projectId",
        lazy: lazyPage(() => import("@/app/audit-trends/page")),
      },

      { path: "define-goal", element: <Navigate to="/audit" replace /> },
      { path: "define-goal/goals/:id", element: <LegacyDefineGoalGoalsRedirect /> },

      { path: "deploy", element: <Navigate to="/audit" replace /> },
      {
        path: "deploy/gtm-oauth-callback",
        lazy: lazyPage(() => import("@/app/auto-tag/gtm-oauth-callback/page")),
      },
      {
        path: "deploy/configure/:id",
        lazy: lazyPage(() => import("@/app/auto-tag/configure/[id]/page")),
      },
      {
        path: "deploy/process/:id",
        lazy: lazyPage(() => import("@/app/auto-tag/process/[id]/page")),
      },

      { path: "validate", lazy: lazyPage(() => import("@/app/xrapper/page")) },
      {
        path: "validate/process/:id",
        lazy: lazyPage(() => import("@/app/xrapper/process/[id]/page")),
      },
      { path: "validate/results", lazy: lazyPage(() => import("@/app/xrapper/results/page")) },

      { path: "xdr", element: <Navigate to="/audit" replace /> },
      { path: "xdr/goals/:id", element: <LegacyDefineGoalGoalsRedirect /> },
      { path: "auto-tag", element: <Navigate to="/audit" replace /> },
      {
        path: "auto-tag/gtm-oauth-callback",
        element: <RedirectPreserveSearch to="/deploy/gtm-oauth-callback" />,
      },
      { path: "auto-tag/configure/:id", element: <LegacyDeployConfigureRedirect /> },
      { path: "auto-tag/process/:id", element: <LegacyDeployProcessRedirect /> },
      { path: "xrapper", element: <Navigate to="/validate" replace /> },
      { path: "xrapper/process/:id", element: <LegacyValidateProcessRedirect /> },
      { path: "xrapper/results", element: <Navigate to="/validate/results" replace /> },

      { path: "approvals", lazy: lazyPage(() => import("@/app/approvals/page")) },
      { path: "configuration", lazy: lazyPage(() => import("@/app/configuration/page")) },
      {
        path: "configuration/integrations",
        lazy: lazyPage(() => import("@/app/configuration/integrations/page")),
      },
      { path: "settings", lazy: lazyPage(() => import("@/app/settings/page")) },
      {
        path: "settings/interactions",
        lazy: lazyPage(() => import("@/app/settings/interactions/page")),
      },
      {
        path: "settings/white-labeling",
        lazy: lazyPage(() => import("@/app/settings/white-labeling/page")),
      },
      { path: "debug", lazy: lazyPage(() => import("@/app/debug/page")) },
      { path: "*", lazy: lazyPage(() => import("@/app/not-found/page")) },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
