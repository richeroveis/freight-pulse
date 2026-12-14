#!/usr/bin/env python3
"""
scripts/verify_frontend_abi_parity.py
AST-parses FreightPulse public methods and return keys from contracts/freight_pulse.py,
then scans frontend/src/ for every readContract/writeContract call and verifies:
1. Every frontend functionName exists on the contract.
2. Every args array length matches the contract's required/optional parameters.
3. get_refundable_balance returns 'refundable_wei' and frontend parses 'refundable_wei'.
"""

from __future__ import annotations
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "contracts" / "freight_pulse.py"
FRONTEND_SRC = ROOT / "frontend" / "src"


def parse_contract_abi():
    source = CONTRACT_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    methods: dict[str, dict] = {}

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "FreightPulse":
            for item in node.body:
                if not isinstance(item, ast.FunctionDef):
                    continue
                decs = [ast.unparse(d) for d in item.decorator_list]
                if not any("gl.public" in d for d in decs):
                    continue
                params = [a.arg for a in item.args.args if a.arg != "self"]
                num_defaults = len(item.args.defaults)
                min_args = len(params) - num_defaults
                max_args = len(params)

                # Collect dict keys returned directly if dict literal
                return_keys: set[str] = set()
                for sub in ast.walk(item):
                    if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Dict):
                        for k in sub.value.keys:
                            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                return_keys.add(k.value)

                methods[item.name] = {
                    "params": params,
                    "min_args": min_args,
                    "max_args": max_args,
                    "decorators": decs,
                    "return_keys": return_keys,
                }
    return methods


def split_top_level_args(args_str: str) -> list[str]:
    args_str = args_str.strip()
    if not args_str:
        return []
    parts = []
    depth = 0
    cur = []
    in_str = None
    escape = False
    for ch in args_str:
        if escape:
            cur.append(ch)
            escape = False
            continue
        if ch == "\\" and in_str:
            cur.append(ch)
            escape = True
            continue
        if ch in ("'", '"', "`"):
            if in_str == ch:
                in_str = None
            elif in_str is None:
                in_str = ch
        elif in_str is None:
            if ch in ("(", "[", "{"):
                depth += 1
            elif ch in (")", "]", "}"):
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def main() -> int:
    methods = parse_contract_abi()
    assert "get_refundable_balance" in methods, "get_refundable_balance missing from contract"
    assert "refundable_wei" in methods["get_refundable_balance"]["return_keys"], (
        "get_refundable_balance must return 'refundable_wei'"
    )
    print(f"[parity] Parsed {len(methods)} public methods from {CONTRACT_PATH.name}")
    print(f"[parity] Verified get_refundable_balance return keys: {sorted(methods['get_refundable_balance']['return_keys'])}")

    call_pattern = re.compile(
        r'(?:readContract|writeContract)\s*\(\s*\{(?P<body>[^}]*?)\}\s*\)',
        re.DOTALL,
    )
    fn_pattern = re.compile(r'functionName\s*:\s*["\']([A-Za-z0-9_]+)["\']')
    args_pattern = re.compile(r'args\s*:\s*\[([^\]]*)\]', re.DOTALL)

    checked_calls = 0
    errors: list[str] = []

    for path in sorted(FRONTEND_SRC.rglob("*.ts*")):
        text = path.read_text(encoding="utf-8")
        for m in call_pattern.finditer(text):
            body = m.group("body")
            fn_m = fn_pattern.search(body)
            if not fn_m:
                # Dynamic helper like writeMethod(functionName, args)
                continue
            fn_name = fn_m.group(1)
            checked_calls += 1
            if fn_name not in methods:
                errors.append(f"{path.relative_to(ROOT)}: unknown contract method '{fn_name}'")
                continue
            abi = methods[fn_name]
            args_m = args_pattern.search(body)
            arg_count = len(split_top_level_args(args_m.group(1))) if args_m else 0
            if not (abi["min_args"] <= arg_count <= abi["max_args"]):
                errors.append(
                    f"{path.relative_to(ROOT)}: '{fn_name}' expects {abi['min_args']}..{abi['max_args']} args "
                    f"({abi['params']}), got {arg_count}"
                )

    panels_text = (FRONTEND_SRC / "lib" / "panels.ts").read_text(encoding="utf-8")
    if "refundable_wei" not in panels_text:
        errors.append("frontend/src/lib/panels.ts must parse 'refundable_wei'")

    if errors:
        for err in errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    print(f"[parity] Verified {checked_calls} static contract calls across frontend/src/ — 0 mismatches!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
