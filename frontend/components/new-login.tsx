"use client"

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';

// Inline SVG icons to eliminate lucide-react bundle on login page
// This significantly reduces initial bundle size and TBT
const UserIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24" width="20" height="20">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
  </svg>
);

const LockIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24" width="20" height="20">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
  </svg>
);

const EyeIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24" width="20" height="20">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
  </svg>
);

const EyeOffIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24" width="20" height="20">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21" />
  </svg>
);

const CheckIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24" width="16" height="16">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
  </svg>
);

// Memoize API URL to prevent re-computation on every render
const getApiUrl = (): string => {
  if (typeof window === 'undefined') return '/api';
  
  // Check environment variable first
  const envApiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (envApiUrl) {
    // Ensure it ends with /api
    return envApiUrl.endsWith('/api') ? envApiUrl : `${envApiUrl}/api`;
  }
  
  // Fallback: construct from port if available
  const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000';
  
  // Auto-detect from hostname
  const hostname = window.location.hostname.toLowerCase();
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    return `http://localhost:${port}/api`;
  } else if (hostname.includes('tagkpitest')) {
    return 'https://tagkpitest-api.xerago.com/api';
  } else if (hostname.includes('tagkpidev')) {
    return 'https://tagkpidev-api.xerago.com/api';
  }
  return 'https://tagkpitest-api.xerago.com/api';
};

