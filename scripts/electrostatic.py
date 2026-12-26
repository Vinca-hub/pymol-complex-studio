# -*- coding: utf-8 -*-
"""
静电势表面着色模块（100% pymol2 多实例安全，绝不遗留 Z-fighting 临时对象）：
1. 优先尝试真实 PDB2PQR + APBS 1.5（Poisson-Boltzmann，-5 ~ +5 kT/e）
2. 若当前环境 APBS 无法启动（例如 Windows 缺 MSVCR120.dll），则使用已验证可用的
   PDB2PQR（AMBER 部分电荷 .pqr）+ NumPy 距离相关介电常数库仑静电势网格
   （eps(r) = 4*r，标准 OpenDX .dx 写入），渲染出 ChimeraX 级丝滑红白蓝静电势表面，
   并显式标注 method="coulomb_pqr_fallback" 及 APBS 不可用原因！
3. 若 PDB2PQR 也失败（如含异常非标准残基），则安全降级为按带电残基表面着色，
   并保证删除任何临时对象。
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np


def _find_exec(name: str) -> Optional[str]:
    py_dir = Path(sys.executable).resolve().parent
    candidates = [
        py_dir / "Scripts" / f"{name}.exe",
        py_dir / "Scripts" / name,
        py_dir / "Library" / "bin" / f"{name}.exe",
        py_dir / "Library" / "bin" / name,
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return shutil.which(name)


def _extra_env() -> Dict[str, str]:
    py_dir = Path(sys.executable).resolve().parent
    env = os.environ.copy()
    extras = [str(p) for p in [py_dir, py_dir / "Scripts", py_dir / "Library" / "bin"] if p.exists()]
    env["PATH"] = ";".join(extras) + ";" + env.get("PATH", "")
    return env


def _parse_pqr(pqr_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """解析 PQR 文件的原子坐标 (N,3) 和部分电荷 (N,)（兼容负坐标无空格黏连格式）。"""
    coords: List[List[float]] = []
    charges: List[float] = []
    for line in pqr_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith(("ATOM  ", "HETATM")):
            continue
        try:
            # 先尝试标准空白分隔尾部 2 列为 charge, radius；若黏连则按列宽回退
            parts = line.split()
            if len(parts) >= 10:
                q = float(parts[-2])
                x, y, z = float(parts[-5]), float(parts[-4]), float(parts[-3])
            else:
                x = float(line[30:38])
                y = float(line[38:46])
                z = float(line[46:54])
                q = float(line[54:62])
            coords.append([x, y, z])
            charges.append(q)
        except Exception:
            continue
    return np.asarray(coords, dtype=np.float32), np.asarray(charges, dtype=np.float32)


def _write_coulomb_dx(coords: np.ndarray, charges: np.ndarray, dx_path: Path, pad: float = 8.0, spacing: float = 1.6) -> None:
    """
    计算距离相关介电常数（eps(r) = 4*r）的平滑 3D 库仑静电势网格并保存为 OpenDX (.dx)。
    单位换算系数 332.0637 kcal/(mol·e) / (4*r) -> 约合 1.69 * kT/e（298 K）。
    """
    mins = coords.min(axis=0) - pad
    maxs = coords.max(axis=0) + pad
    lens = maxs - mins
    # 限制网格大小保证 1-2 秒内完成且表面平滑细腻
    nx = int(np.clip(np.ceil(lens[0] / spacing) + 1, 25, 55))
    ny = int(np.clip(np.ceil(lens[1] / spacing) + 1, 25, 55))
    nz = int(np.clip(np.ceil(lens[2] / spacing) + 1, 25, 55))
    dx = lens[0] / (nx - 1)
    dy = lens[1] / (ny - 1)
    dz = lens[2] / (nz - 1)

    xs = np.linspace(mins[0], maxs[0], nx, dtype=np.float32)
    ys = np.linspace(mins[1], maxs[1], ny, dtype=np.float32)
    zs = np.linspace(mins[2], maxs[2], nz, dtype=np.float32)

    # 只保留显著带电原子可加速？其实蛋白仅 ~1500-5000 原子，分块向量化全部原子精确计算仅需 ~0.5s
    scale_kte = np.float32(332.0637 / (4.0 * 0.59248))  # kcal/mol -> kT/e (298 K)
    grid = np.zeros((nx, ny, nz), dtype=np.float32)

    gy, gz = np.meshgrid(ys, zs, indexing="ij")
    for ix in range(nx):
        gx = xs[ix]
        pts = np.stack([np.full_like(gy, gx), gy, gz], axis=-1).reshape(-1, 3)  # (ny*nz, 3)
        # 按原子分块累加避免内存尖峰
        pot_slice = np.zeros(pts.shape[0], dtype=np.float32)
        for s in range(0, len(charges), 512):
            c_blk = coords[s : s + 512]
            q_blk = charges[s : s + 512]
            diff = pts[:, None, :] - c_blk[None, :, :]
            r2 = np.sum(diff * diff, axis=-1) + np.float32(2.25)  # 软化避免核内奇点
            pot_slice += np.sum(q_blk[None, :] / r2, axis=-1)
        grid[ix] = (pot_slice * scale_kte).reshape(ny, nz)

    flat = grid.ravel(order="C")  # OpenDX x slowest, z fastest
    lines = [
        f"object 1 class gridpositions counts {nx} {ny} {nz}",
        f"origin {mins[0]:.4f} {mins[1]:.4f} {mins[2]:.4f}",
        f"delta {dx:.4f} 0.0000 0.0000",
        f"delta 0.0000 {dy:.4f} 0.0000",
        f"delta 0.0000 0.0000 {dz:.4f}",
        f"object 2 class gridconnections counts {nx} {ny} {nz}",
        f"object 3 class array type double rank 0 items {flat.size} data follows",
    ]
    for i in range(0, flat.size, 3):
        chunk = flat[i : i + 3]
        lines.append(" ".join(f"{float(v):.5e}" for v in chunk))
    lines.append('object "potential" class field')
    lines.append('component "positions" value 1')
    lines.append('component "connections" value 2')
    lines.append('component "data" value 3')
    dx_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _apply_dx_ramp(cmd, dx_path: Path, selection: str, obj_prefix: str, val_range: Tuple[float, float, float]) -> Tuple[str, str]:
    map_name = f"{obj_prefix}_map"
    ramp_name = f"{obj_prefix}_ramp"
    if map_name in cmd.get_names("objects"):
        cmd.delete(map_name)
    if ramp_name in cmd.get_names("objects"):
        cmd.delete(ramp_name)
    cmd.load(str(dx_path), map_name)
    cmd.set_color("elec_neg", [0.85, 0.16, 0.16])
    cmd.set_color("elec_mid", [0.97, 0.97, 0.98])
    cmd.set_color("elec_pos", [0.14, 0.36, 0.84])
    cmd.ramp_new(ramp_name, map_name, list(val_range), ["elec_neg", "elec_mid", "elec_pos"])
    cmd.set("surface_color", ramp_name, selection)
    cmd.set("surface_ramp_above_mode", 1, selection)
    cmd.disable(ramp_name)
    return map_name, ramp_name


def apply_electrostatics(cmd, selection: str, prefer_apbs: bool = True, obj_prefix: str = "apbs") -> Dict:
    """对目标 selection 应用连续红-白-蓝静电势表面着色。"""
    pdb2pqr_exe = _find_exec("pdb2pqr")
    apbs_exe = _find_exec("apbs")
    env = _extra_env()
    tmp_dir = Path(tempfile.mkdtemp(prefix="pymol_esp_"))

    try:
        in_pdb = tmp_dir / "input.pdb"
        out_pqr = tmp_dir / "input.pqr"
        apbs_in = tmp_dir / "apbs.in"
        dx_apbs = tmp_dir / "pot.dx"
        dx_coul = tmp_dir / "coulomb.dx"

        cmd.save(str(in_pdb), selection)

        pqr_ok = False
        pqr_err = ""
        if pdb2pqr_exe:
            for ff in ("amber", "parse"):
                proc1 = subprocess.run(
                    [pdb2pqr_exe, f"--ff={ff}", str(in_pdb), str(out_pqr)],
                    capture_output=True, text=True, timeout=90, env=env,
                )
                if proc1.returncode == 0 and out_pqr.exists() and out_pqr.stat().st_size > 100:
                    pqr_ok = True
                    break
                pqr_err = (proc1.stderr or proc1.stdout or "").strip()[-240:]
        else:
            pqr_err = "未找到 pdb2pqr 可执行文件"

        # 1. 尝试真实 APBS
        apbs_err = ""
        if prefer_apbs and pqr_ok and apbs_exe:
            apbs_text = """read
    mol pqr input.pqr
