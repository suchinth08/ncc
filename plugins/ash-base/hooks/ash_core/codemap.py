"""Deterministic code map for brownfield work: modules, symbols, imports, tests,
and the AC -> test -> module traceability links. Stdlib only (ast), no model.

    python codemap.py --repo <project> [--write] [--json]

--write stores it as .ash/graph.json. It is the "code graph" the planner, blueprint
and maintain agents ground their work in, and doubles as the RTM (every
acceptance criterion with the tests that carry its `# AC: <id>` marker).

Python sources only (the pilot archetype). Other languages: add a collector that
fills the same schema."""
import argparse
import ast
import json
import os
import re
import sys
import time

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
             ".ash", ".ash.local", ".mypy_cache", "build", "dist", "mutants", ".claude"}
_AC_ID = re.compile(r"[A-Z][A-Z0-9]+-\d+\.(?:AC|DOD)(?:-\d+)?(?:\.[A-Za-z0-9]+)?")
_MARKER = re.compile(r"#\s*AC:\s*(.+)")


def _py_files(root, sub):
    base = os.path.join(root, sub)
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn.endswith(".py"):
                yield os.path.join(dirpath, fn)


def _rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _parse(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
        return src, ast.parse(src)
    except (OSError, SyntaxError, ValueError):
        return "", None


def _module_name(root, path, src_dir):
    rel = os.path.relpath(path, os.path.join(root, src_dir)).replace(os.sep, "/")
    rel = rel[:-3]
    if rel.endswith("/__init__"):
        rel = rel[: -len("/__init__")]
    return rel.replace("/", ".")


def _imports(tree):
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [(a.name, None) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            level = node.level or 0
            mod = ("." * level) + (node.module or "")
            names += [(mod, a.name) for a in node.names]
    return names


def _resolve(imp, module, known, current=None):
    """Map an import (module, name) to a known project module, or ''."""
    mod, name = imp
    if mod.startswith(".") and current:
        pkg = current.rsplit(".", 1)[0] if "." in current else ""
        stripped = mod.lstrip(".")
        mod = (pkg + "." + stripped).strip(".") if stripped else pkg
    for cand in ((mod + "." + name) if name else None, mod):
        if cand and cand in known:
            return cand
    return ""


def collect_modules(root, src_dir="src"):
    mods = {}
    for path in _py_files(root, src_dir):
        src, tree = _parse(path)
        if tree is None:
            continue
        name = _module_name(root, path, src_dir)
        symbols = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append({"name": node.name, "kind": "function", "line": node.lineno,
                                "public": not node.name.startswith("_")})
            elif isinstance(node, ast.ClassDef):
                symbols.append({"name": node.name, "kind": "class", "line": node.lineno,
                                "public": not node.name.startswith("_")})
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.append({"name": f"{node.name}.{sub.name}", "kind": "method",
                                        "line": sub.lineno, "public": not sub.name.startswith("_")})
        mods[name] = {"path": _rel(root, path), "doc": (ast.get_docstring(tree) or "").split("\n")[0],
                      "symbols": symbols, "_tree": tree, "lines": src.count("\n") + 1}
    for name, m in mods.items():
        deps = {_resolve(i, name, mods, name) for i in _imports(m["_tree"])}
        m["imports"] = sorted(d for d in deps if d and d != name)
    for m in mods.values():
        del m["_tree"]
    return mods


def collect_tests(root, mods, test_dir="tests"):
    tests = {}
    for path in _py_files(root, test_dir):
        src, tree = _parse(path)
        if tree is None:
            continue
        lines = src.splitlines()
        imported = sorted({r for i in _imports(tree) if (r := _resolve(i, None, mods))})
        funcs = [n for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")]
        funcs.sort(key=lambda n: n.lineno)
        rel = _rel(root, path)
        for i, fn in enumerate(funcs):
            start = fn.lineno
            # a marker comment directly above the def (decorators/blank lines allowed) or inside the body
            above = start - 1
            while above > 0 and (lines[above - 1].strip().startswith(("@", "#")) or not lines[above - 1].strip()):
                above -= 1
            end = getattr(fn, "end_lineno", start)
            ids = []
            for ln in range(max(1, above), min(len(lines), end) + 1):
                m = _MARKER.search(lines[ln - 1])
                if m:
                    ids += _AC_ID.findall(m.group(1))
            tests[f"{rel}::{fn.name}"] = {"file": rel, "line": fn.lineno,
                                          "acs": sorted(set(ids)), "modules": imported}
    return tests


def collect_acs(root):
    acs = {}
    ledger_dir = os.path.join(root, ".ash", "ledger")
    if os.path.isdir(ledger_dir):
        for fn in sorted(os.listdir(ledger_dir)):
            if fn.endswith(".json"):
                try:
                    with open(os.path.join(ledger_dir, fn), "r", encoding="utf-8") as fh:
                        led = json.load(fh)
                except (OSError, ValueError):
                    continue
                for ac in led.get("acceptance_criteria") or []:
                    if ac.get("id"):
                        acs[ac["id"]] = {"text": ac.get("text", ""), "trace": led.get("trace_id", "")}
    return acs


def build(root, src_dir="src", test_dir="tests"):
    root = os.path.abspath(root)
    mods = collect_modules(root, src_dir)
    tests = collect_tests(root, mods, test_dir)
    ledger_acs = collect_acs(root)

    marked = {}
    for tid, t in tests.items():
        for ac in t["acs"]:
            marked.setdefault(ac, []).append(tid)

    ac_map = {}
    for ac_id, info in sorted(ledger_acs.items()):
        # a ledger AC (KAN-1.AC-02) is carried by its own and its sub-statement (KAN-1.AC-02.a) markers
        ids = sorted(k for k in marked if k == ac_id or k.startswith(ac_id + "."))
        carried = sorted({t for k in ids for t in marked[k]})
        covered = sorted({m for t in carried for m in tests[t]["modules"]})
        ac_map[ac_id] = {"text": info["text"], "statements": ids, "tests": carried,
                         "modules": covered, "has_test": bool(carried)}
    unmapped = sorted(a for a, v in ac_map.items() if not v["has_test"])
    extra = sorted(k for k in marked
                   if not any(k == a or k.startswith(a + ".") for a in ledger_acs))
    return {
        "generated": round(time.time(), 3),
        "root": root,
        "modules": mods,
        "tests": tests,
        "acs": ac_map,
        "summary": {
            "modules": len(mods),
            "symbols": sum(len(m["symbols"]) for m in mods.values()),
            "tests": len(tests),
            "acs": len(ac_map),
            "acs_without_tests": unmapped,
            "markers_not_in_ledger": extra,
        },
    }


def write_graph(root, graph):
    path = os.path.join(root, ".ash", "graph.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(graph, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return path


def read_summary(root):
    """Summary dict from a previously written .ash/graph.json, or None."""
    try:
        with open(os.path.join(root, ".ash", "graph.json"), "r", encoding="utf-8") as fh:
            return json.load(fh).get("summary")
    except (OSError, ValueError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the ASH code map / RTM.")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--src", default="src")
    ap.add_argument("--tests", default="tests")
    ap.add_argument("--write", action="store_true", help="write .ash/graph.json")
    ap.add_argument("--json", action="store_true", help="print the whole graph")
    args = ap.parse_args(argv)
    g = build(args.repo, args.src, args.tests)
    if args.write:
        print(f"wrote {write_graph(os.path.abspath(args.repo), g)}")
    if args.json:
        print(json.dumps(g, indent=1, sort_keys=True))
    else:
        s = g["summary"]
        print(f"modules={s['modules']} symbols={s['symbols']} tests={s['tests']} acs={s['acs']}")
        for ac_id, v in g["acs"].items():
            print(f"  {ac_id}: {len(v['tests'])} tests, {len(v['statements'])} statements"
                  f" -> {', '.join(v['modules']) or '-'}")
        if s["acs_without_tests"]:
            print("  ACs WITHOUT tests:", ", ".join(s["acs_without_tests"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
