/**
 * @file    aurora_control.c
 * @brief   Project AURORA v2.2 — 50 Hz 控制核心实现
 */

#include "aurora_control.h"
#include <math.h>
#include <stddef.h>

#define AURORA_TWO_PI_F 6.28318530718f

static void yaw_burst_reset(AuroraController_t *ctrl)
{
  ctrl->yaw_burst_on_left    = 0U;
  ctrl->yaw_burst_brake_left = 0U;
  ctrl->yaw_burst_vel_us     = 0.0f;
  ctrl->yaw_stall_boost_us   = 0.0f;
  ctrl->yaw_prev_burst_err   = 0.0f;
  ctrl->yaw_had_burst        = false;
}

static float clampf(float val, float low, float high)
{
  if (val < low)  return low;
  if (val > high) return high;
  return val;
}

/* -------------------- 一阶低通滤波器 -------------------- */

static void lpf_init(AuroraLpf_t *lpf, float alpha)
{
  lpf->alpha       = clampf(alpha, 0.01f, 1.0f);
  lpf->y           = 0.0f;
  lpf->initialized = false;
}

static void lpf_reset(AuroraLpf_t *lpf)
{
  lpf->y           = 0.0f;
  lpf->initialized = false;
}

static float lpf_update_asym(AuroraLpf_t *lpf, float x, float alpha_approach)
{
  if (!lpf->initialized)
  {
    lpf->y           = x;
    lpf->initialized = true;
  }
  else
  {
    /* 人脸向中心回落或跨零时提高滤波穿透率，提前 20~30 ms 感知到位以便瞬间死刹 */
    bool  approaching = (fabsf(x) < fabsf(lpf->y)) || ((x * lpf->y) < 0.0f);
    float a           = approaching ? alpha_approach : lpf->alpha;
    lpf->y            = a * x + (1.0f - a) * lpf->y;
  }
  return lpf->y;
}

/* -------------------- 抗积分饱和 PID -------------------- */

/* 面向 100 Hz 亚微秒 PWM (0.0476 µs) 的双轴独立精调参数：
 *  - 圆形中心静默死区由 AURORA_CENTER_DEADZONE_R_PX (22 px) 在外层统一扣除，内层 pid->deadband_px 置 0 防双重扣减；
 *  - Yaw  (横向，270°，无重力矩) 与 Pitch (纵向，±90°，对抗重力) 独立增益 + Smith 延时预估提前收油。
 */
#define AURORA_SOFT_DEADBAND_PX (0.0f)

/* 根据控制环刷新率 (100 Hz vs 50 Hz) 自动折算每拍物理参数
 * 架构：三阶加加速度平滑提速 + 渐退式速度前馈 + 防反冲 Smith 预估 + 迟滞归心一脚死刹
 *   - 加速/巡航段：三阶 Jerk 平滑 + 柔顺输出滤波（把 30 Hz 手机帧融成 100 Hz 丝滑曲线）
 *   - 临近/刹停段：Smith 预估防反冲归零 + 前馈自动退场 + 瞬间切直通强刹，彻底杜绝过冲来回修正
 */
#if (AURORA_CTRL_FREQ_HZ == 100U)
  /* Yaw 横向：恢复经 147s 实测验证零自激振荡的强阻尼参数 (KP=0.0112, LEAD=235, MAX_ACC=0.180) */
  #define AURORA_YAW_KP            (0.0112f * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_YAW_OUT_LIM       (2.20f   * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_YAW_LEAD_PX       (235.0f)
  #define AURORA_YAW_FF_GAIN       (0.45f)
  #define AURORA_YAW_IN_LPF        (0.44f)
  #define AURORA_YAW_IN_LPF_FAST   (0.78f)  /* 误差回落趋零时快速感知到位 */
  #define AURORA_YAW_OUT_LPF       (0.68f)
  #define AURORA_YAW_A_ACC         (0.50f)
  #define AURORA_YAW_A_DEC         (0.96f)
  #define AURORA_YAW_MAX_ACC       (0.180f)
  #define AURORA_YAW_MAX_DEC       (1.450f)
  /* Pitch 纵向：对抗手机重力惯性，加强预估提前刹车 + 瞬时强刹 + 200°/s 浪涌安全限速 */
  #define AURORA_PITCH_KP          (0.0124f * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_PITCH_OUT_LIM     (2.00f   * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_PITCH_LEAD_PX     (265.0f)
  #define AURORA_PITCH_FF_GAIN     (0.36f)
  #define AURORA_PITCH_IN_LPF      (0.46f)
  #define AURORA_PITCH_IN_LPF_FAST (0.88f)
  #define AURORA_PITCH_OUT_LPF     (0.76f)
  #define AURORA_PITCH_A_ACC       (0.54f)
  #define AURORA_PITCH_A_DEC       (1.00f)
  #define AURORA_PITCH_MAX_ACC     (0.210f)
  #define AURORA_PITCH_MAX_DEC     (2.400f)
  #define AURORA_PITCH_AXIS_SNAP_PX (10.0f) /* 纵向独立到位即死刹（不等横向完成） */

  #define AURORA_JERK_ACC_ALPHA    (0.46f)  /* 恢复平滑三阶加加速度滤波，杜绝高增益自激 */
  #define AURORA_BRAKE_OUT_ACTIVE  (0.92f)  /* 主动减速段直通输出 */
  #define AURORA_BRAKE_CIRCLE_A    (1.00f)  /* 归心锁停瞬时响应 */
  #define AURORA_BRAKE_CIRCLE_D    (4.000f) /* 归心锁停一拍刹死 */
  #define AURORA_BRAKE_OUT_LPF     (1.00f)  /* 锁停态 100% 锚定当前角，零滑行前冲 */
  #define AURORA_FF_LPF_ALPHA      (0.11f)
  #define AURORA_FF_MAX_VEL        (0.95f)
  #define AURORA_SCURVE_ZERO_EPS   (0.0030f)
  #define AURORA_PREDICT_DECAY     (0.935f) /* ~0.4s 温和刹停 (总补跟 ≤17°)，彻底根治高速丢脸甩飞 135° */
  #define AURORA_IDLE_YAW_STEP     (0.35f)  /* 35 °/s 单轴温和回中 */
  #define AURORA_IDLE_PITCH_STEP   (0.20f)  /* 20 °/s 轻柔单轴抬头，远离 1200 mA 电源红线 */
  #define AURORA_SRCH_YAW_STEP     (0.40f)
  #define AURORA_SRCH_PITCH_STEP   (0.30f)
