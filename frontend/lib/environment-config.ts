// Comprehensive Environment Configuration System
// This file handles all environment-based API domain calls

export type Environment = 'local' | 'development' | 'test' | 'production';

export interface EnvironmentConfig {
  apiUrl: string;
  pythonApiUrl: string;
  backendDomain: string;
  name: string;
  description: string;
}

// Environment-specific configurations
export const ENVIRONMENT_CONFIGS: Record<Environment, EnvironmentConfig> = {
  local: {
    apiUrl: 'http://localhost:8000/api',
    pythonApiUrl: 'http://localhost:8000',
    backendDomain: 'localhost:8000',
    name: 'Local Development',
    description: 'Local development environment'
  },
  development: {
    apiUrl: 'https://devxelera-api.xerago.com/api',
    pythonApiUrl: 'https://devxelera-api.xerago.com',
    backendDomain: 'devxelera-api.xerago.com',
    name: 'Development',
    description: 'Development environment'
  },
  test: {
    apiUrl: 'https://testxelera-api.xerago.com/api',
    pythonApiUrl: 'https://testxelera-api.xerago.com',
    backendDomain: 'testxelera-api.xerago.com',
    name: 'Test',
    description: 'Test environment'
  },
  production: {
    apiUrl: 'https://xelera-api.xerago.com/api',
    pythonApiUrl: 'https://xelera-api.xerago.com',
    backendDomain: 'xelera-api.xerago.com',
    name: 'Production',
    description: 'Production environment'
  }
};

// Environment detection with comprehensive logic
export const detectEnvironment = (): Environment => {
  // 1. Check explicit environment variable (highest priority)
  const envVar = process.env.NEXT_PUBLIC_APP_ENVIRONMENT?.toLowerCase();
  if (envVar && envVar in ENVIRONMENT_CONFIGS) {
    console.log(`🏷️ Environment detected from NEXT_PUBLIC_APP_ENVIRONMENT: ${envVar}`);
    return envVar as Environment;
  }

  // 2. Check explicit API URL override
  const explicitApiUrl = process.env.NEXT_PUBLIC_API_URL;
  if (explicitApiUrl) {
    console.log(`🔧 Explicit API URL detected: ${explicitApiUrl}`);
    // Determine environment based on URL
    if (explicitApiUrl.includes('localhost') || explicitApiUrl.includes('127.0.0.1')) {
      return 'local';
    } else if (explicitApiUrl.includes('devxelera')) {
      return 'development';
    } else if (explicitApiUrl.includes('testxelera')) {
      return 'test';
    } else if (explicitApiUrl.includes('xelera')) {
      return 'production';
    }
  }

  // 3. Client-side hostname detection
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname.toLowerCase();
    const port = window.location.port;
    
    console.log(`🌐 Detecting environment from hostname: ${hostname}:${port}`);
    
    // Local development detection
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      // Check for common development ports
      if (port && (parseInt(port) >= 3000 && parseInt(port) <= 3009)) {
        console.log(`🏠 Local development detected on port ${port}`);
        return 'local';
      }
      return 'local';
    }
    
    // Environment-specific hostname detection
    if (hostname.includes('devxelera') || hostname.includes('dev-xelera')) {
      return 'development';
    } else if (hostname.includes('testxelera') || hostname.includes('test-xelera')) {
      return 'test';
    } else if (hostname.includes('xelera') && !hostname.includes('dev') && !hostname.includes('test')) {
      return 'production';
    }
  }

  // 4. Default fallback
  console.log(`🔄 Defaulting to local environment`);
  return 'local';
};

// Get environment configuration
export const getEnvironmentConfig = (): EnvironmentConfig => {
  const environment = detectEnvironment();
  const config = ENVIRONMENT_CONFIGS[environment];
  
  if (typeof window !== 'undefined') {
    console.log(`🔧 Using ${config.name} environment configuration`);
    console.log(`📡 API URL: ${config.apiUrl}`);
    console.log(`🐍 Python API URL: ${config.pythonApiUrl}`);
    console.log(`🌐 Backend Domain: ${config.backendDomain}`);
  }
  
  return config;
};

// Get API URL with environment-specific overrides
export const getApiUrl = (): string => {
  // Always prioritize explicit environment variable
  const explicitApiUrl = process.env.NEXT_PUBLIC_API_URL;
  if (explicitApiUrl) {
    if (typeof window !== 'undefined') {
      console.log(`🔧 Using explicit API URL from environment: ${explicitApiUrl}`);
    }
    return explicitApiUrl;
  }
  
  // For server-side rendering, default to local development
  if (typeof window === 'undefined') {
    return 'http://localhost:8000/api';
  }
  
  // Use environment-specific configuration for client-side
  const config = getEnvironmentConfig();
  return config.apiUrl;
};

// Get Python API URL with environment-specific overrides
export const getPythonApiUrl = (): string => {
  // Always prioritize explicit environment variable
  const explicitPythonApiUrl = process.env.NEXT_PUBLIC_PYTHON_API_URL;
  if (explicitPythonApiUrl) {
    if (typeof window !== 'undefined') {
      console.log(`🐍 Using explicit Python API URL from environment: ${explicitPythonApiUrl}`);
    }
    return explicitPythonApiUrl;
  }
  
  // For server-side rendering, default to local development
  if (typeof window === 'undefined') {
    return 'http://localhost:8000';
  }
  
  // Use environment-specific configuration for client-side
  const config = getEnvironmentConfig();
  return config.pythonApiUrl;
};

// Get backend domain
export const getBackendDomain = (): string => {
  const config = getEnvironmentConfig();
  return config.backendDomain;
};

// Environment information for debugging
export const getEnvironmentInfo = () => {
  const environment = detectEnvironment();
  const config = ENVIRONMENT_CONFIGS[environment];
  
  return {
    environment,
    config,
    detectedFrom: typeof window !== 'undefined' ? 'hostname' : 'server-side',
    hostname: typeof window !== 'undefined' ? window.location.hostname : 'N/A',
    port: typeof window !== 'undefined' ? window.location.port : 'N/A',
    envVars: {
      NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || 'not set',
      NEXT_PUBLIC_PYTHON_API_URL: process.env.NEXT_PUBLIC_PYTHON_API_URL || 'not set',
      NEXT_PUBLIC_APP_ENVIRONMENT: process.env.NEXT_PUBLIC_APP_ENVIRONMENT || 'not set'
    }
  };
};

// Validate environment configuration
export const validateEnvironmentConfig = (): boolean => {
  try {
    const config = getEnvironmentConfig();
    const apiUrl = getApiUrl();
    const pythonApiUrl = getPythonApiUrl();
    
    console.log('✅ Environment configuration validation:');
    console.log(`   Environment: ${config.name}`);
    console.log(`   API URL: ${apiUrl}`);
    console.log(`   Python API URL: ${pythonApiUrl}`);
    console.log(`   Backend Domain: ${config.backendDomain}`);
    
    return true;
  } catch (error) {
    console.error('❌ Environment configuration validation failed:', error);
    return false;
  }
};

// Export default configuration
export const API_CONFIG = {
  BASE_URL: getApiUrl(),
  PYTHON_API_URL: getPythonApiUrl(),
  BACKEND_DOMAIN: getBackendDomain(),
  ENVIRONMENT: detectEnvironment(),
  TIMEOUT: 10000,
  HEADERS: {
    'Content-Type': 'application/json',
  }
};
