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

/* ==================== 硬件舵机类型、行程与方向配置 ==================== */

/* 下舵机（Yaw 360°）类型开关：
 *   0 = 360° 角度定位型（含无机械挡块的磁编码/数字 360° 定位舵机：500~2500 µs 对应 0°~360°，1500 µs 回中 180°）
 *   1 = 360° 连续旋转速度型（1500 µs 停转，偏离 1500 µs 无限连续转圈控速）
 */
#ifndef AURORA_YAW_IS_CONTINUOUS
#define AURORA_YAW_IS_CONTINUOUS    0
#endif

/* 中心静默迟滞双圆半径（640×480 虚拟像素，与手机画面绿叉圆圈同步，+10% 舒适容差）：
 * - 已锁稳时：只有人脸偏离超出外圆 UNLOCK_R (26.5 px) 才解锁启动舵机；
 * - 追焦过程中：一直精准追回内圆 LOCK_R (12.0 px，贴近正中心) 立即零滑行死刹并重新锁稳，
 *   保证每次追焦都回到正中，且下次启动必须再次超出绿叉圆范围。
 */
#define AURORA_CENTER_UNLOCK_R_PX   (26.5f)
#define AURORA_CENTER_LOCK_R_PX     (12.0f)
#define AURORA_CENTER_DEADZONE_R_PX AURORA_CENTER_UNLOCK_R_PX

/* 追脸整体速度倍率（1.0f=极速丝滑快刹档，想更快可试 1.15f，想更柔可降到 0.85f） */
#define AURORA_TRACK_SPEED_SCALE    (1.0f)

/* 双轴闭环方向极性开关（+1.0f 或 -1.0f）：
 * 若实测某轴朝远离人脸的反方向跑，将对应宏改为 (-1.0f) 即可翻转。
 */
#define AURORA_YAW_DIR              (1.0f)
#define AURORA_PITCH_DIR            (1.0f)

/* 舵机满量程规格（对应 500 ~ 2500 µs 的物理行程，单位：度）
 * - Yaw  下舵机：270° 定位型（无机械挡块防扫齿设计，但有效控制角为 270°：0°->500 µs, 135°->1500 µs, 270°->2500 µs）
 * - Pitch 上舵机：±90°（即 180° 满量程，垂直朝上 0°->1500 µs, -90°->500 µs, +90°->2500 µs）
 */
#define AURORA_YAW_SERVO_SPAN_DEG   270.0f
#define AURORA_PITCH_SERVO_SPAN_DEG 180.0f

/* 控制环与舵机 PWM 刷新率一键开关（支持 100U 或 50U）：
 * - 100U = 100 Hz (10 ms) 数字舵机高频模式
 * -  50U =  50 Hz (20 ms) 常规兼容模式
 * 利用 STM32F401 的 32 位 TIM2 (84 MHz)，分频至 21 MHz (PSC=3)：
 *   1 µs = 21 ticks -> 脉宽分辨率提升至 0.0476 µs（270° 舵机达 0.0064°/步，彻底消除 1 µs 整数台阶）
 */
#ifndef AURORA_CTRL_FREQ_HZ
#define AURORA_CTRL_FREQ_HZ         100U
#endif
#define AURORA_CTRL_PERIOD_MS       (1000U / AURORA_CTRL_FREQ_HZ)
#define AURORA_CTRL_DT_S            (1.0f / (float)AURORA_CTRL_FREQ_HZ)
#define AURORA_PWM_TICKS_PER_US     (21U)
#define AURORA_SERVO_PWM_PSC        (3U) /* 84 MHz / (3 + 1) = 21 MHz */
#define AURORA_SERVO_PWM_ARR        (((1000000U / AURORA_CTRL_FREQ_HZ) * AURORA_PWM_TICKS_PER_US) - 1U)

/* PWM 脉宽范围（单位 µs 与对应 21 MHz TIM2 CCR 计数值） */
#define AURORA_SERVO_MIN_US         500U
#define AURORA_SERVO_CENTER_US      1500U
#define AURORA_SERVO_MAX_US         2500U
#define AURORA_SERVO_MIN_CCR        (AURORA_SERVO_MIN_US * AURORA_PWM_TICKS_PER_US)
#define AURORA_SERVO_CENTER_CCR     (AURORA_SERVO_CENTER_US * AURORA_PWM_TICKS_PER_US)
#define AURORA_SERVO_MAX_CCR        (AURORA_SERVO_MAX_US * AURORA_PWM_TICKS_PER_US)

