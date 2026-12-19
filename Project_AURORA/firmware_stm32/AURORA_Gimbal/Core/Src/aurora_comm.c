/**
 * @file    aurora_comm.c
 * @brief   Project AURORA v2.2 — 双串口 DMA 通信实现（USART1 BLE 接收 + USART2 遥测发送）
 */

#include "aurora_comm.h"
#include "usart.h"
#include <stdio.h>
#include <string.h>

/* ==================== USART1 DMA 接收与软件环形缓冲 ==================== */

static uint8_t           s_uart1_dma_buf[AURORA_UART1_DMA_RX_SIZE];
static volatile uint16_t s_dma_old_pos = 0U;

/* 单生产者 (USART1/DMA ISR) - 单消费者 (Vision_Rx_Task) 无锁环形队列 */
static uint8_t           s_ring_buf[AURORA_UART1_RING_SIZE];
static volatile uint16_t s_ring_head = 0U; /* ISR 写指针 */
static volatile uint16_t s_ring_tail = 0U; /* Task 读指针 */

static AuroraCommStats_t  s_stats     = {0};
static AuroraRxNotifyCb_t s_notify_cb = NULL;

/* USART2 DMA 发送缓冲（必须为全局/静态内存，避免栈变量在 DMA 传输中被覆盖） */
static uint8_t s_uart2_tx_buf[AURORA_UART2_TX_BUF_SIZE];

static void ring_push_bytes(const uint8_t *src, uint16_t len)
{
  for (uint16_t i = 0U; i < len; i++)
  {
    uint16_t next = (uint16_t)((s_ring_head + 1U) % AURORA_UART1_RING_SIZE);
    if (next != s_ring_tail)
    {
      s_ring_buf[s_ring_head] = src[i];
      s_ring_head             = next;
    }
    /* 若队列已满，丢弃最新字节防止覆盖未读数据 */
  }
  s_stats.rx_bytes_total += len;
}

static uint16_t ring_available(void)
{
  uint16_t head = s_ring_head;
  uint16_t tail = s_ring_tail;
  if (head >= tail)
  {
    return (uint16_t)(head - tail);
  }
  return (uint16_t)(AURORA_UART1_RING_SIZE - tail + head);
}

static uint8_t ring_peek_at(uint16_t offset)
{
  uint16_t idx = (uint16_t)((s_ring_tail + offset) % AURORA_UART1_RING_SIZE);
  return s_ring_buf[idx];
}

static void ring_consume(uint16_t count)
{
  s_ring_tail = (uint16_t)((s_ring_tail + count) % AURORA_UART1_RING_SIZE);
}

static void uart1_start_dma_rx_internal(void)
{
  s_dma_old_pos = 0U;

  /* 启动前清除可能残留的 ORE/FE/NE/PE/IDLE 标志，避免热插拔毛刺导致 DMA 拒绝启动 */
  __HAL_UART_CLEAR_OREFLAG(&huart1);
  __HAL_UART_CLEAR_IDLEFLAG(&huart1);

  /* 启动 UART1 的 DMA + IDLE 空闲中断接收（Circular 模式） */
  (void)HAL_UARTEx_ReceiveToIdle_DMA(&huart1, s_uart1_dma_buf, AURORA_UART1_DMA_RX_SIZE);

  /* 关闭 DMA 半传输中断，只在 IDLE 空闲或缓冲区满时触发回调，减少不必要的中断 */
  if (huart1.hdmarx != NULL)
  {
    __HAL_DMA_DISABLE_IT(huart1.hdmarx, DMA_IT_HT);
  }
}

void Aurora_Comm_StartVisionRx(AuroraRxNotifyCb_t notify_cb)
{
  s_notify_cb = notify_cb;
  s_ring_head = 0U;
  s_ring_tail = 0U;
  uart1_start_dma_rx_internal();
}

void Aurora_Comm_EnsureVisionRxActive(void)
{
  bool rx_active = (huart1.RxState == HAL_UART_STATE_BUSY_RX) &&
                   (huart1.ReceptionType == HAL_UART_RECEPTION_TOIDLE) &&
                   ((huart1.Instance->CR3 & USART_CR3_DMAR) != 0U) &&
                   ((huart1.Instance->CR1 & USART_CR1_IDLEIE) != 0U);
  if (!rx_active)
  {
    (void)HAL_UART_AbortReceive(&huart1);
    uart1_start_dma_rx_internal();
  }
}

