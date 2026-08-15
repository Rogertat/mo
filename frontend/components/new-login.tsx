"use client"

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Building2, Eye, EyeOff } from 'lucide-react';

import asset1Logo from '../Asset 1 1.png';
import asset2Logo from '../Asset 2 1.png';
import frame8028Logo from '../Frame 8028.png';
import gdprLogo from '../gdpr-compliant 1.png';
import group27Logo from '../Group 27.png';
import image121Logo from '../image 121.png';
import image124Logo from '../image 124.png';
import owaspLogo from '../OWASP_black_logo 1.png';
import leftPanelBg from '../image 1.png';
import trueMeasureLoginPanelLogo from '@/src/assets/xerago-truemeasure-lockup.svg';
import { joinApiPath, resolveApiBaseUrl } from "@/lib/api-config";
import { getAuthToken, persistAuthSession } from "@/lib/auth";
import { useWhiteLabel } from "@/components/white-label/provider";

// Validation functions
const validateEmailInline = (email: string): { isValid: boolean; message?: string } => {
  if (!email) return { isValid: false, message: 'Email is required' };
  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  if (!emailRegex.test(email)) return { isValid: false, message: 'Please enter a valid email address' };
  return { isValid: true };
};

const validatePasswordInline = (password: string): { isValid: boolean; message?: string } => {
  if (!password) return { isValid: false, message: 'Password is required' };
  if (password.length < 8) return { isValid: false, message: 'Password must be at least 8 characters long' };
  return { isValid: true };
};

function observeSsoSectionIntersecting(
  entries: IntersectionObserverEntry[],
  onIntersect: () => void
): void {
  entries.forEach((entry) => {
    if (entry.isIntersecting) onIntersect();
  });
}

// Form validation hook
const useLoginForm = () => {
  const [values, setValues] = useState({ email: '', password: '' });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);

  const validateField = (field: 'email' | 'password', value: string) => {
    const validator = field === 'email' ? validateEmailInline : validatePasswordInline;
    const result = validator(value);
    if (!result.isValid && result.message) {
      setErrors(prev => ({ ...prev, [field]: result.message! }));
      return false;
    }
    setErrors(prev => {
      const newErrors = { ...prev };
      delete newErrors[field];
      return newErrors;
    });
    return true;
  };

  const setFieldValue = (field: 'email' | 'password', value: string) => {
    setValues(prev => ({ ...prev, [field]: value }));
    if (touched[field] || !!errors[field]) {
      validateField(field, value);
    }
  };

  const setFieldTouched = (field: 'email' | 'password') => {
    setTouched(prev => ({ ...prev, [field]: true }));
    validateField(field, values[field]);
  };

  const validateForm = () => {
    setTouched({ email: true, password: true });
    const emailOk = validateField('email', values.email);
    const passwordOk = validateField('password', values.password);
    return emailOk && passwordOk;
  };

  const isValid = Object.keys(errors).length === 0 && values.email && values.password;

  return { values, errors, touched, isSubmitting, isValid, setFieldValue, setFieldTouched, setIsSubmitting, validateForm };
};

// Error message components
const FieldErrorMessage = ({ error, touched, id }: Readonly<{ error?: string; touched?: boolean; id?: string }>) => {
  if (!error || !touched) return null;
  return <div id={id} className="mt-1 text-sm text-destructive" role="alert">{error}</div>;
};

const FormErrorMessage = ({ error }: Readonly<{ error?: string }>) => {
  if (!error) return null;
  return (
    <div className="mb-4 flex items-center gap-2 px-3 py-2 rounded-md border text-sm text-destructive bg-destructive/10 border-destructive/20" role="alert">
      <span>{error}</span>
    </div>
  );
};

// Get API URL (normalized, always ends with /api)
const getApiUrl = (): string => {
  if (typeof window === "undefined") return "/api";
  return resolveApiBaseUrl();
};

// SSO URL detection
const getSSOUrlInline = (): string => {
  const ssoUrl = import.meta.env.VITE_SSO_URL;
  if (ssoUrl) return ssoUrl.endsWith('/') ? ssoUrl : `${ssoUrl}/`;
  
  const hostname = typeof window !== 'undefined' ? window.location.hostname.toLowerCase() : '';
  if (hostname.includes('test')) return 'https://truemeasuretestsso.example.com/';
  if (hostname.includes('demo') || hostname.includes('prod') || hostname.includes('live')) {
    return 'https://truemeasuredemosso.example.com/';
  }
  return 'https://truemeasuredevsso.example.com/';
};

// Style constants
const INPUT_STYLE = {
  borderColor: '#E5E7EB',
  backgroundColor: '#ffffff',
  color: '#000000',
  fontFamily: "'Space Grotesk', sans-serif"
} as const;

