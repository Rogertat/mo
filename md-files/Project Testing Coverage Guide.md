# Project Testing Coverage Guide

## Overview
This guide defines the standard testing and coverage setup for all projects in this repository.

## Project Structure Requirements

### Directory Structure
Every project must have the following structure:
```
project-root/
├── src/              # Source code directory
├── tests/            # Test files directory
├── coverage/         # Coverage reports (generated)
│   └── coverage.xml  # Coverage report in XML format
├── package.json      # Node.js dependencies
├── jest.config.js    # Jest configuration
└── sonar-project.properties  # SonarQube configuration
```

## Testing Framework

### Framework: Jest
- **Framework**: Jest (for Node.js/JavaScript/TypeScript projects)
- **Version**: Latest stable version
- **Installation**: `npm install --save-dev jest @types/jest jest-environment-jsdom`

## Test File Naming Convention

All test files must follow one of these naming patterns:
- `<filename>.test.js`
- `<filename>.test.ts`
- `<filename>.spec.js`
- `<filename>.spec.ts`

**Examples:**
- `utils.js` → `utils.test.js` or `utils.spec.js`
- `api.ts` → `api.test.ts` or `api.spec.ts`

## Code Coverage Configuration

### Coverage Requirements
1. Coverage reports must be generated in XML format
2. Coverage file location: `coverage/coverage.xml`
3. Coverage must be generated automatically on test run
4. Minimum coverage thresholds (recommended):
   - Statements: 80%
   - Branches: 75%
   - Functions: 80%
   - Lines: 80%

### Jest Coverage Configuration
Jest must be configured to:
- Generate coverage reports in XML format
- Output to `coverage/` directory
- Include all source files from `src/`
- Exclude test files and node_modules

## SonarQube Integration

### sonar-project.properties
Every project must include a `sonar-project.properties` file with:
- Project key and name
- Source directory (`src/`)
- Test directory (`tests/`)
- Coverage report path (`coverage/coverage.xml`)
- Language settings

## Setup Steps

### 1. Install Dependencies
```bash
npm install --save-dev jest @types/jest jest-environment-jsdom
```

### 2. Create Directory Structure
```bash
mkdir -p src tests coverage
```

### 3. Configure Jest
Create `jest.config.js` with coverage settings.

### 4. Configure SonarQube
Create `sonar-project.properties` with project settings.

### 5. Add Test Scripts
Add to `package.json`:
- `test`: Run tests
- `test:coverage`: Run tests with coverage
- `test:watch`: Run tests in watch mode

## Commands Reference

### Install Dependencies
```bash
npm install
```

### Run Tests
```bash
npm test
```

### Generate Coverage
```bash
npm run test:coverage
```

### Run Sonar Scanner
```bash
sonar-scanner
```

## Workflow

1. Write source code in `src/` directory
2. Write tests in `tests/` directory following naming convention
3. Run tests: `npm test`
4. Generate coverage: `npm run test:coverage`
5. Coverage XML is automatically created at `coverage/coverage.xml`
6. Run SonarQube scanner: `sonar-scanner`

## Best Practices

1. **Test Organization**: Mirror the `src/` structure in `tests/`
2. **Coverage**: Aim for high coverage but focus on meaningful tests
3. **CI/CD**: Integrate test and coverage generation in CI/CD pipelines
4. **SonarQube**: Run SonarQube scanner after coverage generation
5. **Keep it Simple**: Avoid unnecessary tools and complexity

## Notes

- Coverage XML format is required for SonarQube integration
- Test files should be co-located or in `tests/` directory
- Always verify `coverage/coverage.xml` is generated after running tests
- Update `sonar-project.properties` if project structure changes

