const fs = require('fs');
const path = require('path');

// Ensure coverage directory exists
const coverageDir = path.join(__dirname, '..', 'coverage');
if (!fs.existsSync(coverageDir)) {
  fs.mkdirSync(coverageDir, { recursive: true });
}

// Check for cobertura-coverage.xml and rename to coverage.xml
const coberturaPath = path.join(coverageDir, 'cobertura-coverage.xml');
const coverageXmlPath = path.join(coverageDir, 'coverage.xml');

if (fs.existsSync(coberturaPath)) {
  fs.copyFileSync(coberturaPath, coverageXmlPath);
  console.log('✓ Coverage XML generated at coverage/coverage.xml');
} else {
  console.warn('⚠ Warning: cobertura-coverage.xml not found. Coverage may not have been generated.');
}

