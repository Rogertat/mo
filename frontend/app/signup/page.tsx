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

const COUNTRY_CODES = [
  { code: "+1", label: "🇺🇸 United States" },
  { code: "+1", label: "🇨🇦 Canada" },
  { code: "+7", label: "🇷🇺 Russia" },
  { code: "+20", label: "🇪🇬 Egypt" },
  { code: "+27", label: "🇿🇦 South Africa" },
  { code: "+31", label: "🇳🇱 Netherlands" },
  { code: "+32", label: "🇧🇪 Belgium" },
  { code: "+33", label: "🇫🇷 France" },
  { code: "+34", label: "🇪🇸 Spain" },
  { code: "+39", label: "🇮🇹 Italy" },
  { code: "+41", label: "🇨🇭 Switzerland" },
  { code: "+44", label: "🇬🇧 United Kingdom" },
  { code: "+45", label: "🇩🇰 Denmark" },
  { code: "+46", label: "🇸🇪 Sweden" },
  { code: "+47", label: "🇳🇴 Norway" },
  { code: "+49", label: "🇩🇪 Germany" },
  { code: "+52", label: "🇲🇽 Mexico" },
  { code: "+54", label: "🇦🇷 Argentina" },
  { code: "+55", label: "🇧🇷 Brazil" },
  { code: "+60", label: "🇲🇾 Malaysia" },
  { code: "+61", label: "🇦🇺 Australia" },
  { code: "+62", label: "🇮🇩 Indonesia" },
  { code: "+63", label: "🇵🇭 Philippines" },
  { code: "+64", label: "🇳🇿 New Zealand" },
  { code: "+65", label: "🇸🇬 Singapore" },
  { code: "+66", label: "🇹🇭 Thailand" },
  { code: "+81", label: "🇯🇵 Japan" },
  { code: "+82", label: "🇰🇷 South Korea" },
  { code: "+86", label: "🇨🇳 China" },
  { code: "+90", label: "🇹🇷 Turkey" },
  { code: "+91", label: "🇮🇳 India" },
  { code: "+92", label: "🇵🇰 Pakistan" },
  { code: "+93", label: "🇦🇫 Afghanistan" },
  { code: "+94", label: "🇱🇰 Sri Lanka" },
  { code: "+95", label: "🇲🇲 Myanmar" },
  { code: "+98", label: "🇮🇷 Iran" },
  { code: "+212", label: "🇲🇦 Morocco" },
  { code: "+213", label: "🇩🇿 Algeria" },
  { code: "+216", label: "🇹🇳 Tunisia" },
  { code: "+218", label: "🇱🇾 Libya" },
  { code: "+234", label: "🇳🇬 Nigeria" },
  { code: "+254", label: "🇰🇪 Kenya" },
  { code: "+255", label: "🇹🇿 Tanzania" },
  { code: "+256", label: "🇺🇬 Uganda" },
  { code: "+263", label: "🇿🇼 Zimbabwe" },
  { code: "+351", label: "🇵🇹 Portugal" },
  { code: "+353", label: "🇮🇪 Ireland" },
  { code: "+358", label: "🇫🇮 Finland" },
  { code: "+371", label: "🇱🇻 Latvia" },
  { code: "+372", label: "🇪🇪 Estonia" },
  { code: "+380", label: "🇺🇦 Ukraine" },
  { code: "+385", label: "🇭🇷 Croatia" },
  { code: "+420", label: "🇨🇿 Czech Republic" },
  { code: "+421", label: "🇸🇰 Slovakia" },
  { code: "+880", label: "🇧🇩 Bangladesh" },
  { code: "+961", label: "🇱🇧 Lebanon" },
  { code: "+962", label: "🇯🇴 Jordan" },
  { code: "+963", label: "🇸🇾 Syria" },
  { code: "+964", label: "🇮🇶 Iraq" },
  { code: "+965", label: "🇰🇼 Kuwait" },
  { code: "+966", label: "🇸🇦 Saudi Arabia" },
  { code: "+968", label: "🇴🇲 Oman" },
  { code: "+970", label: "🇵🇸 Palestine" },
  { code: "+971", label: "🇦🇪 United Arab Emirates" },
  { code: "+972", label: "🇮🇱 Israel" },
  { code: "+973", label: "🇧🇭 Bahrain" },
  { code: "+974", label: "🇶🇦 Qatar" },
  { code: "+975", label: "🇧🇹 Bhutan" },
  { code: "+976", label: "🇲🇳 Mongolia" },
  { code: "+977", label: "🇳🇵 Nepal" },
  { code: "+994", label: "🇦🇿 Azerbaijan" },
  { code: "+995", label: "🇬🇪 Georgia" },
  { code: "+998", label: "🇺🇿 Uzbekistan" },
];

export default function SignupPage() {
  const navigate = useNavigate();
  const [countryCode, setCountryCode] = useState("+91");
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
  const [successPopupOpen, setSuccessPopupOpen] = useState(false);
  const [successPopupMessage, setSuccessPopupMessage] = useState("");

  const onChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const onMobileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const digitsOnly = e.target.value.replace(/\D/g, "").slice(0, 15);
    setFormData((prev) => ({ ...prev, mobile_number: digitsOnly }));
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
        body: JSON.stringify({ email: formData.email, name: formData.name }),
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
          mobile_number: `${countryCode}${formData.mobile_number}`,
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Form submission failed");

      const successMessage =
        "The admin team will verify your request and share your login credentials to your registered email address once approved. Please wait.";
      setSuccessPopupMessage(successMessage);
      setSuccessPopupOpen(true);
    } catch (err: any) {
      setError(err.message || "Form submission failed");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-white px-4">
      <div className="w-full max-w-lg border border-gray-200 rounded-xl p-6 shadow-sm">
        <div className="mb-4 flex justify-center">
          <img src="/truemeasure-logo-v1.svg" alt="TrueMeasure logo" className="h-12 w-auto" />
        </div>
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
          <div className="flex gap-2">
            <select
              className="border rounded-lg p-3 bg-white"
              value={countryCode}
              onChange={(e) => setCountryCode(e.target.value)}
              aria-label="Country code"
            >
              {COUNTRY_CODES.map((country) => (
                <option key={`${country.code}-${country.label}`} value={country.code}>
                  {country.label} ({country.code})
                </option>
              ))}
            </select>
            <input
              className="w-full border rounded-lg p-3"
              name="mobile_number"
              placeholder="Mobile number"
              value={formData.mobile_number}
              onChange={onMobileChange}
              inputMode="numeric"
              pattern="[0-9]{6,15}"
              title="Enter 6 to 15 digits"
              required
            />
          </div>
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

      {successPopupOpen && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
            <h3 className="text-lg font-semibold mb-2">Form Submitted</h3>
            <p className="text-sm text-gray-700">{successPopupMessage}</p>
            <div className="mt-4 flex justify-end">
              <button
                type="button"
                className="px-4 py-2 rounded bg-emerald-600 text-white"
                onClick={() => {
                  setSuccessPopupOpen(false);
                  navigate("/login");
                }}
              >
                OK
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