#else
  #define AURORA_YAW_KP            (0.0210f * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_YAW_OUT_LIM       (6.60f   * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_YAW_LEAD_PX       (112.0f)
  #define AURORA_YAW_FF_GAIN       (0.54f)
  #define AURORA_YAW_IN_LPF        (0.62f)
  #define AURORA_YAW_IN_LPF_FAST   (0.88f)
  #define AURORA_YAW_OUT_LPF       (0.80f)
  #define AURORA_YAW_A_ACC         (0.68f)
  #define AURORA_YAW_A_DEC         (0.98f)
  #define AURORA_YAW_MAX_ACC       (0.600f)
  #define AURORA_YAW_MAX_DEC       (3.000f)

  #define AURORA_PITCH_KP          (0.0225f * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_PITCH_OUT_LIM     (6.60f   * AURORA_TRACK_SPEED_SCALE)
  #define AURORA_PITCH_LEAD_PX     (128.0f)
  #define AURORA_PITCH_FF_GAIN     (0.36f)
  #define AURORA_PITCH_IN_LPF      (0.64f)
  #define AURORA_PITCH_IN_LPF_FAST (0.94f)
  #define AURORA_PITCH_OUT_LPF     (0.86f)
  #define AURORA_PITCH_A_ACC       (0.70f)
  #define AURORA_PITCH_A_DEC       (1.00f)
  #define AURORA_PITCH_MAX_ACC     (0.640f)
  #define AURORA_PITCH_MAX_DEC     (4.600f)
  #define AURORA_PITCH_AXIS_SNAP_PX (10.0f)

  #define AURORA_JERK_ACC_ALPHA    (0.65f)
  #define AURORA_BRAKE_OUT_ACTIVE  (0.94f)
  #define AURORA_BRAKE_CIRCLE_A    (1.00f)
  #define AURORA_BRAKE_CIRCLE_D    (6.500f)
  #define AURORA_BRAKE_OUT_LPF     (1.00f)
  #define AURORA_FF_LPF_ALPHA      (0.20f)
  #define AURORA_FF_MAX_VEL        (1.80f)
  #define AURORA_SCURVE_ZERO_EPS   (0.0060f)
  #define AURORA_PREDICT_DECAY     (0.984f)
  #define AURORA_IDLE_YAW_STEP     (1.00f)
  #define AURORA_IDLE_PITCH_STEP   (0.80f)
  #define AURORA_SRCH_YAW_STEP     (0.80f)
  #define AURORA_SRCH_PITCH_STEP   (0.60f)
#endif

static void pid_init_axis(AuroraPid_t *pid, float kp, float out_lim)
{
  pid->kp                 = kp;
  pid->ki                 = 0.0f;
  pid->kd                 = 0.0f;
  pid->d_lpf_alpha        = 0.20f;
  pid->deadband_px        = AURORA_SOFT_DEADBAND_PX;
  pid->integral_limit     = 80.0f;
  pid->output_limit_deg   = out_lim;
  pid->enable_anti_windup = true;
  pid->integral           = 0.0f;
  pid->prev_err           = 0.0f;
  pid->d_filt             = 0.0f;
  pid->has_prev           = false;
}

static float pid_update(AuroraPid_t *pid, float err_px, float dt_s);

static void ff_observer_reset(AuroraController_t *ctrl)
{
  ctrl->yaw_tgt_vel_est   = 0.0f;
  ctrl->pitch_tgt_vel_est = 0.0f;
  ctrl->prev_filt_err_x   = 0.0f;
  ctrl->prev_filt_err_y   = 0.0f;
  ctrl->has_prev_filt     = false;
}

static float smooth_axis_target_vel(AuroraPid_t *pid,
                                    float eff_err_px,
                                    float dir_vel,
                                    float lead_px,
                                    float tgt_vel_ff,
                                    bool inside_circle,
                                    bool *locked,
                                    float dt_s)
{
  /* 1) 人脸落在中心绿叉圆内：双轴彻底静默不移动 */
  if (inside_circle)
  {
    *locked = true;
    (void)pid_update(pid, 0.0f, dt_s);
    return 0.0f;
  }
  *locked = false;

  /* 2) 防反冲 Smith 延时预估 + 临近渐退速度前馈：
   *    - 将 pred_err 钳位为绝不跨零反号：高速逼近中心时只提前收油归零刹停，绝不反向踢一脚导致来回修正；
   *    - 远处人走动时给足速度前馈补齐滞后，进入 70 px 落点区或已触发预估刹车时前馈自动退场，零过冲落稳！ */
  float raw_pred = eff_err_px - (lead_px * dir_vel);
  float pred_err = 0.0f;
  if (eff_err_px > 0.0f)
  {
    pred_err = (raw_pred > 0.0f) ? raw_pred : 0.0f;
  }
  else if (eff_err_px < 0.0f)
  {
    pred_err = (raw_pred < 0.0f) ? raw_pred : 0.0f;
  }

  float base_vel = pid_update(pid, pred_err, dt_s);
  float ff_term  = 0.0f;
  if ((pred_err != 0.0f) && ((tgt_vel_ff * eff_err_px) > 0.0f))
  {
    float ff_taper = clampf((fabsf(eff_err_px) - 22.0f) / 48.0f, 0.0f, 1.0f);
    ff_term        = tgt_vel_ff * ff_taper;
  }
  return clampf(base_vel + ff_term, -pid->output_limit_deg, pid->output_limit_deg);
}

