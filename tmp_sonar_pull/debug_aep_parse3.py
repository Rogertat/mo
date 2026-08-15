import importlib.util
import re
from pathlib import Path

spec = importlib.util.spec_from_file_location("fix", "tmp_sonar_pull/fix_s3735.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

text = Path("frontend/components/audit-results-real.tsx").read_text(encoding="utf-8")
idx = text.find("void runAepPostHealVerification")
# Walk to after .then
i = mod.skip_ws(text, idx + 4)
m = re.match(r"[A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*", text[i:])
i = mod.skip_ws(text, i + m.end())
end = mod.consume_call(text, i)
k = mod.skip_ws(text, end)
k += 1  # .
k = mod.skip_ws(text, k)
m = re.match(r"(then|catch|finally)\b", text[k:])
k += m.end()
k = mod.skip_ws(text, k)
end = mod.consume_call(text, k)
print("after then", end)

# .catch
k = mod.skip_ws(text, end)
print("next", repr(text[k : k + 30]))
assert text[k] == "."
k += 1
k = mod.skip_ws(text, k)
m = re.match(r"(then|catch|finally)\b", text[k:])
print("method", m.group(0))
k += m.end()
k = mod.skip_ws(text, k)
print("catch open", repr(text[k : k + 40]))
end2 = mod.consume_call(text, k)
print("catch end", end2)
if end2:
    k = mod.skip_ws(text, end2)
    print("after catch", repr(text[k : k + 40]))
    k += 1
    k = mod.skip_ws(text, k)
    m = re.match(r"(then|catch|finally)\b", text[k:])
    print("method3", m.group(0) if m else None)
    k += m.end()
    k = mod.skip_ws(text, k)
    end3 = mod.consume_call(text, k)
    print("finally end", end3)
