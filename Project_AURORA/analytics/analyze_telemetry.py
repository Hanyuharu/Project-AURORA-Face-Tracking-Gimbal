"""
Project AURORA — 实机遥测数据分析脚本 (analyze_telemetry.py)

基于 NumPy + Pandas + Matplotlib，对 record_telemetry.py 录制的实机 CSV（兼容 JustFloat 与 CSV 两种模式）
自动完成全指标量化分析并生成 4 联图诊断面板与 JSON/控制台报告。

使用示例：
  python Project_AURORA/analytics/analyze_telemetry.py Project_AURORA/analytics/output/raw/xxx.csv
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# 与固件 aurora_control.h 对齐的判定参数
OUTER_START_RADIUS_PX = 26.5   # 外圆启动半径
INNER_LOCK_RADIUS_PX = 12.0    # 内圆死刹半径
STALL_PROTECT_MA = 3500.0      # 过流保护阈值

FSM_COLORS = {
    "IDLE": "#94a3b8",
    "SEARCH": "#f59e0b",
    "TRACK": "#10b981",
    "PREDICT": "#3b82f6",
    "PROTECT": "#ef4444",
}

FSM_NAMES = {
    0: "IDLE",
    1: "SEARCH",
    2: "TRACK",
    3: "PREDICT",
    4: "PROTECT",
}


def _trapz(y: np.ndarray, x: np.ndarray) -> float:
    """兼容 NumPy 1.x (trapz) 与 NumPy 2.x (trapezoid)。"""
    fn = getattr(np, "trapezoid", None) or np.trapz
    return float(fn(y, x))


def load_telemetry_df(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    if df.empty:
        raise ValueError(f"CSV 文件为空: {csv_path}")

    # 统一时间轴 t_s（若录制中途按过 Reset 导致 STM32 timestamp_ms 回绕归零，自动展开为单调递增连续时间轴）
    if "timestamp_ms" in df.columns:
        ts = df["timestamp_ms"].to_numpy(dtype=float)
        raw_t = df["t_s"].to_numpy(dtype=float) if "t_s" in df.columns else (ts - ts[0]) / 1000.0
        if len(raw_t) > 1 and np.any(np.diff(raw_t) < -0.5):
            unwrapped = np.zeros_like(ts)
            for i in range(1, len(ts)):
                d_ms = ts[i] - ts[i - 1]
                if 0.0 <= d_ms <= 5000.0:
                    unwrapped[i] = unwrapped[i - 1] + d_ms / 1000.0
                else:
                    # 复位重启段：保留约 0.25 s 复位间隙
                    unwrapped[i] = unwrapped[i - 1] + 0.25
            df["t_s"] = unwrapped
        elif "t_s" not in df.columns:
            df["t_s"] = raw_t
    elif "t_s" not in df.columns:
        df["t_s"] = np.arange(len(df), dtype=float) * 0.02

    # 统一状态名
    if "fsm_name" not in df.columns:
        df["fsm_name"] = df["fsm_state"].round().astype(int).map(
            lambda x: FSM_NAMES.get(x, f"UNK_{x}")
        )

    # 统一误差列（JustFloat 输出 filt_err_x/y，CSV 模式输出 err_x/y）
    if "err_x" not in df.columns and "filt_err_x" in df.columns:
        df["err_x"] = df["filt_err_x"]
        df["err_y"] = df["filt_err_y"]

    # 派生分析特征（NumPy 矢量化计算）
    df["err_r_px"] = np.hypot(df["err_x"].to_numpy(dtype=float), df["err_y"].to_numpy(dtype=float))
    t = df["t_s"].to_numpy(dtype=float)
    dt = np.diff(t)
    df["dt_ms"] = np.concatenate([[np.median(dt) * 1000.0 if len(dt) else 20.0], dt * 1000.0])

    # 防止 USB 串口合包导致极小 dt 拉爆数值微分（STM32 固定 50 Hz = 20 ms 发送）
    nominal_dt = float(np.median(dt[dt > 0.005])) if np.any(dt > 0.005) else 0.02
    safe_dt = np.where(dt >= 0.005, dt, nominal_dt)
    yaw_arr = df["yaw_deg"].to_numpy(dtype=float)
    pitch_arr = df["pitch_deg"].to_numpy(dtype=float)
    if len(t) >= 2:
        yaw_vel = np.diff(yaw_arr) / safe_dt
        pitch_vel = np.diff(pitch_arr) / safe_dt
        df["yaw_vel_dps"] = np.concatenate([[yaw_vel[0]], yaw_vel])
        df["pitch_vel_dps"] = np.concatenate([[pitch_vel[0]], pitch_vel])
    else:
        df["yaw_vel_dps"] = 0.0
        df["pitch_vel_dps"] = 0.0
    df["power_w"] = df["power_mw"].to_numpy(dtype=float) / 1000.0
    return df


def compute_metrics(df: pd.DataFrame) -> dict[str, Any]:
    t = df["t_s"].to_numpy(dtype=float)
    duration_s = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    dt_ms = np.diff(t) * 1000.0 if len(t) > 1 else np.array([20.0])
    eff_hz = (len(df) - 1) / duration_s if duration_s > 0 else 0.0

    # 状态占比统计（Pandas groupby）
    fsm_counts = df["fsm_name"].value_counts()
    fsm_breakdown = {
        name: {
            "frames": int(cnt),
            "ratio_pct": round(100.0 * cnt / len(df), 2),
        }
        for name, cnt in fsm_counts.items()
    }

    # 功耗与电流统计（全局 + 按状态分组）
    cur = df["current_ma"].to_numpy(dtype=float)
    pwr_w = df["power_w"].to_numpy(dtype=float)
    energy_j = _trapz(pwr_w, t) if len(t) > 1 else 0.0
    energy_mwh = energy_j / 3.6  # 1 mWh = 3.6 J

    power_by_state: dict[str, dict[str, float]] = {}
    for state_name, grp in df.groupby("fsm_name"):
        g_cur = grp["current_ma"].to_numpy(dtype=float)
        g_pwr = grp["power_w"].to_numpy(dtype=float)
        power_by_state[str(state_name)] = {
            "mean_ma": round(float(np.mean(g_cur)), 2),
            "p95_ma": round(float(np.percentile(g_cur, 95)), 2),
            "peak_ma": round(float(np.max(g_cur)), 2),
            "mean_w": round(float(np.mean(g_pwr)), 3),
        }

    # 追踪精度统计（聚焦 TRACK 状态）
    track_df = df[df["fsm_name"] == "TRACK"]
    tracking_metrics: dict[str, Any] = {"track_frames": int(len(track_df))}
    if len(track_df) > 0:
        ex = track_df["err_x"].to_numpy(dtype=float)
        ey = track_df["err_y"].to_numpy(dtype=float)
        er = track_df["err_r_px"].to_numpy(dtype=float)

        in_outer = er <= OUTER_START_RADIUS_PX
        in_inner = er <= INNER_LOCK_RADIUS_PX

        tracking_metrics.update({
            "rmse_x_px": round(float(np.sqrt(np.mean(ex ** 2))), 2),
            "rmse_y_px": round(float(np.sqrt(np.mean(ey ** 2))), 2),
            "rmse_r_px": round(float(np.sqrt(np.mean(er ** 2))), 2),
            "mae_r_px": round(float(np.mean(er)), 2),
            "p95_r_px": round(float(np.percentile(er, 95)), 2),
            "max_r_px": round(float(np.max(er)), 2),
            "in_outer_circle_pct": round(float(100.0 * np.mean(in_outer)), 2),
            "in_inner_lock_pct": round(float(100.0 * np.mean(in_inner)), 2),
            "max_yaw_vel_dps": round(float(np.max(np.abs(track_df["yaw_vel_dps"]))), 2),
            "max_pitch_vel_dps": round(float(np.max(np.abs(track_df["pitch_vel_dps"]))), 2),
        })
        # 逐个连续锁稳驻留段计算真实稳态抖动（避免把不同站立位置的锁稳角混在一起算标准差）
        dwell_yaw_stds: list[float] = []
        dwell_pitch_stds: list[float] = []
        run_len = 0
        start_pos = 0
        yaw_vals = track_df["yaw_deg"].to_numpy(dtype=float)
        pitch_vals = track_df["pitch_deg"].to_numpy(dtype=float)
        for i, flag in enumerate(in_outer):
            if flag:
                if run_len == 0:
                    start_pos = i
                run_len += 1
            else:
                if run_len >= 15:  # 至少连续 0.3 s 停在静默圈内
                    dwell_yaw_stds.append(float(np.std(yaw_vals[start_pos:i])))
                    dwell_pitch_stds.append(float(np.std(pitch_vals[start_pos:i])))
                run_len = 0
        if run_len >= 15:
            dwell_yaw_stds.append(float(np.std(yaw_vals[start_pos:len(in_outer)])))
            dwell_pitch_stds.append(float(np.std(pitch_vals[start_pos:len(in_outer)])))
        if dwell_yaw_stds:
            tracking_metrics["locked_dwell_count"] = len(dwell_yaw_stds)
            tracking_metrics["locked_yaw_std_deg"] = round(float(np.median(dwell_yaw_stds)), 4)
            tracking_metrics["locked_pitch_std_deg"] = round(float(np.median(dwell_pitch_stds)), 4)

    # 仅在实测 CSV 模式且电流 >= 50 mA 时反算真实 INA219 母线电压 V_bus = P / I（观测满载压降）
    source_mode = str(df["source_mode"].iloc[0]) if "source_mode" in df.columns else "unknown"
    bus_volt_stats: dict[str, float] = {}
    if source_mode == "csv":
        valid_v = df[df["current_ma"] >= 50.0]
        if len(valid_v) >= 5:
            v_bus = valid_v["power_mw"].to_numpy(dtype=float) / valid_v["current_ma"].to_numpy(dtype=float)
            v_bus = v_bus[(v_bus > 2.0) & (v_bus < 12.0)]
            if len(v_bus) >= 5:
                bus_volt_stats = {
                    "mean_v": round(float(np.mean(v_bus)), 2),
                    "p05_v": round(float(np.percentile(v_bus, 5)), 2),
                    "min_v": round(float(np.min(v_bus)), 2),
                }

    return {
        "sampling": {
            "frames": int(len(df)),
            "duration_s": round(duration_s, 3),
            "effective_hz": round(eff_hz, 2),
            "median_dt_ms": round(float(np.median(dt_ms)), 2),
            "max_dt_ms": round(float(np.max(dt_ms)), 2),
            "source_mode": str(df["source_mode"].iloc[0]) if "source_mode" in df.columns else "unknown",
        },
        "fsm_breakdown": fsm_breakdown,
        "motion": {
            "yaw_min_deg": round(float(df["yaw_deg"].min()), 2),
            "yaw_max_deg": round(float(df["yaw_deg"].max()), 2),
            "pitch_min_deg": round(float(df["pitch_deg"].min()), 2),
            "pitch_max_deg": round(float(df["pitch_deg"].max()), 2),
            "peak_yaw_vel_dps": round(float(np.max(np.abs(df["yaw_vel_dps"]))), 2),
            "peak_pitch_vel_dps": round(float(np.max(np.abs(df["pitch_vel_dps"]))), 2),
        },
        "power": {
            "mean_ma": round(float(np.mean(cur)), 2),
            "median_ma": round(float(np.median(cur)), 2),
            "p95_ma": round(float(np.percentile(cur, 95)), 2),
            "peak_ma": round(float(np.max(cur)), 2),
            "min_ma": round(float(np.min(cur)), 2),
            "mean_w": round(float(np.mean(pwr_w)), 3),
            "peak_w": round(float(np.max(pwr_w)), 3),
            "energy_j": round(energy_j, 3),
            "energy_mwh": round(energy_mwh, 4),
            "stall_margin_ma": round(STALL_PROTECT_MA - float(np.max(cur)), 2),
            "bus_voltage": bus_volt_stats,
            "by_state": power_by_state,
        },
        "tracking": tracking_metrics,
    }


def _shade_fsm(ax: plt.Axes, t: np.ndarray, states: np.ndarray) -> None:
    if len(t) == 0:
        return
    start_idx = 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[start_idx]:
            st = str(states[start_idx])
            color = FSM_COLORS.get(st, "#cbd5e1")
            t0 = t[start_idx]
            t1 = t[i - 1] if i < len(states) else t[-1]
            ax.axvspan(t0, t1, color=color, alpha=0.10, lw=0)
            start_idx = i


def plot_dashboard(df: pd.DataFrame, metrics: dict[str, Any], out_png: Path, title: str) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    t = df["t_s"].to_numpy(dtype=float)
    states = df["fsm_name"].to_numpy()

    fig, axes = plt.subplots(4, 1, figsize=(13, 11.4), sharex=True, dpi=140)
    fig.suptitle(
        f"Project AURORA 实机遥测分析 — {title}\n"
        f"采样 {metrics['sampling']['frames']} 帧 ({metrics['sampling']['duration_s']} s @ {metrics['sampling']['effective_hz']} Hz) | "
        f"平均电流 {metrics['power']['mean_ma']:.1f} mA | 峰值 {metrics['power']['peak_ma']:.1f} mA | "
        f"平均功率 {metrics['power']['mean_w']:.2f} W",
        fontsize=12,
        fontweight="bold",
        y=0.985,
        linespacing=1.45,
    )

    # Panel 1: 视觉跟踪误差
    ax = axes[0]
    _shade_fsm(ax, t, states)
    ax.plot(t, df["err_x"], label="err_x (px)", color="#2563eb", lw=1.2)
    ax.plot(t, df["err_y"], label="err_y (px)", color="#f97316", lw=1.2)
    ax.plot(t, df["err_r_px"], label="|err| radial (px)", color="#0f172a", lw=1.0, alpha=0.75)
    ax.axhline(OUTER_START_RADIUS_PX, color="#16a34a", ls="--", lw=0.9, label=f"启动外圆 ±{OUTER_START_RADIUS_PX} px")
    ax.axhline(-OUTER_START_RADIUS_PX, color="#16a34a", ls="--", lw=0.9)
    ax.axhline(INNER_LOCK_RADIUS_PX, color="#22c55e", ls=":", lw=0.9, label=f"死刹内圆 ±{INNER_LOCK_RADIUS_PX} px")
    ax.axhline(-INNER_LOCK_RADIUS_PX, color="#22c55e", ls=":", lw=0.9)
    ax.set_ylabel("像素误差 (px)")
    ax.legend(loc="upper right", ncol=5, fontsize=8)
    ax.grid(True, alpha=0.25)

    # Panel 2: 云台双轴角度
    ax = axes[1]
    _shade_fsm(ax, t, states)
    ax.plot(t, df["yaw_deg"], label="Yaw 偏航角 (°)", color="#0284c7", lw=1.4)
    ax2 = ax.twinx()
    ax2.plot(t, df["pitch_deg"], label="Pitch 俯仰角 (°)", color="#dc2626", lw=1.4)
    ax.set_ylabel("Yaw (°)", color="#0284c7")
    ax2.set_ylabel("Pitch (°)", color="#dc2626")
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8)
    ax.grid(True, alpha=0.25)

    # Panel 3: 角速度变化（反映丝滑度与启停冲击）
    ax = axes[2]
    _shade_fsm(ax, t, states)
    ax.plot(t, df["yaw_vel_dps"], label="Yaw 角速度 (°/s)", color="#0891b2", lw=1.1)
    ax.plot(t, df["pitch_vel_dps"], label="Pitch 角速度 (°/s)", color="#e11d48", lw=1.1)
    ax.axhline(0.0, color="#64748b", lw=0.7)
    ax.set_ylabel("角速度 (°/s)")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(True, alpha=0.25)

    # Panel 4: INA219 舵机电流与功率
    ax = axes[3]
    _shade_fsm(ax, t, states)
    ax.plot(t, df["current_ma"], label="INA219 总电流 (mA)", color="#7c3aed", lw=1.3)
    ax.fill_between(t, 0, df["current_ma"], color="#7c3aed", alpha=0.14)
    ax.axhline(
        metrics["power"]["mean_ma"],
        color="#4c1d95",
        ls="--",
        lw=1.0,
        label=f"均值 {metrics['power']['mean_ma']:.1f} mA",
    )
    ax.set_ylabel("舵机电流 (mA)")
    ax.set_xlabel("时间 t (s)   [背景色: 灰=IDLE  黄=SEARCH  绿=TRACK  蓝=PREDICT  红=PROTECT]")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(True, alpha=0.25)

    fig.tight_layout(rect=[0, 0, 1, 0.92])
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)


def print_report(metrics: dict[str, Any], csv_path: Path, png_path: Path) -> None:
    s = metrics["sampling"]
    p = metrics["power"]
    m = metrics["motion"]
    tr = metrics["tracking"]

    print("\n" + "=" * 68)
    print(f"Project AURORA 实机遥测分析报告: {csv_path.name}")
    print("=" * 68)
    print(
        f"[采样健康度] 模式={s['source_mode']} | 帧数={s['frames']} | 时长={s['duration_s']} s | "
        f"实测速率={s['effective_hz']} Hz | 中位间隔={s['median_dt_ms']} ms (最大 {s['max_dt_ms']} ms)"
    )
    fsm_str = ", ".join(f"{k}: {v['frames']}帧 ({v['ratio_pct']}%)" for k, v in metrics["fsm_breakdown"].items())
    print(f"[状态机分布] {fsm_str}")
    print(
        f"[双轴运动范围] Yaw: [{m['yaw_min_deg']:.2f}°, {m['yaw_max_deg']:.2f}°] (峰值角速度 {m['peak_yaw_vel_dps']:.1f} °/s) | "
        f"Pitch: [{m['pitch_min_deg']:.2f}°, {m['pitch_max_deg']:.2f}°] (峰值角速度 {m['peak_pitch_vel_dps']:.1f} °/s)"
    )
    print(
        f"[INA219 功耗] 均值={p['mean_ma']:.1f} mA ({p['mean_w']:.2f} W) | 中位数={p['median_ma']:.1f} mA | "
        f"P95={p['p95_ma']:.1f} mA | 峰值={p['peak_ma']:.1f} mA ({p['peak_w']:.2f} W) | "
        f"总耗能={p['energy_j']:.2f} J ({p['energy_mwh']:.4f} mWh)"
    )
    if p.get("bus_voltage"):
        bv = p["bus_voltage"]
        print(f"[实测 6V 母线电压] 均值={bv['mean_v']:.2f} V | P05={bv['p05_v']:.2f} V | 满载最低={bv['min_v']:.2f} V")
    if tr["track_frames"] > 0:
        print(
            f"[TRACK 追踪精度] 有效帧={tr['track_frames']} | "
            f"RMSE(X/Y/R)={tr['rmse_x_px']}/{tr['rmse_y_px']}/{tr['rmse_r_px']} px | "
            f"P95误差={tr['p95_r_px']} px | 外圆内占比={tr['in_outer_circle_pct']}% | 内圆锁稳占比={tr['in_inner_lock_pct']}%"
        )
        if "locked_yaw_std_deg" in tr:
            print(
                f"[锁稳抖动度] Yaw σ={tr['locked_yaw_std_deg']}° | Pitch σ={tr['locked_pitch_std_deg']}°"
            )
    else:
        print("[TRACK 追踪精度] 本次录制未进入 TRACK 状态（无手机人脸锁定时属正常，如处于 SEARCH/IDLE）")
    print(f"[输出图表] {png_path}")
    print("=" * 68)


def main() -> int:
    parser = argparse.ArgumentParser(description="Project AURORA NumPy/Pandas 实机遥测分析脚本")
    parser.add_argument("csv_path", type=Path, help="record_telemetry.py 生成的 CSV 文件路径")
    parser.add_argument("--out-png", type=Path, default=None, help="输出 PNG 图表路径")
    parser.add_argument("--out-json", type=Path, default=None, help="输出 JSON 指标路径")
    args = parser.parse_args()

    df = load_telemetry_df(args.csv_path)
    metrics = compute_metrics(df)

    out_dir = Path(__file__).resolve().parent / "output" / "reports"
    stem = args.csv_path.stem
    png_path = args.out_png or (out_dir / f"{stem}_report.png")
    json_path = args.out_json or (out_dir / f"{stem}_metrics.json")

    plot_dashboard(df, metrics, png_path, title=stem)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    print_report(metrics, args.csv_path, png_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
