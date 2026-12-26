# -*- coding: utf-8 -*-
"""
跨平台 PyMOL Python 解释器自动探测工具：
按优先级查找可用的 pymol2 / pymol 环境，避免在脚本与文档中硬编码本机路径。
用法：
  python scripts/find_pymol.py           # 打印最优 Python / PyMOL 可执行文件路径
  python scripts/find_pymol.py --json    # 输出全部探测结果 JSON
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List


def _candidate_pythons() -> List[Path]:
    cands: List[Path] = []
    seen = set()

    def add(p: Path):
        key = str(p).lower()
        if key not in seen and p.exists():
            seen.add(key)
            cands.append(p)

    # 1. 环境变量显式指定
    for env_key in ("PYMOL_PYTHON", "PYMOL_HOME", "PYMOL_PATH"):
        val = os.environ.get(env_key)
        if not val:
            continue
        vp = Path(val)
        if vp.is_file():
            add(vp)
        elif vp.is_dir():
            for rel in ("python.exe", "bin/python", "bin/python3"):
                add(vp / rel)

    # 2. 当前 Python 自身
    add(Path(sys.executable))

    # 3. Conda / Mamba 常见目录
    home = Path.home()
    roots = [
        home / "miniconda3",
        home / "anaconda3",
        home / "miniforge3",
        home / "mambaforge",
        Path(r"C:\ProgramData\pymol"),
        Path(r"C:\Program Files\PyMOL"),
        Path(r"D:\software\pymol"),
        Path("/opt/conda"),
        Path("/opt/homebrew/Caskroom/pymol"),
        Path("/Applications/PyMOL.app/Contents"),
    ]
    for r in roots:
        if not r.exists():
            continue
        for rel in ("python.exe", "bin/python", "bin/python3"):
            add(r / rel)
        envs_dir = r / "envs"
        if envs_dir.is_dir():
            for ed in envs_dir.iterdir():
                for rel in ("python.exe", "bin/python", "bin/python3"):
                    add(ed / rel)

    # 4. PATH 中的 pymol
    pymol_bin = shutil.which("pymol")
    if pymol_bin:
        pb = Path(pymol_bin).resolve()
        for rel in ("../python.exe", "python.exe", "../bin/python", "python"):
            add((pb.parent / rel).resolve())

    return cands


def _probe_python(py_exe: Path) -> Dict:
    code = (
        "import json, sys; "
        "info = {'ok': False, 'python': sys.executable, 'py_version': sys.version.split()[0], "
        "'pymol_version': None, 'has_pillow': False, 'has_numpy': False, 'has_pdb2pqr': False}; "
        "\ntry:\n"
        " import pymol2; p=pymol2.PyMOL(); p.start(); info['pymol_version']=p.cmd.get_version()[0]; p.stop(); info['ok']=True\n"
        "except Exception:\n pass\n"
        "for m, k in [('PIL','has_pillow'), ('numpy','has_numpy'), ('pdb2pqr','has_pdb2pqr')]:\n"
        " try: __import__(m); info[k]=True\n"
        " except Exception: pass\n"
        "print(json.dumps(info))"
    )
    try:
        r = subprocess.run([str(py_exe), "-c", code], capture_output=True, text=True, timeout=15)
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip().splitlines()[-1])
            return data
    except Exception:
        pass
    return {"ok": False, "python": str(py_exe)}


def find_best_pymol(probe_all: bool = False) -> Dict:
    found: List[Dict] = []
    for py in _candidate_pythons():
        info = _probe_python(py)
        if info.get("ok"):
            # 评分：具备 Pillow + NumPy + pdb2pqr 的环境排最前
            score = (
                10
                + (5 if info.get("has_pillow") else 0)
                + (2 if info.get("has_numpy") else 0)
                + (3 if info.get("has_pdb2pqr") else 0)
            )
            info["score"] = score
            found.append(info)
            if not probe_all and score >= 20:
                break
    found.sort(key=lambda d: d.get("score", 0), reverse=True)
    return {
        "best": found[0] if found else None,
        "all_found": found,
    }


def main():
    as_json = "--json" in sys.argv
    res = find_best_pymol(probe_all=as_json)
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if res["best"]:
            print(res["best"]["python"])
        else:
            print("NOT_FOUND", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