/**
 * @brief HAL UART 接收至空闲事件回调（覆盖弱定义）
 *        DMA_CIRCULAR 模式下，Size 表示 DMA 当前写入位置索引 (0 ~ AURORA_UART1_DMA_RX_SIZE)。
 */
void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size)
{
  if (huart->Instance != USART1)
  {
    return;
  }

  if (Size != s_dma_old_pos)
  {
    if (Size > s_dma_old_pos)
    {
      /* 未回卷：直接拷出 [s_dma_old_pos .. Size) */
      ring_push_bytes(&s_uart1_dma_buf[s_dma_old_pos], (uint16_t)(Size - s_dma_old_pos));
    }
    else
    {
      /* 已回卷：先拷尾部 [s_dma_old_pos .. END)，再拷头部 [0 .. Size) */
      ring_push_bytes(&s_uart1_dma_buf[s_dma_old_pos], (uint16_t)(AURORA_UART1_DMA_RX_SIZE - s_dma_old_pos));
      if (Size > 0U)
      {
        ring_push_bytes(&s_uart1_dma_buf[0], Size);
      }
    }
    s_dma_old_pos = Size;

    /* 通知上层任务（Step 3 接入 FreeRTOS 二值信号量唤醒 Vision_Rx_Task） */
    if (s_notify_cb != NULL)
    {
      s_notify_cb();
    }
  }
}

/**
 * @brief 串口错误恢复回调：若总线干扰导致 ORE/FE/NE，自动重启 DMA 接收不死锁
 */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
  if (huart->Instance == USART1)
  {
    s_stats.frame_err_cnt++;
    uart1_start_dma_rx_internal();
  }
}

bool Aurora_Comm_ProcessVisionRing(AuroraVisionTarget_t *latest_target)
{
  bool got_valid = false;
  uint8_t candidate[AURORA_FRAME_LEN];
  AuroraVisionTarget_t parsed;

  /* 滑动窗口解包：自动对齐帧头 0xAA 0x55，天然免疫 BLE 粘包与拆包 */
  while (ring_available() >= AURORA_FRAME_LEN)
  {
    if (ring_peek_at(0U) != AURORA_FRAME_HEAD_0 ||
        ring_peek_at(1U) != AURORA_FRAME_HEAD_1)
    {
      ring_consume(1U);
      continue;
    }

    for (uint16_t i = 0U; i < AURORA_FRAME_LEN; i++)
    {
      candidate[i] = ring_peek_at(i);
    }

    if (Aurora_ParseVisionFrame(candidate, AURORA_FRAME_LEN, &parsed) == AURORA_PARSE_OK)
    {
      ring_consume(AURORA_FRAME_LEN);
      s_stats.frame_ok_cnt++;
      s_stats.last_rx_tick_ms = HAL_GetTick();
      if (latest_target != NULL)
      {
        *latest_target = parsed;
      }
      got_valid = true;
    }
    else
    {
      /* 假帧头或校验失败：仅丢弃 1 字节继续向后搜索真实帧头 */
      ring_consume(1U);
      s_stats.frame_err_cnt++;
    }
  }

  return got_valid;
}

void Aurora_Comm_GetStats(AuroraCommStats_t *stats_out)
{
  if (stats_out != NULL)
  {
    *stats_out = s_stats;
  }
}

/* ==================== USART2 遥测打包与 DMA 发送 ==================== */

size_t Aurora_Comm_PackJustFloat(uint8_t *out_buf,
                                 size_t out_cap,
                                 const AuroraCtrlOutput_t *ctrl_out,
                                 float current_ma)
{
  /* 8 个 IEEE-754 单精度浮点 (32 字节) + VOFA+ 帧尾 {0x00, 0x00, 0x80, 0x7F} (4 字节) */
  static const uint8_t vofa_tail[4] = { 0x00U, 0x00U, 0x80U, 0x7FU };
  const size_t total_len = 8U * sizeof(float) + sizeof(vofa_tail);

  if (out_buf == NULL || ctrl_out == NULL || out_cap < total_len)
  {
    return 0U;
  }

  float ch[8];
  ch[0] = ctrl_out->filt_err_x;
  ch[1] = ctrl_out->filt_err_y;
  ch[2] = ctrl_out->yaw_cmd_deg;
  ch[3] = ctrl_out->pitch_cmd_deg;
  ch[4] = ctrl_out->pid_out_x;
  ch[5] = ctrl_out->pid_out_y;
  ch[6] = current_ma;
  ch[7] = (float)ctrl_out->fsm_state;

  memcpy(out_buf, ch, sizeof(ch));
  memcpy(out_buf + sizeof(ch), vofa_tail, sizeof(vofa_tail));
  return total_len;
}

