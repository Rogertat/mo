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

function RedirectPreserveSearch({ to }: { to: string }) {
  const { search, hash } = useLocation()
  return <Navigate to={`${to}${search}${hash}`} replace />
}

function LegacyDefineGoalGoalsRedirect() {
  const { id } = useParams()
  return <Navigate to={`/define-goal/goals/${id}`} replace />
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
      { index: true, lazy: () => import("@/app/page").then((m) => ({ Component: m.default })) },
      { path: "login", lazy: () => import("@/app/login/page").then((m) => ({ Component: m.default })) },
      { path: "signup", lazy: () => import("@/app/signup/page").then((m) => ({ Component: m.default })) },
      { path: "audit", lazy: () => import("@/app/audit/page").then((m) => ({ Component: m.default })) },
      { path: "audit/environments", lazy: () => import("@/app/audit/environments/page").then((m) => ({ Component: m.default })) },
      { path: "audit/controller", lazy: () => import("@/app/audit/controller/page").then((m) => ({ Component: m.default })) },
      {
        path: "audit-trends",
        lazy: () => import("@/app/audit-trends/page").then((m) => ({ Component: m.default })),
      },
      {
        path: "audit-trends/:projectId",
        lazy: () => import("@/app/audit-trends/page").then((m) => ({ Component: m.default })),
      },

      { path: "define-goal", lazy: () => import("@/app/xdr/page").then((m) => ({ Component: m.default })) },
      { path: "define-goal/goals/:id", lazy: () => import("@/app/xdr/goals/[id]/page").then((m) => ({ Component: m.default })) },

      { path: "deploy", lazy: () => import("@/app/auto-tag/page").then((m) => ({ Component: m.default })) },
      {
        path: "deploy/gtm-oauth-callback",
        lazy: () => import("@/app/auto-tag/gtm-oauth-callback/page").then((m) => ({ Component: m.default })),
      },
      {
        path: "deploy/configure/:id",
        lazy: () => import("@/app/auto-tag/configure/[id]/page").then((m) => ({ Component: m.default })),
      },
      {
        path: "deploy/process/:id",
        lazy: () => import("@/app/auto-tag/process/[id]/page").then((m) => ({ Component: m.default })),
      },

      { path: "validate", lazy: () => import("@/app/xrapper/page").then((m) => ({ Component: m.default })) },
      {
        path: "validate/process/:id",
        lazy: () => import("@/app/xrapper/process/[id]/page").then((m) => ({ Component: m.default })),
      },
      { path: "validate/results", lazy: () => import("@/app/xrapper/results/page").then((m) => ({ Component: m.default })) },

      { path: "xdr", element: <Navigate to="/define-goal" replace /> },
      { path: "xdr/goals/:id", element: <LegacyDefineGoalGoalsRedirect /> },
      { path: "auto-tag", element: <Navigate to="/deploy" replace /> },
      {
        path: "auto-tag/gtm-oauth-callback",
        element: <RedirectPreserveSearch to="/deploy/gtm-oauth-callback" />,
      },
      { path: "auto-tag/configure/:id", element: <LegacyDeployConfigureRedirect /> },
      { path: "auto-tag/process/:id", element: <LegacyDeployProcessRedirect /> },
      { path: "xrapper", element: <Navigate to="/validate" replace /> },
      { path: "xrapper/process/:id", element: <LegacyValidateProcessRedirect /> },
      { path: "xrapper/results", element: <Navigate to="/validate/results" replace /> },

      { path: "settings", lazy: () => import("@/app/settings/page").then((m) => ({ Component: m.default })) },
      { path: "debug", lazy: () => import("@/app/debug/page").then((m) => ({ Component: m.default })) },
      { path: "*", lazy: () => import("@/app/not-found/page").then((m) => ({ Component: m.default })) },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
