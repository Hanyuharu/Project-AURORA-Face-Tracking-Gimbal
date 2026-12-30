/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * File Name          : freertos.c
  * Description        : Code for freertos applications
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Includes ------------------------------------------------------------------*/
#include "FreeRTOS.h"
#include "task.h"
#include "main.h"
#include "cmsis_os.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "aurora_protocol.h"
#include "aurora_control.h"
#include "aurora_comm.h"
#include "aurora_i2c_dev.h"
#include "gpio.h"
#include "tim.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
/* USER CODE BEGIN Variables */
/* 受 stateMutex 保护的共享运行状态 */
static AuroraController_t   s_ctrl;
static AuroraVisionTarget_t s_latest_target    = {0};
static AuroraCtrlOutput_t   s_last_ctrl_out    = {0};
static bool                 s_has_target       = false;
static uint32_t             s_last_target_tick = 0U;
static float                s_current_ma       = 0.0f;
static float                s_power_mw         = 0.0f;
static bool                 s_mode_toggle_req  = false;
static volatile bool        s_self_test_ok     = true;

/* 视觉帧超时阈值：超过 300 ms 未收到新帧视为目标暂时不可见 */
#define AURORA_VISION_TIMEOUT_MS 300U

/* 备份寄存器角位记忆魔数（NRST 复位期间保持不丢失，实现零阶跃软回中） */
#define AURORA_BKP_YAW_MAGIC     0xA55A0000U
#define AURORA_BKP_PITCH_MAGIC   0x5AA50000U
#define AURORA_BKP_MAGIC_MASK    0xFFFF0000U

static void aurora_bkp_init(void)
{
  __HAL_RCC_PWR_CLK_ENABLE();
  HAL_PWR_EnableBkUpAccess();
}

static bool aurora_bkp_load_angles(float *yaw_out, float *pitch_out)
{
  uint32_t raw_y = RTC->BKP0R;
  uint32_t raw_p = RTC->BKP1R;
  if (((raw_y & AURORA_BKP_MAGIC_MASK) != AURORA_BKP_YAW_MAGIC) ||
      ((raw_p & AURORA_BKP_MAGIC_MASK) != AURORA_BKP_PITCH_MAGIC))
  {
    return false;
  }

  float y = (float)(int16_t)(raw_y & 0xFFFFU) * 0.1f;
  float p = (float)(int16_t)(raw_p & 0xFFFFU) * 0.1f;
  if ((y < AURORA_YAW_MIN_DEG - 1.0f) || (y > AURORA_YAW_MAX_DEG + 1.0f) ||
      (p < AURORA_PITCH_MIN_DEG - 1.0f) || (p > AURORA_PITCH_MAX_DEG + 1.0f))
  {
    return false;
  }

  *yaw_out   = y;
  *pitch_out = p;
  return true;
}

static void aurora_bkp_save_angles(float yaw_deg, float pitch_deg)
{
  int16_t y10 = (int16_t)((yaw_deg >= 0.0f) ? (yaw_deg * 10.0f + 0.5f) : (yaw_deg * 10.0f - 0.5f));
  int16_t p10 = (int16_t)((pitch_deg >= 0.0f) ? (pitch_deg * 10.0f + 0.5f) : (pitch_deg * 10.0f - 0.5f));
  RTC->BKP0R  = AURORA_BKP_YAW_MAGIC   | (uint16_t)y10;
  RTC->BKP1R  = AURORA_BKP_PITCH_MAGIC | (uint16_t)p10;
}
/* USER CODE END Variables */
/* Definitions for Control_Task */
osThreadId_t Control_TaskHandle;
const osThreadAttr_t Control_Task_attributes = {
  .name = "Control_Task",
  .stack_size = 256 * 4,
  .priority = (osPriority_t) osPriorityNormal,
};
/* Definitions for Vision_Rx_Task */
osThreadId_t Vision_Rx_TaskHandle;
const osThreadAttr_t Vision_Rx_Task_attributes = {
  .name = "Vision_Rx_Task",
  .stack_size = 256 * 4,
  .priority = (osPriority_t) osPriorityAboveNormal,
};
/* Definitions for Monitor_Task */
osThreadId_t Monitor_TaskHandle;
const osThreadAttr_t Monitor_Task_attributes = {
  .name = "Monitor_Task",
  .stack_size = 256 * 4,
  .priority = (osPriority_t) osPriorityNormal,
};
/* Definitions for Telemetry_Task */
osThreadId_t Telemetry_TaskHandle;
const osThreadAttr_t Telemetry_Task_attributes = {
  .name = "Telemetry_Task",
  .stack_size = 256 * 4,
  .priority = (osPriority_t) osPriorityBelowNormal,
};
/* Definitions for stateMutex */
osMutexId_t stateMutexHandle;
const osMutexAttr_t stateMutex_attributes = {
  .name = "stateMutex"
};
/* Definitions for visionRxSem */
osSemaphoreId_t visionRxSemHandle;
const osSemaphoreAttr_t visionRxSem_attributes = {
  .name = "visionRxSem"
};