static float scurve_vel_step(float current_vel,
                             float target_vel,
                             float alpha_acc,
                             float alpha_dec,
                             float max_acc,
                             float max_dec,
                             float *acc_filt,
                             bool *is_braking)
{
  bool  braking = (fabsf(target_vel) < fabsf(current_vel)) ||
                  ((target_vel * current_vel) < 0.0f);
  if (is_braking != NULL)
  {
    *is_braking = braking;
  }

  float dv = 0.0f;
  if (braking)
  {
    /* 刹车段：立即清零加速平滑缓存并全额施加减速度，一脚利落刹住 */
    if (acc_filt != NULL)
    {
      *acc_filt = 0.0f;
    }
    dv = clampf((target_vel - current_vel) * alpha_dec, -max_dec, max_dec);
  }
  else
  {
    /* 加速段：三阶加加速度平滑滤波，速度更快的同时起步与跟拍更丝滑无顿挫 */
    float raw_dv = clampf((target_vel - current_vel) * alpha_acc, -max_acc, max_acc);
    if (acc_filt != NULL)
    {
      *acc_filt = AURORA_JERK_ACC_ALPHA * raw_dv + (1.0f - AURORA_JERK_ACC_ALPHA) * (*acc_filt);
      dv        = *acc_filt;
    }
    else
    {
      dv = raw_dv;
    }
  }

  float next_v = current_vel + dv;
  if ((target_vel == 0.0f) && (fabsf(next_v) < AURORA_SCURVE_ZERO_EPS))
  {
    next_v = 0.0f;
  }
  return next_v;
}

static void pid_reset(AuroraPid_t *pid)
{
  pid->integral = 0.0f;
  pid->prev_err = 0.0f;
  pid->d_filt   = 0.0f;
  pid->has_prev = false;
}

static float pid_update(AuroraPid_t *pid, float err_px, float dt_s)
{
  /* 1. 连续软死区：误差很小时平滑归零并缓慢衰减积分与微分，消除死区边界突跳 */
  if (fabsf(err_px) <= pid->deadband_px)
  {
    pid->integral *= 0.90f;
    pid->d_filt   *= 0.70f;
    pid->prev_err  = 0.0f;
    pid->has_prev  = true;
    return 0.0f;
  }

  /* 扣除死区宽度，保证跨过死区边界时 P/D 连续无阶跃 */
  float eff_err = (err_px > 0.0f) ? (err_px - pid->deadband_px)
                                  : (err_px + pid->deadband_px);

  /* 2. 比例项 P + 远距平滑提速（偏离 >45 px 渐进提速最高 1.65×，靠近中心自动回落 1.0× 稳稳落点） */
  float turbo  = 1.0f + 0.65f * clampf((fabsf(eff_err) - 45.0f) / 115.0f, 0.0f, 1.0f);
  float p_term = pid->kp * turbo * eff_err;

  /* 3. 带低通滤波的微分项 D（抑制 BLE 30 Hz -> 50 Hz 重复帧阶梯噪声） */
  float d_term = 0.0f;
  if (pid->has_prev && dt_s > 0.0f)
  {
    float raw_d = pid->kd * (eff_err - pid->prev_err) / dt_s;
    pid->d_filt = pid->d_lpf_alpha * raw_d + (1.0f - pid->d_lpf_alpha) * pid->d_filt;
    d_term      = pid->d_filt;
  }
  pid->prev_err = eff_err;
  pid->has_prev = true;

  /* 4. 积分项 I + 条件积分抗饱和 */
  float cand_i = pid->integral + eff_err * dt_s;
  if (pid->enable_anti_windup)
  {
    cand_i = clampf(cand_i, -pid->integral_limit, pid->integral_limit);
    float raw_out = p_term + pid->ki * cand_i + d_term;
    bool sat_high = (raw_out > pid->output_limit_deg) && (eff_err > 0.0f);
    bool sat_low  = (raw_out < -pid->output_limit_deg) && (eff_err < 0.0f);
    if (!(sat_high || sat_low))
    {
      pid->integral = cand_i;
    }
  }
  else
  {
    pid->integral = cand_i;
  }

  float out = p_term + pid->ki * pid->integral + d_term;
  return clampf(out, -pid->output_limit_deg, pid->output_limit_deg);
}

/* -------------------- 公开控制接口 -------------------- */

static float yaw_deg_to_pulse_us_f(float yaw_deg)
{
#if (AURORA_YAW_IS_CONTINUOUS == 1)
  float vel_us = clampf(yaw_deg, AURORA_YAW_MIN_DEG, AURORA_YAW_MAX_DEG);
  float pulse  = (float)AURORA_YAW_CENTER_PULSE_US + vel_us;
  return clampf(pulse, (float)AURORA_SERVO_MIN_US, (float)AURORA_SERVO_MAX_US);
#else
  float clamped = clampf(yaw_deg, 0.0f, AURORA_YAW_SERVO_SPAN_DEG);
  return (float)AURORA_SERVO_MIN_US +
         (clamped / AURORA_YAW_SERVO_SPAN_DEG) *
         (float)(AURORA_SERVO_MAX_US - AURORA_SERVO_MIN_US);
#endif
}

static float pitch_deg_to_pulse_us_f(float pitch_deg)
{
  float clamped   = clampf(pitch_deg, AURORA_PITCH_MIN_DEG, AURORA_PITCH_MAX_DEG);
  float half_span = AURORA_PITCH_SERVO_SPAN_DEG * 0.5f;
  float half_us   = (float)(AURORA_SERVO_MAX_US - AURORA_SERVO_MIN_US) * 0.5f;
  float pulse     = (float)AURORA_SERVO_CENTER_US + (clamped / half_span) * half_us;
  return clampf(pulse, (float)AURORA_SERVO_MIN_US, (float)AURORA_SERVO_MAX_US);
}

uint32_t Aurora_YawAngleToCompare(float yaw_deg)
{
  float ccr = yaw_deg_to_pulse_us_f(yaw_deg) * (float)AURORA_PWM_TICKS_PER_US;
  ccr       = clampf(ccr, (float)AURORA_SERVO_MIN_CCR, (float)AURORA_SERVO_MAX_CCR);
  return (uint32_t)(ccr + 0.5f);
}

uint32_t Aurora_PitchAngleToCompare(float pitch_deg)
{
  float ccr = pitch_deg_to_pulse_us_f(pitch_deg) * (float)AURORA_PWM_TICKS_PER_US;
  ccr       = clampf(ccr, (float)AURORA_SERVO_MIN_CCR, (float)AURORA_SERVO_MAX_CCR);
  return (uint32_t)(ccr + 0.5f);
}

uint16_t Aurora_YawAngleToPulseUs(float yaw_deg)
{
  return (uint16_t)(yaw_deg_to_pulse_us_f(yaw_deg) + 0.5f);
}

uint16_t Aurora_PitchAngleToPulseUs(float pitch_deg)
{
  return (uint16_t)(pitch_deg_to_pulse_us_f(pitch_deg) + 0.5f);
}

