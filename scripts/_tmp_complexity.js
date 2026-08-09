const fs = require("fs")

function findFunctions(src) {
  const lines = src.split(/\r?\n/)
  const results = []

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    let name = null
    let indent = 0
    let m
    if ((m = line.match(/^([ \t]*)(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(/))) {
      name = m[2]
      indent = m[1].length
    } else if (
      (m = line.match(
        /^([ \t]*)(?:export\s+)?const\s+(\w+)\s*=\s*React\.(?:useCallback|useMemo)\(/
      ))
    ) {
      name = m[2]
      indent = m[1].length
    } else if (
      (m = line.match(/^([ \t]*)(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?(?:\(|[A-Za-z_$])/))
    ) {
      const slice = lines.slice(i, i + 3).join("\n")
      if (/=>|React\.(useCallback|useMemo)/.test(slice) || /\basync\b/.test(line)) {
        name = m[2]
        indent = m[1].length
      }
    }
    if (!name) continue

    let bodyStart = -1
    let acc = ""
    for (let j = i; j < Math.min(lines.length, i + 40); j++) {
      acc += lines[j] + "\n"
      if (/=>\s*[^{\n]/.test(acc) && !/=>\s*\{/.test(acc) && j > i) {
        bodyStart = -2
        break
      }
      if (/\{/.test(acc)) {
        bodyStart = j
        break
      }
    }
    if (bodyStart < 0) continue

    let depth = 0
    let end = bodyStart
    let started = false
    for (let j = bodyStart; j < lines.length; j++) {
      const cleaned = stripStrings(lines[j])
      for (const ch of cleaned) {
        if (ch === "{") {
          depth++
          started = true
        } else if (ch === "}") {
          depth--
        }
      }
      if (started && depth === 0) {
        end = j
        break
      }
    }

    let cc = 0
    let nesting = 0
    let skipUntil = -1
    for (let j = bodyStart + 1; j < end; j++) {
      if (j <= skipUntil) continue
      const raw = lines[j]
      const trimmed = raw.trim()
      if (!trimmed || trimmed.startsWith("//")) continue

      const nested = raw.match(
        /^([ \t]*)(?:async\s+)?function\s+\w+|^(?:[ \t]*)const\s+\w+\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>|^(?:[ \t]*)const\s+\w+\s*=\s*React\.(?:useCallback|useMemo)\(/
      )
      if (nested && (nested[1] || "").length > indent) {
        let d = 0
        let st = false
        for (let k = j; k < end; k++) {
          const c = stripStrings(lines[k])
          for (const ch of c) {
            if (ch === "{") {
              d++
              st = true
            } else if (ch === "}") d--
          }
          if (st && d === 0) {
            skipUntil = k
            break
          }
        }
        continue
      }

      let struct = null
      if (/\belse\s+if\s*\(/.test(trimmed)) struct = "elseif"
      else if (/^\s*else\b/.test(trimmed) || /\}\s*else\b/.test(trimmed)) struct = "else"
      else if (/\bif\s*\(/.test(trimmed)) struct = "if"
      else if (/\bfor\s*\(/.test(trimmed)) struct = "for"
      else if (/\bwhile\s*\(/.test(trimmed)) struct = "while"
      else if (/\bswitch\s*\(/.test(trimmed)) struct = "switch"
      else if (/\bcatch\s*\(/.test(trimmed)) struct = "catch"

      const ands = (trimmed.match(/&&/g) || []).length
      const ors = (trimmed.match(/\|\|/g) || []).length
      const ternaries = (trimmed.replace(/\?\?/g, "").match(/\?/g) || []).length

      const nestBonus = nesting
      if (struct === "else" || struct === "elseif") cc += 1
      else if (struct) cc += 1 + nestBonus
      // Sonar: each && || ? adds 1 + nesting
      cc += ands * (1 + nestBonus) + ors * (1 + nestBonus) + ternaries * (1 + nestBonus)

      const cleaned = stripStrings(trimmed)
      let delta = 0
      for (const ch of cleaned) {
        if (ch === "{") delta++
        if (ch === "}") delta--
      }
      if (delta !== 0) nesting = Math.max(0, nesting + delta)
    }

    if (cc >= 10) results.push({ name, line: i + 1, end: end + 1, cc, indent })
  }
  results.sort((a, b) => b.cc - a.cc)
  return results
}

function stripStrings(l) {
  return l
    .replace(/'(?:\\.|[^'\\])*'/g, '""')
    .replace(/"(?:\\.|[^"\\])*"/g, '""')
    .replace(/`(?:\\.|[^\\`])*`/g, '""')
}

for (const file of [
  "frontend/components/audit-results-real.tsx",
  "frontend/components/audit-results-filters-panel.tsx",
]) {
  console.log("\n===", file, "===")
  const r = findFunctions(fs.readFileSync(file, "utf8"))
  for (const x of r.slice(0, 40)) {
    console.log(
      String(x.cc).padStart(4),
      x.name.padStart(42),
      "L" + x.line + "-" + x.end,
      "ind" + x.indent
    )
  }
}
