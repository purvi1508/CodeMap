"""Zero-LLM static inventory for any registered language.

Example:
    python -m src.analyzers.language_scan ./project --output-dir runs/project-static
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
import fnmatch

from .language_registry import build_project_model

# Match whole path elements and globbed filenames, including JS/TS conventions.
_TEST_DIRS = {"test", "tests", "__tests__", "__mocks__"}
_TEST_NAMES = ("test_*.py", "*_test.py", "conftest.py", "*.test.js",
               "*.test.jsx", "*.test.mjs", "*.test.cjs", "*.test.ts",
               "*.test.tsx", "*.test.mts", "*.test.cts", "*.spec.js",
               "*.spec.jsx", "*.spec.mjs", "*.spec.cjs", "*.spec.ts",
               "*.spec.tsx", "*.spec.mts", "*.spec.cts", "*_test.go", "*Test.java")


def is_test_file(relative_path):
    path = Path(relative_path)
    return bool(_TEST_DIRS.intersection(path.parts[:-1])) or any(
        fnmatch.fnmatchcase(path.name, pattern) for pattern in _TEST_NAMES)


def scan(source, *, include_tests=False):
    from ..ingest import CodeIngestor
    from types import SimpleNamespace
    ingestion = CodeIngestor(ignore_patterns=set() if include_tests else _TEST_DIRS).ingest(source)
    # Explicit post-filter also works with older FileParser wildcard behavior.
    files = ingestion.files
    if not include_tests:
        files = [f for f in files if not is_test_file(f.relative_path)]
    return build_project_model(SimpleNamespace(files=files))


def main(argv=None):
    p = argparse.ArgumentParser(description="CodeMap static source inventory — no LLM or diagram renderer required")
    p.add_argument("source", help="GitHub URL or local source path")
    p.add_argument("--output-dir", required=True, type=Path, help="Fresh output directory")
    p.add_argument("--include-tests", action="store_true")
    args = p.parse_args(argv)
    root = args.output_dir
    try:
        if root.is_symlink() or (root.exists() and (not root.is_dir() or any(root.iterdir()))):
            raise ValueError("Choose an empty output directory; existing results were not modified")
        # Do not create outputs inside the source before ingestion.
        model = scan(args.source, include_tests=args.include_tests)
        target = root / "codemap" / "code_model.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                    prefix=".code_model-", suffix=".tmp", delete=False) as f:
                temp = Path(f.name)
                json.dump(model.to_dict(), f, indent=2, ensure_ascii=False)
                f.write("\n")
            # Atomic publication without silently overwriting an existing result.
            os.link(temp, target)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        print("  Static source inventory")
        for language, info in model.coverage["languages"].items():
            print(f"  {language:<14}: {info['parsed_files']}/{info['detected_files']} files parsed")
            if not info["adapter_registered"]:
                print(f"    No adapter registered for {language}.")
        for kind, count in sorted(Counter(s.kind for s in model.symbols).items()):
            print(f"  {kind:<14}: {count}")
        print(f"  Imports       : {len(model.imports)}")
        print(f"  Call sites    : {len(model.calls)}")
        print(f"  LLM calls     : 0")
        print(f"  Saved         : {target}")
        if not model.modules:
            print("  No parseable registered-language files. Inspect the saved coverage report.")
            return 1
        if model.coverage["unparsed_supported_files"] or model.coverage["unsupported_code_files"]:
            print("  Partial coverage: inspect per-file outcomes.")
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"  Static scan failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