/* 舵机软限位与回中设定 */
#if (AURORA_YAW_IS_CONTINUOUS == 1)
  /* 360° 连续旋转速度型：yaw_cmd_deg 表示相对停转脉宽的速度偏置 (µs)，0.0f = 立即刹停
   * 注意：20kg 级改装 360° 连续舵机内部增益极陡（±60~80 µs 即接近满速），
   * 配合手机 BLE ~150-250 ms 延时若持续给大脉宽必然冲过头；
   * 因此采用「三级脉冲点动 + 刹车冷却」：每次只给 20~40 ms 短脉冲，随即回 1500 µs 刹车等新画面。
   */
  #define AURORA_YAW_MIN_DEG          (-120.0f)
  #define AURORA_YAW_MAX_DEG          (120.0f)
  #define AURORA_YAW_CENTER_DEG       (0.0f)
  #define AURORA_YAW_STOP_TRIM_US     (0)      /* 若 1500 µs 仍极缓慢爬行，微调 ±5 ~ ±15 µs 归零 */
  #define AURORA_YAW_CONT_DEADBAND_PX (24.0f)  /* 连续舵机停转死区 (±24 px ≈ ±2.2°) */

  /* 三级脉冲点动幅值 (µs) 与对应脉宽/刹车拍数（每拍 20 ms）：
   * 满载 20kg 金属底座 + 上舵机 + 手机静摩擦较大，需 ≥40~60 ms 且 ≥50 µs 才能可靠起转；
   * 若一拍推动后误差几乎未缩小，自适应防卡死自升压会自动每次 +10 µs（最高 +50 µs）直到顺畅起转。
   */
  #define AURORA_YAW_BURST_FAR_ERR_PX  (160.0f)
  #define AURORA_YAW_BURST_MID_ERR_PX  (75.0f)
  #define AURORA_YAW_BURST_FAR_US      (75.0f)
  #define AURORA_YAW_BURST_MID_US      (62.0f)
  #define AURORA_YAW_BURST_NEAR_US     (50.0f)
  #define AURORA_YAW_BURST_FAR_ON      (3U)    /* 60 ms 有力短脉冲 */
  #define AURORA_YAW_BURST_MID_ON      (2U)    /* 40 ms 短脉冲 */
  #define AURORA_YAW_BURST_NEAR_ON     (2U)    /* 40 ms 微点动 */
  #define AURORA_YAW_BURST_FAR_BRAKE   (8U)    /* 160 ms 刹车等新画面 */
  #define AURORA_YAW_BURST_MID_BRAKE   (8U)    /* 160 ms 刹车等新画面 */
  #define AURORA_YAW_BURST_NEAR_BRAKE  (9U)    /* 180 ms 刹车等新画面 */
  #define AURORA_YAW_STALL_BOOST_STEP  (10.0f) /* 推不动时每轮自动加力步长 (µs) */
  #define AURORA_YAW_STALL_BOOST_MAX   (50.0f) /* 自升压上限 (µs) */

  #define AURORA_YAW_CONT_SEARCH_US    (55.0f) /* 巡航低速幅值 (µs)，设 0.0f 可关闭巡航防绞线 */
  #define AURORA_YAW_CENTER_PULSE_US   ((uint16_t)(AURORA_SERVO_CENTER_US + AURORA_YAW_STOP_TRIM_US))
#else
  /* 270° 角度定位型：留 5° 软限位避开 90° 盲区边界，中位 135° = 1500 µs */
  #define AURORA_YAW_MIN_DEG        5.0f
  #define AURORA_YAW_MAX_DEG        265.0f
  #define AURORA_YAW_CENTER_DEG     135.0f
  #define AURORA_YAW_CENTER_PULSE_US AURORA_SERVO_CENTER_US
#endif

/* Pitch 上舵机：以垂直朝上为 0° (1500 µs)
 * 实测 INA219 数据显示 ~81.5° 处顶到机械限位导致堵转电流激增 (92 -> 418 -> 729 -> 1380 mA 触发掉电)；
 * 因此将软限位精准设为 [-72°, +78°]（总行程 150°），榨干全部安全行程且绝不顶死堵转。 */
#define AURORA_PITCH_MIN_DEG        (-72.0f)
#define AURORA_PITCH_MAX_DEG        (78.0f)
#define AURORA_PITCH_CENTER_DEG     (0.0f)

/* 巡航模式 (STATE_SEARCH) 俯仰目标角（度）：默认 45° 平视/仰视找人（若实测朝反方向低头，改为 -45.0f 即可） */
#define AURORA_SEARCH_PITCH_DEG     (45.0f)

