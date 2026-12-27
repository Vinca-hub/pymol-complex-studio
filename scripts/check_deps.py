# -*- coding: utf-8 -*-
"""
跨平台依赖探测与安全引导安装脚本（check_deps.py）：
默认只读检测 PyMOL / RDKit / Pillow / NumPy / PLIP / OpenBabel / Conda / Docker，
输出 JSON 报告与精准安装命令。仅在用户显式传 --install-plip / --install-pymol 且带 --yes 时，
才在独立 conda 环境（绝不修改已有 PyMOL 主环境！）执行安装。
"""

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent


def _find_pymol_python() -> Optional[str]:
    fp = SCRIPT_DIR / "find_pymol.py"
    if not fp.exists():
        return None
    try:
        r = subprocess.run([sys.executable, str(fp)], capture_output=True, text=True, timeout=15)
        out = r.stdout.strip().splitlines()
        return out[-1].strip() if (r.returncode == 0 and out and Path(out[-1].strip()).exists()) else None
    except Exception:
        return None


def _probe_pkg_in_python(py_exe: str, pkg: str) -> bool:
    try:
        r = subprocess.run([py_exe, "-c", f"import importlib.util; print(int(bool(importlib.util.find_spec('{pkg}'))))"], capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and r.stdout.strip() == "1"
    except Exception:
        return False


def _find_conda(pymol_py: Optional[str]) -> Optional[str]:
    for name in ("mamba", "micromamba", "conda"):
        w = shutil.which(name)
        if w:
            return w
    if pymol_py:
        root = Path(pymol_py).resolve().parent
        for rel in ("Scripts/conda.exe", "condabin/conda.bat", "bin/conda"):
            cand = root / rel
            if cand.exists():
                return str(cand)
    return None


def _find_plip_cli(pymol_py: Optional[str]) -> Optional[str]:
    for name in ("plip", "plipcmd"):
        w = shutil.which(name)
        if w:
            return w
    if pymol_py:
        root = Path(pymol_py).resolve().parent
        for rel in ("Scripts/plip.exe", "Scripts/plipcmd.exe", "bin/plip", "bin/plipcmd"):
            cand = root / rel
            if cand.exists():
                return str(cand)
    # 探测独立 conda 环境（常见名：plip / plip_env）
    for env_base in (Path.home() / "miniconda3" / "envs", Path.home() / "anaconda3" / "envs", Path("D:/software/pymol/envs")):
        for en in ("plip", "plip_env"):
            for rel in ("Scripts/plipcmd.exe", "Scripts/plip.exe", "bin/plipcmd", "bin/plip"):
                cand = env_base / en / rel
                if cand.exists():
                    return str(cand)
    return None


def detect_all(stage: str = "all") -> Dict:
    pymol_py = _find_pymol_python()
    conda_exe = _find_conda(pymol_py)
    docker_exe = shutil.which("docker")
    os_name = platform.system()

    pkgs = {}
    if pymol_py:
        check_list = ("rdkit", "numpy", "PIL", "Bio") if stage == "core" else ("rdkit", "numpy", "PIL", "Bio", "openbabel")
        for pkg in check_list:
            pkgs[pkg] = _probe_pkg_in_python(pymol_py, pkg)
    else:
        check_list = ("rdkit", "numpy", "PIL", "Bio") if stage == "core" else ("rdkit", "numpy", "PIL", "Bio", "openbabel")
        for pkg in check_list:
            pkgs[pkg] = bool(importlib.util.find_spec(pkg))

    missing_core = []
    if not pymol_py:
        missing_core.append("pymol")
    for req in ("numpy", "PIL", "rdkit"):
        if not pkgs.get(req):
            missing_core.append(req)
    core_ready = (len(missing_core) == 0)

    pymol_hint = (
        f'"{conda_exe}" create -y -n pymol_studio -c conda-forge pymol-open-source rdkit pillow numpy'
        if conda_exe
        else "请先安装 Miniforge / Conda，再运行: conda create -y -n pymol_studio -c conda-forge pymol-open-source rdkit pillow numpy（预计 1–3 分钟）"
    )
    if stage == "core":
        return {
            "stage": "core",
            "os": os_name,
            "core_ready": core_ready,
            "missing_core": missing_core,
            "pymol_found": bool(pymol_py),
            "pymol_python": pymol_py,
            "packages": pkgs,
            "conda": conda_exe,
            "install_hints": {"pymol_install": pymol_hint},
            "eta": {"pymol_open_source": "1–3 min (conda-forge)"},
        }

    plip_cli = _find_plip_cli(pymol_py)
    plip_py = _probe_pkg_in_python(pymol_py, "plip") if pymol_py else False
    plip_hint = (
        f'"{conda_exe}" create -y -n plip -c conda-forge plip'
        if conda_exe
        else (
            "docker pull pharmai/plip:latest"
            if docker_exe
            else "推荐使用独立 Conda 环境安装 PLIP（避免破坏现有 PyMOL/RDKit 依赖）: conda create -y -n plip -c conda-forge plip（预计 2–5 分钟；Windows 上不建议直接 pip 装 openbabel）"
        )
    )
    if stage == "plip":
        return {
            "stage": "plip",
            "os": os_name,
            "plip_found": bool(plip_cli or plip_py),
            "plip_cli": plip_cli,
            "plip_in_pymol_python": plip_py,
            "openbabel_in_pymol": pkgs.get("openbabel", False),
            "conda": conda_exe,
            "docker": docker_exe,
            "install_hints": {"plip_install": plip_hint},
            "eta": {"plip_isolated_env": "2–5 min (conda-forge, includes openbabel)"},
        }

    return {
        "stage": "all",
        "os": os_name,
        "core_ready": core_ready,
        "missing_core": missing_core,
        "pymol_found": bool(pymol_py),
        "pymol_python": pymol_py,
        "packages": pkgs,
        "plip_found": bool(plip_cli or plip_py),
        "plip_cli": plip_cli,
        "plip_in_pymol_python": plip_py,
        "conda": conda_exe,
        "docker": docker_exe,
        "install_hints": {"pymol_install": pymol_hint, "plip_install": plip_hint},
        "eta": {
            "pymol_open_source": "1–3 min (conda-forge)",
            "plip_isolated_env": "2–5 min (conda-forge, includes openbabel)",
        },
    }


def _install_in_isolated_env(conda_exe: str, env_name: str, packages: List[str]) -> int:
    cmd = [conda_exe, "create", "-y", "-n", env_name, "-c", "conda-forge", *packages]
    print("Executing:", " ".join(cmd), flush=True)
    return subprocess.run(cmd).returncode


def main():
    p = argparse.ArgumentParser(description="Check (and optionally install in isolated conda env) core deps & optional PLIP")
    p.add_argument("--stage", default="core", choices=["core", "plip", "all"], help="core=仅查必备(PyMOL/NumPy/Pillow/RDKit)，plip=按需查可选PLIP，all=全量")
    p.add_argument("--install-pymol", action="store_true", help="在独立 conda 环境 pymol_studio 中安装 pymol-open-source + rdkit + pillow + numpy")
    p.add_argument("--install-plip", action="store_true", help="在独立 conda 环境 plip 中安装 plip（不触碰现有 PyMOL 环境）")
    p.add_argument("--yes", action="store_true", help="确认执行安装（安全闸门）")
    a = p.parse_args()

    stage_eff = "all" if (a.install_pymol or a.install_plip) else a.stage
    info = detect_all(stage=stage_eff)
    if not (a.install_pymol or a.install_plip):
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return

    if not a.yes:
        print(json.dumps({"error": "安装操作必须显式传入 --yes，且建议先向用户确认耗时与磁盘空间。", "report": info}, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    if not info["conda"]:
        print(json.dumps({"error": "未找到 conda/mamba，无法自动创建独立环境。请参考 install_hints 手动安装。", "install_hints": info["install_hints"]}, ensure_ascii=False, indent=2))
        raise SystemExit(1)

    if a.install_pymol and not info["pymol_found"]:
        rc = _install_in_isolated_env(info["conda"], "pymol_studio", ["pymol-open-source", "rdkit", "pillow", "numpy"])
        if rc != 0:
            raise SystemExit(rc)

    if a.install_plip and not info["plip_found"]:
        rc = _install_in_isolated_env(info["conda"], "plip", ["plip"])
        if rc != 0:
            raise SystemExit(rc)

    print(json.dumps({"ok": True, "after": detect_all()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