uint16_t Aurora_AngleToPulseUs(float angle_deg)
{
  float clamped = clampf(angle_deg, 0.0f, 180.0f);
  /* 兼容旧接口：0° -> 500 µs, 90° -> 1500 µs, 180° -> 2500 µs */
  float pulse = (float)AURORA_SERVO_MIN_US +
                (clamped / 180.0f) * (float)(AURORA_SERVO_MAX_US - AURORA_SERVO_MIN_US);
  return (uint16_t)(pulse + 0.5f);
}

void Aurora_Control_Init(AuroraController_t *ctrl)
{
  if (ctrl == NULL)
  {
    return;
  }

  /* 双轴独立滤波与增益初始化（Yaw 轻快起步 + 丝滑滑行；Pitch 补偿 480 px 纵横比与手机重力矩） */
#if (AURORA_YAW_IS_CONTINUOUS == 1)
  lpf_init(&ctrl->yaw_lpf, 0.65f);
#else
  lpf_init(&ctrl->yaw_lpf, AURORA_YAW_IN_LPF);
#endif
  lpf_init(&ctrl->pitch_lpf, AURORA_PITCH_IN_LPF);
  pid_init_axis(&ctrl->yaw_pid, AURORA_YAW_KP, AURORA_YAW_OUT_LIM);
  pid_init_axis(&ctrl->pitch_pid, AURORA_PITCH_KP, AURORA_PITCH_OUT_LIM);

  ctrl->state                = AURORA_STATE_IDLE;
  ctrl->yaw_cmd_deg          = AURORA_YAW_CENTER_DEG;
  ctrl->pitch_cmd_deg        = AURORA_PITCH_CENTER_DEG;
  ctrl->yaw_out_deg          = AURORA_YAW_CENTER_DEG;
  ctrl->pitch_out_deg        = AURORA_PITCH_CENTER_DEG;
  ctrl->yaw_vel_cmd          = 0.0f;
  ctrl->pitch_vel_cmd        = 0.0f;
  ctrl->yaw_acc_filt         = 0.0f;
  ctrl->pitch_acc_filt       = 0.0f;
  ctrl->yaw_braking          = false;
  ctrl->pitch_braking        = false;
  ctrl->center_locked        = true;
  ctrl->yaw_locked           = true;
  ctrl->pitch_locked         = true;
  ff_observer_reset(ctrl);
  ctrl->yaw_out_lpf_alpha    = AURORA_YAW_OUT_LPF;
  ctrl->pitch_out_lpf_alpha  = AURORA_PITCH_OUT_LPF;

  ctrl->lost_time_s          = 0.0f;
  ctrl->search_phase_s       = 0.0f;
  ctrl->overcurrent_time_s   = 0.0f;
  ctrl->last_vel_yaw         = 0.0f;
  ctrl->last_vel_pitch       = 0.0f;
  yaw_burst_reset(ctrl);

  ctrl->predict_timeout_s   = AURORA_PREDICT_TIMEOUT_S;
  ctrl->search_idle_delay_s = 3.0f;
  ctrl->search_amp_deg      = 45.0f;
  ctrl->search_freq_hz      = 0.12f;
  ctrl->predict_decay       = AURORA_PREDICT_DECAY;
  ctrl->overcurrent_ma      = 3500.0f;
  ctrl->overcurrent_hold_s  = 1.0f;
  ctrl->enable_predict      = true;
}

void Aurora_Control_SetInitialAngles(AuroraController_t *ctrl,
                                     float yaw_deg,
                                     float pitch_deg)
{
  if (ctrl == NULL)
  {
    return;
  }
  float clamped_yaw   = clampf(yaw_deg, AURORA_YAW_MIN_DEG, AURORA_YAW_MAX_DEG);
  float clamped_pitch = clampf(pitch_deg, AURORA_PITCH_MIN_DEG, AURORA_PITCH_MAX_DEG);
  ctrl->yaw_cmd_deg   = clamped_yaw;
  ctrl->yaw_out_deg   = clamped_yaw;
  ctrl->pitch_cmd_deg = clamped_pitch;
  ctrl->pitch_out_deg = clamped_pitch;
}

void Aurora_Control_ResetProtection(AuroraController_t *ctrl)
{
  if (ctrl == NULL || ctrl->state != AURORA_STATE_PROTECT)
  {
    return;
  }
  ctrl->state                = AURORA_STATE_IDLE;
  ctrl->overcurrent_time_s   = 0.0f;
  ctrl->lost_time_s          = 0.0f;
  ctrl->yaw_vel_cmd          = 0.0f;
  ctrl->pitch_vel_cmd        = 0.0f;
  ctrl->yaw_acc_filt         = 0.0f;
  ctrl->pitch_acc_filt       = 0.0f;
  ctrl->yaw_braking          = false;
  ctrl->pitch_braking        = false;
  ctrl->center_locked        = true;
  ctrl->yaw_locked           = true;
  ctrl->pitch_locked         = true;
  ff_observer_reset(ctrl);
  yaw_burst_reset(ctrl);
  pid_reset(&ctrl->yaw_pid);
  pid_reset(&ctrl->pitch_pid);
  lpf_reset(&ctrl->yaw_lpf);
  lpf_reset(&ctrl->pitch_lpf);
}

void Aurora_Control_ToggleMode(AuroraController_t *ctrl)
{
  if (ctrl == NULL)
  {
    return;
  }
  if (ctrl->state == AURORA_STATE_PROTECT)
  {
    Aurora_Control_ResetProtection(ctrl);
  }
  else if (ctrl->state == AURORA_STATE_SEARCH)
  {
    ctrl->state       = AURORA_STATE_IDLE;
    ctrl->lost_time_s = 0.0f;
  }
  else
  {
    ctrl->state          = AURORA_STATE_SEARCH;
    ctrl->search_phase_s = 0.0f;
  }
}

