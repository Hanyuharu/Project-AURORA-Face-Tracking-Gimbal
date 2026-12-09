/**
 * @file    aurora_control.h
 * @brief   Project AURORA v2.2 — 50 Hz 控制核心（一阶低通滤波 + 抗饱和 PID + 5 状态机 + 舵机 PWM 映射）
 *
 * 与 analytics/gimbal_sim.py 参数及状态转移 1:1 对齐。
 */

#ifndef __AURORA_CONTROL_H
#define __AURORA_CONTROL_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>
#include <stdint.h>
#include "aurora_protocol.h"

/* 舵机机械限位与回中角度（度） */
#define AURORA_YAW_MIN_DEG      15.0f
#define AURORA_YAW_MAX_DEG      165.0f
#define AURORA_YAW_CENTER_DEG   90.0f

#define AURORA_PITCH_MIN_DEG    45.0f
#define AURORA_PITCH_MAX_DEG    135.0f
#define AURORA_PITCH_CENTER_DEG 90.0f

/* 50 Hz PWM 脉宽范围（单位 µs，对应 TIM2 PSC=83, ARR=19999 -> 1 tick = 1 µs） */
#define AURORA_SERVO_MIN_US     500U
#define AURORA_SERVO_MAX_US     2500U

/**
 * @brief 5 状态有限状态机编号（与 architecture.md / VOFA+ 遥测编号一致）
 */
typedef enum
{
  AURORA_STATE_IDLE    = 0,  /*!< 待机回中 (90°, 90°) */
  AURORA_STATE_SEARCH  = 1,  /*!< 自动正弦巡航扫描 */
  AURORA_STATE_TRACK   = 2,  /*!< 50 Hz 闭环人脸追踪 */
  AURORA_STATE_PREDICT = 3,  /*!< 短时丢失惯性预测 (0 ~ 1.0 s) */
  AURORA_STATE_PROTECT = 4   /*!< 过流堵转 / 急停保护态 */
} AuroraFsmState_t;

/**
 * @brief 一阶低通滤波器结构体：y[k] = alpha * x[k] + (1 - alpha) * y[k-1]
 */
typedef struct
{
  float alpha;
  float y;
  bool  initialized;
} AuroraLpf_t;

/**
 * @brief 单轴抗积分饱和 PID 结构体
 */
typedef struct
{
  float kp;
  float ki;
  float kd;
  float deadband_px;
  float integral_limit;
  float output_limit_deg;
  bool  enable_anti_windup;

  float integral;
  float prev_err;
  bool  has_prev;
} AuroraPid_t;

/**
 * @brief 单周期控制输出结果（供 TIM2 PWM 输出与 UART2 遥测使用）
 */
typedef struct
{
  AuroraFsmState_t fsm_state;
  float            yaw_cmd_deg;
  float            pitch_cmd_deg;
  uint16_t         yaw_pulse_us;
  uint16_t         pitch_pulse_us;
  float            pid_out_x;
  float            pid_out_y;
  float            filt_err_x;
  float            filt_err_y;
} AuroraCtrlOutput_t;

/**
 * @brief 控制器完整上下文结构体
 */
typedef struct
{
  AuroraLpf_t      yaw_lpf;
  AuroraLpf_t      pitch_lpf;
  AuroraPid_t      yaw_pid;
  AuroraPid_t      pitch_pid;

  AuroraFsmState_t state;
  float            yaw_cmd_deg;
  float            pitch_cmd_deg;

  /* 状态计时与预测速度缓存 */
  float            lost_time_s;
  float            search_phase_s;
  float            overcurrent_time_s;
  float            last_vel_yaw;
  float            last_vel_pitch;

  /* FSM 可调参数 */
  float            predict_timeout_s;
  float            search_idle_delay_s;
  float            search_amp_deg;
  float            search_freq_hz;
  float            predict_decay;
  float            overcurrent_ma;
  float            overcurrent_hold_s;
  bool             enable_predict;
} AuroraController_t;

/**
 * @brief 使用默认仿真验证参数初始化控制器（回中 90°, 状态 IDLE）
 */
void Aurora_Control_Init(AuroraController_t *ctrl);

/**
 * @brief 人工按键复位：从 STATE_PROTECT 解除保护并回到 IDLE
 */
void Aurora_Control_ResetProtection(AuroraController_t *ctrl);

/**
 * @brief 模式按键切换（IDLE <-> SEARCH，若处于 PROTECT 则先解除保护）
 */
void Aurora_Control_ToggleMode(AuroraController_t *ctrl);

/**
 * @brief  执行一次 50 Hz (dt=0.02f) 控制步进
 * @param  ctrl       控制器实例
 * @param  target     最新视觉目标（可为 NULL 表示尚未收到帧）
 * @param  dt_s       周期时间（秒），通常为 0.02f
 * @param  current_ma INA219 实测总电流（mA），未接传感器时传 0.0f
 * @param  estop      true 表示急停按键触发保护
 * @param  out        输出结构体（写入舵机角度、PWM 脉宽与遥测数据）
 */
void Aurora_Control_Step(AuroraController_t *ctrl,
                         const AuroraVisionTarget_t *target,
                         float dt_s,
                         float current_ma,
                         bool estop,
                         AuroraCtrlOutput_t *out);

/**
 * @brief  将舵机角度 [0°, 180°] 线性映射为 TIM2 PWM 脉宽 [500 µs, 2500 µs]
 */
uint16_t Aurora_AngleToPulseUs(float angle_deg);

#ifdef __cplusplus
}
#endif

#endif /* __AURORA_CONTROL_H */
