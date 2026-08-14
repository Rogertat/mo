/** @type {import('jest').Config} */
module.exports = {
  setupFilesAfterEnv: ['<rootDir>/jest.setup.js'],
  testEnvironment: 'jest-environment-jsdom',
  testMatch: [
    '**/tests/**/*.{test,spec}.{js,jsx,ts,tsx}',
    '**/__tests__/**/*.{js,jsx,ts,tsx}',
  ],
  transform: {
    '^.+\\.(ts|tsx)$': ['ts-jest', {
      tsconfig: '<rootDir>/tsconfig.jest.json',
      isolatedModules: true,
      diagnostics: false,
    }],
  },
  moduleNameMapper: {
    '^@/lib/api-config$': '<rootDir>/tests/__mocks__/api-config.ts',
    '^@/lib/heal-proof-policy$': '<rootDir>/tests/__mocks__/heal-proof-policy.ts',
    '^@/lib/approval-mode-vite-env$': '<rootDir>/tests/__mocks__/approval-mode-vite-env.ts',
    // lib/api/*.ts reach api-config relatively; without this they pull the real
    // module, whose Vite `import.meta.env` jest cannot parse.
    '^\\.\\./api-config$': '<rootDir>/tests/__mocks__/api-config.ts',
    '^@/(.*)$': '<rootDir>/$1',
    '\\.(css|less|sass|scss)$': '<rootDir>/tests/__mocks__/styleMock.js',
  },
  collectCoverageFrom: [
    'src/**/*.{js,jsx,ts,tsx}',
    'app/**/*.{js,jsx,ts,tsx}',
    'components/**/*.{js,jsx,ts,tsx}',
    'lib/**/*.{js,jsx,ts,tsx}',
    'hooks/**/*.{js,jsx,ts,tsx}',
    'services/**/*.{js,jsx,ts,tsx}',
    'utils/**/*.{js,jsx,ts,tsx}',
    '!**/*.d.ts',
    '!**/node_modules/**',
    '!**/dist/**',
    '!**/coverage/**',
    '!**/*.config.{js,ts}',
  ],
  coverageDirectory: 'coverage',
  coverageReporters: ['text', 'lcov', 'cobertura'],
  coverageThreshold: {
    global: {
      branches: 75,
      functions: 80,
      lines: 80,
      statements: 80,
    },
  },
}