static int32_t float_to_tenths(float v)
{
  return (v >= 0.0f) ? (int32_t)(v * 10.0f + 0.5f) : (int32_t)(v * 10.0f - 0.5f);
}

size_t Aurora_Comm_PackCsvLine(char *out_buf,
                               size_t out_cap,
                               uint32_t timestamp_ms,
                               const AuroraVisionTarget_t *target,
                               const AuroraCtrlOutput_t *ctrl_out,
                               float current_ma,
                               float power_mw)
{
  if (out_buf == NULL || ctrl_out == NULL || out_cap < 64U)
  {
    return 0U;
  }

  int     valid = (target != NULL && target->valid) ? 1 : 0;
  int     cx    = (target != NULL) ? (int)target->cx : AURORA_CENTER_X;
  int     cy    = (target != NULL) ? (int)target->cy : AURORA_CENTER_Y;
  int     err_x = (target != NULL) ? (int)target->err_x : 0;
  int     err_y = (target != NULL) ? (int)target->err_y : 0;

  int32_t yaw10 = float_to_tenths(ctrl_out->yaw_cmd_deg);
  int32_t pit10 = float_to_tenths(ctrl_out->pitch_cmd_deg);
  int32_t cur10 = float_to_tenths(current_ma);
  int32_t pwr10 = float_to_tenths(power_mw);

  int32_t yaw_abs = (yaw10 < 0) ? -yaw10 : yaw10;
  int32_t pit_abs = (pit10 < 0) ? -pit10 : pit10;
  int32_t cur_abs = (cur10 < 0) ? -cur10 : cur10;
  int32_t pwr_abs = (pwr10 < 0) ? -pwr10 : pwr10;

  int n = snprintf(out_buf, out_cap,
                   "%lu,%d,%d,%d,%d,%d,%d,%s%ld.%ld,%s%ld.%ld,%s%ld.%ld,%s%ld.%ld\r\n",
                   (unsigned long)timestamp_ms,
                   (int)ctrl_out->fsm_state,
                   valid,
                   cx, cy, err_x, err_y,
                   (yaw10 < 0 ? "-" : ""), (long)(yaw_abs / 10), (long)(yaw_abs % 10),
                   (pit10 < 0 ? "-" : ""), (long)(pit_abs / 10), (long)(pit_abs % 10),
                   (cur10 < 0 ? "-" : ""), (long)(cur_abs / 10), (long)(cur_abs % 10),
                   (pwr10 < 0 ? "-" : ""), (long)(pwr_abs / 10), (long)(pwr_abs % 10));

  if (n <= 0 || (size_t)n >= out_cap)
  {
    return 0U;
  }
  return (size_t)n;
}

bool Aurora_Comm_SendTelemetryDMA(uint32_t timestamp_ms,
                                  const AuroraVisionTarget_t *target,
                                  const AuroraCtrlOutput_t *ctrl_out,
                                  float current_ma,
                                  float power_mw)
{
  if (ctrl_out == NULL)
  {
    return false;
  }

  /* 仅当 USART2 DMA 发送空闲时才覆盖缓冲并启动下一次传输，绝不阻塞 CPU */
  if (huart2.gState != HAL_UART_STATE_READY)
  {
    return false;
  }

  size_t tx_len = 0U;
#if (AURORA_TELEMETRY_MODE == AURORA_TELEMETRY_MODE_CSV)
  tx_len = Aurora_Comm_PackCsvLine((char *)s_uart2_tx_buf,
                                   sizeof(s_uart2_tx_buf),
                                   timestamp_ms,
                                   target,
                                   ctrl_out,
                                   current_ma,
                                   power_mw);
#else
  (void)timestamp_ms;
  (void)target;
  (void)power_mw;
  tx_len = Aurora_Comm_PackJustFloat(s_uart2_tx_buf,
                                     sizeof(s_uart2_tx_buf),
                                     ctrl_out,
                                     current_ma);
#endif

  if (tx_len == 0U)
  {
    return false;
  }

  return (HAL_UART_Transmit_DMA(&huart2, s_uart2_tx_buf, (uint16_t)tx_len) == HAL_OK);
}
