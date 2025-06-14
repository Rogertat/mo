import React, { useState, useEffect } from 'react';
import { useNavigate } from '@tanstack/react-router';
import { z } from 'zod';

const loginSchema = z.object({
  email: z.string().email('Please enter a valid email address'),
  password: z.string().min(6, 'Password must be at least 6 characters'),
  rememberMe: z.boolean().optional(),
});

const Login = () => {
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [loginError, setLoginError] = useState('');
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    rememberMe: false
  });
  const [errors, setErrors] = useState({});

  // Check if already logged in
  useEffect(() => {
    const authToken = localStorage.getItem('authToken');
    if (authToken) {
      navigate({ to: '/dashboard' });
    }
  }, [navigate]);

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value
    }));

    // Clear error when typing
    if (errors[name]) {
      setErrors(prev => ({ ...prev, [name]: '' }));
    }
  };

  const togglePasswordVisibility = () => {
    setShowPassword(!showPassword);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    setLoginError('');
    
    try {
      // Validate with Zod
      loginSchema.parse(formData);
      
      // Static login check - in a real app, this would be an API call
      if (formData.email === 'sdr@xerago.com' && formData.password === '123456') {
        // Store auth in localStorage
        localStorage.setItem('authToken', 'demo-token-123456');
        localStorage.setItem('user', JSON.stringify({
          name: 'Admin',
          email: formData.email,
          role: 'admin'
        }));
        
        // Store in sessionStorage if not "remember me"
        if (!formData.rememberMe) {
          sessionStorage.setItem('authToken', 'demo-token-123456');
        }
        
        // Redirect to dashboard
        navigate({ to: '/' });
      } else if (formData.email === 'francis@xerago.com' && formData.password === 'Francis@123') {
        // Store auth in localStorage
        localStorage.setItem('authToken', 'demo-token-789012');
        localStorage.setItem('user', JSON.stringify({
          name: 'Francis',
          email: formData.email,
          role: 'user'
        }));
        
        
        // Store in sessionStorage if not "remember me"
        if (!formData.rememberMe) {
          sessionStorage.setItem('authToken', 'demo-token-789012');
        }
        
        // Redirect to dashboard
        navigate({ to: '/' });
      } else {
        setLoginError('Invalid email or password');
      }
    } catch (error) {
      console.error('Validation error:', error);
      
      // Set form errors
      if (error.errors) {
        const newErrors = {};
        error.errors.forEach(err => {
          const path = err.path[0];
          newErrors[path] = err.message;
        });
        setErrors(newErrors);
      }
    }
  };

  return (
    <div className="flex min-h-screen">
      {/* Left Panel - Blue Background */}
      <div className="hidden md:flex md:w-1/2 bg-indigo-800 justify-center items-center">
        <div className="text-white text-4xl font-bold px-10">
          Xelera
        </div>
      </div>
      
      {/* Right Panel - Login Form */}
      <div className="w-full md:w-1/2 flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <h1 className="text-3xl font-bold text-gray-800 mb-10">Welcome back</h1>
          
          {loginError && (
            <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded mb-4">
              {loginError}
            </div>
          )}
          
          <form onSubmit={handleSubmit} className="space-y-6">
            {/* Email Field */}
            <div>
              <input
                type="email"
                name="email"
                placeholder="E-mail"
                className="w-full px-4 py-3 border rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500"
                value={formData.email}
                onChange={handleChange}
              />
              {errors.email && (
                <div className="text-red-500 text-sm mt-1">
                  {errors.email}
                </div>
              )}
            </div>
            
            {/* Password Field */}
            <div>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  name="password"
                  placeholder="Password"
                  className="w-full px-4 py-3 border rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500"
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
    <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21" />
    </svg>
  ) : (
    <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
    </svg>
  )}
</button>

              </div>
              {errors.password && (
                <div className="text-red-500 text-sm mt-1">
                  {errors.password}
                </div>
              )}
            </div>
            
            {/* Remember Me and Forgot Password */}
            <div className="flex items-center justify-between">
              <div className="flex items-center">
                <input
                  type="checkbox"
                  id="rememberMe"
                  name="rememberMe"
                  className="h-4 w-4 text-indigo-600 focus:ring-indigo-500 border-gray-300 rounded"
                  checked={formData.rememberMe}
                  onChange={handleChange}
                />
                <label htmlFor="rememberMe" className="ml-2 block text-sm text-gray-700">
                  Remember me
                </label>
              </div>
              <div className="text-sm">
                <a href="#" className="text-gray-600 hover:text-indigo-500">
                  Forgot password?
                </a>
              </div>
            </div>
            
            {/* Login Button */}
            <div>
            <button
  type="submit"
  className="w-full bg-emerald-600 text-white py-3 px-4 rounded-md hover:bg-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600 focus:ring-offset-2"
>
  Login
</button>

            </div>
          </form>
          
          {/* Divider */}
          {/* <div className="flex items-center justify-center my-8">
            <div className="border-t border-gray-300 flex-grow"></div>
            <div className="mx-4 text-gray-500">Or</div>
            <div className="border-t border-gray-300 flex-grow"></div>
          </div> */}
          
          {/* SSO Login Button (disabled) */}
          {/* <button
            type="button"
            className="w-full flex items-center justify-center py-3 px-4 border border-gray-300 rounded-md shadow-sm bg-white text-gray-700 hover:bg-gray-50 opacity-50 cursor-not-allowed"
            disabled
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-3" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm.75-11.25a.75.75 0 00-1.5 0v2.5h-2.5a.75.75 0 000 1.5h2.5v2.5a.75.75 0 001.5 0v-2.5h2.5a.75.75 0 000-1.5h-2.5v-2.5z" clipRule="evenodd" />
            </svg>
            Login with SSO
          </button> */}
          
          {/* Sign Up Link (Disabled) */}
          <div className="text-center mt-6 text-gray-500">
            Don't have an account? <span className="text-gray-500 cursor-not-allowed">Sign up</span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Login;