const NewLogin = () => {
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [loginError, setLoginError] = useState('');
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    rememberMe: false
  });

  // Simple replaceHistory function - no hook needed
  const replaceHistory = useCallback((path: string) => {
    if (typeof window !== 'undefined') {
      window.history.replaceState(null, '', path);
    }
  }, []);

  // Icons are now inline SVGs - no need to defer rendering
  // This eliminates the lucide-react bundle completely from login page

  // Defer auth check aggressively to avoid blocking initial render
  useEffect(() => {
    let cleanup: (() => void) | undefined;
    
    const checkAuth = () => {
      const authToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
      if (authToken) {
        navigate('/');
        return;
      }

      // Handle browser back button - prevent going back to login if authenticated
      const handlePopState = () => {
        const currentAuthToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
        if (currentAuthToken) {
          window.history.pushState(null, '', '/');
          navigate('/');
        }
      };

      window.addEventListener('popstate', handlePopState);
      cleanup = () => window.removeEventListener('popstate', handlePopState);
    };

    // Aggressively defer to avoid blocking - use multiple layers of deferral
    if (typeof window !== 'undefined') {
      // First defer with requestAnimationFrame, then scheduler
      requestAnimationFrame(() => {
        if ('scheduler' in window && 'postTask' in (window as any).scheduler) {
          const task = (window as any).scheduler.postTask(checkAuth, { priority: 'background' });
          return () => {
            task.abort?.();
            cleanup?.();
          };
        } else if ('requestIdleCallback' in window) {
          const idleId = window.requestIdleCallback(checkAuth, { timeout: 500 });
          return () => {
            window.cancelIdleCallback(idleId);
            cleanup?.();
          };
        } else {
          // Multiple setTimeout layers to break up task
          setTimeout(() => {
            setTimeout(checkAuth, 0);
          }, 0);
          return cleanup;
        }
      });
    }
    
    return cleanup;
  }, [navigate]);

  // Memoize handlers to prevent unnecessary re-renders
  // Use functional updates to avoid dependency on loginError
  const handleChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value, type, checked } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value
    }));
    
    // Clear error when typing - use functional update
    setLoginError(prev => prev ? '' : prev);
  }, []);

  const togglePasswordVisibility = useCallback(() => {
    setShowPassword(prev => !prev);
  }, []);

  // Memoize API URL to prevent re-computation
  const apiUrl = useMemo(() => getApiUrl(), []);

  const handleSubmit = useCallback(async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError('');

    // Basic client-side validation to avoid backend 422 and React error
    if (!formData.username && !formData.password) {
      setLoginError('Enter email and password to sign in.');
      return;
    }
    if (!formData.username) {
      setLoginError('Enter your email to sign in.');
      return;
    }
    if (!formData.password) {
      setLoginError('Enter your password to sign in.');
      return;
    }
    
    try {
      // Call the backend login API
      const response = await fetch(`${apiUrl}/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          email: formData.username, // Using username field as email
          password: formData.password
        })
      });

      if (response.ok) {
        const userData = await response.json();
        
        // Store auth in sessionStorage for security
        const sessionToken = `auth-token-${Date.now()}`;
        sessionStorage.setItem('authToken', sessionToken);
        sessionStorage.setItem('user', JSON.stringify({
          id: userData.id,
          name: userData.name,
          email: userData.email,
          role: userData.role
        }));
        sessionStorage.setItem('loginTime', new Date().toISOString());
        
        // Set session expiry (8 hours)
        const expiryTime = new Date();
        expiryTime.setHours(expiryTime.getHours() + 8);
        sessionStorage.setItem('sessionExpiry', expiryTime.toISOString());
        
        // Only use localStorage if "remember me" is checked
        if (formData.rememberMe) {
          localStorage.setItem('authToken', sessionToken);
          localStorage.setItem('user', JSON.stringify({
            id: userData.id,
            name: userData.name,
            email: userData.email,
            role: userData.role
          }));
        }
        
        // Prevent back navigation by replacing history entry
        replaceHistory('/');
        
        // Redirect to dashboard
        navigate('/');
      } else {
        const errorData = await response.json().catch(() => ({}));
        setLoginError(errorData.detail || 'Invalid email or password');
      }
    } catch (error) {
      console.error('Login error:', error);
      setLoginError('Network error. Please try again.');
    }
  }, [formData, replaceHistory, navigate, apiUrl]);

  return (
    <div className="min-h-screen flex">
      {/* Left Panel - Branding */}
      <div className="hidden lg:flex lg:w-1/2 bg-gradient-to-br from-green-50 to-green-100 justify-center items-center">
        <div className="text-center px-8 max-w-md">
          {/* Logo - Using regular img for maximum control and performance */}
          {/* Explicitly prevent Next.js from optimizing this image */}
          <div className="mb-0" data-logo-container>
            <img
              src="/tagkpi_logo.png"
              alt="TagKPI Logo"
              width={250}
              height={125}
              loading="eager"
              decoding="async"
              className="mx-auto"
              style={{ 
                color: 'transparent',
                display: 'block',
                maxWidth: '100%',
                height: 'auto'
              }}
            />
          </div>
          
          {/* Branding Text */}
          <p className="text-lg text-gray-700 leading-relaxed text-center mt-4 whitespace-nowrap -ml-8">
            Automate and Optimize Digital Analytics Implementation
          </p>
        </div>
      </div>
      
      {/* Right Panel - Login Form */}
      <div className="w-full lg:w-1/2 flex items-center justify-center p-8 bg-white">
        <div className="w-full max-w-md">
          {/* Form Header */}
          <div className="mb-8">
            <h2 className="text-lg font-semibold text-gray-800 mb-4">
              Enter your credentials to access your account
            </h2>
          </div>
          
          {loginError && (
            <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded-lg mb-6">
              {loginError}
            </div>
          )}
          
          <form onSubmit={handleSubmit} className="space-y-4 text-left" noValidate>
            {/* Email Field */}
            <div>
              <label htmlFor="username" className="block text-sm font-medium text-gray-900 mb-1">
                Email
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <UserIcon className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  type="email"
                  id="username"
                  name="username"
                  placeholder="Enter your email"
                  className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent"
                  value={formData.username}
                  onChange={handleChange}
                />
              </div>
            </div>
            
            {/* Password Field */}
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-900 mb-1">
                Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <LockIcon className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  type={showPassword ? "text" : "password"}
                  id="password"
                  name="password"
                  placeholder="Enter your password"
                  className="w-full pl-10 pr-12 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent"
                  value={formData.password}
                  onChange={handleChange}
                />
                <button
                  type="button"
                  onClick={togglePasswordVisibility}
                  className="absolute inset-y-0 right-0 pr-3 flex items-center"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? (
                    <EyeOffIcon className="h-5 w-5 text-gray-400 hover:text-gray-600" />
                  ) : (
                    <EyeIcon className="h-5 w-5 text-gray-400 hover:text-gray-600" />
                  )}
                </button>
              </div>
            </div>
            
            {/* Remember Me and Forgot Password */}
            <div className="flex items-center justify-between text-center">
              <div className="flex items-center">
                <input
                  type="checkbox"
                  id="rememberMe"
                  name="rememberMe"
                  className="h-4 w-4 text-green-600 focus:ring-green-500 border-gray-300 rounded"
                  checked={formData.rememberMe}
                  onChange={handleChange}
                />
                <label htmlFor="rememberMe" className="ml-2 block text-sm text-gray-900">
                  Remember me
                </label>
              </div>
              <div className="text-sm">
                <button 
                  type="button" 
                  className="text-gray-700 hover:text-green-700 transition-colors font-medium"
                >
                  Forgot password?
                </button>
              </div>
            </div>
            
            {/* Sign In Button */}
            <div>
              <button
                type="submit"
                className="w-full bg-green-600 text-white py-2 px-4 rounded-lg hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 transition-colors flex items-center justify-center"
              >
                Sign in
                <svg className="ml-2 h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
              </button>
            </div>
            
            {/* Separator */}
            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-gray-300" />
              </div>
              <div className="relative flex justify-center text-sm">
                <span className="px-2 bg-white text-gray-700 font-medium">OR CONTINUE WITH</span>
              </div>
            </div>
            
            {/* SSO Button */}
            <div>
              <button
                type="button"
                className="w-full bg-blue-800 text-white py-2 px-4 rounded-lg hover:bg-blue-900 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 transition-colors flex items-center justify-center"
              >
                <CheckIcon className="mr-2 h-4 w-4" />
                SSO
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

export default NewLogin;
