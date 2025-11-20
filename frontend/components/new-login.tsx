"use client"

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Eye, EyeOff, User, Lock, Check } from 'lucide-react';
import { useReplaceHistory } from '@/hooks/usePreventBackNavigation';
import { API_CONFIG } from '@/lib/api-config';

const NewLogin = () => {
  const router = useRouter();
  const { replaceHistory } = useReplaceHistory();
  const [showPassword, setShowPassword] = useState(false);
  const [loginError, setLoginError] = useState('');
  const logoRef = React.useRef<HTMLImageElement>(null);
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    rememberMe: false
  });

  // Force eager loading of logo image
  useEffect(() => {
    if (logoRef.current) {
      // Explicitly set loading to eager and remove any Next.js attributes
      logoRef.current.loading = 'eager';
      logoRef.current.setAttribute('fetchpriority', 'high');
      logoRef.current.setAttribute('decoding', 'sync');
      // Remove Next.js image optimization attributes if present
      logoRef.current.removeAttribute('data-nimg');
      logoRef.current.removeAttribute('data-next-image');
    }
  }, []);

  // Check if already logged in and handle back navigation
  useEffect(() => {
    const authToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
    if (authToken) {
      router.push('/');
      return;
    }

    // Handle browser back button - prevent going back to login if authenticated
    const handlePopState = (event: PopStateEvent) => {
      const currentAuthToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
      if (currentAuthToken) {
        // User is authenticated, prevent going back to login
        window.history.pushState(null, '', '/');
        router.push('/');
      }
    };

    // Add popstate listener
    window.addEventListener('popstate', handlePopState);

    // Cleanup listener on unmount
    return () => {
      window.removeEventListener('popstate', handlePopState);
    };
  }, [router]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value, type, checked } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value
    }));
    
    // Clear error when typing
    if (loginError) {
      setLoginError('');
    }
  };

  const togglePasswordVisibility = () => {
    setShowPassword(!showPassword);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError('');
    
    try {
      // Call the backend login API
      const response = await fetch(`${API_CONFIG.BASE_URL}/login`, {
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
        router.push('/');
      } else {
        const errorData = await response.json().catch(() => ({}));
        setLoginError(errorData.detail || 'Invalid email or password');
      }
    } catch (error) {
      console.error('Login error:', error);
      setLoginError('Network error. Please try again.');
    }
  };

  return (
    <div className="min-h-screen flex">
      {/* Left Panel - Branding */}
      <div className="hidden lg:flex lg:w-1/2 bg-gradient-to-br from-green-50 to-green-100 justify-center items-center">
        <div className="text-center px-8 max-w-md">
          {/* Logo - Using regular img for maximum control and performance */}
          {/* Explicitly prevent Next.js from optimizing this image */}
          <div className="mb-0" data-logo-container>
            <img
              ref={logoRef}
              src="/tagkpi_logo.png"
              alt="TagKPI Logo"
              width={250}
              height={125}
              loading="eager"
              fetchPriority="high"
              decoding="sync"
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
          <p className="text-lg text-gray-700 leading-relaxed text-center -mt-1">
             Automate and Optimize Digital Analytics Implementation          </p>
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
          
          <form onSubmit={handleSubmit} className="space-y-4 text-left">
            {/* Email Field */}
            <div>
              <label htmlFor="username" className="block text-sm font-medium text-gray-900 mb-1">
                Email
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <User className="h-5 w-5 text-gray-400" />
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
                  <Lock className="h-5 w-5 text-gray-400" />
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
                    <EyeOff className="h-5 w-5 text-gray-400 hover:text-gray-600" />
                  ) : (
                    <Eye className="h-5 w-5 text-gray-400 hover:text-gray-600" />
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
                <Check className="mr-2 h-4 w-4" />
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
