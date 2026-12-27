# -*- coding: utf-8 -*-
"""
将 pymol-complex-studio 打包为轻量可一键安装的 .skill 文件（ZIP 格式）。
排除本地重复 PNG 大图、__pycache__、临时输出与 git 元数据。
"""

import argparse
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
INCLUDE_DIRS = ["config", "scripts", "references", "assets/sample_pdbs", "docs"]
INCLUDE_FILES = ["SKILL.md", "README.md", "README_CN.md", "LICENSE"]
SKIP_SUFFIXES = {".pyc", ".pyo", ".pse", ".tmp"}
SKIP_PARTS = {"__pycache__", ".git", "pymol_output", "output"}


def build_skill_package(out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fn in INCLUDE_FILES:
            fp = SKILL_ROOT / fn
            if fp.exists():
                zf.write(fp, f"pymol-complex-studio/{fn}")
                added += 1
        for drel in INCLUDE_DIRS:
            d = SKILL_ROOT / drel
            if not d.exists():
                continue
            for fp in sorted(d.rglob("*")):
                if not fp.is_file():
                    continue
                if any(pt in SKIP_PARTS for pt in fp.parts) or fp.suffix.lower() in SKIP_SUFFIXES:
                    continue
                arc = f"pymol-complex-studio/{fp.relative_to(SKILL_ROOT).as_posix()}"
                zf.write(fp, arc)
                added += 1
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"Built {out_path} ({added} files, {size_mb:.2f} MB)")
    return out_path


def main():
    p = argparse.ArgumentParser(description="Build distributable pymol-complex-studio.skill archive")
    p.add_argument("--out", default=str(SKILL_ROOT / "dist" / "pymol-complex-studio.skill"))
    a = p.parse_args()
    build_skill_package(Path(a.out))


if __name__ == "__main__":
    main()
