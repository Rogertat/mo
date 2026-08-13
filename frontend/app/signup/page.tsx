"use client"

import { Suspense } from "react"
import SignupPage from "@/components/auth/signup-page"

function SignupLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-white">
      <div className="text-center">
        <div className="mx-auto mb-4 h-12 w-12 animate-spin rounded-full border-b-2 border-green-600" />
        <p className="text-gray-600">Loading sign up…</p>
      </div>
    </div>
  )
}

export default function SignupRoutePage() {
  return (
    <Suspense fallback={<SignupLoading />}>
      <SignupPage />
    </Suspense>
  )
}