void Aurora_Control_Step(AuroraController_t *ctrl,
                         const AuroraVisionTarget_t *target,
                         float dt_s,
                         float current_ma,
                         bool estop,
                         AuroraCtrlOutput_t *out)
{
  if (ctrl == NULL || out == NULL)
  {
    return;
  }

  /* 1. 最高优先级：急停或持续过流触发保护态 */
  if (estop)
  {
    ctrl->state = AURORA_STATE_PROTECT;
  }
  else if (ctrl->state != AURORA_STATE_PROTECT)
  {
    if (current_ma >= ctrl->overcurrent_ma)
    {
      ctrl->overcurrent_time_s += dt_s;
      if (ctrl->overcurrent_time_s >= ctrl->overcurrent_hold_s)
      {
        ctrl->state = AURORA_STATE_PROTECT;
      }
    }
    else
    {
      ctrl->overcurrent_time_s = 0.0f;
    }
  }

  if (ctrl->state == AURORA_STATE_PROTECT)
  {
#if (AURORA_YAW_IS_CONTINUOUS == 1)
    /* 连续旋转舵机保护态必须立刻归零速度 (1500 µs) 刹停，绝不能保持上一帧速度继续转 */
    ctrl->yaw_cmd_deg          = AURORA_YAW_CENTER_DEG;
    ctrl->yaw_out_deg          = AURORA_YAW_CENTER_DEG;
    yaw_burst_reset(ctrl);
#else
    ctrl->yaw_cmd_deg          = ctrl->yaw_out_deg;
#endif
    ctrl->pitch_cmd_deg = ctrl->pitch_out_deg;
    ctrl->yaw_vel_cmd   = 0.0f;
    ctrl->pitch_vel_cmd = 0.0f;
    ctrl->yaw_acc_filt  = 0.0f;
    ctrl->pitch_acc_filt = 0.0f;
    ctrl->yaw_braking   = true;
    ctrl->pitch_braking = true;
    ctrl->center_locked = true;
    ctrl->yaw_locked    = true;
    ctrl->pitch_locked  = true;
    ff_observer_reset(ctrl);
    out->fsm_state      = AURORA_STATE_PROTECT;
    out->yaw_cmd_deg    = ctrl->yaw_out_deg;
    out->pitch_cmd_deg  = ctrl->pitch_out_deg;
    out->yaw_pulse_us   = Aurora_YawAngleToPulseUs(ctrl->yaw_out_deg);
    out->pitch_pulse_us = Aurora_PitchAngleToPulseUs(ctrl->pitch_out_deg);
    out->yaw_ccr        = Aurora_YawAngleToCompare(ctrl->yaw_out_deg);
    out->pitch_ccr      = Aurora_PitchAngleToCompare(ctrl->pitch_out_deg);
    out->pid_out_x      = 0.0f;
    out->pid_out_y      = 0.0f;
    out->filt_err_x     = 0.0f;
    out->filt_err_y     = 0.0f;
    return;
  }

  bool  has_face   = (target != NULL && target->valid);
  float pid_out_x  = 0.0f;
  float pid_out_y  = 0.0f;
  float filt_err_x = 0.0f;
  float filt_err_y = 0.0f;

  /* 2. 状态转移逻辑 */
  if (has_face)
  {
    if (ctrl->state == AURORA_STATE_PREDICT)
    {
      /* 短时丢失恢复：保留 LPF 历史以消除顿挫，仅清零积分避免跳变 */
      ctrl->yaw_pid.integral   = 0.0f;
      ctrl->pitch_pid.integral = 0.0f;
    }
    else if (ctrl->state != AURORA_STATE_TRACK)
    {
      pid_reset(&ctrl->yaw_pid);
      pid_reset(&ctrl->pitch_pid);
      lpf_reset(&ctrl->yaw_lpf);
      lpf_reset(&ctrl->pitch_lpf);
      ctrl->yaw_cmd_deg          = ctrl->yaw_out_deg;
      ctrl->pitch_cmd_deg        = ctrl->pitch_out_deg;
      ctrl->yaw_vel_cmd          = 0.0f;
      ctrl->pitch_vel_cmd        = 0.0f;
      ctrl->yaw_acc_filt         = 0.0f;
      ctrl->pitch_acc_filt       = 0.0f;
      ctrl->yaw_braking          = false;
      ctrl->pitch_braking        = false;
      ctrl->center_locked        = true;
      ctrl->yaw_locked           = true;
      ctrl->pitch_locked         = true;
      ff_observer_reset(ctrl);
      yaw_burst_reset(ctrl);
    }
    ctrl->state       = AURORA_STATE_TRACK;
    ctrl->lost_time_s = 0.0f;
  }
  else
  {
    ctrl->lost_time_s += dt_s;
    if (ctrl->state == AURORA_STATE_TRACK)
    {
      if (ctrl->enable_predict)
      {
        ctrl->state         = AURORA_STATE_PREDICT;
        /* 限幅 PREDICT 初始惯性速度：丢脸后温和补跟 <=17° (Yaw) / <=7° (Pitch) 并迅速刹稳待重锁，绝不盲冲甩飞 */
        ctrl->yaw_vel_cmd   = clampf(ctrl->yaw_vel_cmd, -1.10f, 1.10f);
        ctrl->pitch_vel_cmd = clampf(ctrl->pitch_vel_cmd, -0.45f, 0.45f);
      }
      else
      {
        ctrl->state          = AURORA_STATE_SEARCH;
        ctrl->search_phase_s = 0.0f;
      }
    }
    else if (ctrl->state == AURORA_STATE_PREDICT)
    {
      if (ctrl->lost_time_s >= ctrl->predict_timeout_s)
      {
        ctrl->state          = AURORA_STATE_SEARCH;
        ctrl->search_phase_s = 0.0f;
      }
    }
    else if (ctrl->state == AURORA_STATE_IDLE)
    {
      if (ctrl->lost_time_s >= ctrl->search_idle_delay_s)
      {
        ctrl->state          = AURORA_STATE_SEARCH;
        ctrl->search_phase_s = 0.0f;
      }
    }
  }

  /* 3. 各状态控制律输出 */
  switch (ctrl->state)
  {
    case AURORA_STATE_IDLE:
      ctrl->yaw_vel_cmd    = 0.0f;
      ctrl->pitch_vel_cmd  = 0.0f;
      ctrl->yaw_acc_filt   = 0.0f;
      ctrl->pitch_acc_filt = 0.0f;
      ctrl->yaw_braking    = false;
      ctrl->pitch_braking  = false;
      ff_observer_reset(ctrl);
#if (AURORA_YAW_IS_CONTINUOUS == 1)
      ctrl->yaw_cmd_deg          = AURORA_YAW_CENTER_DEG; /* 立即停转 */
      yaw_burst_reset(ctrl);
      ctrl->pitch_cmd_deg += clampf(AURORA_PITCH_CENTER_DEG - ctrl->pitch_cmd_deg,
                                    -AURORA_IDLE_PITCH_STEP, AURORA_IDLE_PITCH_STEP);
#else
      /* 分时单轴软回中：先回 Yaw 至中位 ±2° 内，再以 20°/s 轻抬 Pitch，彻底避免复位双轴电流叠加 */
      if (fabsf(AURORA_YAW_CENTER_DEG - ctrl->yaw_cmd_deg) > 2.0f)
      {
        ctrl->yaw_cmd_deg += clampf(AURORA_YAW_CENTER_DEG - ctrl->yaw_cmd_deg,
                                    -AURORA_IDLE_YAW_STEP, AURORA_IDLE_YAW_STEP);
      }
      else
      {
        ctrl->yaw_cmd_deg    = AURORA_YAW_CENTER_DEG;
        ctrl->pitch_cmd_deg += clampf(AURORA_PITCH_CENTER_DEG - ctrl->pitch_cmd_deg,
                                      -AURORA_IDLE_PITCH_STEP, AURORA_IDLE_PITCH_STEP);
      }
#endif
      break;

    case AURORA_STATE_TRACK:
      if (target != NULL)
      {
        float raw_ex = (float)target->err_x;
        float raw_ey = (float)target->err_y;
        filt_err_x = lpf_update_asym(&ctrl->yaw_lpf, raw_ex, AURORA_YAW_IN_LPF_FAST);
        filt_err_y = lpf_update_asym(&ctrl->pitch_lpf, raw_ey, AURORA_PITCH_IN_LPF_FAST);

        /* 估计人脸真实世界角速度（云台当前角速度 + 画面误差变化率），用于运动前馈消除拖尾 */
        float dir_vel_x = AURORA_YAW_DIR   * ctrl->yaw_vel_cmd;
        float dir_vel_y = AURORA_PITCH_DIR * ctrl->pitch_vel_cmd;
        if (!ctrl->has_prev_filt)
        {
          ctrl->prev_filt_err_x = filt_err_x;
          ctrl->prev_filt_err_y = filt_err_y;
          ctrl->has_prev_filt   = true;
        }
        else
        {
          float raw_vx = dir_vel_x + (filt_err_x - ctrl->prev_filt_err_x) / 10.5f;
          float raw_vy = dir_vel_y + (filt_err_y - ctrl->prev_filt_err_y) / 10.5f;
          ctrl->prev_filt_err_x   = filt_err_x;
          ctrl->prev_filt_err_y   = filt_err_y;
          ctrl->yaw_tgt_vel_est   = clampf(
            AURORA_FF_LPF_ALPHA * raw_vx + (1.0f - AURORA_FF_LPF_ALPHA) * ctrl->yaw_tgt_vel_est,
            -AURORA_FF_MAX_VEL, AURORA_FF_MAX_VEL);
          ctrl->pitch_tgt_vel_est = clampf(
            AURORA_FF_LPF_ALPHA * raw_vy + (1.0f - AURORA_FF_LPF_ALPHA) * ctrl->pitch_tgt_vel_est,
            -AURORA_FF_MAX_VEL, AURORA_FF_MAX_VEL);
        }

        /* 中心迟滞归心双圆逻辑（+10% 舒适容差 + 瞬时锚定死刹）：
         *  - 已锁稳时：滤波后误差超出外圆 (26.5 px) 才解锁启动舵机（抗单帧噪声）；
         *  - 追焦中：原始误差或滤波误差任一进入正中心内圆 (12.0 px) 立刻死刹锁稳，零延迟！ */
        float radial_err     = sqrtf(filt_err_x * filt_err_x + filt_err_y * filt_err_y);
        float raw_radial_err = sqrtf(raw_ex * raw_ex + raw_ey * raw_ey);
        if (ctrl->center_locked)
        {
          if (radial_err > AURORA_CENTER_UNLOCK_R_PX)
          {
            ctrl->center_locked = false;
          }
        }
        else
        {
          if ((radial_err <= AURORA_CENTER_LOCK_R_PX) ||
              (raw_radial_err <= AURORA_CENTER_LOCK_R_PX))
          {
            ctrl->center_locked = true;
          }
        }

        bool  inside_circle = ctrl->center_locked;
        float eff_err_x     = 0.0f;
        float eff_err_y     = 0.0f;
        if (inside_circle)
        {
          /* 进内圆当拍立即清零速度/前馈，并将指令角直接锚定到当前输出角，彻底消除 LPF 残余前冲！ */
          ctrl->yaw_tgt_vel_est   = 0.0f;
          ctrl->pitch_tgt_vel_est = 0.0f;
          ctrl->yaw_vel_cmd       = 0.0f;
          ctrl->pitch_vel_cmd     = 0.0f;
          ctrl->yaw_acc_filt      = 0.0f;
          ctrl->pitch_acc_filt    = 0.0f;
          ctrl->yaw_braking       = true;
          ctrl->pitch_braking     = true;
#if (AURORA_YAW_IS_CONTINUOUS == 0)
          ctrl->yaw_cmd_deg       = ctrl->yaw_out_deg;
#endif
          ctrl->pitch_cmd_deg     = ctrl->pitch_out_deg;
        }
        else if (radial_err > AURORA_CENTER_LOCK_R_PX)
        {
          /* 仅扣除 12 px 归心锁停半径，保证一直有力地把人脸精准拉回正中心 */
          float radial_scale = (radial_err - AURORA_CENTER_LOCK_R_PX) / radial_err;
          eff_err_x          = filt_err_x * radial_scale;
          eff_err_y          = filt_err_y * radial_scale;
        }

        /* 纵向独立到位死刹：即使横向还在追焦，只要上下误差已落入 ±10 px 内，上舵机立即原地刹死不点头 */
        bool pitch_settled = inside_circle ||
                             ((fabsf(raw_ey) <= AURORA_PITCH_AXIS_SNAP_PX) &&
                              (fabsf(filt_err_y) <= AURORA_CENTER_LOCK_R_PX));
        if (pitch_settled)
        {
          ctrl->pitch_tgt_vel_est = 0.0f;
          ctrl->pitch_vel_cmd     = 0.0f;
          ctrl->pitch_acc_filt    = 0.0f;
          ctrl->pitch_braking     = true;
          ctrl->pitch_locked      = true;
          ctrl->pitch_cmd_deg     = ctrl->pitch_out_deg;
          (void)pid_update(&ctrl->pitch_pid, 0.0f, dt_s);
          pid_out_y = 0.0f;
        }
        else
        {
          float pitch_a_dec   = AURORA_PITCH_A_DEC;
          float pitch_max_dec = AURORA_PITCH_MAX_DEC;
          float target_vel_y  = AURORA_PITCH_DIR * smooth_axis_target_vel(
                                                     &ctrl->pitch_pid,
                                                     eff_err_y,
                                                     dir_vel_y,
                                                     AURORA_PITCH_LEAD_PX,
                                                     AURORA_PITCH_FF_GAIN * ctrl->pitch_tgt_vel_est,
                                                     false,
                                                     &ctrl->pitch_locked,
                                                     dt_s);
          ctrl->pitch_vel_cmd = scurve_vel_step(ctrl->pitch_vel_cmd, target_vel_y,
                                                AURORA_PITCH_A_ACC, pitch_a_dec,
                                                AURORA_PITCH_MAX_ACC, pitch_max_dec,
                                                &ctrl->pitch_acc_filt,
                                                &ctrl->pitch_braking);
          pid_out_y           = ctrl->pitch_vel_cmd;
          if ((target_vel_y == 0.0f) && (fabsf(ctrl->pitch_vel_cmd) < 0.04f))
          {
            /* 预估刹停到位时消除残余 cmd-out 滞后，杜绝点头微冲 */
            ctrl->pitch_cmd_deg = ctrl->pitch_out_deg;
          }
          else
          {
            ctrl->pitch_cmd_deg += pid_out_y;
          }
        }

#if (AURORA_YAW_IS_CONTINUOUS == 1)
        /* 360° 连续旋转舵机：三级脉冲点动 + 刹车冷却 + 防卡死自升压 */
        float abs_ex = fabsf(filt_err_x);
        if (abs_ex <= AURORA_YAW_CONT_DEADBAND_PX)
        {
          yaw_burst_reset(ctrl);
          pid_out_x = 0.0f;
        }
        else if (ctrl->yaw_burst_on_left > 0U)
        {
          pid_out_x = ctrl->yaw_burst_vel_us;
          ctrl->yaw_burst_on_left--;
        }
        else if (ctrl->yaw_burst_brake_left > 0U)
        {
          pid_out_x = 0.0f;
          ctrl->yaw_burst_brake_left--;
        }
        else
        {
          if (ctrl->yaw_had_burst)
          {
            bool  same_side = (filt_err_x * ctrl->yaw_prev_burst_err) > 0.0f;
            float progress  = fabsf(ctrl->yaw_prev_burst_err) - abs_ex;
            if (same_side && (progress < 10.0f))
            {
              ctrl->yaw_stall_boost_us = clampf(
                ctrl->yaw_stall_boost_us + AURORA_YAW_STALL_BOOST_STEP,
                0.0f,
                AURORA_YAW_STALL_BOOST_MAX);
            }
            else
            {
              ctrl->yaw_stall_boost_us = clampf(
                ctrl->yaw_stall_boost_us - AURORA_YAW_STALL_BOOST_STEP,
                0.0f,
                AURORA_YAW_STALL_BOOST_MAX);
            }
          }
          ctrl->yaw_prev_burst_err = filt_err_x;
          ctrl->yaw_had_burst      = true;

          float dir     = (filt_err_x > 0.0f) ? AURORA_YAW_DIR : (-AURORA_YAW_DIR);
          float base_us = AURORA_YAW_BURST_NEAR_US;
          if (abs_ex > AURORA_YAW_BURST_FAR_ERR_PX)
          {
            base_us                    = AURORA_YAW_BURST_FAR_US;
            ctrl->yaw_burst_on_left    = AURORA_YAW_BURST_FAR_ON;
            ctrl->yaw_burst_brake_left = AURORA_YAW_BURST_FAR_BRAKE;
          }
          else if (abs_ex > AURORA_YAW_BURST_MID_ERR_PX)
          {
            base_us                    = AURORA_YAW_BURST_MID_US;
            ctrl->yaw_burst_on_left    = AURORA_YAW_BURST_MID_ON;
            ctrl->yaw_burst_brake_left = AURORA_YAW_BURST_MID_BRAKE;
          }
          else
          {
            base_us                    = AURORA_YAW_BURST_NEAR_US;
            ctrl->yaw_burst_on_left    = AURORA_YAW_BURST_NEAR_ON;
            ctrl->yaw_burst_brake_left = AURORA_YAW_BURST_NEAR_BRAKE;
          }
          float mag_us = clampf(base_us + ctrl->yaw_stall_boost_us, 0.0f, AURORA_YAW_MAX_DEG);
          ctrl->yaw_burst_vel_us = dir * mag_us;
          pid_out_x              = ctrl->yaw_burst_vel_us;
          if (ctrl->yaw_burst_on_left > 0U)
          {
            ctrl->yaw_burst_on_left--;
          }
        }
        ctrl->yaw_cmd_deg = pid_out_x;
#else
        float yaw_a_dec    = inside_circle ? AURORA_BRAKE_CIRCLE_A : AURORA_YAW_A_DEC;
        float yaw_max_dec  = inside_circle ? AURORA_BRAKE_CIRCLE_D : AURORA_YAW_MAX_DEC;
        float target_vel_x = AURORA_YAW_DIR * smooth_axis_target_vel(
                                                &ctrl->yaw_pid,
                                                eff_err_x,
                                                dir_vel_x,
                                                AURORA_YAW_LEAD_PX,
                                                AURORA_YAW_FF_GAIN * ctrl->yaw_tgt_vel_est,
                                                inside_circle,
                                                &ctrl->yaw_locked,
                                                dt_s);
        ctrl->yaw_vel_cmd  = scurve_vel_step(ctrl->yaw_vel_cmd, target_vel_x,
                                             AURORA_YAW_A_ACC, yaw_a_dec,
                                             AURORA_YAW_MAX_ACC, yaw_max_dec,
                                             &ctrl->yaw_acc_filt,
                                             &ctrl->yaw_braking);
        pid_out_x          = ctrl->yaw_vel_cmd;
        if (!inside_circle)
        {
          ctrl->yaw_cmd_deg += pid_out_x;
        }
#endif

        ctrl->last_vel_yaw   = ctrl->yaw_vel_cmd;
        ctrl->last_vel_pitch = ctrl->pitch_vel_cmd;
      }
      break;

    case AURORA_STATE_PREDICT:
      ctrl->pitch_vel_cmd *= ctrl->predict_decay;
      ctrl->last_vel_pitch = ctrl->pitch_vel_cmd;
      pid_out_y            = ctrl->pitch_vel_cmd;
#if (AURORA_YAW_IS_CONTINUOUS == 1)
      /* 连续舵机短时丢帧立即刹停，绝不惯性续转防止把目标甩出视野 */
      pid_out_x         = 0.0f;
      ctrl->yaw_cmd_deg = 0.0f;
      ctrl->yaw_vel_cmd = 0.0f;
      yaw_burst_reset(ctrl);
#else
      ctrl->yaw_vel_cmd *= ctrl->predict_decay;
      ctrl->last_vel_yaw = ctrl->yaw_vel_cmd;
      pid_out_x          = ctrl->yaw_vel_cmd;
      ctrl->yaw_cmd_deg += pid_out_x;
#endif
      ctrl->pitch_cmd_deg  += pid_out_y;
      break;

    case AURORA_STATE_SEARCH:
    {
      ctrl->search_phase_s += dt_s;
      ctrl->yaw_vel_cmd     = 0.0f;
      ctrl->pitch_vel_cmd   = 0.0f;
      ctrl->yaw_acc_filt    = 0.0f;
      ctrl->pitch_acc_filt  = 0.0f;
      ctrl->yaw_braking     = false;
      ctrl->pitch_braking   = false;
      ff_observer_reset(ctrl);
#if (AURORA_YAW_IS_CONTINUOUS == 1)
      yaw_burst_reset(ctrl);
      /* 低速对称正弦往复，每个周期净转角为 0，防止连续单向转圈绞断舵机线 */
      ctrl->yaw_cmd_deg = AURORA_YAW_CONT_SEARCH_US *
                          sinf(AURORA_TWO_PI_F * 0.25f * ctrl->search_phase_s);
#else
      float target_yaw = AURORA_YAW_CENTER_DEG +
                         ctrl->search_amp_deg *
                         sinf(AURORA_TWO_PI_F * ctrl->search_freq_hz * ctrl->search_phase_s);
      ctrl->yaw_cmd_deg   += clampf(target_yaw - ctrl->yaw_cmd_deg,
                                    -AURORA_SRCH_YAW_STEP, AURORA_SRCH_YAW_STEP);
#endif
      ctrl->pitch_cmd_deg += clampf(AURORA_SEARCH_PITCH_DEG - ctrl->pitch_cmd_deg,
                                    -AURORA_SRCH_PITCH_STEP, AURORA_SRCH_PITCH_STEP);
      break;
    }

    default:
      break;
  }

  /* 4. 机械限位保护与最终输出平滑（消除阶梯感与模式切换顿挫） */
  ctrl->yaw_cmd_deg   = clampf(ctrl->yaw_cmd_deg, AURORA_YAW_MIN_DEG, AURORA_YAW_MAX_DEG);
  ctrl->pitch_cmd_deg = clampf(ctrl->pitch_cmd_deg, AURORA_PITCH_MIN_DEG, AURORA_PITCH_MAX_DEG);

  /* 输出滤波按工况动态切换：
   *  - 归心锁停：0.96 直通一脚死刹（零滑行拖尾）
   *  - 主动减速：0.88 快速跟刹（绝不因平滑滞后冲过头）
   *  - 加速/跟拍：0.64 丝滑融合（把 30 Hz 手机视觉帧融成 100 Hz 无顿挫曲线） */
  float yaw_out_alpha   = ctrl->yaw_locked
                            ? AURORA_BRAKE_OUT_LPF
                            : (ctrl->yaw_braking
                                 ? AURORA_BRAKE_OUT_ACTIVE
                                 : clampf(ctrl->yaw_out_lpf_alpha, 0.05f, 1.0f));
  float pitch_out_alpha = ctrl->pitch_locked
                            ? AURORA_BRAKE_OUT_LPF
                            : (ctrl->pitch_braking
                                 ? AURORA_BRAKE_OUT_ACTIVE
                                 : clampf(ctrl->pitch_out_lpf_alpha, 0.05f, 1.0f));
#if (AURORA_YAW_IS_CONTINUOUS == 1)
  /* 脉冲点动模式直通输出，确保脉宽精准、刹车拍瞬间回到 1500 µs 无拖尾 */
  ctrl->yaw_out_deg = ctrl->yaw_cmd_deg;
#else
  ctrl->yaw_out_deg += yaw_out_alpha * (ctrl->yaw_cmd_deg - ctrl->yaw_out_deg);
#endif
  ctrl->pitch_out_deg += pitch_out_alpha * (ctrl->pitch_cmd_deg - ctrl->pitch_out_deg);
  ctrl->yaw_out_deg    = clampf(ctrl->yaw_out_deg, AURORA_YAW_MIN_DEG, AURORA_YAW_MAX_DEG);
  ctrl->pitch_out_deg  = clampf(ctrl->pitch_out_deg, AURORA_PITCH_MIN_DEG, AURORA_PITCH_MAX_DEG);

  out->fsm_state      = ctrl->state;
  out->yaw_cmd_deg    = ctrl->yaw_out_deg;
  out->pitch_cmd_deg  = ctrl->pitch_out_deg;
  out->yaw_pulse_us   = Aurora_YawAngleToPulseUs(ctrl->yaw_out_deg);
  out->pitch_pulse_us = Aurora_PitchAngleToPulseUs(ctrl->pitch_out_deg);
  out->yaw_ccr        = Aurora_YawAngleToCompare(ctrl->yaw_out_deg);
  out->pitch_ccr      = Aurora_PitchAngleToCompare(ctrl->pitch_out_deg);
  out->pid_out_x      = pid_out_x;
  out->pid_out_y      = pid_out_y;
  out->filt_err_x     = filt_err_x;
  out->filt_err_y     = filt_err_y;
}
