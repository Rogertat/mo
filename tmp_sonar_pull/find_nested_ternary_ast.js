/**
 * Find nested ternary (ConditionalExpression containing ConditionalExpression)
 * in all S3358 CSV components using TypeScript compiler API.
 */
const fs = require("fs");
const path = require("path");
const ts = require(path.join(__dirname, "..", "frontend", "node_modules", "typescript"));

const root = path.resolve(__dirname, "..");
const csvPath = path.join(root, "tmp_sonar_pull", "issues_typescript_S3358.csv");

function parseCsv(text) {
  // Proper quoted-CSV parse for: key,type,severity,rule,message,component,line
  const rows = [];
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter(Boolean);
  for (let i = 1; i < lines.length; i++) {
    const fields = [];
    let cur = "";
    let inQuotes = false;
    const line = lines[i];
    for (let j = 0; j < line.length; j++) {
      const ch = line[j];
      if (ch === '"') {
        if (inQuotes && line[j + 1] === '"') {
          cur += '"';
          j++;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === "," && !inQuotes) {
        fields.push(cur);
        cur = "";
      } else {
        cur += ch;
      }
    }
    fields.push(cur);
    const component = fields[5];
    const lineNum = Number(fields[6]);
    if (component && Number.isFinite(lineNum)) {
      rows.push({ component, line: lineNum });
    }
  }
  return rows;
}

function unwrapExpr(node) {
  while (node) {
    if (ts.isParenthesizedExpression(node)) {
      node = node.expression;
      continue;
    }
    if (ts.isAsExpression(node) || ts.isTypeAssertionExpression(node) || ts.isSatisfiesExpression(node)) {
      node = node.expression;
      continue;
    }
    if (ts.isNonNullExpression(node)) {
      node = node.expression;
      continue;
    }
    break;
  }
  return node;
}

function findNestedTernaries(filePath, sourceText) {
  const kind = filePath.endsWith(".ts") && !filePath.endsWith(".tsx")
    ? ts.ScriptKind.TS
    : ts.ScriptKind.TSX;
  const sf = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true, kind);
  const hits = [];

  function visit(node) {
    if (ts.isConditionalExpression(node)) {
      // Sonar S3358: classic nested chain — branch itself is (unwraps to) another ternary
      const thenNode = unwrapExpr(node.whenTrue);
      const elseNode = unwrapExpr(node.whenFalse);
      if (ts.isConditionalExpression(thenNode) || ts.isConditionalExpression(elseNode)) {
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        hits.push({
          line: line + 1,
          text: sourceText.split(/\r?\n/)[line].trim().slice(0, 140),
        });
      }
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
  return hits;
}

const csv = fs.readFileSync(csvPath, "utf8");
const rows = parseCsv(csv);
const byFile = new Map();
for (const r of rows) {
  if (!byFile.has(r.component)) byFile.set(r.component, []);
  byFile.get(r.component).push(r.line);
}

let totalHits = 0;
const fileResults = [];
const nearCsv = [];

for (const [component, csvLines] of [...byFile.entries()].sort()) {
  const full = path.join(root, component);
  if (!fs.existsSync(full)) {
    fileResults.push({ component, hits: [{ line: 0, text: "MISSING" }] });
    continue;
  }
  const src = fs.readFileSync(full, "utf8");
  const hits = findNestedTernaries(full, src);
  totalHits += hits.length;
  if (hits.length) {
    fileResults.push({ component, hits });
  }
  for (const csvLine of csvLines) {
    const nearby = hits.some((h) => Math.abs(h.line - csvLine) <= 20);
    if (nearby) {
      nearCsv.push({ component, csvLine, hits: hits.filter((h) => Math.abs(h.line - csvLine) <= 20) });
    }
  }
}

console.log(`Nested ternaries (AST) across CSV files: ${totalHits}`);
console.log(`CSV rows with nearby nested ternary: ${nearCsv.length}`);
for (const r of nearCsv) {
  console.log(`  CSV ${r.component}:${r.csvLine} -> nested at ${r.hits.map((h) => h.line).join(",")}`);
}
console.log("\nAll AST hits by file:");
for (const fr of fileResults) {
  console.log(`  ${fr.component}: ${fr.hits.length}`);
  for (const h of fr.hits.slice(0, 15)) {
    console.log(`    L${h.line}: ${h.text}`);
  }
  if (fr.hits.length > 15) console.log(`    ... +${fr.hits.length - 15} more`);
}

// Also scan entire frontend for classic nested ternaries
const frontendRoot = path.join(root, "frontend");
function walkDir(dir, acc = []) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    if (ent.name === "node_modules" || ent.name === ".next" || ent.name === "dist") continue;
    const full = path.join(dir, ent.name);
    if (ent.isDirectory()) walkDir(full, acc);
    else if (/\.(tsx?|jsx?)$/.test(ent.name)) acc.push(full);
  }
  return acc;
}
const allFiles = walkDir(frontendRoot);
let frontendTotal = 0;
const frontendHits = [];
for (const full of allFiles) {
  const src = fs.readFileSync(full, "utf8");
  const hits = findNestedTernaries(full, src);
  if (hits.length) {
    frontendTotal += hits.length;
    frontendHits.push({ file: path.relative(root, full).replace(/\\/g, "/"), hits });
  }
}
console.log(`\nEntire frontend classic nested ternaries: ${frontendTotal}`);
for (const fr of frontendHits) {
  console.log(`  ${fr.file}: ${fr.hits.length}`);
  for (const h of fr.hits) console.log(`    L${h.line}: ${h.text}`);
}
