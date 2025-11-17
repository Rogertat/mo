#!/usr/bin/env node

/**
 * Diagnostic script to verify chunk error fixes are properly configured
 * Run this before/after deployment to ensure everything is set up correctly
 * 
 * Usage: node scripts/verify-chunk-config.js
 */

const fs = require('fs')
const path = require('path')

console.log('🔍 Verifying Chunk Error Fix Configuration...\n')

let hasErrors = false
let hasWarnings = false

// Check 1: Environment variable
console.log('1️⃣ Checking environment variable...')
const envVar = process.env.NEXT_PUBLIC_APP_ENVIRONMENT
const nodeEnv = process.env.NODE_ENV

if (!envVar && nodeEnv !== 'development') {
  console.warn('⚠️  WARNING: NEXT_PUBLIC_APP_ENVIRONMENT is not set')
  console.warn('   This means chunks will use production caching (aggressive)')
  console.warn('   For dev/test: Set NEXT_PUBLIC_APP_ENVIRONMENT=development or test')
  hasWarnings = true
} else {
  console.log(`✅ Environment variable: ${envVar || nodeEnv}`)
  if (envVar === 'development' || envVar === 'test') {
    console.log('   → Chunks will use NO-CACHE strategy (correct for dev/test)')
  } else if (envVar === 'production' || !envVar) {
    console.log('   → Chunks will use AGGRESSIVE caching (correct for production)')
  }
}

// Check 2: next.config.mjs exists and has correct configuration
console.log('\n2️⃣ Checking next.config.mjs...')
const configPath = path.join(__dirname, '../next.config.mjs')
if (fs.existsSync(configPath)) {
  const configContent = fs.readFileSync(configPath, 'utf8')
  
  const checks = {
    'Environment detection': /NEXT_PUBLIC_APP_ENVIRONMENT.*development|test/i.test(configContent),
    'Chunk cache control': /chunkCacheControl/i.test(configContent),
    'CDN headers': /CDN-Cache-Control/i.test(configContent),
    'Build manifest no-cache': /buildManifest/i.test(configContent) && /no-store/i.test(configContent),
    'Runtime chunk no-cache': /runtime\.js/i.test(configContent) && /no-store/i.test(configContent),
  }
  
  Object.entries(checks).forEach(([check, passed]) => {
    if (passed) {
      console.log(`   ✅ ${check}`)
    } else {
      console.error(`   ❌ ${check} - MISSING`)
      hasErrors = true
    }
  })
} else {
  console.error('   ❌ next.config.mjs not found')
  hasErrors = true
}

// Check 3: Chunk error handler exists
console.log('\n3️⃣ Checking chunk error handler...')
const handlerPath = path.join(__dirname, '../components/chunk-error-handler.tsx')
if (fs.existsSync(handlerPath)) {
  const handlerContent = fs.readFileSync(handlerPath, 'utf8')
  const hasRetry = /MAX_RELOAD_ATTEMPTS/i.test(handlerContent)
  const hasErrorUI = /chunk-error-overlay/i.test(handlerContent)
  const hasWebpackIntercept = /interceptWebpackChunkLoading/i.test(handlerContent)
  
  if (hasRetry && hasErrorUI && hasWebpackIntercept) {
    console.log('   ✅ Chunk error handler properly configured')
  } else {
    console.warn('   ⚠️  Chunk error handler may be missing some features')
    hasWarnings = true
  }
} else {
  console.error('   ❌ chunk-error-handler.tsx not found')
  hasErrors = true
}

// Check 4: Dynamic import utilities exist
console.log('\n4️⃣ Checking dynamic import utilities...')
const dynamicImportPath = path.join(__dirname, '../utils/dynamic-import-with-retry.ts')
const retryImportPath = path.join(__dirname, '../utils/retry-dynamic-import.ts')

if (fs.existsSync(dynamicImportPath) && fs.existsSync(retryImportPath)) {
  console.log('   ✅ Dynamic import utilities exist')
} else {
  console.error('   ❌ Dynamic import utilities missing')
  hasErrors = true
}

// Check 5: Layout has webpack interceptor
console.log('\n5️⃣ Checking layout.tsx for webpack interceptor...')
const layoutPath = path.join(__dirname, '../app/layout.tsx')
if (fs.existsSync(layoutPath)) {
  const layoutContent = fs.readFileSync(layoutPath, 'utf8')
  if (layoutContent.includes('webpack-chunk-interceptor') || 
      layoutContent.includes('__webpack_require__')) {
    console.log('   ✅ Webpack interceptor script found')
  } else {
    console.warn('   ⚠️  Webpack interceptor script may be missing')
    hasWarnings = true
  }
} else {
  console.error('   ❌ layout.tsx not found')
  hasErrors = true
}

// Check 6: Pages using dynamic imports
console.log('\n6️⃣ Checking pages for dynamic imports...')
const auditPagePath = path.join(__dirname, '../app/audit/page.tsx')
const xrapperPagePath = path.join(__dirname, '../app/xrapper/page.tsx')

const pagesChecked = []
if (fs.existsSync(auditPagePath)) {
  const auditContent = fs.readFileSync(auditPagePath, 'utf8')
  if (auditContent.includes('dynamicWithRetry')) {
    console.log('   ✅ audit/page.tsx uses dynamic imports')
    pagesChecked.push('audit')
  } else {
    console.warn('   ⚠️  audit/page.tsx may not be using dynamic imports')
    hasWarnings = true
  }
}

if (fs.existsSync(xrapperPagePath)) {
  const xrapperContent = fs.readFileSync(xrapperPagePath, 'utf8')
  if (xrapperContent.includes('dynamicWithRetry')) {
    console.log('   ✅ xrapper/page.tsx uses dynamic imports')
    pagesChecked.push('xrapper')
  } else {
    console.warn('   ⚠️  xrapper/page.tsx may not be using dynamic imports')
    hasWarnings = true
  }
}

// Summary
console.log('\n' + '='.repeat(60))
console.log('📊 Summary:')
if (hasErrors) {
  console.error('❌ ERRORS FOUND - Configuration needs to be fixed')
  process.exit(1)
} else if (hasWarnings) {
  console.warn('⚠️  WARNINGS FOUND - Review recommended')
  console.log('\n💡 Recommendations:')
  if (!envVar && nodeEnv !== 'development') {
    console.log('   - Set NEXT_PUBLIC_APP_ENVIRONMENT=development for dev/test')
  }
  process.exit(0)
} else {
  console.log('✅ All checks passed! Configuration looks good.')
  console.log('\n💡 Next steps:')
  console.log('   1. Ensure NEXT_PUBLIC_APP_ENVIRONMENT is set in deployment')
  console.log('   2. Purge CDN cache after deployment')
  console.log('   3. Verify cache headers in browser DevTools')
  process.exit(0)
}

