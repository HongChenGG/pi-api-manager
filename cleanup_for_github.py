#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Remove build artifacts and redundant files before publishing to GitHub."""

from __future__ import annotations

import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))

DIRS = [
    "build",
    "dist",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
]

FILES = [
    "main_head_patch.txt",
    "pi-Extension-Manager.spec",
    "pi-Manager.spec",
    "build.bat",
    "build.ps1",
    "nuitka.bat",
    "package.bat",
    "run.bat",
    "README.txt",
    "文件说明.txt",
]


def rm_path(path: str) -> None:
    if not os.path.exists(path) and not os.path.islink(path):
        return
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
            print(f"  removed dir  {os.path.relpath(path, ROOT)}")
        else:
            os.remove(path)
            print(f"  removed file {os.path.relpath(path, ROOT)}")
    except Exception as e:
        print(f"  skip {path}: {e}")


def main() -> int:
    print("Cleaning for GitHub publish...")
    print(f"Root: {ROOT}")
    for name in DIRS:
        rm_path(os.path.join(ROOT, name))
    for name in FILES:
        rm_path(os.path.join(ROOT, name))
    for dirpath, dirnames, filenames in os.walk(ROOT):
        # copy dirnames list because we may mutate
        for d in list(dirnames):
            if d == "__pycache__":
                rm_path(os.path.join(dirpath, d))
        for fn in filenames:
            if fn.endswith((".pyc", ".pyo", ".spec")):
                rm_path(os.path.join(dirpath, fn))
    print("Done.")
    print()
    print("Next:")
    print("  git init")
    print("  git add .")
    print('  git commit -m "Initial commit: pi Manager"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
