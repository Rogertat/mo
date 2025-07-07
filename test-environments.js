#!/usr/bin/env node

/**
 * Environment Testing Script
 * Tests API connectivity across all configured environments
 */

const https = require('https');
const http = require('http');

// Environment configurations
const ENVIRONMENTS = {
  local: {
    name: 'Local Development',
    apiUrl: 'http://localhost:8000',
    protocol: 'http'
  },
  development: {
    name: 'Development',
    apiUrl: 'https://devxelera-api.xerago.com',
    protocol: 'https'
  },
  test: {
    name: 'Test',
    apiUrl: 'https://testxelera-api.xerago.com',
    protocol: 'https'
  },
  production: {
    name: 'Production',
    apiUrl: 'https://xelera-api.xerago.com',
    protocol: 'https'
  }
};

// Test endpoints
const TEST_ENDPOINTS = [
  '/health',
  '/api/validation/status',
  '/docs'
];

/**
 * Test a single endpoint
 */
function testEndpoint(environment, endpoint) {
  return new Promise((resolve) => {
    const config = ENVIRONMENTS[environment];
    const url = new URL(endpoint, config.apiUrl);
    const client = config.protocol === 'https' ? https : http;
    
    const options = {
      hostname: url.hostname,
      port: url.port || (config.protocol === 'https' ? 443 : 80),
      path: url.pathname + url.search,
      method: 'GET',
      timeout: 5000,
      headers: {
        'User-Agent': 'Environment-Test-Script/1.0'
      }
    };

    const req = client.request(options, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        resolve({
          environment,
          endpoint,
          status: res.statusCode,
          success: res.statusCode >= 200 && res.statusCode < 400,
          message: `${res.statusCode} ${res.statusMessage}`,
          responseSize: data.length
        });
      });
    });

    req.on('error', (error) => {
      resolve({
        environment,
        endpoint,
        status: 0,
        success: false,
        message: error.message,
        error: error.code
      });
    });

    req.on('timeout', () => {
      req.destroy();
      resolve({
        environment,
        endpoint,
        status: 0,
        success: false,
        message: 'Request timeout'
      });
    });

    req.end();
  });
}

/**
 * Test all environments
 */
async function testAllEnvironments() {
  console.log('🔧 Testing API endpoints across all environments...\n');
  
  const results = {};
  
  for (const [envKey, envConfig] of Object.entries(ENVIRONMENTS)) {
    console.log(`\n📡 Testing ${envConfig.name} (${envConfig.apiUrl})`);
    console.log('─'.repeat(60));
    
    results[envKey] = {};
    
    for (const endpoint of TEST_ENDPOINTS) {
      process.stdout.write(`  ${endpoint.padEnd(25)} ... `);
      
      const result = await testEndpoint(envKey, endpoint);
      results[envKey][endpoint] = result;
      
      if (result.success) {
        console.log(`✅ ${result.status} (${result.responseSize}B)`);
      } else {
        console.log(`❌ ${result.message}`);
      }
    }
  }
  
  // Summary
  console.log('\n' + '='.repeat(80));
  console.log('📊 SUMMARY');
  console.log('='.repeat(80));
  
  for (const [envKey, envConfig] of Object.entries(ENVIRONMENTS)) {
    const envResults = results[envKey];
    const totalTests = Object.keys(envResults).length;
    const successfulTests = Object.values(envResults).filter(r => r.success).length;
    const successRate = Math.round((successfulTests / totalTests) * 100);
    
    const status = successRate === 100 ? '✅' : 
                   successRate >= 50 ? '⚠️ ' : '❌';
    
    console.log(`${status} ${envConfig.name.padEnd(20)} ${successfulTests}/${totalTests} (${successRate}%)`);
  }
  
  // Validation service specific test
  console.log('\n🔍 Python Validation Service Status:');
  console.log('─'.repeat(40));
  
  for (const [envKey, envConfig] of Object.entries(ENVIRONMENTS)) {
    const validationResult = results[envKey]['/api/validation/status'];
    if (validationResult) {
      const status = validationResult.success ? '✅ Available' : '❌ Unavailable';
      console.log(`  ${envConfig.name.padEnd(15)} ${status}`);
    }
  }
  
  console.log('\n💡 For local development, make sure to run:');
  console.log('   cd backend && python start_backend.py');
  console.log('\n🔧 To fix frontend connection issues:');
  console.log('   1. Copy frontend/env.example to frontend/.env.local');
  console.log('   2. Uncomment the LOCAL DEVELOPMENT section');
  console.log('   3. Restart your frontend development server');
}

// Run the tests
testAllEnvironments().catch(console.error); 