"use client";

import React, { useState } from "react";
import { useNavigate } from "react-router-dom";

const getApiUrl = (): string => {
  if (typeof window === "undefined") return "/api";

  const runtimeApiUrl = (window as any).__ENV__?.API_URL as string | undefined;
  if (runtimeApiUrl) return runtimeApiUrl.endsWith("/api") ? runtimeApiUrl : `${runtimeApiUrl}/api`;

  const envApiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (envApiUrl) return envApiUrl.endsWith("/api") ? envApiUrl : `${envApiUrl}/api`;

  const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || "8000";
  return `http://localhost:${port}/api`;
};

/** Strip scheme, path, query; align with backend `_normalize_domain_like_input`. */
function normalizeSignupDomain(raw: string): string {
  let s = String(raw || "").trim().toLowerCase();
  if (!s) return "";
  if (s.startsWith("http://")) s = s.slice(7);
  else if (s.startsWith("https://")) s = s.slice(8);
  if (s.startsWith("www.")) s = s.slice(4);
  s = s.split("#")[0].split("?")[0].split("/")[0].trim();
  return s;
}

export default function SignupPage() {
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    name: "",
    domain_name: "",
    mobile_number: "",
    email: "",
    otp: "",
  });
  const [isSendingOtp, setIsSendingOtp] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const onChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const sendOtp = async () => {
    setError("");
    setMessage("");
    if (!formData.email) {
      setError("Please enter email id before requesting OTP.");
      return;
    }
    setIsSendingOtp(true);
    try {
      const response = await fetch(`${getApiUrl()}/signup/send-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: formData.email }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Failed to send OTP");
      setMessage("OTP sent to your email.");
    } catch (err: any) {
      setError(err.message || "Failed to send OTP");
    } finally {
      setIsSendingOtp(false);
    }
  };

  const submitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);
    try {
      const response = await fetch(`${getApiUrl()}/signup/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...formData,
          domain_name: normalizeSignupDomain(formData.domain_name),
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Form submission failed");

      const successMessage = result.message || "Form submitted. Admin will verify and get back to you.";
      window.alert(successMessage);
      navigate("/login");
    } catch (err: any) {
      setError(err.message || "Form submission failed");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-white px-4">
      <div className="w-full max-w-lg border border-gray-200 rounded-xl p-6 shadow-sm">
        <h1 className="text-2xl font-semibold mb-1">Sign up</h1>
        <p className="text-sm text-gray-600 mb-6">Fill the form and verify OTP to submit.</p>

        {message && <div className="mb-4 text-sm text-green-700 bg-green-50 border border-green-200 rounded p-2">{message}</div>}
        {error && <div className="mb-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2">{error}</div>}

        <form className="space-y-4" onSubmit={submitForm}>
          <input className="w-full border rounded-lg p-3" name="name" placeholder="Name" value={formData.name} onChange={onChange} required />
          <input
            className="w-full border rounded-lg p-3"
            name="domain_name"
            placeholder="Domain (e.g. example.com or https://example.com)"
            value={formData.domain_name}
            onChange={onChange}
            required
          />
          <input className="w-full border rounded-lg p-3" name="mobile_number" placeholder="Mobile number" value={formData.mobile_number} onChange={onChange} required />
          <input className="w-full border rounded-lg p-3" name="email" type="email" placeholder="Email id" value={formData.email} onChange={onChange} required />

          <div className="flex gap-2">
            <input className="w-full border rounded-lg p-3" name="otp" placeholder="Enter OTP" value={formData.otp} onChange={onChange} required />
            <button type="button" onClick={sendOtp} disabled={isSendingOtp} className="px-4 rounded-lg bg-emerald-600 text-white disabled:opacity-70">
              {isSendingOtp ? "Sending..." : "Send OTP"}
            </button>
          </div>

          <button type="submit" disabled={isSubmitting} className="w-full rounded-lg bg-emerald-600 text-white py-3 font-medium disabled:opacity-70">
            {isSubmitting ? "Submitting..." : "Submit"}
          </button>
        </form>
      </div>
    </div>
  );
}
