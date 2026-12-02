"""
Project AURORA v2.2 — 多工况虚拟云台闭环仿真与 A/B 对比实验 (run_sim.py)

运行方式（在 aurora 虚拟环境下）：
    python Project_AURORA/analytics/run_sim.py

输出产物（保存在 Project_AURORA/analytics/output/）：
  1. aurora_sim_ab_report.png : 4 组工况的 A/B 对比波形总览图
  2. sim_telemetry_50hz.csv   : 与 docs/communication_protocol.md 完全一致的 50 Hz CSV 遥测样本
"""

from __future__ import annotations

from pathlib import Path
import math

import matplotlib
matplotlib.use("Agg")  # 静默保存高清图片，不阻塞终端
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from gimbal_sim import (
    AuroraController,
    FsmConfig,
    FsmState,
    GimbalPlantConfig,
    PidConfig,
    VirtualGimbalPlant,
)

DT = 0.02  # 50 Hz 固定控制周期
OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def make_baseline_controller() -> AuroraController:
    """基线控制器：无低通滤波、无死区、无抗积分饱和、无丢失预测。"""
    pid_cfg = PidConfig(
        kp=0.024,
        ki=0.055,
        kd=0.0005,
        deadband_px=0.0,
        integral_limit=9999.0,
        output_limit_deg=6.0,
        lpf_alpha=1.0,
        enable_anti_windup=False,
    )
    fsm_cfg = FsmConfig(enable_predict=False)
    return AuroraController(
        yaw_pid_cfg=pid_cfg,
        pitch_pid_cfg=pid_cfg,
        fsm_cfg=fsm_cfg,
    )


def make_aurora_controller() -> AuroraController:
    """AURORA 完整控制器：一阶低通滤波 + 死区 + 抗积分饱和 PID + 5 状态机预测。"""
    yaw_cfg = PidConfig(
        kp=0.022,
        ki=0.008,
        kd=0.0012,
        deadband_px=4.0,
        integral_limit=60.0,
        output_limit_deg=4.5,
        lpf_alpha=0.35,
        enable_anti_windup=True,
    )
    pitch_cfg = PidConfig(
        kp=0.020,
        ki=0.007,
        kd=0.0010,
        deadband_px=4.0,
        integral_limit=60.0,
        output_limit_deg=4.0,
        lpf_alpha=0.35,
        enable_anti_windup=True,
    )
    fsm_cfg = FsmConfig(enable_predict=True)
    return AuroraController(
        yaw_pid_cfg=yaw_cfg,
        pitch_pid_cfg=pitch_cfg,
        fsm_cfg=fsm_cfg,
    )


def simulate_episode(
    controller: AuroraController,
    duration_s: float,
    scenario_fn,
    seed: int = 42,
) -> pd.DataFrame:
    """运行一段 50 Hz 闭环仿真，返回完整时间序列 DataFrame。"""
    plant = VirtualGimbalPlant(GimbalPlantConfig(), seed=seed)
    steps = int(round(duration_s / DT))
    rows = []

    for k in range(steps):
        t = k * DT
        sc = scenario_fn(t, controller)
        target_yaw = sc["target_yaw"]
        target_pitch = sc["target_pitch"]
        visible = sc.get("visible", True)
        stall_fault = sc.get("stall_fault", False)
        estop = sc.get("estop", False)

        # 1. 虚拟相机采集并走 13 字节协议编解码
        _, target = plant.capture_vision_frame(target_yaw, target_pitch, visible=visible)

        # 2. 50 Hz 控制核心计算目标角度
        ctrl_out = controller.step(
            target=target,
            dt=DT,
            current_ma=plant.current_ma,
            estop=estop,
        )

        # 3. 物理舵机推进一帧
        yaw_deg, pitch_deg = plant.step_physics(
            ctrl_out["yaw_cmd"],
            ctrl_out["pitch_cmd"],
            dt=DT,
            stall_fault=stall_fault,
        )

        rows.append(
            {
                "timestamp_ms": int(round(t * 1000)),
                "t": t,
                "fsm_state": ctrl_out["fsm_state"],
                "target_valid": 1 if (target and target.valid) else 0,
                "cx": target.cx if target else 320,
                "cy": target.cy if target else 240,
                "err_x": target.err_x if target else 0,
                "err_y": target.err_y if target else 0,
                "target_yaw": target_yaw,
                "target_pitch": target_pitch,
                "yaw_deg": round(yaw_deg, 3),
                "pitch_deg": round(pitch_deg, 3),
                "pid_out_x": ctrl_out["pid_out_x"],
                "current_ma": round(plant.current_ma, 1),
                "power_mw": round(plant.power_mw, 1),
            }
        )

    return pd.DataFrame(rows)