const LABEL_STYLE: React.CSSProperties = {
  fontFamily: 'Inter, sans-serif',
  fontSize: '15px',
  fontWeight: 500,
  color: '#0D0D0D',
  margin: '0px 0px 6px'
};

const INPUT_BASE_STYLE: React.CSSProperties = {
  fontFamily: 'Inter, sans-serif',
  backgroundColor: '#FFFFFF',
  fontSize: '15px',
  color: '#0D0D0D',
  height: '46.93px',
  padding: '12px 16px',
  WebkitBoxShadow: '0 0 0 1000px white inset',
  boxShadow: '0 0 0 1000px white inset'
};

// Some setups import images as `{ src, width, height, ... }` instead of a string URL.
// Normalize to a URL string so <img src="..."> always works.
const imgUrl = (img: any): string => (typeof img === 'string' ? img : (img?.src ?? ''));

const LEFT_PANEL_FOOTER_LOGOS = [
  { src: imgUrl(asset1Logo), alt: 'Compliance badge 1' },
  { src: imgUrl(asset2Logo), alt: 'Compliance badge 2' },
  { src: imgUrl(frame8028Logo), alt: 'Compliance badge 3' },
  { src: imgUrl(gdprLogo), alt: 'GDPR compliant' },
  { src: imgUrl(group27Logo), alt: 'Compliance badge 4' },
  { src: imgUrl(image121Logo), alt: 'Compliance badge 5' },
  { src: imgUrl(image124Logo), alt: 'Compliance badge 6' },
  { src: imgUrl(owaspLogo), alt: 'OWASP badge' },
] as const;

const SHOW_COMPLIANCE_FOOTER = import.meta.env.VITE_SHOW_COMPLIANCE_FOOTER === 'true';

async function completeSsoLogin(options: {
  token: string
  navigate: (path: string, opts?: { replace?: boolean }) => void
  setSubmitError: (msg: string) => void
  setIsProcessingSSO: (v: boolean) => void
}): Promise<void> {
  const { token, navigate, setSubmitError, setIsProcessingSSO } = options
  try {
    setIsProcessingSSO(true)
    sessionStorage.setItem("session_token", token)

    const response = await fetch(joinApiPath(getApiUrl(), "/sso/verify"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })

    if (!response.ok) {
      failSsoLogin(navigate, setSubmitError, setIsProcessingSSO, "SSO authentication failed. Please try again.")
      return
    }

    const userData = await response.json()
    const accessToken = userData?.access_token
    if (!accessToken || typeof accessToken !== "string") {
      failSsoLogin(
        navigate,
        setSubmitError,
        setIsProcessingSSO,
        "SSO login did not return an access token. The server must issue a JWT for API calls."
      )
      return
    }
    persistAuthSession({
      access_token: accessToken,
      user: {
        id: userData.id,
        name: userData.name,
        email: userData.email,
        role: userData.role,
        allowed_domain: userData.allowed_domain,
      },
    })

    setTimeout(() => {
      navigate("/", { replace: true })
    }, 100)
  } catch {
    failSsoLogin(navigate, setSubmitError, setIsProcessingSSO, "SSO authentication error. Please try again.")
  }
}

function failSsoLogin(
  navigate: (path: string, opts?: { replace?: boolean }) => void,
  setSubmitError: (msg: string) => void,
  setIsProcessingSSO: (v: boolean) => void,
  message: string
): void {
  sessionStorage.removeItem("session_token")
  setSubmitError(message)
  setIsProcessingSSO(false)
  navigate("/login", { replace: true })
}

type SsoProvider = {
  id: string
  name: string
  display_name: string
  protocol: string
  is_active: boolean
  is_default: boolean
  is_connected: boolean
  login_url: string | null
}

function ssoProviderDisabled(provider: SsoProvider, loadingSSOCheck: boolean): boolean {
  if (loadingSSOCheck) return true
  if (!provider.is_active || !provider.is_connected) return true
  if (provider.protocol !== "SAML" && !provider.login_url) return true
  return false
}

function ssoProviderTitle(provider: SsoProvider): string {
  if (!provider.is_active) return "SSO provider is disabled"
  if (!provider.is_connected) return "SSO provider is not connected"
  return ""
}

