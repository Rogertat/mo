"use client"

import { useEffect, useState } from "react"
import { useLocation } from "react-router-dom"
import { Bell, Check, RefreshCcw } from "lucide-react"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { TipsProvider } from "@/context/tips-context"
import { usePreventBackNavigation } from "@/hooks/usePreventBackNavigation"
import { ApiClient } from "@/lib/api-config"
import { toast } from "@/components/ui/use-toast"

interface LayoutWrapperProps {
  readonly children: React.ReactNode
}

export function LayoutWrapper({ children }: LayoutWrapperProps) {
  const pathname = useLocation().pathname
  const isLoginPage = pathname === "/login" || pathname === "/signup"
  const [user, setUser] = useState<any>(null)
  const [notifOpen, setNotifOpen] = useState(false)
  const [pendingRequests, setPendingRequests] = useState<any[]>([])
  const [readRequestIds, setReadRequestIds] = useState<number[]>([])
  const [selectedRequest, setSelectedRequest] = useState<any>(null)
  const [confirmRejectRequest, setConfirmRejectRequest] = useState<any>(null)
  const [notifError, setNotifError] = useState("")
  const [signupModalAction, setSignupModalAction] = useState<null | "approve" | "reject">(null)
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
      const userData = sessionStorage.getItem("user") || localStorage.getItem("user")
      if (userData) {
        setUser(JSON.parse(userData))
      }
      setShowChangePassword(sessionStorage.getItem("mustChangePassword") === "true")
    } catch {
      setUser(null)
    }
  }, [pathname])

  const isAdmin = String(user?.role || "").toLowerCase() === "admin"

  const fetchSignupRequests = async () => {
    if (!isAdmin || isLoginPage) return
    setNotifError("")
    try {
      const res = await ApiClient.get<{ requests: any[] }>("/signup/requests")
      const requests = Array.isArray(res?.requests) ? res.requests : []
      const pending = requests.filter((r: any) => r.status === "pending")
      setPendingRequests(pending)
      setReadRequestIds((prev) => prev.filter((id) => pending.some((r: any) => r.id === id)))
      setNotifError("")
    } catch (e: any) {
      setNotifError(e?.message || "Failed to load requests")
    }
  }

  useEffect(() => {
    fetchSignupRequests()
  }, [isAdmin, isLoginPage])

  const approveRequest = async (requestId: number) => {
    setNotifError("")
    setSignupModalAction("approve")
    try {
      await ApiClient.post(`/signup/requests/${requestId}/approve`)
      setSelectedRequest(null)
      await fetchSignupRequests()
      toast({
        title: "Request approved",
        description: "Signup approved and credentials email sent.",
      })
    } catch (e: any) {
      setNotifError(e?.message || "Failed to approve request")
    } finally {
      setSignupModalAction(null)
    }
  }

  const rejectRequest = async (requestId: number) => {
    setNotifError("")
    setSignupModalAction("reject")
    try {
      await ApiClient.post(`/signup/requests/${requestId}/reject`)
      setSelectedRequest(null)
      setConfirmRejectRequest(null)
      await fetchSignupRequests()
      toast({
        title: "Request rejected",
        description: "Applicant has been notified by email.",
      })
    } catch (e: any) {
      setNotifError(e?.message || "Failed to reject request")
    } finally {
      setSignupModalAction(null)
    }
  }

  const unreadCount = pendingRequests.filter((r: any) => !readRequestIds.includes(r.id)).length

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
          {isAdmin && !isLoginPage && (
            <div className="absolute top-4 right-4 z-40 flex flex-col items-end md:right-8">
            <button
              type="button"
              className="relative bg-white border border-gray-200 rounded-full p-3 shadow-md"
              onClick={() => setNotifOpen((prev) => !prev)}
            >
              <Bell className="h-5 w-5 text-gray-700" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-5 h-5 px-1 rounded-full bg-red-500 text-white text-xs flex items-center justify-center">
                  {unreadCount}
                </span>
              )}
            </button>
            {notifOpen && (
              <div className="mt-2 w-[390px] bg-white border border-gray-200 rounded-2xl shadow-xl overflow-hidden">
                <div className="px-5 pt-4 pb-3 border-b border-gray-100 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-lg">Notifications</span>
                    <button
                      type="button"
                      onClick={fetchSignupRequests}
                      className="text-gray-600 hover:text-gray-900"
                      title="Refresh"
                    >
                      <RefreshCcw className="h-4 w-4" />
                    </button>
                  </div>
                  <button
                    type="button"
                    className="text-sm text-gray-800 hover:text-gray-900"
                    onClick={() => setReadRequestIds(pendingRequests.map((r: any) => r.id))}
                  >
                    Mark all as read
                  </button>
                </div>
                {notifError && <div className="text-xs text-red-600 mb-2">{notifError}</div>}
                {pendingRequests.length === 0 ? (
                  <div className="p-4 text-sm text-gray-500">No pending requests</div>
                ) : (
                  <div className="p-3 space-y-3 max-h-[430px] overflow-auto">
                    {pendingRequests.map((req) => (
                      <button
                        key={req.id}
                        type="button"
                        onClick={() => {
                          setNotifError("")
                          setSelectedRequest(req)
                          if (!readRequestIds.includes(req.id)) {
                            setReadRequestIds((prev) => [...prev, req.id])
                          }
                        }}
                        className="w-full text-left p-3 rounded-xl border border-gray-200 hover:bg-gray-50"
                      >
                        <div className="flex items-center justify-between mb-2">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex items-center rounded-full bg-orange-500 text-white text-xs font-semibold px-2.5 py-0.5">
                              Warning
                            </span>
                            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
                          </div>
                          {readRequestIds.includes(req.id) ? (
                            <Check className="h-4 w-4 text-gray-700" />
                          ) : (
                            <span className="h-4 w-4" />
                          )}
                        </div>
                        <div className="text-base font-semibold leading-6">
                          Signup Request - {req.name}
                        </div>
                        <div className="text-sm leading-6 text-gray-700">
                          New onboarding request for {req.email} ({req.domain_name})
                        </div>
                        <div className="text-sm text-gray-600 mt-1">
                          {new Date(req.submitted_at).toLocaleString()}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            </div>
          )}

          {children}
        </main>

        {selectedRequest && (
          <div className="fixed inset-0 z-50 bg-black/30 flex items-center justify-center p-4">
            <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
              <h3 className="text-lg font-semibold mb-3">Signup Request Details</h3>
              <div className="space-y-1 text-sm">
                <div><span className="font-medium">Name:</span> {selectedRequest.name}</div>
                <div><span className="font-medium">Domain:</span> {selectedRequest.domain_name}</div>
                <div><span className="font-medium">Mobile:</span> {selectedRequest.mobile_number}</div>
                <div><span className="font-medium">Email:</span> {selectedRequest.email}</div>
              </div>
              {notifError && (
                <div className="mt-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded p-2">{notifError}</div>
              )}
              <div className="mt-4 flex flex-wrap justify-end gap-2">
                <button
                  type="button"
                  className="px-3 py-2 border rounded disabled:opacity-50"
                  disabled={!!signupModalAction}
                  onClick={() => {
                    setNotifError("")
                    setSelectedRequest(null)
                  }}
                >
                  Close
                </button>
                <button
                  type="button"
                  className="px-3 py-2 border border-red-300 text-red-700 rounded hover:bg-red-50 disabled:opacity-50"
                  disabled={!!signupModalAction}
                  onClick={() => setConfirmRejectRequest(selectedRequest)}
                >
                  {signupModalAction === "reject" ? "Rejecting…" : "Reject"}
                </button>
                <button
                  type="button"
                  className="px-3 py-2 bg-emerald-600 text-white rounded disabled:opacity-50"
                  disabled={!!signupModalAction}
                  onClick={() => approveRequest(selectedRequest.id)}
                >
                  {signupModalAction === "approve" ? "Approving…" : "Approve"}
                </button>
              </div>
            </div>
          </div>
        )}

        {confirmRejectRequest && (
          <div className="fixed inset-0 z-[60] bg-black/40 flex items-center justify-center p-4">
            <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
              <h3 className="text-lg font-semibold mb-2">Reject Signup Request</h3>
              <p className="text-sm text-gray-700">
                Reject request for <span className="font-medium">{confirmRejectRequest.email}</span>?
                They will receive an email saying their signup was not approved.
              </p>
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  className="px-3 py-2 border rounded"
                  disabled={signupModalAction === "reject"}
                  onClick={() => setConfirmRejectRequest(null)}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="px-3 py-2 bg-red-600 text-white rounded disabled:opacity-50"
                  disabled={signupModalAction === "reject"}
                  onClick={() => rejectRequest(confirmRejectRequest.id)}
                >
                  {signupModalAction === "reject" ? "Rejecting…" : "Confirm Reject"}
                </button>
              </div>
            </div>
          </div>
        )}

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