/* Private function prototypes -----------------------------------------------*/
/* USER CODE BEGIN FunctionPrototypes */
static void vision_rx_isr_notify(void);
/* USER CODE END FunctionPrototypes */

void StartDefaultTask(void *argument);
void StartVisionRxTask(void *argument);
void StartMonitorTask(void *argument);
void StartTelemetryTask(void *argument);

void MX_FREERTOS_Init(void); /* (MISRA C 2004 rule 8.1) */

/**
  * @brief  FreeRTOS initialization
  * @param  None
  * @retval None
  */
void MX_FREERTOS_Init(void) {
  /* USER CODE BEGIN Init */

  /* USER CODE END Init */
  /* Create the mutex(es) */
  /* creation of stateMutex */
  stateMutexHandle = osMutexNew(&stateMutex_attributes);

  /* USER CODE BEGIN RTOS_MUTEX */
  /* add mutexes, ... */
  /* USER CODE END RTOS_MUTEX */

  /* Create the semaphores(s) */
  /* creation of visionRxSem */
  visionRxSemHandle = osSemaphoreNew(1, 1, &visionRxSem_attributes);

  /* USER CODE BEGIN RTOS_SEMAPHORES */
  /* add semaphores, ... */
  /* USER CODE END RTOS_SEMAPHORES */

  /* USER CODE BEGIN RTOS_TIMERS */
  /* start timers, add new ones, ... */
  /* USER CODE END RTOS_TIMERS */

  /* USER CODE BEGIN RTOS_QUEUES */
  /* add queues, ... */
  /* USER CODE END RTOS_QUEUES */

  /* Create the thread(s) */
  /* creation of Control_Task */
  Control_TaskHandle = osThreadNew(StartDefaultTask, NULL, &Control_Task_attributes);

  /* creation of Vision_Rx_Task */
  Vision_Rx_TaskHandle = osThreadNew(StartVisionRxTask, NULL, &Vision_Rx_Task_attributes);

  /* creation of Monitor_Task */
  Monitor_TaskHandle = osThreadNew(StartMonitorTask, NULL, &Monitor_Task_attributes);

  /* creation of Telemetry_Task */
  Telemetry_TaskHandle = osThreadNew(StartTelemetryTask, NULL, &Telemetry_Task_attributes);

  /* USER CODE BEGIN RTOS_THREADS */
  /* 确保 Control_Task 拥有最高控制优先级（高于 Vision_Rx_Task） */
  (void)osThreadSetPriority(Control_TaskHandle, osPriorityHigh);
  /* USER CODE END RTOS_THREADS */

  /* USER CODE BEGIN RTOS_EVENTS */
  /* add events, ... */
  /* USER CODE END RTOS_EVENTS */

}

/* USER CODE BEGIN Header_StartDefaultTask */
/**
  * @brief  Function implementing the defaultTask thread.
  * @param  argument: Not used
  * @retval None
  */