function SsoProviderButtons(props: Readonly<{
  loadingSSOCheck: boolean
  ssoProviders: SsoProvider[]
  onProviderClick: (provider: SsoProvider) => void
  onOtpClick: () => void
}>) {
  const { loadingSSOCheck, ssoProviders, onProviderClick, onOtpClick } = props
  const buttonStyle: React.CSSProperties = {
    fontFamily: "Inter, sans-serif",
    backgroundColor: "#FFFFFF",
    color: "#0D0D0D",
    fontSize: "14.4px",
    fontWeight: 500,
    width: "400px",
    height: "46.93px",
    padding: "12px 24px",
  }
  const buttonClass =
    "inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0 disabled:pointer-events-none disabled:opacity-70"

  return (
    <div className="mt-3 space-y-2">
      {loadingSSOCheck ? (
        <button type="button" disabled className={buttonClass} style={buttonStyle}>
          <div className="flex items-center space-x-2" role="status">
            <div className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
            <span>Checking SSO...</span>
          </div>
        </button>
      ) : null}
      {!loadingSSOCheck &&
        ssoProviders.length > 0 &&
        ssoProviders.map((p) => (
          <button
            key={p.id || p.name}
            type="button"
            onClick={() => onProviderClick(p)}
            disabled={ssoProviderDisabled(p, false)}
            className={buttonClass}
            style={buttonStyle}
            title={ssoProviderTitle(p)}
          >
            <Building2 className="mr-2 h-5 w-5 text-[#16A34A]" />
            Sign in with SSO
          </button>
        ))}
      {!loadingSSOCheck && ssoProviders.length === 0 ? (
        <button
          type="button"
          onClick={() => {
            window.location.href = getSSOUrlInline()
          }}
          className={buttonClass}
          style={buttonStyle}
          title="Sign in with your organization's SSO"
        >
          <Building2 className="mr-2 h-5 w-5 text-[#16A34A]" />
          Sign in with SSO
        </button>
      ) : null}
      <button
        type="button"
        onClick={onOtpClick}
        className="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0"
        style={buttonStyle}
        title="Login for non-admin users with OTP"
      >
        Demo User Login OTP
      </button>
    </div>
  )
}

async function fetchSsoProvidersList(): Promise<SsoProvider[]> {
  const providersUrl = joinApiPath(getApiUrl(), "/public/sso/providers")
  const providersResp = await fetch(providersUrl, {
    priority: "low" as any,
  })
  if (!providersResp.ok) return []
  const providersData = await providersResp.json()
  if (providersData && providersData.success && Array.isArray(providersData.providers)) {
    return providersData.providers
  }
  return []
}

function scheduleIdle(fn: () => void, timeoutMs: number): () => void {
  if ("requestIdleCallback" in window) {
    const idleId = requestIdleCallback(fn, { timeout: timeoutMs })
    return () => cancelIdleCallback(idleId)
  }
  const timeoutId = setTimeout(fn, timeoutMs)
  return () => clearTimeout(timeoutId)
}

function OtpLoginModal(props: Readonly<{
  open: boolean
  otpStep: "email" | "verify"
  otpEmail: string
  otpCode: string
  otpError: string
  otpLoading: boolean
  onClose: () => void
  onEmailChange: (value: string) => void
  onCodeChange: (value: string) => void
  onSendOtp: () => void
  onVerifyOtp: () => void
}>) {
  const {
    open,
    otpStep,
    otpEmail,
    otpCode,
    otpError,
    otpLoading,
    onClose,
    onEmailChange,
    onCodeChange,
    onSendOtp,
    onVerifyOtp,
  } = props
  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
        <h3 className="text-lg font-semibold mb-2">Demo User Login OTP</h3>

        {otpStep === "email" ? (
          <>
            <p className="text-sm text-gray-600 mb-3">Enter your registered email address.</p>
            <input
              type="email"
              name="demo_otp_email"
              autoComplete="off"
              className="w-full border rounded-lg p-3"
              placeholder="you@company.com"
              value={otpEmail}
              onChange={(e) => onEmailChange(e.target.value)}
              disabled={otpLoading}
            />
          </>
        ) : null}

        {otpStep === "verify" ? (
          <>
            <p className="text-sm text-gray-600 mb-3">
              Enter the 6-digit OTP sent to <span className="font-medium">{otpEmail}</span>.
            </p>
            <div className="rounded-md border border-green-200 bg-green-50 text-green-700 text-sm px-3 py-2 mb-3">
              OTP sent successfully.
            </div>
            <input
              type="text"
              className="w-full border rounded-lg p-3"
              placeholder="Enter OTP"
              value={otpCode}
              onChange={(e) => onCodeChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
              disabled={otpLoading}
              autoFocus
              inputMode="numeric"
              autoComplete="one-time-code"
            />
          </>
        ) : null}

        {otpError ? (
          <div className="mt-3 rounded-md border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">
            {otpError}
          </div>
        ) : null}

        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            className="px-3 py-2 border rounded"
            onClick={onClose}
            disabled={otpLoading}
          >
            Cancel
          </button>

          {otpStep === "email" ? (
            <button
              type="button"
              className="px-4 py-2 rounded bg-emerald-600 text-white disabled:opacity-70"
              onClick={onSendOtp}
              disabled={otpLoading}
            >
              {otpLoading ? "Sending..." : "Continue"}
            </button>
          ) : null}

          {otpStep === "verify" ? (
            <button
              type="button"
              className="px-4 py-2 rounded bg-emerald-600 text-white disabled:opacity-70"
              onClick={onVerifyOtp}
              disabled={otpLoading}
            >
              {otpLoading ? "Verifying..." : "Verify & Login"}
            </button>
          ) : null}
        </div>
      </div>
    </div>
  )
}