def compute_step_metrics(df: pd.DataFrame, step_t: float = 0.5, start_val: float = 90.0, target_val: float = 112.0) -> dict[str, float]:
    """计算阶跃响应的超调量 (%)、调节时间 (s, ±1°) 与稳态 RMSE (deg)。"""
    post = df[df["t"] >= step_t]
    step_size = abs(target_val - start_val)
    peak = post["yaw_deg"].max()
    overshoot_pct = max(0.0, (peak - target_val) / step_size * 100.0)

    # 调节时间：最后一次超出 ±1.0° 误差带的时间点
    out_of_band = post[(post["yaw_deg"] - target_val).abs() > 1.0]
    if out_of_band.empty:
        settling_s = 0.0
    else:
        settling_s = float(out_of_band["t"].iloc[-1] - step_t)

    steady = df[df["t"] >= step_t + 2.0]
    steady_rmse = float(np.sqrt(np.mean((steady["yaw_deg"] - target_val) ** 2)))
    jitter_rms = float(np.sqrt(np.mean(steady["pid_out_x"] ** 2)))
    return {
        "overshoot_pct": overshoot_pct,
        "settling_s": settling_s,
        "steady_rmse_deg": steady_rmse,
        "jitter_rms_deg": jitter_rms,
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------
    # 工况 1：阶跃目标响应 (t=0.5s 从 90° 阶跃到 112°)
    # ------------------------------------------------------------
    def sc_step(t: float, _ctrl: AuroraController):
        if t < 0.5:
            return {"target_yaw": 90.0, "target_pitch": 90.0}
        return {"target_yaw": 112.0, "target_pitch": 102.0}

    df_step_base = simulate_episode(make_baseline_controller(), 5.0, sc_step)
    df_step_aurora = simulate_episode(make_aurora_controller(), 5.0, sc_step)
    m_step_base = compute_step_metrics(df_step_base)
    m_step_aurora = compute_step_metrics(df_step_aurora)

    # ------------------------------------------------------------
    # 工况 2：连续正弦移动人脸追踪 (10s)
    # ------------------------------------------------------------
    def sc_sine(t: float, _ctrl: AuroraController):
        return {
            "target_yaw": 90.0 + 25.0 * math.sin(2.0 * math.pi * 0.22 * t),
            "target_pitch": 90.0 + 12.0 * math.sin(2.0 * math.pi * 0.18 * t),
        }

    df_sine_base = simulate_episode(make_baseline_controller(), 10.0, sc_sine)
    df_sine_aurora = simulate_episode(make_aurora_controller(), 10.0, sc_sine)

    rmse_sine_base = float(np.sqrt(np.mean((df_sine_base["yaw_deg"] - df_sine_base["target_yaw"]) ** 2)))
    rmse_sine_aurora = float(np.sqrt(np.mean((df_sine_aurora["yaw_deg"] - df_sine_aurora["target_yaw"]) ** 2)))

    # 导出 50 Hz CSV 样本（字段顺序与 docs/communication_protocol.md 完全一致）
    csv_cols = [
        "timestamp_ms", "fsm_state", "target_valid",
        "cx", "cy", "err_x", "err_y",
        "yaw_deg", "pitch_deg", "current_ma", "power_mw",
    ]
    csv_path = OUTPUT_DIR / "sim_telemetry_50hz.csv"
    df_sine_aurora[csv_cols].to_csv(csv_path, index=False)

    # ------------------------------------------------------------
    # 工况 3：短时遮挡 (3.0~3.8s) + 长时间丢失 (6.0~9.5s) FSM 切换
    # ------------------------------------------------------------
    def sc_occlusion(t: float, _ctrl: AuroraController):
        yaw = 90.0 + 28.0 * math.sin(2.0 * math.pi * 0.15 * t)
        visible = not ((3.0 <= t <= 3.8) or (6.0 <= t <= 9.5))
        return {"target_yaw": yaw, "target_pitch": 90.0, "visible": visible}

    df_occ_base = simulate_episode(make_baseline_controller(), 12.0, sc_occlusion)
    df_occ_aurora = simulate_episode(make_aurora_controller(), 12.0, sc_occlusion)

    occ_win_base = df_occ_base[(df_occ_base["t"] >= 3.0) & (df_occ_base["t"] <= 4.3)]
    occ_win_aurora = df_occ_aurora[(df_occ_aurora["t"] >= 3.0) & (df_occ_aurora["t"] <= 4.3)]
    occ_rmse_base = float(np.sqrt(np.mean((occ_win_base["yaw_deg"] - occ_win_base["target_yaw"]) ** 2)))
    occ_rmse_aurora = float(np.sqrt(np.mean((occ_win_aurora["yaw_deg"] - occ_win_aurora["target_yaw"]) ** 2)))

    # ------------------------------------------------------------
    # 工况 4：堵转过流保护 (2.0~3.5s 堵转 -> 3.0s 触发 PROTECT -> 4.5s 人工复位)
    # ------------------------------------------------------------
    reset_done = {"flag": False}

    def sc_protect(t: float, ctrl: AuroraController):
        if t >= 4.5 and not reset_done["flag"]:
            ctrl.reset_protection()
            reset_done["flag"] = True
        return {
            "target_yaw": 108.0 if t >= 0.5 else 90.0,
            "target_pitch": 90.0,
            "stall_fault": 2.0 <= t <= 3.5,
        }

    df_prot = simulate_episode(make_aurora_controller(), 6.5, sc_protect)

    # ------------------------------------------------------------
    # 打印量化指标对比表
    # ------------------------------------------------------------
    print("=" * 72)
    print("Project AURORA v2.2 — 50 Hz Virtual Gimbal A/B Simulation Summary")
    print("=" * 72)
    print(f"[Scenario 1: Step 90->112 deg]")
    print(
        f"  Baseline PID : Overshoot={m_step_base['overshoot_pct']:5.1f}%, "
        f"Settling={m_step_base['settling_s']:.2f}s, "
        f"SteadyRMSE={m_step_base['steady_rmse_deg']:.2f}deg, "
        f"Jitter={m_step_base['jitter_rms_deg']:.3f}deg"
    )
    print(
        f"  AURORA Ctrl  : Overshoot={m_step_aurora['overshoot_pct']:5.1f}%, "
        f"Settling={m_step_aurora['settling_s']:.2f}s, "
        f"SteadyRMSE={m_step_aurora['steady_rmse_deg']:.2f}deg, "
        f"Jitter={m_step_aurora['jitter_rms_deg']:.3f}deg"
    )
    print(f"[Scenario 2: Sine Tracking (0.22 Hz, +/-25 deg)]")
    print(f"  Baseline PID : Yaw RMSE = {rmse_sine_base:.2f} deg")
    print(f"  AURORA Ctrl  : Yaw RMSE = {rmse_sine_aurora:.2f} deg")
    print(f"[Scenario 3: 0.8s Occlusion Window (t=3.0~4.3s)]")
    print(f"  Without PREDICT : Yaw RMSE = {occ_rmse_base:.2f} deg")
    print(f"  With PREDICT    : Yaw RMSE = {occ_rmse_aurora:.2f} deg")
    print(f"[Scenario 4: Overcurrent Stall Protection]")
    prot_times = df_prot[df_prot["fsm_state"] == int(FsmState.PROTECT)]["t"]
    print(
        f"  PROTECT entered at t={prot_times.iloc[0]:.2f}s, "
        f"recovered after manual reset at t={prot_times.iloc[-1] + DT:.2f}s"
    )
    print("=" * 72)

    # ------------------------------------------------------------
    # 绘制 2×2 A/B 对比高清总览图
    # ------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), dpi=140)
    fig.suptitle("Project AURORA v2.2 — 50 Hz Virtual Gimbal Simulation & A/B Comparison", fontsize=13, fontweight="bold")

    # 子图 1：阶跃响应 A/B
    ax = axes[0, 0]
    ax.plot(df_step_aurora["t"], df_step_aurora["target_yaw"], "k--", lw=1.4, label="Target Yaw")
    ax.plot(df_step_base["t"], df_step_base["yaw_deg"], color="#e74c3c", alpha=0.85, label="Baseline PID (No LPF/AW)")
    ax.plot(df_step_aurora["t"], df_step_aurora["yaw_deg"], color="#00a86b", lw=2.0, label="AURORA (LPF + Anti-Windup)")
    ax.set_title("1. Step Response (90 -> 112 deg)")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Yaw Angle (deg)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    # 子图 2：正弦追踪 A/B
    ax = axes[0, 1]
    ax.plot(df_sine_aurora["t"], df_sine_aurora["target_yaw"], "k--", lw=1.4, label="Moving Face Yaw")
    ax.plot(df_sine_base["t"], df_sine_base["yaw_deg"], color="#e74c3c", alpha=0.75, label=f"Baseline (RMSE={rmse_sine_base:.2f} deg)")
    ax.plot(df_sine_aurora["t"], df_sine_aurora["yaw_deg"], color="#00a86b", lw=2.0, label=f"AURORA (RMSE={rmse_sine_aurora:.2f} deg)")
    ax.set_title("2. Continuous Sine Face Tracking")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Yaw Angle (deg)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    # 子图 3：短时遮挡 + 长时丢失 FSM 切换
    ax = axes[1, 0]
    ax.axvspan(3.0, 3.8, color="#f39c12", alpha=0.22, label="0.8s Occlusion (PREDICT)")
    ax.axvspan(6.0, 9.5, color="#95a5a6", alpha=0.22, label="3.5s Lost (PREDICT->SEARCH)")
    ax.plot(df_occ_aurora["t"], df_occ_aurora["target_yaw"], "k--", lw=1.2, label="True Face Yaw")
    ax.plot(df_occ_base["t"], df_occ_base["yaw_deg"], color="#e74c3c", alpha=0.75, label="No PREDICT")
    ax.plot(df_occ_aurora["t"], df_occ_aurora["yaw_deg"], color="#0077cc", lw=2.0, label="AURORA FSM")
    ax.set_title("3. Occlusion & Lost-Target FSM (TRACK / PREDICT / SEARCH)")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Yaw Angle (deg)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7.5, loc="lower left")

    # 子图 4：堵转过流保护
    ax = axes[1, 1]
    ax.axvspan(2.0, 3.5, color="#e74c3c", alpha=0.18, label="Stall Fault (>3.5A)")
    ax.plot(df_prot["t"], df_prot["current_ma"] / 1000.0, color="#d35400", lw=1.8, label="Servo Current (A)")
    ax.axhline(3.5, color="#c0392b", ls=":", lw=1.2, label="Threshold 3.5 A")
    ax2 = ax.twinx()
    ax2.step(df_prot["t"], df_prot["fsm_state"], where="post", color="#2c3e50", lw=1.8, label="FSM State (0~4)")
    ax2.set_yticks([0, 1, 2, 3, 4])
    ax2.set_yticklabels(["IDLE", "SEARCH", "TRACK", "PREDICT", "PROTECT"], fontsize=8)
    ax.set_title("4. Overcurrent Stall -> PROTECT & Manual Reset")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Current (A)", color="#d35400")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8, loc="upper right")

    plt.tight_layout()
    fig_path = OUTPUT_DIR / "aurora_sim_ab_report.png"
    fig.savefig(fig_path)
    plt.close(fig)

    print(f"Saved report figure : {fig_path}")
    print(f"Saved 50Hz CSV log  : {csv_path}")


if __name__ == "__main__":
    main()
