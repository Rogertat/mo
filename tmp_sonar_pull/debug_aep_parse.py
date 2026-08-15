import importlib.util
import re
from pathlib import Path

spec = importlib.util.spec_from_file_location("fix", "tmp_sonar_pull/fix_s3735.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

text = Path("frontend/components/audit-results-real.tsx").read_text(encoding="utf-8")
idx = text.find("void runAepPostHealVerification")
i = mod.skip_ws(text, idx + 4)
m = re.match(r"[A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*", text[i:])
i = mod.skip_ws(text, i + m.end())
end = mod.consume_call(text, i)
print("call1 end", end)

k = mod.skip_ws(text, end)
assert text[k] == "."
k += 1
k = mod.skip_ws(text, k)
m = re.match(r"(then|catch|finally)\b", text[k:])
print("method", m.group(0))
k += m.end()
k = mod.skip_ws(text, k)
print("then open", repr(text[k : k + 40]))
end2 = mod.consume_call(text, k)
print("then end", end2)
if end2 is None:
    depth = 0
    in_s = None
    esc = False
    j = k
    while j < len(text):
        c = text[j]
        if in_s:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == in_s:
                in_s = None
            j += 1
            continue
        if c in ("'", '"', "`"):
            in_s = c
            j += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                print("balanced at", j, repr(text[j - 20 : j + 20]))
                break
            if depth < 0:
                print("neg", j, repr(text[j - 40 : j + 40]))
                break
        j += 1
    else:
        print("never balanced depth", depth)
