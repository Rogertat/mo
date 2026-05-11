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
import trueMeasureLoginPanelLogo from '../TrueMeasure LOGO V1 (1).png';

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
const FieldErrorMessage = ({ error, touched, id }: { error?: string; touched?: boolean; id?: string }) => {
  if (!error || !touched) return null;
  return <div id={id} className="mt-1 text-sm text-destructive" role="alert">{error}</div>;
};

const FormErrorMessage = ({ error }: { error?: string }) => {
  if (!error) return null;
  return (
    <div className="mb-4 flex items-center gap-2 px-3 py-2 rounded-md border text-sm text-destructive bg-destructive/10 border-destructive/20" role="alert">
      <span>{error}</span>
    </div>
  );
};

// Get API URL
const getApiUrl = (): string => {
  if (typeof window === 'undefined') return '/api';

  const runtimeApiUrl = (window as any).__ENV__?.API_URL as string | undefined;
  if (runtimeApiUrl) {
    return runtimeApiUrl.endsWith('/api') ? runtimeApiUrl : `${runtimeApiUrl}/api`;
  }
  
  const envApiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (envApiUrl) {
    return envApiUrl.endsWith('/api') ? envApiUrl : `${envApiUrl}/api`;
  }
  
  const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000';
  const hostname = window.location.hostname.toLowerCase();
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    return `http://localhost:${port}/api`;
  }
  // Use same-origin API in non-local environments unless explicitly configured.
  return `${window.location.origin}/api`;
};

