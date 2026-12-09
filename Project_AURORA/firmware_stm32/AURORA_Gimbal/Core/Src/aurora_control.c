/**
 * @file    aurora_control.c
 * @brief   Project AURORA v2.2 — 50 Hz 控制核心实现
 */

#include "aurora_control.h"
#include <math.h>
#include <stddef.h>

#define AURORA_TWO_PI_F 6.28318530718f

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

static float lpf_update(AuroraLpf_t *lpf, float x)
{
  if (!lpf->initialized)
  {
    lpf->y           = x;
    lpf->initialized = true;
  }
  else
  {
    lpf->y = lpf->alpha * x + (1.0f - lpf->alpha) * lpf->y;
  }
  return lpf->y;
}

/* -------------------- 抗积分饱和 PID -------------------- */

static void pid_init_default(AuroraPid_t *pid)
{
  pid->kp                 = 0.018f;
  pid->ki                 = 0.012f;
  pid->kd                 = 0.0012f;
  pid->deadband_px        = 5.0f;
  pid->integral_limit     = 120.0f;
  pid->output_limit_deg   = 4.0f;
  pid->enable_anti_windup = true;
  pid->integral           = 0.0f;
  pid->prev_err           = 0.0f;
  pid->has_prev           = false;
}

static void pid_reset(AuroraPid_t *pid)
{
  pid->integral = 0.0f;
  pid->prev_err = 0.0f;
  pid->has_prev = false;
}

