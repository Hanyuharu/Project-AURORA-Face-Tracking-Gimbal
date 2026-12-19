"""
Project AURORA v2.2 — 2-DOF 虚拟云台物理模型与 50 Hz 控制核心 (gimbal_sim.py)

严格对齐 docs/architecture.md 的 STM32 Control_Task (50 Hz) 设计：
  1. LowPassFilter      : 一阶低通滤波器（平滑人脸检测框抖动）
  2. PidController      : 抗积分饱和 PID（像素死区 + 积分限幅 + 条件积分 + 输出限幅）
  3. AuroraController   : 5 状态有限状态机 (IDLE / SEARCH / TRACK / PREDICT / PROTECT)
  4. VirtualGimbalPlant : 2-DOF 20kg 舵机云台物理模型（一阶惯性延迟 + 限速 + 机械限位 + 视觉噪声 + 电流估算）
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import math
import random

from protocol import (
    CENTER_X,
    CENTER_Y,
    VIRTUAL_HEIGHT,
    VIRTUAL_WIDTH,
    VisionTarget,
    pack_vision_frame,
    parse_vision_frame,
)


class FsmState(IntEnum):
    """5 状态有限状态机编号（与 architecture.md / VOFA+ 遥测编号一致）。"""
    IDLE = 0      # 待机回中
    SEARCH = 1    # 自动巡航扫描
    TRACK = 2     # 50 Hz 闭环追踪
    PREDICT = 3   # 短时丢失惯性预测 (0 ~ 1.0 s)
    PROTECT = 4   # 过流堵转 / 急停安全保护


@dataclass
class GimbalPlantConfig:
    """虚拟 2-DOF 云台与摄像头物理参数。"""
    yaw_min: float = 15.0
    yaw_max: float = 165.0
    yaw_center: float = 90.0

    pitch_min: float = 45.0
    pitch_max: float = 135.0
    pitch_center: float = 90.0

    servo_tau_s: float = 0.06       # 20kg 金属舵机一阶响应时间常数 (s)
    max_speed_deg_s: float = 300.0  # 舵机最大角速度 (deg/s)
    fov_x_deg: float = 60.0         # 水平视场角 (deg) -> 640 px
    fov_y_deg: float = 45.0         # 垂直视场角 (deg) -> 480 px
    cam_noise_px: float = 2.0       # MediaPipe 框坐标抖动标准差 (px)


@dataclass
class PidConfig:
    """单轴 PID 与低通滤波参数（与 STM32 aurora_control.c 架构对齐）。"""
    kp: float = 0.014
    ki: float = 0.008
    kd: float = 0.0006
    d_lpf_alpha: float = 0.25         # 微分项一阶低通滤波系数 (1.0 = 关闭 D 滤波)
    deadband_px: float = 8.0          # 连续软死区（像素），防止微抖与边界突跳
    integral_limit: float = 120.0     # 积分项绝对值上限
    output_limit_deg: float = 2.0     # 单步 (20 ms) 最大角度增量 (2°/20ms = 100°/s)
    lpf_alpha: float = 0.22           # 一阶低通滤波系数 (1.0 = 关闭滤波)
    enable_anti_windup: bool = True   # 是否开启抗积分饱和


@dataclass
class FsmConfig:
    """5 状态机切换与保护阈值（与 architecture.md 对齐）。"""
    predict_timeout_s: float = 1.0      # 短时丢失预测最长持续时间 (s)
    search_idle_delay_s: float = 3.0    # IDLE 无目标超过 3s 进入自动巡航
    search_amp_deg: float = 35.0        # 巡航扫描幅度 (±35°)
    search_freq_hz: float = 0.15        # 巡航正弦频率 (Hz)
    predict_decay: float = 0.92         # 预测阶段每 20ms 的速度衰减因子
    overcurrent_ma: float = 3500.0      # 过流堵转阈值 (3.5 A)
    overcurrent_hold_s: float = 1.0     # 持续过流 1.0 s 触发保护
    enable_predict: bool = True         # 是否启用丢失预测（A/B 对比开关）


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class LowPassFilter:
    """一阶低通滤波器：y[k] = alpha * x[k] + (1 - alpha) * y[k-1]。"""

    def __init__(self, alpha: float = 0.35) -> None:
        self.alpha = _clamp(alpha, 0.01, 1.0)
        self._initialized = False
        self._y = 0.0

    def reset(self, value: float = 0.0) -> None:
        self._initialized = False
        self._y = value

    def update(self, x: float) -> float:
        if not self._initialized:
            self._y = x
            self._initialized = True
        else:
            self._y = self.alpha * x + (1.0 - self.alpha) * self._y
        return self._y


class PidController:
    """
    增量式/速度输出型抗积分饱和 PID（输出为本周期云台角度增量 Δangle）。
    输入：像素误差 err (px)；输出：本周期舵机目标角度增量 (deg)。
    """

    def __init__(self, cfg: PidConfig) -> None:
        self.cfg = cfg
        self.integral = 0.0
        self.prev_err = 0.0
        self.d_filt = 0.0
        self._has_prev = False

    def reset(self) -> None:
        self.integral = 0.0
        self.prev_err = 0.0
        self.d_filt = 0.0
        self._has_prev = False

    def update(self, err_px: float, dt: float) -> float:
        # 1. 连续软死区：误差很小平滑归零并衰减积分/微分，消除边界 D 项突跳
        if abs(err_px) <= self.cfg.deadband_px:
            self.integral *= 0.90
            self.d_filt *= 0.70
            self.prev_err = 0.0
            self._has_prev = True
            return 0.0

        eff_err = (err_px - self.cfg.deadband_px) if err_px > 0.0 else (err_px + self.cfg.deadband_px)

        # 2. 比例项 P
        p_term = self.cfg.kp * eff_err

        # 3. 带低通滤波的微分项 D
        if self._has_prev and dt > 0.0:
            raw_d = self.cfg.kd * (eff_err - self.prev_err) / dt
            self.d_filt = self.cfg.d_lpf_alpha * raw_d + (1.0 - self.cfg.d_lpf_alpha) * self.d_filt
            d_term = self.d_filt
        else:
            d_term = 0.0
        self.prev_err = eff_err
        self._has_prev = True

        # 4. 积分项 I + 抗积分饱和（条件积分 + 积分限幅）
        candidate_integral = self.integral + eff_err * dt
        if self.cfg.enable_anti_windup:
            candidate_integral = _clamp(
                candidate_integral, -self.cfg.integral_limit, self.cfg.integral_limit
            )
            raw_out = p_term + self.cfg.ki * candidate_integral + d_term
            # 若输出已饱和且误差继续把积分往饱和方向推，则冻结积分更新
            saturated_high = raw_out > self.cfg.output_limit_deg and eff_err > 0
            saturated_low = raw_out < -self.cfg.output_limit_deg and eff_err < 0
            if not (saturated_high or saturated_low):
                self.integral = candidate_integral
        else:
            self.integral = candidate_integral

        out = p_term + self.cfg.ki * self.integral + d_term
        return _clamp(out, -self.cfg.output_limit_deg, self.cfg.output_limit_deg)


class AuroraController:
    """
    STM32 Control_Task (50 Hz) + Monitor_Task 保护逻辑的 Python 孪生实现。
    """

    def __init__(
        self,
        plant_cfg: GimbalPlantConfig | None = None,
        yaw_pid_cfg: PidConfig | None = None,
        pitch_pid_cfg: PidConfig | None = None,
        fsm_cfg: FsmConfig | None = None,
        out_lpf_alpha: float = 1.0,
    ) -> None:
        self.plant_cfg = plant_cfg or GimbalPlantConfig()
        self.yaw_pid_cfg = yaw_pid_cfg or PidConfig()
        self.pitch_pid_cfg = pitch_pid_cfg or PidConfig()
        self.fsm_cfg = fsm_cfg or FsmConfig()
        self.out_lpf_alpha = _clamp(out_lpf_alpha, 0.05, 1.0)

        self.yaw_lpf = LowPassFilter(self.yaw_pid_cfg.lpf_alpha)
        self.pitch_lpf = LowPassFilter(self.pitch_pid_cfg.lpf_alpha)
        self.yaw_pid = PidController(self.yaw_pid_cfg)
        self.pitch_pid = PidController(self.pitch_pid_cfg)

        self.state = FsmState.IDLE
        self.yaw_cmd = self.plant_cfg.yaw_center
        self.pitch_cmd = self.plant_cfg.pitch_center
        self.yaw_out = self.plant_cfg.yaw_center
        self.pitch_out = self.plant_cfg.pitch_center

        # 状态计时器与预测速度缓存
        self._lost_time_s = 0.0
        self._search_phase_s = 0.0
        self._overcurrent_time_s = 0.0
        self._last_vel_yaw = 0.0    # deg / tick
        self._last_vel_pitch = 0.0  # deg / tick

    def reset_protection(self) -> None:
        """人工按键复位：从 STATE_PROTECT 解除保护并回到 IDLE 回中。"""
        if self.state == FsmState.PROTECT:
            self.state = FsmState.IDLE
            self._overcurrent_time_s = 0.0
            self._lost_time_s = 0.0
            self.yaw_pid.reset()
            self.pitch_pid.reset()
            self.yaw_lpf.reset()
            self.pitch_lpf.reset()

    def step(
        self,
        target: VisionTarget | None,
        dt: float = 0.02,
        current_ma: float = 350.0,
        estop: bool = False,
    ) -> dict[str, float | int]:
        """执行一次 50 Hz (dt=0.02s) 控制周期。"""
        # 1. 最高优先级：安全保护监测（过流堵转或急停按键）
        if estop:
            self.state = FsmState.PROTECT
        elif self.state != FsmState.PROTECT:
            if current_ma >= self.fsm_cfg.overcurrent_ma:
                self._overcurrent_time_s += dt
                if self._overcurrent_time_s >= self.fsm_cfg.overcurrent_hold_s:
                    self.state = FsmState.PROTECT
            else:
                self._overcurrent_time_s = 0.0

        if self.state == FsmState.PROTECT:
            # 保护态冻结舵机输出，绝不乱动
            self.yaw_cmd = self.yaw_out
            self.pitch_cmd = self.pitch_out
            return {
                "fsm_state": int(self.state),
                "yaw_cmd": self.yaw_out,
                "pitch_cmd": self.pitch_out,
                "pid_out_x": 0.0,
                "pid_out_y": 0.0,
                "filt_err_x": 0.0,
                "filt_err_y": 0.0,
            }

        has_face = bool(target is not None and target.valid)
        pid_out_x = 0.0
        pid_out_y = 0.0
        filt_err_x = 0.0
        filt_err_y = 0.0

        # 2. 状态转移逻辑
        if has_face:
            if self.state == FsmState.PREDICT:
                self.yaw_pid.integral = 0.0
                self.pitch_pid.integral = 0.0
            elif self.state != FsmState.TRACK:
                self.yaw_pid.reset()
                self.pitch_pid.reset()
                self.yaw_lpf.reset()
                self.pitch_lpf.reset()
                self.yaw_cmd = self.yaw_out
                self.pitch_cmd = self.pitch_out
            self.state = FsmState.TRACK
            self._lost_time_s = 0.0
        else:
            self._lost_time_s += dt
            if self.state == FsmState.TRACK:
                if self.fsm_cfg.enable_predict:
                    self.state = FsmState.PREDICT
                else:
                    self.state = FsmState.SEARCH
                    self._search_phase_s = 0.0
            elif self.state == FsmState.PREDICT:
                if self._lost_time_s >= self.fsm_cfg.predict_timeout_s:
                    self.state = FsmState.SEARCH
                    self._search_phase_s = 0.0
            elif self.state == FsmState.IDLE:
                if self._lost_time_s >= self.fsm_cfg.search_idle_delay_s:
                    self.state = FsmState.SEARCH
                    self._search_phase_s = 0.0

        # 3. 各状态控制输出
        if self.state == FsmState.IDLE:
            # 平滑回中到 (90°, 90°)
            self.yaw_cmd += _clamp(self.plant_cfg.yaw_center - self.yaw_cmd, -1.5, 1.5)
            self.pitch_cmd += _clamp(self.plant_cfg.pitch_center - self.pitch_cmd, -1.5, 1.5)

        elif self.state == FsmState.TRACK and target is not None:
            filt_err_x = self.yaw_lpf.update(float(target.err_x))
            filt_err_y = self.pitch_lpf.update(float(target.err_y))

            pid_out_x = self.yaw_pid.update(filt_err_x, dt)
            pid_out_y = self.pitch_pid.update(filt_err_y, dt)

            self.yaw_cmd += pid_out_x
            self.pitch_cmd += pid_out_y

            # 用指数平滑记录近期追踪速度，供短时丢失 PREDICT 使用
            self._last_vel_yaw = 0.3 * pid_out_x + 0.7 * self._last_vel_yaw
            self._last_vel_pitch = 0.3 * pid_out_y + 0.7 * self._last_vel_pitch

        elif self.state == FsmState.PREDICT:
            # 衰减惯性预测：短时遮挡时按原运动方向平滑减速，不突然停顿或乱晃
            self._last_vel_yaw *= self.fsm_cfg.predict_decay
            self._last_vel_pitch *= self.fsm_cfg.predict_decay
            pid_out_x = self._last_vel_yaw
            pid_out_y = self._last_vel_pitch
            self.yaw_cmd += pid_out_x
            self.pitch_cmd += pid_out_y

        elif self.state == FsmState.SEARCH:
            # 慢速正弦巡航扫描偏航轴，俯仰轴平滑回中
            self._search_phase_s += dt
            target_yaw = self.plant_cfg.yaw_center + self.fsm_cfg.search_amp_deg * math.sin(
                2.0 * math.pi * self.fsm_cfg.search_freq_hz * self._search_phase_s
            )
            self.yaw_cmd += _clamp(target_yaw - self.yaw_cmd, -1.2, 1.2)
            self.pitch_cmd += _clamp(self.plant_cfg.pitch_center - self.pitch_cmd, -1.0, 1.0)

        # 4. 机械限位保护与最终输出平滑
        self.yaw_cmd = _clamp(self.yaw_cmd, self.plant_cfg.yaw_min, self.plant_cfg.yaw_max)
        self.pitch_cmd = _clamp(self.pitch_cmd, self.plant_cfg.pitch_min, self.plant_cfg.pitch_max)

        self.yaw_out += self.out_lpf_alpha * (self.yaw_cmd - self.yaw_out)
        self.pitch_out += self.out_lpf_alpha * (self.pitch_cmd - self.pitch_out)
        self.yaw_out = _clamp(self.yaw_out, self.plant_cfg.yaw_min, self.plant_cfg.yaw_max)
        self.pitch_out = _clamp(self.pitch_out, self.plant_cfg.pitch_min, self.plant_cfg.pitch_max)

        return {
            "fsm_state": int(self.state),
            "yaw_cmd": self.yaw_out,
            "pitch_cmd": self.pitch_out,
            "pid_out_x": pid_out_x,
            "pid_out_y": pid_out_y,
            "filt_err_x": filt_err_x,
            "filt_err_y": filt_err_y,
        }


class VirtualGimbalPlant:
    """
    2-DOF 云台物理世界仿真器：
      - 模拟舵机一阶惯性与角速度上限；
      - 把世界坐标中的人脸投影到 640×480 虚拟相机画面，并走真实 13 字节协议打包/解包；
      - 估算舵机总电流 (mA) 与功率 (mW)，支持注入堵转过流故障。
    """

    def __init__(self, cfg: GimbalPlantConfig | None = None, seed: int = 42) -> None:
        self.cfg = cfg or GimbalPlantConfig()
        self.rng = random.Random(seed)
        self.yaw_deg = self.cfg.yaw_center
        self.pitch_deg = self.cfg.pitch_center
        self.current_ma = 220.0
        self.power_mw = 220.0 * 6.0

    def step_physics(
        self,
        yaw_cmd: float,
        pitch_cmd: float,
        dt: float = 0.02,
        stall_fault: bool = False,
    ) -> tuple[float, float]:
        """推进一帧物理舵机状态，返回当前实际 (yaw_deg, pitch_deg)。"""
        max_step = self.cfg.max_speed_deg_s * dt
        alpha = dt / (self.cfg.servo_tau_s + dt)

        dyaw = _clamp((yaw_cmd - self.yaw_deg) * alpha, -max_step, max_step)
        dpitch = _clamp((pitch_cmd - self.pitch_deg) * alpha, -max_step, max_step)

        if not stall_fault:
            self.yaw_deg = _clamp(self.yaw_deg + dyaw, self.cfg.yaw_min, self.cfg.yaw_max)
            self.pitch_deg = _clamp(self.pitch_deg + dpitch, self.cfg.pitch_min, self.cfg.pitch_max)

        # 电流估算：静态待机 ~220 mA + 运动负载电流；若堵转则飙升至 ~4100 mA
        speed_deg_s = (abs(dyaw) + abs(dpitch)) / dt
        if stall_fault:
            self.current_ma = 4100.0 + self.rng.gauss(0.0, 60.0)
        else:
            self.current_ma = 220.0 + speed_deg_s * 6.5 + self.rng.gauss(0.0, 15.0)
            self.current_ma = max(180.0, self.current_ma)
        self.power_mw = self.current_ma * 6.0  # 6.0V 舵机动力轨
        return self.yaw_deg, self.pitch_deg

    def capture_vision_frame(
        self,
        target_yaw_deg: float,
        target_pitch_deg: float,
        visible: bool = True,
    ) -> tuple[bytes, VisionTarget | None]:
        """
        将世界坐标中的人脸投影到相机 640×480 画面，
        经由真实 13 字节协议打包 -> 解包，完全还原手机 BLE -> STM32 链路。
        """
        if not visible:
            raw = pack_vision_frame(valid=False)
            parsed = parse_vision_frame(raw)
            return raw, parsed.data

        px_per_deg_x = VIRTUAL_WIDTH / self.cfg.fov_x_deg
        px_per_deg_y = VIRTUAL_HEIGHT / self.cfg.fov_y_deg

        # 人脸在画面中的相对偏移（加上摄像头检测抖动噪声）
        cx = CENTER_X + (target_yaw_deg - self.yaw_deg) * px_per_deg_x + self.rng.gauss(
            0.0, self.cfg.cam_noise_px
        )
        cy = CENTER_Y + (target_pitch_deg - self.pitch_deg) * px_per_deg_y + self.rng.gauss(
            0.0, self.cfg.cam_noise_px
        )

        # 如果目标已经跑出摄像头视场 (FOV)，则视为未检测到人脸
        in_fov = (0.0 <= cx <= VIRTUAL_WIDTH) and (0.0 <= cy <= VIRTUAL_HEIGHT)
        if not in_fov:
            raw = pack_vision_frame(valid=False)
        else:
            raw = pack_vision_frame(valid=True, cx=cx, cy=cy, box_w=120, box_h=120)

        parsed = parse_vision_frame(raw)
        return raw, parsed.data
