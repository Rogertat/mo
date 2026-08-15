"""Convert e2e apiHandler if-chains into dispatchMockRoutes handlers (preserve early returns)."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def find_matching_brace(src: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    in_str = None
    escape = False
    while i < len(src):
        c = src[i]
        if in_str:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == in_str:
                in_str = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            in_str = c
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("no matching brace")


def find_matching_paren(src: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    in_str = None
    escape = False
    while i < len(src):
        c = src[i]
        if in_str:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == in_str:
                in_str = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            in_str = c
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("no matching paren")


def ensure_import(src: str) -> str:
    if "mock-route-dispatch" in src:
        return src
    needle = 'import { mockVendorApis } from "./fixtures/vendor-api"\n'
    if needle not in src:
        raise SystemExit("vendor-api import not found")
    return src.replace(
        needle,
        needle
        + "import {\n"
        + "  dispatchMockRoutes,\n"
        + "  type MockRouteHandler,\n"
        + '} from "./fixtures/mock-route-dispatch"\n',
        1,
    )


def rewrite_returns(body: str) -> str:
    """Replace `return fulfill(...)/route.continue(...)` with await + return true."""
    body = body.replace("req.", "request.")
    out: list[str] = []
    i = 0
    while i < len(body):
        m = re.match(r"return\s+(fulfill\(|route\.continue\()", body[i:])
        if not m:
            out.append(body[i])
            i += 1
            continue
        # find start of call
        call_start = i + m.start(1)
        # find '(' of call
        paren = body.find("(", call_start)
        end = find_matching_paren(body, paren)
        call = body[call_start : end + 1]
        # skip optional semicolon / whitespace after
        j = end + 1
        if j < len(body) and body[j] == ";":
            j += 1
        out.append(f"await {call}\n      return true")
        i = j
    return "".join(out)


def rewrite_handler_block(cond: str, block: str) -> str:
    body = rewrite_returns(block.strip("\n"))
    if "return true" not in body:
        body = body.rstrip() + "\n      return true"
    indented = "\n".join(("      " + ln if ln.strip() else ln) for ln in body.splitlines())
    return (
        "    async ({ route, path, method, url, request }) => {\n"
        f"      if (!({cond})) return false\n"
        f"{indented}\n"
        "    }"
    )


def convert_api_handler(src: str, start_marker: str) -> str:
    idx = src.find(start_marker)
    if idx < 0:
        raise SystemExit(f"marker not found: {start_marker[:60]}")
    brace = src.find("{", idx)
    end = find_matching_brace(src, brace)
    body = src[brace + 1 : end]

    preamble_re = re.compile(
        r"^\s*const req = route\.request\(\)\s*"
        r"const method = req\.method\(\)\s*"
        r"const url = new URL\(req\.url\(\)\)\s*"
        r"const path = url\.pathname\s*",
        re.S,
    )
    m = preamble_re.match(body)
    if not m:
        raise SystemExit("unexpected apiHandler preamble")
    rest = body[m.end() :]

    handlers: list[str] = []
    i = 0
    n = len(rest)
    trailing = ""
    while i < n:
        while i < n and rest[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if rest.startswith("if (", i):
            cond_start = i + 3  # '('
            cond_end = find_matching_paren(rest, cond_start)
            cond = rest[cond_start + 1 : cond_end].strip()
            j = cond_end + 1
            while j < n and rest[j] in " \t\r\n":
                j += 1
            if j >= n or rest[j] != "{":
                raise SystemExit(f"if without brace near {rest[i : i + 80]!r}")
            body_end = find_matching_brace(rest, j)
            block = rest[j + 1 : body_end]
            handlers.append(rewrite_handler_block(cond, block))
            i = body_end + 1
            continue
        trailing = rest[i:].strip()
        break

    default_fulfill = "await fulfill(route, { ok: true })"
    if trailing.startswith("return "):
        default_fulfill = "await " + trailing[len("return ") :].rstrip().rstrip(";")

    handlers_src = ",\n".join(handlers)
    replacement = (
        f"{start_marker}"
        "{\n"
        "  const handlers: MockRouteHandler[] = [\n"
        f"{handlers_src}\n"
        "  ]\n"
        "  if (await dispatchMockRoutes(route, handlers)) return\n"
        f"  {default_fulfill}\n"
        "}"
    )
    return src[:idx] + replacement + src[end + 1 :]


def main() -> None:
    path = Path(sys.argv[1])
    src = ensure_import(path.read_text(encoding="utf-8"))
    marker = "const apiHandler = async (route: Route) => "
    count = 0
    while True:
        idx = src.find(marker)
        if idx < 0:
            break
        brace = src.find("{", idx)
        peek = src[brace : brace + 120]
        if "MockRouteHandler" in peek or "dispatchMockRoutes" in peek:
            end = find_matching_brace(src, brace)
            src = (
                src[:idx]
                + "const __DONE_apiHandler = async (route: Route) => "
                + src[idx + len(marker) :]
            )
            continue
        src = convert_api_handler(src, marker)
        count += 1
    src = src.replace("const __DONE_apiHandler = async (route: Route) => ", marker)
    path.write_text(src, encoding="utf-8")
    print(f"{path}: converted {count} apiHandler(s)")


if __name__ == "__main__":
    main()