static float pid_update(AuroraPid_t *pid, float err_px, float dt_s)
{
  /* 1. 中心死区：误差很小时直接归零，防止舵机高频微震 */
  if (fabsf(err_px) <= pid->deadband_px)
  {
    pid->prev_err = 0.0f;
    pid->has_prev = true;
    return 0.0f;
  }

  /* 2. 比例项 P */
  float p_term = pid->kp * err_px;

  /* 3. 微分项 D */
  float d_term = 0.0f;
  if (pid->has_prev && dt_s > 0.0f)
  {
    d_term = pid->kd * (err_px - pid->prev_err) / dt_s;
  }
  pid->prev_err = err_px;
  pid->has_prev = true;

  /* 4. 积分项 I + 条件积分抗饱和 */
  float cand_i = pid->integral + err_px * dt_s;
  if (pid->enable_anti_windup)
  {
    cand_i = clampf(cand_i, -pid->integral_limit, pid->integral_limit);
    float raw_out = p_term + pid->ki * cand_i + d_term;
    bool sat_high = (raw_out > pid->output_limit_deg) && (err_px > 0.0f);
    bool sat_low  = (raw_out < -pid->output_limit_deg) && (err_px < 0.0f);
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

uint16_t Aurora_AngleToPulseUs(float angle_deg)
{
  float clamped = clampf(angle_deg, 0.0f, 180.0f);
  /* 0° -> 500 µs, 90° -> 1500 µs, 180° -> 2500 µs */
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

  lpf_init(&ctrl->yaw_lpf, 0.35f);
  lpf_init(&ctrl->pitch_lpf, 0.35f);
  pid_init_default(&ctrl->yaw_pid);
  pid_init_default(&ctrl->pitch_pid);

  ctrl->state              = AURORA_STATE_IDLE;
  ctrl->yaw_cmd_deg        = AURORA_YAW_CENTER_DEG;
  ctrl->pitch_cmd_deg      = AURORA_PITCH_CENTER_DEG;

  ctrl->lost_time_s        = 0.0f;
  ctrl->search_phase_s     = 0.0f;
  ctrl->overcurrent_time_s = 0.0f;
  ctrl->last_vel_yaw       = 0.0f;
  ctrl->last_vel_pitch     = 0.0f;

  ctrl->predict_timeout_s   = 1.0f;
  ctrl->search_idle_delay_s = 3.0f;
  ctrl->search_amp_deg      = 35.0f;
  ctrl->search_freq_hz      = 0.15f;
  ctrl->predict_decay       = 0.92f;
  ctrl->overcurrent_ma      = 3500.0f;
  ctrl->overcurrent_hold_s  = 1.0f;
  ctrl->enable_predict      = true;
}

void Aurora_Control_ResetProtection(AuroraController_t *ctrl)
{
  if (ctrl == NULL || ctrl->state != AURORA_STATE_PROTECT)
  {
    return;
  }
  ctrl->state              = AURORA_STATE_IDLE;
  ctrl->overcurrent_time_s = 0.0f;
  ctrl->lost_time_s        = 0.0f;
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
    out->fsm_state      = AURORA_STATE_PROTECT;
    out->yaw_cmd_deg    = ctrl->yaw_cmd_deg;
    out->pitch_cmd_deg  = ctrl->pitch_cmd_deg;
    out->yaw_pulse_us   = Aurora_AngleToPulseUs(ctrl->yaw_cmd_deg);
    out->pitch_pulse_us = Aurora_AngleToPulseUs(ctrl->pitch_cmd_deg);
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
    if (ctrl->state != AURORA_STATE_TRACK)
    {
      pid_reset(&ctrl->yaw_pid);
      pid_reset(&ctrl->pitch_pid);
      lpf_reset(&ctrl->yaw_lpf);
      lpf_reset(&ctrl->pitch_lpf);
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
        ctrl->state = AURORA_STATE_PREDICT;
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
      ctrl->yaw_cmd_deg   += clampf(AURORA_YAW_CENTER_DEG - ctrl->yaw_cmd_deg, -1.5f, 1.5f);
      ctrl->pitch_cmd_deg += clampf(AURORA_PITCH_CENTER_DEG - ctrl->pitch_cmd_deg, -1.5f, 1.5f);
      break;

    case AURORA_STATE_TRACK:
      if (target != NULL)
      {
        filt_err_x = lpf_update(&ctrl->yaw_lpf, (float)target->err_x);
        filt_err_y = lpf_update(&ctrl->pitch_lpf, (float)target->err_y);

        pid_out_x = pid_update(&ctrl->yaw_pid, filt_err_x, dt_s);
        pid_out_y = pid_update(&ctrl->pitch_pid, filt_err_y, dt_s);

        ctrl->yaw_cmd_deg   += pid_out_x;
        ctrl->pitch_cmd_deg += pid_out_y;

        ctrl->last_vel_yaw   = 0.3f * pid_out_x + 0.7f * ctrl->last_vel_yaw;
        ctrl->last_vel_pitch = 0.3f * pid_out_y + 0.7f * ctrl->last_vel_pitch;
      }
      break;

    case AURORA_STATE_PREDICT:
      ctrl->last_vel_yaw   *= ctrl->predict_decay;
      ctrl->last_vel_pitch *= ctrl->predict_decay;
      pid_out_x             = ctrl->last_vel_yaw;
      pid_out_y             = ctrl->last_vel_pitch;
      ctrl->yaw_cmd_deg    += pid_out_x;
      ctrl->pitch_cmd_deg  += pid_out_y;
      break;

    case AURORA_STATE_SEARCH:
    {
      ctrl->search_phase_s += dt_s;
      float target_yaw = AURORA_YAW_CENTER_DEG +
                         ctrl->search_amp_deg *
                         sinf(AURORA_TWO_PI_F * ctrl->search_freq_hz * ctrl->search_phase_s);
      ctrl->yaw_cmd_deg   += clampf(target_yaw - ctrl->yaw_cmd_deg, -1.2f, 1.2f);
      ctrl->pitch_cmd_deg += clampf(AURORA_PITCH_CENTER_DEG - ctrl->pitch_cmd_deg, -1.0f, 1.0f);
      break;
    }

    default:
      break;
  }

  /* 4. 机械限位保护 */
  ctrl->yaw_cmd_deg   = clampf(ctrl->yaw_cmd_deg, AURORA_YAW_MIN_DEG, AURORA_YAW_MAX_DEG);
  ctrl->pitch_cmd_deg = clampf(ctrl->pitch_cmd_deg, AURORA_PITCH_MIN_DEG, AURORA_PITCH_MAX_DEG);

  out->fsm_state      = ctrl->state;
  out->yaw_cmd_deg    = ctrl->yaw_cmd_deg;
  out->pitch_cmd_deg  = ctrl->pitch_cmd_deg;
  out->yaw_pulse_us   = Aurora_AngleToPulseUs(ctrl->yaw_cmd_deg);
  out->pitch_pulse_us = Aurora_AngleToPulseUs(ctrl->pitch_cmd_deg);
  out->pid_out_x      = pid_out_x;
  out->pid_out_y      = pid_out_y;
  out->filt_err_x     = filt_err_x;
  out->filt_err_y     = filt_err_y;
}