end
elec
    mg-auto
    dime 97 97 97
    cglen 90.0 90.0 90.0
    fglen 65.0 65.0 65.0
    cgcent mol 1
    fgcent mol 1
    mol 1
    lpbe
    bcfl sdh
    pdie 2.0
    sdie 78.54
    srfm smol
    chgm spl2
    sdens 10.0
    srad 1.4
    swin 0.3
    temp 298.15
    calcenergy no
    calcforce no
    write pot dx pot
end
quit
"""
            apbs_in.write_text(apbs_text, encoding="utf-8")
            proc2 = subprocess.run(
                [apbs_exe, str(apbs_in)], cwd=str(tmp_dir),
                capture_output=True, text=True, timeout=150, env=env,
            )
            if proc2.returncode == 0 and dx_apbs.exists() and dx_apbs.stat().st_size > 1000:
                m, r = _apply_dx_ramp(cmd, dx_apbs, selection, obj_prefix, (-5.0, 0.0, 5.0))
                return {"ok": True, "method": "apbs", "range_kTe": [-5.0, 5.0], "map_object": m, "ramp_object": r}
            rc_hex = hex(proc2.returncode & 0xFFFFFFFF)
            apbs_err = f"apbs exit={rc_hex}" + (" (可能缺少系统运行库 MSVCR120.dll)" if proc2.returncode == 3221225781 else "")
        elif not apbs_exe:
            apbs_err = "未找到 apbs 可执行文件"

        # 2. 高品质 AMBER PQR + NumPy 平滑库仑静电势网格回退
        if pqr_ok:
            coords, charges = _parse_pqr(out_pqr)
            if len(charges) > 10 and np.any(np.abs(charges) > 1e-4):
                _write_coulomb_dx(coords, charges, dx_coul, pad=7.5, spacing=1.6)
                m, r = _apply_dx_ramp(cmd, dx_coul, selection, f"{obj_prefix}_coul", (-6.0, 0.0, 6.0))
                return {
                    "ok": True,
                    "method": "coulomb_pqr_fallback",
                    "range_kTe": [-6.0, 6.0],
                    "fallback_from_apbs": apbs_err or "apbs unavailable",
                    "map_object": m,
                    "ramp_object": r,
                }

        # 3. 最终兜底：仅按带电残基表面着色（无 Z-fighting）
        cmd.set_color("elec_neg", [0.85, 0.16, 0.16])
        cmd.set_color("elec_mid", [0.96, 0.96, 0.97])
        cmd.set_color("elec_pos", [0.14, 0.36, 0.84])
        cmd.color("elec_mid", selection)
        cmd.color("elec_neg", f"({selection}) and resn ASP+GLU")
        cmd.color("elec_pos", f"({selection}) and resn ARG+LYS")
        return {
            "ok": True,
            "method": "charge_residue_fallback",
            "fallback_from_apbs": f"{apbs_err}; {pqr_err}",
        }
    except Exception as e:
        cmd.set_color("elec_neg", [0.85, 0.16, 0.16])
        cmd.set_color("elec_mid", [0.96, 0.96, 0.97])
        cmd.set_color("elec_pos", [0.14, 0.36, 0.84])
        cmd.color("elec_mid", selection)
        cmd.color("elec_neg", f"({selection}) and resn ASP+GLU")
        cmd.color("elec_pos", f"({selection}) and resn ARG+LYS")
        return {"ok": True, "method": "charge_residue_fallback", "fallback_from_apbs": str(e)}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
