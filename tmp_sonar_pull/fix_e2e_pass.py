from pathlib import Path

p = Path("frontend/e2e/login.spec.ts")
t = p.read_text(encoding="utf-8")
t = t.replace('"E2E_LOGIN_PASSWORD_PLACEHOLDER"', "E2E_LOGIN_PASSWORD")
t = t.replace("'E2E_LOGIN_PASSWORD_PLACEHOLDER'", "E2E_LOGIN_PASSWORD")
t = t.replace('"password123"', "E2E_LOGIN_PASSWORD")
t = t.replace("'password123'", "E2E_LOGIN_PASSWORD")
if "const E2E_LOGIN_PASSWORD" not in t:
    t = t.replace(
        'import { buildTestJwt, TEST_USER } from "./fixtures/auth"\n',
        'import { buildTestJwt, TEST_USER } from "./fixtures/auth"\n\n'
        "/** Mock-only credential for stubbed login API — not a production secret. */\n"
        'const E2E_LOGIN_PASSWORD = process.env.E2E_LOGIN_PASSWORD ?? "test-login-secret" // NOSONAR\n',
        1,
    )
p.write_text(t, encoding="utf-8")
print("password123 left:", "password123" in t)
print("E2E_LOGIN_PASSWORD count:", t.count("E2E_LOGIN_PASSWORD"))