/* 短时丢脸惯性预测时长（秒）：2.5 s 内按惯性平滑减速续跟并等待人脸重现，超时再切入巡航 */
#define AURORA_PREDICT_TIMEOUT_S    (2.5f)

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
  float d_lpf_alpha;
  float deadband_px;
  float integral_limit;
  float output_limit_deg;
  bool  enable_anti_windup;

  float integral;
  float prev_err;
  float d_filt;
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
  uint32_t         yaw_ccr;
  uint32_t         pitch_ccr;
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
  float            yaw_cmd_deg;    /*!< 内部目标偏航角 [0°, 270°] */
  float            pitch_cmd_deg;  /*!< 内部目标俯仰角 [-45°, +45°] */
  float            yaw_out_deg;    /*!< 经输出平滑后的实际偏航角 */
  float            pitch_out_deg;  /*!< 经输出平滑后的实际俯仰角 */
  float            yaw_vel_cmd;        /*!< S 曲线速度规划器当前偏航速度 (deg/tick) */
  float            pitch_vel_cmd;      /*!< S 曲线速度规划器当前俯仰速度 (deg/tick) */
  float            yaw_acc_filt;       /*!< 三阶加加速度限幅（加速段平滑滤波，刹车段直通） */
  float            pitch_acc_filt;     /*!< 三阶加加速度限幅（加速段平滑滤波，刹车段直通） */
  bool             yaw_braking;        /*!< Yaw 当前是否处于强刹状态（用于切换直通输出） */
  bool             pitch_braking;      /*!< Pitch 当前是否处于强刹状态（用于切换直通输出） */
  float            yaw_tgt_vel_est;    /*!< 观测到的人脸世界角速度前馈估计 (deg/tick) */
  float            pitch_tgt_vel_est;  /*!< 观测到的人脸世界角速度前馈估计 (deg/tick) */
  float            prev_filt_err_x;    /*!< 上一拍滤波后像素误差 X（用于速度观测） */
  float            prev_filt_err_y;    /*!< 上一拍滤波后像素误差 Y（用于速度观测） */
  bool             has_prev_filt;      /*!< 速度观测初始化标志 */
  bool             center_locked;      /*!< 中心迟滞锁稳标志（进 10 px 锁停，出 24 px 解锁） */
  bool             yaw_locked;         /*!< 死区静默标志 */
  bool             pitch_locked;       /*!< 死区静默标志 */
  float            yaw_out_lpf_alpha;  /*!< Yaw 输出平滑系数 (0, 1] */
  float            pitch_out_lpf_alpha;/*!< Pitch 输出平滑系数 (0, 1] */

  /* 状态计时与预测速度缓存 */
  float            lost_time_s;
  float            search_phase_s;
  float            overcurrent_time_s;
  float            last_vel_yaw;
  float            last_vel_pitch;

  /* 360° 连续旋转 Yaw 脉冲点动-刹车状态机（含防卡死自升压） */
  uint8_t          yaw_burst_on_left;
  uint8_t          yaw_burst_brake_left;
  float            yaw_burst_vel_us;
  float            yaw_stall_boost_us;
  float            yaw_prev_burst_err;
  bool             yaw_had_burst;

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
 * @brief 设定控制器初始起始角（用于热复位从备份寄存器恢复复位前位置，避免 0 ms 大阶跃抽大电流）
 */
void Aurora_Control_SetInitialAngles(AuroraController_t *ctrl,
                                     float yaw_deg,
                                     float pitch_deg);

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
 * @brief  将偏航角映射为 TIM2 21 MHz 亚微秒级 CCR 计数值（0.0476 µs 分辨率）
 */
uint32_t Aurora_YawAngleToCompare(float yaw_deg);

/**
 * @brief  将俯仰角映射为 TIM2 21 MHz 亚微秒级 CCR 计数值（0.0476 µs 分辨率）
 */
uint32_t Aurora_PitchAngleToCompare(float pitch_deg);

/**
 * @brief  将偏航角映射为整微秒 PWM 脉宽 [500 µs, 2500 µs]（用于遥测与自检）
 */
uint16_t Aurora_YawAngleToPulseUs(float yaw_deg);

/**
 * @brief  将俯仰角 [-45°, +45°]（垂直朝上为 0° -> 1500 µs）映射为 TIM2 PWM 脉宽
 */
uint16_t Aurora_PitchAngleToPulseUs(float pitch_deg);

/**
 * @brief  兼容旧接口：按标准 180° 舵机将 [0°, 180°] 映射为 [500 µs, 2500 µs]
 */
uint16_t Aurora_AngleToPulseUs(float angle_deg);

#ifdef __cplusplus
}
#endif

#endif /* __AURORA_CONTROL_H */
