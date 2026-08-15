const fs = require("fs")

/**
 * Estimate Sonar-like cognitive complexity, excluding nested function bodies
 * (nested functions are scored independently by Sonar).
 */
function estimate(code) {
  // Remove nested function / arrow-function bodies so they don't inflate parent score.
  const stripped = stripNestedFunctions(code)
  const s = stripped
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/.*$/gm, "")
  const lines = s.split(/\n/)
  let complexity = 0
  let nesting = 0
  for (const line of lines) {
    const t = line.trim()
    if (!t) continue
    const open = (line.match(/\{/g) || []).length
    const close = (line.match(/\}/g) || []).length
    const isElseIf = /^\}?\s*else\s+if\b/.test(t)
    const isElse = /^\}?\s*else\b/.test(t) && !isElseIf
    const isIf = /\bif\s*\(/.test(t)
    const isFor = /\bfor\s*\(/.test(t)
    const isWhile = /\bwhile\s*\(/.test(t)
    const isSwitch = /\bswitch\s*\(/.test(t)
    const isCase = /^\s*case\b/.test(t)
    const isCatch = /\bcatch\s*\(/ .test(t) || /\bcatch\s*\{/.test(t)
    let add = 0
    if (isElseIf) add = 1 + nesting
    else if (isElse) add = 1
    else if (isIf) add = 1 + nesting
    if (isFor) add += 1 + nesting
    if (isWhile) add += 1 + nesting
    if (isSwitch) add += 1 + nesting
    if (isCase) add += 1 + nesting
    if (isCatch) add += 1 + nesting
    add += (t.match(/&&/g) || []).length
    add += (t.match(/\|\|/g) || []).length
    // ternary ? but not ?. or ??
    add += [...t.matchAll(/\?(?![.?])/g)].length
    complexity += add
    nesting += open - close
    if (nesting < 0) nesting = 0
  }
  return complexity
}

function findMatchingBrace(code, bodyStart) {
  let depth = 0
  for (let end = bodyStart; end < code.length; end++) {
    if (code[end] === "{") depth++
    else if (code[end] === "}") {
      depth--
      if (depth === 0) return end + 1
    }
  }
  return code.length
}

function stripNestedFunctions(code) {
  // Replace nested `function name(...){...}` and `=> {...}` / `= function` bodies with stubs.
  // Work from the outer function body only (caller passes one function's source).
  let out = ""
  let i = 0
  // Skip the outer function's own signature until its body opens — keep as-is.
  // Then inside body, strip nested functions.
  const firstBrace = code.indexOf("{")
  if (firstBrace < 0) return code
  // Find OUTER body: use findBodyStart logic for first function only
  out = code.slice(0, firstBrace + 1)
  i = firstBrace + 1
  let depth = 1
  while (i < code.length && depth > 0) {
    // Detect nested function keywords at this depth
    if (depth >= 1) {
      const rest = code.slice(i)
      // const foo = useCallback(async () => { OR const foo = async () => {
      const arrowFn = rest.match(
        /^(?:const|let|var)\s+\w+\s*=\s*(?:React\.)?use(?:Callback|Memo)\s*\(\s*(?:async\s*)?(?:\([^)]*\)|[\w]+)?\s*=>\s*\{/
      )
      const plainArrow =
        rest.match(/^(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?(?:\([^)]*\)|[\w]+)?\s*=>\s*\{/) ||
        rest.match(/^(?:async\s+)?function\s+\w+\s*\([^)]*\)\s*(?::\s*[^{]+)?\{/) ||
        rest.match(/^function\s+\w+\s*\([^)]*\)\s*\{/)
      // inline callbacks: onClick={(e) => {  — these DO count in Sonar for parent
      // so we only strip named nested function declarations / useCallback const assignments

      const match = arrowFn || plainArrow
      if (match && depth === 1) {
        const start = i
        const braceAt = start + match[0].lastIndexOf("{")
        const end = findMatchingBrace(code, braceAt)
        // For useCallback(fn, deps) eat trailing `, [...])`
        let j = end
        if (arrowFn) {
          while (j < code.length && /[\s,]/.test(code[j])) j++
          if (code[j] === "[") {
            let d = 0
            for (; j < code.length; j++) {
              if (code[j] === "[") d++
              else if (code[j] === "]") {
                d--
                if (d === 0) {
                  j++
                  break
                }
              }
            }
          }
          while (j < code.length && /\s/.test(code[j])) j++
          if (code[j] === ")") j++
        }
        out += "/*nested-fn*/"
        i = j
        continue
      }
    }

    const ch = code[i]
    if (ch === "{") depth++
    else if (ch === "}") depth--
    out += ch
    i++
  }
  if (i < code.length) out += code.slice(i)
  return out
}

function findBodyStart(code, start) {
  let i = start
  const paren = code.indexOf("(", i)
  if (paren < 0) return code.indexOf("{", start)
  let depth = 0
  for (i = paren; i < code.length; i++) {
    if (code[i] === "(") depth++
    else if (code[i] === ")") {
      depth--
      if (depth === 0) {
        i++
        break
      }
    }
  }
  while (i < code.length && /\s/.test(code[i])) i++
  if (code[i] === ":") {
    while (i < code.length && code[i] !== "{" && !(code[i] === "=" && code[i + 1] === ">")) i++
  }
  while (i < code.length && /\s/.test(code[i])) i++
  if (code.slice(i, i + 2) === "=>") {
    i += 2
    while (i < code.length && /\s/.test(code[i])) i++
  }
  return code[i] === "{" ? i : -1
}

function analyzeFile(f) {
  const code = fs.readFileSync(f, "utf8")
  const patterns = [
    /^(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+(\w+)/gm,
    /^(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\(/gm,
    /^(?:export\s+)?const\s+(\w+)\s*=\s*\(\)\s*=>/gm,
  ]
  const hits = []
  const seen = new Set()
  for (const re of patterns) {
    let m
    while ((m = re.exec(code))) {
      const name = m[1]
      const start = m.index
      const key = `${name}@${start}`
      if (seen.has(key)) continue
      seen.add(key)
      const bodyStart = findBodyStart(code, start)
      if (bodyStart < 0) continue
      const end = findMatchingBrace(code, bodyStart)
      const body = code.slice(start, end)
      const c = estimate(body)
      const line = code.slice(0, start).split("\n").length
      hits.push({ name, c, line })
    }
  }
  return hits.sort((a, b) => b.c - a.c)
}

const files = process.argv.slice(2)
for (const f of files) {
  console.log("\n" + f)
  const hits = analyzeFile(f).filter((h) => h.c > 12)
  if (!hits.length) {
    console.log("  (all scored functions <=12)")
    continue
  }
  for (const h of hits.slice(0, 25)) {
    console.log(`  ${String(h.c).padStart(4)}  L${h.line}  ${h.name}`)
  }
}
