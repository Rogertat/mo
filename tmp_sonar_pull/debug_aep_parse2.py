import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("fix", "tmp_sonar_pull/fix_s3735.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

text = Path("frontend/components/audit-results-real.tsx").read_text(encoding="utf-8")
idx = text.find("void runAepPostHealVerification")
print("parse", mod.parse_call_expr_end(text, idx + 4))

# Compare GTM which worked (already fixed - no void). Try adobe if any void left.
idx2 = text.find("runAdobePostHealVerification")
print("adobe around", repr(text[idx2 - 10 : idx2 + 40]))
print("parse adobe from void?", )
# find void adobe
idx3 = text.find("void runAdobe")
print("void adobe", idx3)