async function submitPasswordLogin(options: {
  email: string
  password: string
  persistAuthSessionForLogin: (authResponse: unknown) => void
  navigate: (path: string) => void
  setSubmitError: (msg: string) => void
  setIsSubmitting: (v: boolean) => void
}): Promise<void> {
  const {
    email,
    password,
    persistAuthSessionForLogin,
    navigate,
    setSubmitError,
    setIsSubmitting,
  } = options
  setIsSubmitting(true)
  setSubmitError("")
  try {
    const response = await fetch(joinApiPath(getApiUrl(), "/login"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    })
    if (response.ok) {
      const authResponse = await response.json()
      persistAuthSessionForLogin(authResponse)
      navigate("/")
      return
    }
    const errorData = await response.json().catch(() => ({}))
    setSubmitError((errorData as { detail?: string }).detail ?? "Invalid email or password")
  } catch {
    setSubmitError("Login failed. Please try again.")
  } finally {
    setIsSubmitting(false)
  }
}

async function sendDemoOtp(options: {
  otpEmail: string
  setOtpError: (msg: string) => void
  setOtpLoading: (v: boolean) => void
  setOtpStep: (step: "email" | "verify") => void
  setOtpCode: (code: string) => void
}): Promise<void> {
  const { otpEmail, setOtpError, setOtpLoading, setOtpStep, setOtpCode } = options
  const email = otpEmail.trim().toLowerCase()
  const validation = validateEmailInline(email)
  if (!validation.isValid) {
    setOtpError(validation.message ?? "Please enter a valid email address")
    return
  }
  setOtpError("")
  setOtpLoading(true)
  try {
    const response = await fetch(joinApiPath(getApiUrl(), "/login/send-otp"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    })
    const result = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error((result as { detail?: string })?.detail ?? "Failed to send OTP")
    setOtpStep("verify")
    setOtpCode("")
    setOtpError("")
  } catch (error: unknown) {
    setOtpError(error instanceof Error ? error.message : "Failed to send OTP")
  } finally {
    setOtpLoading(false)
  }
}

async function verifyDemoOtp(options: {
  otpEmail: string
  otpCode: string
  persistAuthSessionForLogin: (authResponse: unknown) => void
  navigate: (path: string) => void
  setOtpError: (msg: string) => void
  setOtpLoading: (v: boolean) => void
  setOtpModalOpen: (open: boolean) => void
}): Promise<void> {
  const {
    otpEmail,
    otpCode,
    persistAuthSessionForLogin,
    navigate,
    setOtpError,
    setOtpLoading,
    setOtpModalOpen,
  } = options
  const email = otpEmail.trim().toLowerCase()
  if (!/^\d{6}$/.test(otpCode.trim())) {
    setOtpError("Please enter a valid 6-digit OTP")
    return
  }
  setOtpError("")
  setOtpLoading(true)
  try {
    const response = await fetch(joinApiPath(getApiUrl(), "/login/verify-otp"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, otp: otpCode.trim() }),
    })
    const result = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error((result as { detail?: string })?.detail ?? "OTP verification failed")
    }
    persistAuthSessionForLogin(result)
    setOtpModalOpen(false)
    navigate("/")
  } catch (error: unknown) {
    setOtpError(error instanceof Error ? error.message : "OTP verification failed")
  } finally {
    setOtpLoading(false)
  }
}

