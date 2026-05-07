"use client"

import { useEffect, useState } from "react"
import { useLocation } from "react-router-dom"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { TipsProvider } from "@/context/tips-context"
import { usePreventBackNavigation } from "@/hooks/usePreventBackNavigation"
import { ApiClient } from "@/lib/api-config"

interface LayoutWrapperProps {
  readonly children: React.ReactNode
}

export function LayoutWrapper({ children }: LayoutWrapperProps) {
  const pathname = useLocation().pathname
  const isLoginPage = pathname === "/login" || pathname === "/signup"
  const [showChangePassword, setShowChangePassword] = useState(false)
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [passwordError, setPasswordError] = useState("")
  const [passwordSaving, setPasswordSaving] = useState(false)
  const [passwordSuccessOpen, setPasswordSuccessOpen] = useState(false)

  // Prevent back navigation to login page for authenticated users
  // Hook is called unconditionally (React rules), but only active on non-login pages
  usePreventBackNavigation('/')

  useEffect(() => {
    try {
      setShowChangePassword(sessionStorage.getItem("mustChangePassword") === "true")
    } catch {
      setShowChangePassword(false)
    }
  }, [pathname])

  const handleChangePassword = async () => {
    setPasswordError("")
    if (newPassword.length < 8) {
      setPasswordError("Password must be at least 8 characters.")
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("Passwords do not match.")
      return
    }
    setPasswordSaving(true)
    try {
      await ApiClient.post("/users/change-password", { new_password: newPassword })
      sessionStorage.removeItem("mustChangePassword")
      setShowChangePassword(false)
      setNewPassword("")
      setConfirmPassword("")
      setPasswordSuccessOpen(true)
    } catch (e: any) {
      setPasswordError(e?.message || "Failed to change password")
    } finally {
      setPasswordSaving(false)
    }
  }

  // Login page: Return children immediately without heavy components
  // This significantly improves login page performance by skipping sidebar, tips, etc.
  if (isLoginPage) {
    return <>{children}</>
  }

  // Other pages: Full layout with sidebar and all features
  return (
    <TipsProvider>
      <SidebarProvider defaultOpen={false}>
        <AppSidebar />
        <main className="relative flex-1 overflow-x-hidden max-w-full h-screen overflow-y-auto">
          {children}
        </main>

        {showChangePassword && (
          <div className="fixed inset-0 z-50 bg-black/30 flex items-center justify-center p-4">
            <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
              <h3 className="text-lg font-semibold mb-1">Change Password</h3>
              <p className="text-sm text-gray-600 mb-4">Please change your password before continuing.</p>
              {passwordError && <div className="text-sm text-red-600 mb-2">{passwordError}</div>}
              <input
                type="password"
                placeholder="New password"
                autoComplete="new-password"
                className="w-full border rounded p-2 mb-2"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
              <input
                type="password"
                placeholder="Confirm password"
                autoComplete="new-password"
                className="w-full border rounded p-2 mb-3"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
              <button
                className="w-full bg-emerald-600 text-white rounded p-2 disabled:opacity-70"
                onClick={handleChangePassword}
                disabled={passwordSaving}
              >
                {passwordSaving ? "Saving..." : "Update Password"}
              </button>
            </div>
          </div>
        )}

        {passwordSuccessOpen && (
          <div className="fixed inset-0 z-[60] bg-black/40 flex items-center justify-center p-4">
            <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
              <h3 className="text-lg font-semibold mb-2">Password Updated</h3>
              <p className="text-sm text-gray-700">Password changed successfully.</p>
              <div className="mt-4 flex justify-end">
                <button
                  type="button"
                  className="px-4 py-2 rounded bg-emerald-600 text-white"
                  onClick={() => setPasswordSuccessOpen(false)}
                >
                  OK
                </button>
              </div>
            </div>
          </div>
        )}
      </SidebarProvider>
    </TipsProvider>
  )
}