/* USER CODE END Header_StartDefaultTask */
void StartDefaultTask(void *argument)
{
  /* USER CODE BEGIN StartDefaultTask */
  /* 1. 开机协议与控制自检，并尝试从片内备份寄存器读取热复位前的真实舵机角度 */
  aurora_bkp_init();
  Aurora_Control_Init(&s_ctrl);
  float init_yaw   = AURORA_YAW_CENTER_DEG;
  float init_pitch = AURORA_PITCH_CENTER_DEG;
  bool  warm_reset = aurora_bkp_load_angles(&init_yaw, &init_pitch);
  if (warm_reset)
  {
    Aurora_Control_SetInitialAngles(&s_ctrl, init_yaw, init_pitch);
  }

  s_self_test_ok = Aurora_Protocol_SelfTest() &&
                   (Aurora_YawAngleToPulseUs(AURORA_YAW_CENTER_DEG) == AURORA_YAW_CENTER_PULSE_US) &&
                   (Aurora_PitchAngleToPulseUs(AURORA_PITCH_CENTER_DEG) == AURORA_SERVO_CENTER_US);

  /* 2. 启动 TIM2 两路 21 MHz 亚微秒级 PWM 输出：
   *    - 热复位 (NRST)：从复位前原角度零阶跃起播，由 STATE_IDLE 按 30°/s 柔和回中，杜绝大电流打嗝；
   *    - 首次冷上电：先启 Yaw 回中，延迟 400 ms 待下舵机电流回落后再启 Pitch，双轴错峰消峰。 */
  __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, Aurora_YawAngleToCompare(s_ctrl.yaw_out_deg));
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);
  if (!warm_reset)
  {
    osDelay(400U);
  }
  __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_2, Aurora_PitchAngleToCompare(s_ctrl.pitch_out_deg));
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_2);
  aurora_bkp_save_angles(s_ctrl.yaw_out_deg, s_ctrl.pitch_out_deg);

  /* 3. 严格按 AURORA_CTRL_FREQ_HZ (100 Hz / 10 ms 或 50 Hz / 20 ms) 运行控制主循环 */
  uint32_t tick = osKernelGetTickCount();
  for(;;)
  {
    tick += AURORA_CTRL_PERIOD_MS;

    bool estop_event = Aurora_Gpio_ConsumeEstopEvent();
    AuroraCtrlOutput_t ctrl_out;

    if (osMutexAcquire(stateMutexHandle, 10U) == osOK)
    {
      /* 急停按键：正常态触发保护，保护态再次按下则人工复位 */
      bool trigger_estop = false;
      if (estop_event)
      {
        if (s_ctrl.state == AURORA_STATE_PROTECT)
        {
          Aurora_Control_ResetProtection(&s_ctrl);
        }
        else
        {
          trigger_estop = true;
        }
      }

      if (s_mode_toggle_req)
      {
        s_mode_toggle_req = false;
        Aurora_Control_ToggleMode(&s_ctrl);
      }

      /* 判断最近视觉帧是否超时 */
      AuroraVisionTarget_t active_target = s_latest_target;
      bool target_fresh = s_has_target &&
                          ((HAL_GetTick() - s_last_target_tick) <= AURORA_VISION_TIMEOUT_MS);
      if (!target_fresh)
      {
        active_target.valid = false;
      }

      Aurora_Control_Step(&s_ctrl,
                          target_fresh ? &active_target : NULL,
                          AURORA_CTRL_DT_S,
                          s_current_ma,
                          trigger_estop,
                          &ctrl_out);
      s_last_ctrl_out = ctrl_out;
      osMutexRelease(stateMutexHandle);

      /* 更新 TIM2 硬件 PWM 亚微秒级 CCR 计数值（21 ticks = 1 µs），并同步写入备份寄存器 */
      __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, ctrl_out.yaw_ccr);
      __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_2, ctrl_out.pitch_ccr);
      aurora_bkp_save_angles(ctrl_out.yaw_cmd_deg, ctrl_out.pitch_cmd_deg);
    }

    osDelayUntil(tick);
  }
  /* USER CODE END StartDefaultTask */
}

/* USER CODE BEGIN Header_StartVisionRxTask */
/**
* @brief Function implementing the Vision_Rx_Task thread.
* @param argument: Not used
* @retval None
*/
/* USER CODE END Header_StartVisionRxTask */
void StartVisionRxTask(void *argument)
{
  /* USER CODE BEGIN StartVisionRxTask */
  /* 排空 CubeMX 默认初始计数为 1 的二值信号量，随后启动 USART1 DMA + IDLE 接收 */
  (void)osSemaphoreAcquire(visionRxSemHandle, 0U);
  Aurora_Comm_StartVisionRx(vision_rx_isr_notify);

  AuroraVisionTarget_t parsed;
  for(;;)
  {
    /* 事件驱动挂起：IDLE 中断一来瞬间唤醒；每 200 ms 自动巡检一次 DMA 健康态防热插拔卡死 */
    if (osSemaphoreAcquire(visionRxSemHandle, 200U) == osOK)
    {
      if (Aurora_Comm_ProcessVisionRing(&parsed))
      {
        if (osMutexAcquire(stateMutexHandle, 10U) == osOK)
        {
          s_latest_target    = parsed;
          s_has_target       = true;
          s_last_target_tick = HAL_GetTick();
          osMutexRelease(stateMutexHandle);
        }
      }
    }
    else
    {
      Aurora_Comm_EnsureVisionRxActive();
    }
  }
  /* USER CODE END StartVisionRxTask */
}