// SSO URL detection
const getSSOUrlInline = (): string => {
  const ssoUrl = import.meta.env.VITE_SSO_URL;
  if (ssoUrl) return ssoUrl.endsWith('/') ? ssoUrl : `${ssoUrl}/`;
  
  const hostname = typeof window !== 'undefined' ? window.location.hostname.toLowerCase() : '';
  if (hostname.includes('test')) return 'https://autoanalyticstestsso.example.com/';
  if (hostname.includes('demo') || hostname.includes('prod') || hostname.includes('live')) {
    return 'https://autoanalyticsdemosso.example.com/';
  }
  return 'https://autoanalyticsdevsso.example.com/';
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

const NewLogin = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [submitError, setSubmitError] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isProcessingSSO, setIsProcessingSSO] = useState(false);
  const [loadingSSOCheck, setLoadingSSOCheck] = useState(true);
  const [rememberMe, setRememberMe] = useState(false);
  const [privacyPolicyAccepted, setPrivacyPolicyAccepted] = useState(false);
  const [privacyPolicyError, setPrivacyPolicyError] = useState('');
  const [otpModalOpen, setOtpModalOpen] = useState(false);
  const [otpStep, setOtpStep] = useState<'email' | 'sent' | 'verify'>('email');
  const [otpEmail, setOtpEmail] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpError, setOtpError] = useState('');
  const [otpLoading, setOtpLoading] = useState(false);
  const [ssoProviders, setSsoProviders] = useState<Array<{
    id: string;
    name: string;
    display_name: string;
    protocol: string;
    is_active: boolean;
    is_default: boolean;
    is_connected: boolean;
    login_url: string | null;
  }>>([]);
  const ssoSectionRef = useRef<HTMLDivElement>(null);
  const hasLoadedSSO = useRef(false);

  const persistAuthSession = useCallback((authResponse: any) => {
    const accessToken = authResponse?.access_token as string | undefined;
    const userData = authResponse?.user ?? authResponse;
    if (!accessToken) {
      throw new Error('Login succeeded but no access token was returned.');
    }

    sessionStorage.setItem('authToken', accessToken);
    sessionStorage.setItem('user', JSON.stringify({
      id: userData.id,
      name: userData.name,
      email: userData.email,
      role: userData.role,
      allowed_domain: userData.allowed_domain
    }));
    sessionStorage.setItem('loginTime', new Date().toISOString());

    const expiryTime = new Date();
    expiryTime.setHours(expiryTime.getHours() + 8);
    sessionStorage.setItem('sessionExpiry', expiryTime.toISOString());

    if (rememberMe) {
      localStorage.setItem('authToken', accessToken);
      localStorage.setItem('user', JSON.stringify({
        id: userData.id,
        name: userData.name,
        email: userData.email,
        role: userData.role,
        allowed_domain: userData.allowed_domain
      }));
    }
    const mustChangePassword = Boolean(authResponse?.must_change_password);
    if (mustChangePassword) {
      sessionStorage.setItem('mustChangePassword', 'true');
    } else {
      sessionStorage.removeItem('mustChangePassword');
    }
  }, [rememberMe]);

  // Check if already logged in
  useEffect(() => {
    const authToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
    if (authToken) {
      navigate('/');
    }
  }, [navigate]);

  // SSO login handler
  const handleSSOLogin = useCallback(async (token: string) => {
    try {
      setIsProcessingSSO(true);
      sessionStorage.setItem('session_token', token);
      
      const apiUrl = getApiUrl();
      const response = await fetch(`${apiUrl}/sso/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token })
      });

      if (response.ok) {
        const userData = await response.json();
        const accessToken = (userData as any)?.access_token as string | undefined;
        if (!accessToken || typeof accessToken !== 'string') {
          sessionStorage.removeItem('session_token');
          setSubmitError('SSO login did not return an access token. The server must issue a JWT for API calls.');
          setIsProcessingSSO(false);
          const url = new URL(window.location.href);
          url.searchParams.delete('session_token');
          window.history.replaceState({}, '', url.pathname);
          return;
        }
        sessionStorage.setItem('authToken', accessToken);
        sessionStorage.setItem('user', JSON.stringify({
          id: userData.id,
          name: userData.name,
          email: userData.email,
          role: userData.role,
          allowed_domain: userData.allowed_domain
        }));
        sessionStorage.setItem('loginTime', new Date().toISOString());
        
        const expiryTime = new Date();
        expiryTime.setHours(expiryTime.getHours() + 8);
        sessionStorage.setItem('sessionExpiry', expiryTime.toISOString());
        
        setTimeout(() => {
          navigate('/', { replace: true });
        }, 100);
      } else {
        sessionStorage.removeItem('session_token');
        setSubmitError('SSO authentication failed. Please try again.');
        setIsProcessingSSO(false);
        const url = new URL(window.location.href);
        url.searchParams.delete('session_token');
        window.history.replaceState({}, '', url.pathname);
      }
    } catch (error) {
      sessionStorage.removeItem('session_token');
      setSubmitError('SSO authentication error. Please try again.');
      setIsProcessingSSO(false);
      const url = new URL(window.location.href);
      url.searchParams.delete('session_token');
      window.history.replaceState({}, '', url.pathname);
    }
  }, [navigate]);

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
        const baseUrl = getApiUrl();
        const providersUrl = baseUrl.endsWith('/api')
          ? `${baseUrl}/public/sso/providers`
          : `${baseUrl}/api/public/sso/providers`;
        
        const providersResp = await fetch(providersUrl, {
          priority: 'low' as any,
        });
        if (providersResp.ok && !cancelled) {
          const providersData = await providersResp.json();
          const providers = (providersData && providersData.success && Array.isArray(providersData.providers))
            ? providersData.providers
            : [];
          if (!cancelled) {
            setSsoProviders(providers);
          }
        } else if (!cancelled) {
          setSsoProviders([]);
        }
      } catch (error) {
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
            entries.forEach((entry) => {
              if (entry.isIntersecting && !cancelled && !hasLoadedSSO.current) {
                if ('requestIdleCallback' in window) {
                  requestIdleCallback(loadSSOProviders, { timeout: 2000 });
                } else {
                  setTimeout(loadSSOProviders, 1500);
                }
                observer?.disconnect();
              }
            });
          },
          { rootMargin: '50px' }
        );
        observer.observe(ssoSectionRef.current);
      } else {
        if ('requestIdleCallback' in window) {
          requestIdleCallback(loadSSOProviders, { timeout: 2000 });
        } else {
          setTimeout(loadSSOProviders, 2000);
        }
      }
    };

    if ('requestIdleCallback' in window) {
      const idleId = requestIdleCallback(checkAndObserve, { timeout: 1000 });
      return () => {
        cancelled = true;
        cancelIdleCallback(idleId);
        observer?.disconnect();
      };
    } else {
      const timeoutId = setTimeout(checkAndObserve, 300);
      return () => {
        cancelled = true;
        clearTimeout(timeoutId);
        observer?.disconnect();
      };
    }
  }, []);

  // Handle SSO redirect
  useEffect(() => {
    const sessionToken = searchParams.get('session_token');
    const ssoError = searchParams.get('sso_error');
    
    if (ssoError && !isProcessingSSO) {
      setSubmitError('SSO authentication failed. Please try logging in again.');
      setIsProcessingSSO(false);
      const url = new URL(window.location.href);
      url.searchParams.delete('sso_error');
      window.history.replaceState({}, '', url.pathname);
      return;
    }
    
    if (sessionToken && !isProcessingSSO) {
      handleSSOLogin(sessionToken);
    }
  }, [searchParams, isProcessingSSO, handleSSOLogin]);

  const handleSSOButtonClick = useCallback((provider: typeof ssoProviders[0]) => {
    const url = (provider.protocol === 'SAML') ? getSSOUrlInline() : (provider.login_url || getSSOUrlInline());
    const disabled = loadingSSOCheck || !provider.is_active || !provider.is_connected || (provider.protocol !== 'SAML' && !provider.login_url);
    if (disabled) return;
    window.location.href = url;
  }, [loadingSSOCheck]);

  const {
    values,
    errors,
    touched,
    isSubmitting,
    isValid,
    setFieldValue,
    setFieldTouched,
    setIsSubmitting,
    validateForm
  } = useLoginForm();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;
    
    if (!privacyPolicyAccepted) {
      setPrivacyPolicyError('You must acknowledge the Privacy Policy to continue.');
      return;
    }
    
    setPrivacyPolicyError('');
    setIsSubmitting(true);
    setSubmitError('');
    
    try {
      const apiUrl = getApiUrl();
      const response = await fetch(`${apiUrl}/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          email: values.email,
          password: values.password
        })
      });

      if (response.ok) {
        const authResponse = await response.json();
        persistAuthSession(authResponse);
        navigate('/');
      } else {
        const errorData = await response.json().catch(() => ({}));
        setSubmitError(errorData.detail || 'Invalid email or password');
      }
    } catch (error) {
      setSubmitError('Login failed. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const openOtpLoginModal = () => {
    setOtpModalOpen(true);
    setOtpStep('email');
    setOtpEmail('');
    setOtpCode('');
    setOtpError('');
  };

  const sendOtpForDemoUser = async () => {
    const email = otpEmail.trim().toLowerCase();
    const validation = validateEmailInline(email);
    if (!validation.isValid) {
      setOtpError(validation.message || 'Please enter a valid email address');
      return;
    }
    setOtpError('');
    setOtpLoading(true);
    try {
      const apiUrl = getApiUrl();
      const response = await fetch(`${apiUrl}/login/send-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result?.detail || 'Failed to send OTP');
      setOtpStep('sent');
      setOtpCode('');
      setOtpError('');
    } catch (error: any) {
      setOtpError(error?.message || 'Failed to send OTP');
    } finally {
      setOtpLoading(false);
    }
  };

  const verifyOtpAndLogin = async () => {
    const email = otpEmail.trim().toLowerCase();
    if (!/^\d{6}$/.test(otpCode.trim())) {
      setOtpError('Please enter a valid 6-digit OTP');
      return;
    }
    setOtpError('');
    setOtpLoading(true);
    try {
      const apiUrl = getApiUrl();
      const response = await fetch(`${apiUrl}/login/verify-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, otp: otpCode.trim() }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result?.detail || 'OTP verification failed');
      persistAuthSession(result);
      setOtpModalOpen(false);
      navigate('/');
    } catch (error: any) {
      setOtpError(error?.message || 'OTP verification failed');
    } finally {
      setOtpLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex" style={{ fontFamily: "'Space Grotesk', sans-serif" }}>
      {/* Left Side - Logo & Branding */}
      <div 
        className="hidden lg:flex lg:w-2/5 items-center justify-center relative overflow-hidden pb-14"
        style={{
          backgroundImage: `url('${imgUrl(leftPanelBg)}')`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          backgroundRepeat: 'no-repeat'
        }}
      >
        {/* Gradient overlays */}
        <div 
          className="absolute top-0 right-0 w-80 h-80 pointer-events-none"
          style={{
            background: 'radial-gradient(circle at top right, rgba(34, 197, 94, 0.3) 0%, transparent 65%)',
            filter: 'blur(50px)',
            zIndex: 1
          }}
        />
        
        <div 
          className="absolute bottom-0 left-0 w-80 h-80 pointer-events-none"
          style={{
            background: 'radial-gradient(circle at bottom left, rgba(34, 197, 94, 0.3) 0%, transparent 65%)',
            filter: 'blur(50px)',
            zIndex: 1
          }}
        />

        <div className="text-center relative z-10">
          <div className="relative z-20">
            {/* true measure logo */}
            <div className="mb-4 mx-auto flex max-w-full justify-center px-2">
              <img
                src={trueMeasureLoginPanelLogo}
                alt="TrueMeasure by Xerago — Digital measurement assurance"
                className="h-auto w-full max-w-[min(100%,22rem)] object-contain"
                loading="eager"
                decoding="async"
              />
            </div>
            {/* Welcome message */}
            <div className="mt-2 flex justify-center">
              <p
                style={{
                  fontFamily: 'Inter, sans-serif',
                  fontSize: '0.78rem',
                  fontWeight: 500,
                  color: 'rgb(26, 107, 67)',
                  letterSpacing: '0.05em',
                  textTransform: 'uppercase',
                  maxWidth: '220px',
                  lineHeight: 1.6,
                  textAlign: 'center'
                }}
              >
                Intelligent Analytics Automation
              </p>
            </div>
          </div>
        </div>

        {/* Footer marquee */}
        <div className="absolute bottom-0 left-0 right-0 z-20">
          <div className="bg-transparent py-2">
            <div
              className="px-4"
              style={{
                fontFamily: 'Inter, sans-serif',
                fontSize: '0.7rem',
                fontWeight: 600,
                letterSpacing: '0.08em',
                textTransform: 'uppercase',
                color: 'rgba(26, 107, 67, 0.65)',
                marginBottom: '10px',
                textAlign: 'center'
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
      </div>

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
              {isProcessingSSO ? 'Processing SSO authentication...' : 'Sign in to TrueMeasure'}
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
                  {loadingSSOCheck ? (
                    <button
                      type="button"
                      disabled
                      className="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0 disabled:pointer-events-none disabled:opacity-70"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        backgroundColor: '#FFFFFF',
                        color: '#0D0D0D',
                        fontSize: '14.4px',
                        fontWeight: 500,
                        width: '400px',
                        height: '46.93px',
                        padding: '12px 24px'
                      }}
                    >
                      <div className="flex items-center space-x-2" role="status">
                        <div className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
                        <span>Checking SSO...</span>
                      </div>
                    </button>
                  ) : ssoProviders.length > 0 ? (
                    ssoProviders.map((p) => {
                      const disabled = !p.is_active || !p.is_connected || (p.protocol !== 'SAML' && !p.login_url);
                      return (
                        <button
                          key={p.id || p.name}
                          type="button"
                          onClick={() => handleSSOButtonClick(p)}
                          disabled={disabled}
                          className="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0 disabled:pointer-events-none disabled:opacity-70"
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            backgroundColor: '#FFFFFF',
                            color: '#0D0D0D',
                            fontSize: '14.4px',
                            fontWeight: 500,
                            width: '400px',
                            height: '46.93px',
                            padding: '12px 24px'
                          }}
                          title={!p.is_active ? 'SSO provider is disabled' : (!p.is_connected ? 'SSO provider is not connected' : '')}
                        >
                          <Building2 className="mr-2 h-5 w-5 text-[#16A34A]" />
                          Sign in with SSO
                        </button>
                      );
                    })
                  ) : (
                    // Fallback behavior (legacy): show a single SSO button even when the backend returns no providers.
                    // This keeps SSO visible in the UI as before, using the configured/default SSO URL.
                    <button
                      type="button"
                      onClick={() => {
                        window.location.href = getSSOUrlInline();
                      }}
                      className="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0 disabled:pointer-events-none disabled:opacity-70"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        backgroundColor: '#FFFFFF',
                        color: '#0D0D0D',
                        fontSize: '14.4px',
                        fontWeight: 500,
                        width: '400px',
                        height: '46.93px',
                        padding: '12px 24px'
                      }}
                      title="Sign in with your organization's SSO"
                    >
                      <Building2 className="mr-2 h-5 w-5 text-[#16A34A]" />
                      Sign in with SSO
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={openOtpLoginModal}
                    className="inline-flex items-center justify-center whitespace-nowrap rounded-xl border border-[#E5E7EB] ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#111827] focus-visible:ring-offset-0"
                    style={{
                      fontFamily: 'Inter, sans-serif',
                      backgroundColor: '#FFFFFF',
                      color: '#0D0D0D',
                      fontSize: '14.4px',
                      fontWeight: 500,
                      width: '400px',
                      height: '46.93px',
                      padding: '12px 24px'
                    }}
                    title="Login for non-admin users with OTP"
                  >
                    Demo User Login OTP
                  </button>
                </div>
              </div>
            </div>
            )}
          </div>
        </div>
      </div>

      {otpModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-xl p-5 shadow-xl">
            <h3 className="text-lg font-semibold mb-2">Demo User Login OTP</h3>

            {otpStep === 'email' && (
              <>
                <p className="text-sm text-gray-600 mb-3">Enter your registered email address.</p>
                <input
                  type="email"
                  name="demo_otp_email"
                  autoComplete="off"
                  className="w-full border rounded-lg p-3"
                  placeholder="you@company.com"
                  value={otpEmail}
                  onChange={(e) => setOtpEmail(e.target.value)}
                  disabled={otpLoading}
                />
              </>
            )}

            {otpStep === 'sent' && (
              <>
                <p className="text-sm text-gray-600 mb-3">OTP sent to <span className="font-medium">{otpEmail}</span>.</p>
                <div className="rounded-md border border-green-200 bg-green-50 text-green-700 text-sm px-3 py-2">
                  OTP sent successfully.
                </div>
              </>
            )}

            {otpStep === 'verify' && (
              <>
                <p className="text-sm text-gray-600 mb-3">Enter the 6-digit OTP sent to <span className="font-medium">{otpEmail}</span>.</p>
                <input
                  type="text"
                  className="w-full border rounded-lg p-3"
                  placeholder="Enter OTP"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  disabled={otpLoading}
                />
              </>
            )}

            {otpError && (
              <div className="mt-3 rounded-md border border-red-200 bg-red-50 text-red-700 text-sm px-3 py-2">
                {otpError}
              </div>
            )}

            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                className="px-3 py-2 border rounded"
                onClick={() => setOtpModalOpen(false)}
                disabled={otpLoading}
              >
                Cancel
              </button>

              {otpStep === 'email' && (
                <button
                  type="button"
                  className="px-4 py-2 rounded bg-emerald-600 text-white disabled:opacity-70"
                  onClick={sendOtpForDemoUser}
                  disabled={otpLoading}
                >
                  {otpLoading ? 'Sending...' : 'Continue'}
                </button>
              )}

              {otpStep === 'sent' && (
                <button
                  type="button"
                  className="px-4 py-2 rounded bg-emerald-600 text-white disabled:opacity-70"
                  onClick={() => setOtpStep('verify')}
                  disabled={otpLoading}
                >
                  Enter OTP
                </button>
              )}

              {otpStep === 'verify' && (
                <button
                  type="button"
                  className="px-4 py-2 rounded bg-emerald-600 text-white disabled:opacity-70"
                  onClick={verifyOtpAndLogin}
                  disabled={otpLoading}
                >
                  {otpLoading ? 'Verifying...' : 'Verify & Login'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default NewLogin;
