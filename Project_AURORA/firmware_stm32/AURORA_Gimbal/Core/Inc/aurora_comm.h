/**
 * @file    aurora_comm.h
 * @brief   Project AURORA v2.2 — 双串口 DMA 通信模块（USART1 BLE 接收 + USART2 遥测发送）
 *
 * 物理链路（与 docs/communication_protocol.md 对齐）：
 *   1. USART1 (PB6/PB7, 115200 8N1) + DMA2_Stream2 (Circular) + IDLE 空闲中断
 *      -> 零阻塞接收 BLE 13 字节视觉帧，自动处理粘包、拆包与环形缓冲回卷。
 *   2. USART2 (PA2/PA3,  115200 8N1) + DMA1_Stream6 (Normal)
 *      -> 50 Hz 发送 VOFA+ JustFloat 二进制波形或 CSV 日志文本。
 */

#ifndef __AURORA_COMM_H
#define __AURORA_COMM_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "aurora_protocol.h"
#include "aurora_control.h"

/* 遥测输出模式选择：0 = VOFA+ JustFloat (36 字节二进制)；1 = CSV 文本日志 */
#define AURORA_TELEMETRY_MODE_JUSTFLOAT   0
#define AURORA_TELEMETRY_MODE_CSV         1

#ifndef AURORA_TELEMETRY_MODE
#define AURORA_TELEMETRY_MODE             AURORA_TELEMETRY_MODE_JUSTFLOAT
#endif

/* DMA 环形接收缓冲与软件解包队列容量 */
#define AURORA_UART1_DMA_RX_SIZE          128U
#define AURORA_UART1_RING_SIZE            256U
#define AURORA_UART2_TX_BUF_SIZE          128U

/**
 * @brief 串口视觉接收统计与最新有效目标快照
 */
typedef struct
{
  uint32_t rx_bytes_total;    /*!< 累计通过 DMA 收到的字节数 */
  uint32_t frame_ok_cnt;      /*!< 校验通过的 13 字节帧计数 */
  uint32_t frame_err_cnt;     /*!< 帧头/帧尾/CRC 校验失败计数 */
  uint32_t last_rx_tick_ms;   /*!< 最近一次收到有效帧的 HAL_GetTick() 时间戳 */
} AuroraCommStats_t;

/**
 * @brief 中断唤醒回调函数类型（Step 3 接入 FreeRTOS 时用于释放二值信号量）
 */
typedef void (*AuroraRxNotifyCb_t)(void);

/**
 * @brief 启动 USART1 DMA + IDLE 循环接收
 * @param notify_cb 可选：在 IDLE 中断收到新字节时触发的唤醒回调（传 NULL 表示不启用）
 */
void Aurora_Comm_StartVisionRx(AuroraRxNotifyCb_t notify_cb);

/**
 * @brief 定期检查 USART1 DMA + IDLE 接收是否仍处于活动态；
 *        若因热插拔杜邦线或总线毛刺导致 DMA 异常中止，则自动清标志并重启接收。
 */
void Aurora_Comm_EnsureVisionRxActive(void);

/**
 * @brief  从软件环形缓冲中提取并校验所有完整 13 字节视觉帧（由 Vision_Rx_Task 调用）
 * @param  latest_target 输出参数：若本次提取到至少 1 帧有效数据，写入最新一帧
 * @retval true = 本次有新的有效视觉帧；false = 暂无完整有效帧
 */
bool Aurora_Comm_ProcessVisionRing(AuroraVisionTarget_t *latest_target);

/**
 * @brief 获取串口接收统计信息
 */
void Aurora_Comm_GetStats(AuroraCommStats_t *stats_out);

/**
 * @brief  通过 USART2 + DMA1_Stream6 非阻塞发送一帧遥测数据（JustFloat 或 CSV）
 * @param  timestamp_ms 系统时间戳 (ms)
 * @param  target       最新视觉目标（可为 NULL）
 * @param  ctrl_out     本周期控制输出
 * @param  current_ma   INA219 实测电流 (mA)
 * @param  power_mw     INA219 实测功率 (mW)
 * @retval true = 已提交 DMA 发送；false = 上一帧仍在发送中（本次跳过，绝不阻塞）
 */
bool Aurora_Comm_SendTelemetryDMA(uint32_t timestamp_ms,
                                  const AuroraVisionTarget_t *target,
                                  const AuroraCtrlOutput_t *ctrl_out,
                                  float current_ma,
                                  float power_mw);

/* ---------- 纯打包/喂流工具函数（便于单元测试与复用） ---------- */

/**
 * @brief 打包 VOFA+ JustFloat 帧（固定 36 字节：8 float + 00 00 80 7F）
 */
size_t Aurora_Comm_PackJustFloat(uint8_t *out_buf,
                                 size_t out_cap,
                                 const AuroraCtrlOutput_t *ctrl_out,
                                 float current_ma);

/**
 * @brief 打包 CSV 遥测文本行（不依赖 printf 浮点库，极低 Flash 占用）
 */
size_t Aurora_Comm_PackCsvLine(char *out_buf,
                               size_t out_cap,
                               uint32_t timestamp_ms,
                               const AuroraVisionTarget_t *target,
                               const AuroraCtrlOutput_t *ctrl_out,
                               float current_ma,
                               float power_mw);

#ifdef __cplusplus
}
#endif

#endif /* __AURORA_COMM_H */
