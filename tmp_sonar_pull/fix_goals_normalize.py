from pathlib import Path
path = Path(r"frontend/app/xdr/goals/[id]/page.tsx")
text = path.read_text(encoding="utf-8")
old_start = "    const normalizePropertyKey = (rawKey: string): string => {"
idx = text.find(old_start)
if idx < 0:
    raise SystemExit("start not found")
end_marker = "      return k;\n    };"
end = text.find(end_marker, idx)
if end < 0:
    raise SystemExit("end not found")
end = end + len(end_marker)
new_fn = """    const normalizePropertyKey = (rawKey: string): string => {
      const k = String(rawKey || \"\").trim();
      const lower = k.toLowerCase();
      // Normalize legacy search keys to keyword
      const legacySearchKeys = new Set([
        \"withresult\",
        \"withoutresult\",
        \"resultclick\",
      ]);
      if (legacySearchKeys.has(lower)) {
        return \"keyword\";
      }
      return k;
    };"""
path.write_text(text[:idx] + new_fn + text[end:], encoding="utf-8")
print("ok", end - idx, "->", len(new_fn))