function LoginLeftBrandPanel(props: Readonly<{
  loginBackground: string | null | undefined
  loginLogo: string
  displayBrand: string
}>) {
  const { loginBackground, loginLogo, displayBrand } = props
  return (
    <div
      className="hidden lg:flex lg:w-2/5 items-center justify-center relative overflow-hidden pb-14"
      style={{
        backgroundImage: `url('${loginBackground ? loginBackground : imgUrl(leftPanelBg)}')`,
        backgroundSize: "cover",
        backgroundPosition: "center",
        backgroundRepeat: "no-repeat",
      }}
    >
      <div
        className="absolute top-0 right-0 w-80 h-80 pointer-events-none"
        style={{
          background:
            "radial-gradient(circle at top right, rgba(34, 197, 94, 0.3) 0%, transparent 65%)",
          filter: "blur(50px)",
          zIndex: 1,
        }}
      />
      <div
        className="absolute bottom-0 left-0 w-80 h-80 pointer-events-none"
        style={{
          background:
            "radial-gradient(circle at bottom left, rgba(34, 197, 94, 0.3) 0%, transparent 65%)",
          filter: "blur(50px)",
          zIndex: 1,
        }}
      />
      <div className="text-center relative z-10">
        <div className="relative z-20">
          <div className="mb-4 mx-auto flex max-w-full justify-center px-2">
            <img
              src={loginLogo}
              alt={`${displayBrand} — Digital measurement assurance`}
              className="h-auto w-full max-w-[min(100%,22rem)] object-contain"
              loading="eager"
              decoding="async"
            />
          </div>
        </div>
      </div>
      {SHOW_COMPLIANCE_FOOTER ? (
        <div className="absolute bottom-0 left-0 right-0 z-20">
          <div className="bg-transparent py-2">
            <div
              className="px-4"
              style={{
                fontFamily: "Inter, sans-serif",
                fontSize: "0.7rem",
                fontWeight: 600,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: "rgba(26, 107, 67, 0.65)",
                marginBottom: "10px",
                textAlign: "center",
              }}
            >
              Built on Trust, Backed by Compliance
            </div>
            <div className="login-left-footer-marquee px-4" aria-label="Compliance and security badges">
              <div className="login-left-footer-marquee__track">
                {[...LEFT_PANEL_FOOTER_LOGOS, ...LEFT_PANEL_FOOTER_LOGOS].map((logo, idx) => (
                  <img
                    key={`${logo.src}-${idx}`}
                    src={logo.src}
                    alt={logo.alt}
                    className="h-7 w-auto shrink-0 object-contain"
                    loading="lazy"
                    decoding="async"
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}

const NewLogin = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { brandName, productName, assetUrl } = useWhiteLabel();
  const loginLogo =
    assetUrl("login_logo") || assetUrl("logo") || trueMeasureLoginPanelLogo;
  const loginBackground = assetUrl("login_background");
  const displayBrand = productName ?? brandName ?? "TrueMeasure";
  const [submitError, setSubmitError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isProcessingSSO, setIsProcessingSSO] = useState(false);
  const [loadingSSOCheck, setLoadingSSOCheck] = useState(true);
  const [rememberMe, setRememberMe] = useState(false);
  const [privacyPolicyAccepted, setPrivacyPolicyAccepted] = useState(false);
  const [privacyPolicyError, setPrivacyPolicyError] = useState('');
  const [otpModalOpen, setOtpModalOpen] = useState(false);
  const [otpStep, setOtpStep] = useState<'email' | 'verify'>('email');
  const [otpEmail, setOtpEmail] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpError, setOtpError] = useState('');
  const [otpLoading, setOtpLoading] = useState(false);
  const [ssoProviders, setSsoProviders] = useState<SsoProvider[]>([]);
  const ssoSectionRef = useRef<HTMLDivElement>(null);
  const hasLoadedSSO = useRef(false);
  /** Prevents Strict Mode / stale searchParams from re-running SSO verify for the same token. */
  const ssoHandledTokenRef = useRef<string | null>(null);

  const persistAuthSessionForLogin = useCallback((authResponse: any) => {
    persistAuthSession(authResponse, { rememberMe });
  }, [rememberMe]);

  // Check if already logged in with a usable JWT
  useEffect(() => {
    if (getAuthToken()) {
      navigate('/');
    }
  }, [navigate]);

  // SSO login handler
  const handleSSOLogin = useCallback(
    async (token: string) => {
      await completeSsoLogin({
        token,
        navigate,
        setSubmitError,
        setIsProcessingSSO,
      })
    },
    [navigate]
  )

  // Fetch SSO providers
  useEffect(() => {
    if (hasLoadedSSO.current) return;
    
    let observer: IntersectionObserver | null = null;
    let cancelled = false;

    const loadSSOProviders = async () => {
      if (cancelled || hasLoadedSSO.current) return;
      hasLoadedSSO.current = true;
      
      try {
        setLoadingSSOCheck(true);
        const providers = await fetchSsoProvidersList();
        if (!cancelled) {
          setSsoProviders(providers);
        }
      } catch {
        if (!cancelled) {
          setSsoProviders([]);
        }
      } finally {
        if (!cancelled) {
          setLoadingSSOCheck(false);
        }
      }
    };

    const checkAndObserve = () => {
      if (ssoSectionRef.current && 'IntersectionObserver' in window) {
        observer = new IntersectionObserver(
          (entries) => {
            observeSsoSectionIntersecting(entries, () => {
              if (!cancelled && !hasLoadedSSO.current) {
                scheduleIdle(loadSSOProviders, 2000);
                observer?.disconnect();
              }
            });
          },
          { rootMargin: '50px' }
        );
        observer.observe(ssoSectionRef.current);
        return;
      }
      scheduleIdle(loadSSOProviders, 2000);
    };

    const cancelSchedule = scheduleIdle(checkAndObserve, 1000);
    return () => {
      cancelled = true;
      cancelSchedule();
      observer?.disconnect();
    };
  }, []);

  // Handle SSO redirect
  useEffect(() => {
    const sessionToken = searchParams.get('session_token');
    const ssoError = searchParams.get('sso_error');
    
    if (ssoError && !isProcessingSSO) {
      setSubmitError('SSO authentication failed. Please try logging in again.');
      setIsProcessingSSO(false);
      navigate('/login', { replace: true });
      return;
    }
    
    if (
      sessionToken &&
      !isProcessingSSO &&
      ssoHandledTokenRef.current !== sessionToken
    ) {
      ssoHandledTokenRef.current = sessionToken;
      handleSSOLogin(sessionToken);
    }
  }, [searchParams, isProcessingSSO, handleSSOLogin, navigate]);

  const handleSSOButtonClick = useCallback((provider: SsoProvider) => {
    const url = (provider.protocol === 'SAML') ? getSSOUrlInline() : (provider.login_url ? provider.login_url : getSSOUrlInline());
    if (ssoProviderDisabled(provider, loadingSSOCheck)) return;
    window.location.href = url;
  }, [loadingSSOCheck]);

  const {
    values,
    errors,
    touched,
    isSubmitting,
    setFieldValue,
    setFieldTouched,
    setIsSubmitting,
    validateForm
  } = useLoginForm();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!validateForm()) return
    if (!privacyPolicyAccepted) {
      setPrivacyPolicyError("You must acknowledge the Privacy Policy to continue.")
      return
    }
    setPrivacyPolicyError("")
    await submitPasswordLogin({
      email: values.email,
      password: values.password,
      persistAuthSessionForLogin,
      navigate,
      setSubmitError,
      setIsSubmitting,
    })
  }

  const openOtpLoginModal = () => {
    setOtpModalOpen(true)
    setOtpStep("email")
    setOtpEmail("")
    setOtpCode("")
    setOtpError("")
  }

  const sendOtpForDemoUser = async () => {
    await sendDemoOtp({
      otpEmail,
      setOtpError,
      setOtpLoading,
      setOtpStep,
      setOtpCode,
    })
  }

  const verifyOtpAndLogin = async () => {
    await verifyDemoOtp({
      otpEmail,
      otpCode,
      persistAuthSessionForLogin,
      navigate,
      setOtpError,
      setOtpLoading,
      setOtpModalOpen,
    })
  }

  return (
    <div className="min-h-screen flex" style={{ fontFamily: "'Space Grotesk', sans-serif" }}>
      <LoginLeftBrandPanel
        loginBackground={loginBackground}
        loginLogo={loginLogo}
        displayBrand={displayBrand}
      />

      {/* Right Side - Login Form */}
      <div className="w-full lg:w-3/5 flex items-center justify-center px-4 sm:px-6 lg:px-8" style={{ backgroundColor: '#ffffff' }}>
        <div className="max-w-md w-full space-y-6">
          <div className="text-left">
            <h1
              className="mb-1"
              style={{
                fontFamily: 'Inter, sans-serif',
                fontSize: '26.4px',
                fontWeight: 700,
                lineHeight: 1.3,
                color: 'rgb(13, 13, 13)',
                margin: '0px 0px 4px'
              }}
            >
              {isProcessingSSO ? 'Processing SSO authentication...' : `Sign in to ${displayBrand}`}
            </h1>
          </div>

          <div className="w-full">
            {isProcessingSSO ? (
              <div className="flex flex-col items-center justify-center py-8" role="status" aria-live="polite">
                <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent mb-4" aria-hidden="true"></div>
                <p className="text-sm text-muted-foreground">Authenticating via SSO...</p>
              </div>
            ) : (
            <div className="space-y-3">
              <form onSubmit={handleSubmit} className="space-y-3">
                {/* Email Field */}
                <div className="space-y-2" style={{ margin: '0px 0px 20px' }}>
                  <label
                    htmlFor="email"
                    className="block"
                    style={LABEL_STYLE}
                  >
                    Username / Email address
                  </label>
                  <div className="relative" style={{ margin: '6.375px 0px 0px' }}>
                    <input
                      id="email"
                      type="email"
                      placeholder="you@company.com"
                      value={values.email}
                      onChange={(e) => setFieldValue('email', e.target.value)}
                      onBlur={(e) => {
                        setFieldTouched('email');
                        e.target.style.boxShadow = '0 0 0 1000px white inset';
                      }}
                      aria-describedby={touched.email && errors.email ? 'email-error' : undefined}
                      aria-invalid={touched.email && errors.email ? 'true' : 'false'}
                      className={`flex rounded-lg border ring-offset-background placeholder:text-[#9CA3AF] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 transition-all duration-200 autofill:bg-white autofill:shadow-[inset_0_0_0px_1000px_white] ${
                        touched.email && errors.email 
                          ? 'border-[#DC2626] focus:border-[#DC2626]' 
                          : 'border-[#E5E7EB] focus:border-[#249E5E]'
                      }`}
                      style={{
                        ...INPUT_BASE_STYLE,
                        width: '400px',
                      }}
                      onFocus={(e) => {
                        if (!touched.email || !errors.email) {
                          e.target.style.boxShadow = '0 0 0 3px rgba(36, 158, 94, 0.15), 0 0 0 1000px white inset';
                        } else {
                          e.target.style.boxShadow = '0 0 0 3px rgba(220, 38, 38, 0.1), 0 0 0 1000px white inset';
                        }
                      }}
                      required
                    />
                  </div>
                  <FieldErrorMessage
                    error={errors.email}
                    touched={touched.email}
                    id="email-error"
                  />
                </div>

                {/* Password Field */}
                <div className="space-y-2" style={{ margin: '0px 0px 20px' }}>
                  <label 
                    htmlFor="password" 
                    className="block"
                    style={LABEL_STYLE}
                  >
                    Password
                  </label>
                  <div className="relative w-full" style={{ margin: '6.375px 0px 0px', width: '400px' }}>
                    <input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      placeholder="Enter your password"
                      value={values.password}
                      onChange={(e) => setFieldValue('password', e.target.value)}
                      onBlur={(e) => {
                        setFieldTouched('password');
                        e.target.style.boxShadow = '0 0 0 1000px white inset';
                      }}
                      aria-describedby={touched.password && errors.password ? 'password-error' : undefined}
                      aria-invalid={touched.password && errors.password ? 'true' : 'false'}
                      className={`flex w-full rounded-lg border ring-offset-background placeholder:text-[#9CA3AF] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 transition-all duration-200 autofill:bg-white autofill:shadow-[inset_0_0_0px_1000px_white] ${
                        touched.password && errors.password 
                          ? 'border-[#DC2626] focus:border-[#DC2626]' 
                          : 'border-[#E5E7EB] focus:border-[#249E5E]'
                      }`}
                      style={{
                        ...INPUT_BASE_STYLE,
                        padding: '12px 48px 12px 16px',
                      }}
                      onFocus={(e) => {
                        if (!touched.password || !errors.password) {
                          e.target.style.boxShadow = '0 0 0 3px rgba(36, 158, 94, 0.15), 0 0 0 1000px white inset';
                        } else {
                          e.target.style.boxShadow = '0 0 0 3px rgba(220, 38, 38, 0.1), 0 0 0 1000px white inset';
                        }
                      }}
                      required
                    />
                    <button
                      type="button"
                      className="absolute right-0 top-0 h-full flex items-center justify-center hover:bg-transparent cursor-pointer pr-3 pl-2"
                      onClick={() => setShowPassword(!showPassword)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      style={{
                        color: '#6b7280',
                        background: 'transparent',
                        border: 'none'
                      }}
                    >
                      {showPassword ? (
                        <Eye className="h-5 w-5" />
                      ) : (
                        <EyeOff className="h-5 w-5" />
                      )}
                    </button>
                  </div>
                  <FieldErrorMessage
                    error={errors.password}
                    touched={touched.password}
                    id="password-error"
                  />
                </div>

                <FormErrorMessage error={submitError} />

                {/* Remember / Forgot / Privacy */}
                <div className="space-y-3">
                  <div 
                    className="flex items-center justify-between" 
                    style={{ 
                      margin: '8px 0px 0px',
                      width: '400px',
                      height: '19.69px'
                    }}
                  >
                    <label 
                      className="inline-flex items-center"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontSize: '0.875rem',
                        fontWeight: 400,
                        color: 'rgb(17, 24, 39)'
                      }}
                    >
                      <input
                        id="remember"
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="mr-2 h-4 w-4 rounded border-[#D1D5DB] accent-[#16A34A]"
                      />
                      <span
                        style={{
                          fontFamily: 'Inter, sans-serif',
                          fontSize: '13.12px',
                          color: '#6B7280',
                          fontWeight: 400,
                          lineHeight: 1.5
                        }}
                      >
                        Remember me
                      </span>
                    </label>
                    <a 
                      href="/forgot-password" 
                      className="inline-block transition-colors duration-150"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontSize: '13.12px',
                        fontWeight: 400,
                        color: '#249E5E'
                      }}
                    >
                      Forgot password?
                    </a>
                  </div>

                  <div className="space-y-2">
                    <label className="flex items-start gap-2 leading-snug">
                      <input
                        type="checkbox"
                        checked={privacyPolicyAccepted}
                        onChange={(e) => {
                          setPrivacyPolicyAccepted(e.target.checked);
                          if (e.target.checked && privacyPolicyError) {
                            setPrivacyPolicyError('');
                          }
                        }}
                        className={`mt-[2px] h-4 w-4 rounded accent-[#16A34A] ${
                          privacyPolicyError ? 'border-2 border-red-500' : 'border-[#D1D5DB]'
                        }`}
                      />
                      <span
                        style={{
                          fontFamily: 'Inter, sans-serif',
                          fontSize: '12px',
                          color: privacyPolicyError ? 'rgb(239, 68, 68)' : '#6B7280',
                          fontWeight: 400,
                          lineHeight: 1.5,
                          display: 'inline-block',
                          maxWidth: '400px',
                          whiteSpace: 'nowrap'
                        }}
                      >
                        By signing in, you acknowledge and agree to the{' '}
                        <a
                          href="/privacy-policy"
                          style={{
                            color: privacyPolicyError ? 'rgb(239, 68, 68)' : 'rgb(36, 158, 94)',
                            fontWeight: 500,
                            textDecoration: 'none'
                          }}
                        >
                          Privacy Policy
                        </a>
                      </span>
                    </label>
                    {privacyPolicyError && (
                      <div className="flex items-center gap-2 text-sm text-red-500" role="alert">
                        <svg
                          className="h-5 w-5 flex-shrink-0"
                          viewBox="0 0 20 20"
                          fill="none"
                          xmlns="http://www.w3.org/2000/svg"
                          aria-hidden="true"
                        >
                          <circle cx="10" cy="10" r="10" fill="rgb(239, 68, 68)" />
                          <path
                            d="M10 6v4M10 13h.01"
                            stroke="white"
                            strokeWidth="2"
                            strokeLinecap="round"
                          />
                        </svg>
                        <span>{privacyPolicyError}</span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Submit Button */}
                <button
                  type="submit"
                  className="rounded-xl flex items-center justify-center gap-2 disabled:pointer-events-none disabled:opacity-50"
                  disabled={!values.email || !values.password || isSubmitting}
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    background: '#249E5E',
                    cursor: 'pointer',
                    boxShadow: 'none',
                    border: 'none',
                    fontWeight: 600,
                    fontSize: '14.88px',
                    color: '#FFFFFF',
                    padding: '12px 24px',
                    width: '400px',
                    height: '48.98px',
                    transition: 'all 0.18s'
                  }}
                >
                  {isSubmitting ? (
                    <div className="flex items-center space-x-2">
                      <div className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
                      <span>Signing in...</span>
                    </div>
                  ) : (
                    <>
                      <span>Sign in</span>
                      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="lucide lucide-arrow-right" aria-hidden="true">
                        <path d="M5 12h14"></path>
                        <path d="m12 5 7 7-7 7"></path>
                      </svg>
                    </>
                  )}
                </button>

                <div className="text-center" style={{ width: '400px', marginTop: '8px' }}>
                  <span
                    style={{
                      fontFamily: 'Inter, sans-serif',
                      fontSize: '13.12px',
                      color: '#6B7280'
                    }}
                  >
                    Don't have an account?{' '}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      window.location.href = '/signup';
                    }}
                    style={{
                      fontFamily: 'Inter, sans-serif',
                      fontSize: '13.12px',
                      color: '#249E5E',
                      background: 'transparent',
                      border: 'none',
                      cursor: 'pointer',
                      padding: 0,
                      fontWeight: 500
                    }}
                  >
                    Sign up
                  </button>
                </div>
              </form>

              {/* SSO Section */}
              <div className="mt-4" ref={ssoSectionRef}>
                <div 
                  className="flex items-center gap-4" 
                  style={{ 
                    margin: '24px 0px',
                    width: '400px',
                    height: '18px'
                  }}
                >
                  <div className="flex-1 border-t border-gray-300"></div>
                  <span className="text-xs uppercase text-muted-foreground">OR</span>
                  <div className="flex-1 border-t border-gray-300"></div>
                </div>

                <div className="mt-3 space-y-2">
                  <SsoProviderButtons
                    loadingSSOCheck={loadingSSOCheck}
                    ssoProviders={ssoProviders}
                    onProviderClick={handleSSOButtonClick}
                    onOtpClick={openOtpLoginModal}
                  />
                </div>
              </div>
            </div>
            )}
          </div>
        </div>
      </div>

      <OtpLoginModal
        open={otpModalOpen}
        otpStep={otpStep}
        otpEmail={otpEmail}
        otpCode={otpCode}
        otpError={otpError}
        otpLoading={otpLoading}
        onClose={() => setOtpModalOpen(false)}
        onEmailChange={setOtpEmail}
        onCodeChange={setOtpCode}
        onSendOtp={() => {
          void sendOtpForDemoUser()
        }}
        onVerifyOtp={() => {
          void verifyOtpAndLogin()
        }}
      />
    </div>
  );
};

export default NewLogin;