/* USER CODE BEGIN Header_StartMonitorTask */
/**
* @brief Function implementing the Monitor_Task thread.
* @param argument: Not used
* @retval None
*/
/* USER CODE END Header_StartMonitorTask */
void StartMonitorTask(void *argument)
{
  /* USER CODE BEGIN StartMonitorTask */
  bool     prev_key_pressed = false;
  uint32_t hb_div_cnt       = 0U;

  /* 上电稍等 50 ms 待外设稳压后，非阻塞探测 I2C1 上的 OLED (0x3C) 与 INA219 (0x40) */
  osDelay(50U);
  Aurora_I2C_Init(NULL);

  /* 50 Hz (20 ms) 系统监控循环：按键扫描、INA219 50 Hz 高速测流、故障灯与 1 Hz 心跳灯 */
  for(;;)
  {
    /* 1. 模式切换按键 PB0 上升沿（按下瞬间）检测 */
    bool key_now = Aurora_Gpio_IsModeKeyPressed();
    if (key_now && !prev_key_pressed)
    {
      if (osMutexAcquire(stateMutexHandle, 10U) == osOK)
      {
        s_mode_toggle_req = true;
        osMutexRelease(stateMutexHandle);
      }
    }
    prev_key_pressed = key_now;

    /* 2. 读取 INA219 电流/功率（未接传感器时零耗时跳过） */
    float cur_ma = 0.0f;
    float pwr_mw = 0.0f;
    bool  got_pwr = Aurora_I2C_ReadPower(&cur_ma, &pwr_mw);

    /* 3. 同步共享电流并读取当前状态机 */
    AuroraFsmState_t cur_state = AURORA_STATE_IDLE;
    float yaw_snap   = AURORA_YAW_CENTER_DEG;
    float pitch_snap = AURORA_PITCH_CENTER_DEG;
    if (osMutexAcquire(stateMutexHandle, 10U) == osOK)
    {
      if (got_pwr)
      {
        s_current_ma = cur_ma;
        s_power_mw   = pwr_mw;
      }
      cur_state  = s_ctrl.state;
      yaw_snap   = s_ctrl.yaw_out_deg;
      pitch_snap = s_ctrl.pitch_out_deg;
      osMutexRelease(stateMutexHandle);
    }

    Aurora_I2C_HeartbeatOled(cur_state, yaw_snap, pitch_snap, cur_ma);

    /* 4. 更新 PB12 故障红灯与 PC13 心跳蓝灯（25 × 20 ms = 500 ms 翻转 -> 1 Hz） */
    Aurora_Gpio_SetFaultLed(!s_self_test_ok || (cur_state == AURORA_STATE_PROTECT));

    hb_div_cnt++;
    if (!s_self_test_ok || (hb_div_cnt >= 25U))
    {
      hb_div_cnt = 0U;
      HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
    }

    osDelay(20U);
  }
  /* USER CODE END StartMonitorTask */
}

/* USER CODE BEGIN Header_StartTelemetryTask */
/**
* @brief Function implementing the Telemetry_Task thread.
* @param argument: Not used
* @retval None
*/
/* USER CODE END Header_StartTelemetryTask */
void StartTelemetryTask(void *argument)
{
  /* USER CODE BEGIN StartTelemetryTask */
  /* 50 Hz (20 ms) 遥测发送循环：经 USART2 + DMA1_Stream6 输出 VOFA+ / CSV */
  uint32_t tick = osKernelGetTickCount();
  for(;;)
  {
    tick += 20U;

    AuroraVisionTarget_t target_snap;
    AuroraCtrlOutput_t   ctrl_snap;
    bool                 target_fresh_snap = false;
    float                cur_snap          = 0.0f;
    float                pwr_snap          = 0.0f;

    if (osMutexAcquire(stateMutexHandle, 10U) == osOK)
    {
      uint32_t now_tick  = HAL_GetTick();
      target_snap        = s_latest_target;
      ctrl_snap          = s_last_ctrl_out;
      target_fresh_snap  = s_has_target &&
                           ((now_tick - s_last_target_tick) <= AURORA_VISION_TIMEOUT_MS);
      cur_snap           = s_current_ma;
      pwr_snap           = s_power_mw;
      osMutexRelease(stateMutexHandle);

      (void)Aurora_Comm_SendTelemetryDMA(now_tick,
                                         target_fresh_snap ? &target_snap : NULL,
                                         &ctrl_snap,
                                         cur_snap,
                                         pwr_snap);
    }

    osDelayUntil(tick);
  }
  /* USER CODE END StartTelemetryTask */
}

/* Private application code --------------------------------------------------*/
/* USER CODE BEGIN Application */
/**
 * @brief USART1 IDLE 中断回调注册函数：释放二值信号量唤醒 Vision_Rx_Task
 *        (CMSIS-RTOS v2 的 osSemaphoreRelease 支持在中断上下文中安全调用)
 */
static void vision_rx_isr_notify(void)
{
  if (visionRxSemHandle != NULL)
  {
    (void)osSemaphoreRelease(visionRxSemHandle);
  }
}
/* USER CODE END Application */

