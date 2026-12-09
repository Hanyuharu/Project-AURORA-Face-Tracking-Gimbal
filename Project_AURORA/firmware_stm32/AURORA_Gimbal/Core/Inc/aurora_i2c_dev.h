/**
 * @file    aurora_i2c_dev.h
 * @brief   Project AURORA v2.2 — I2C1 设备安全接口层（OLED 0x3C + INA219 0x40）
 *
 * 硬件映射（docs/architecture.md）：
 *   I2C1_SCL -> PB6 (AF_OD 开漏 + 外部 4.7kΩ 上拉, 400 kHz Fast Mode)
 *   I2C1_SDA -> PB7 (AF_OD 开漏 + 外部 4.7kΩ 上拉, 400 kHz Fast Mode)
 *
 * 工程防卡死设计：
 *   开机时用短超时 (10 ms) 探测 OLED (0x3C) 与 INA219 (0x40) 是否应答 ACK。
 *   未接模块（如尚未焊排针）时自动标记 offline，后续调用零开销直接返回，绝不拖慢 Monitor_Task。
 */

#ifndef __AURORA_I2C_DEV_H
#define __AURORA_I2C_DEV_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>
#include <stdint.h>
#include "aurora_control.h"

/* 7 位 I2C 从机地址（STM32 HAL 传参时需左移 1 位，最低位留给读/写方向位 R/W） */
#define AURORA_I2C_ADDR_OLED_7BIT     0x3CU
#define AURORA_I2C_ADDR_INA219_7BIT   0x40U

#define AURORA_I2C_TIMEOUT_MS         10U

/**
 * @brief I2C1 总线在线设备状态
 */
typedef struct
{
  bool oled_online;
  bool ina219_online;
} AuroraI2cStatus_t;

/**
 * @brief  探测 I2C1 总线上的 OLED (0x3C) 与 INA219 (0x40)，若在线则完成寄存器初始化
 * @param  status_out 可选输出当前在线状态（可传 NULL）
 */
void Aurora_I2C_Init(AuroraI2cStatus_t *status_out);

/**
 * @brief  读取 INA219 舵机轨总电流 (mA) 与功率 (mW)
 * @note   若 INA219 未连接，直接输出 0.0f 并返回 false，不触发总线等待
 */
bool Aurora_I2C_ReadPower(float *current_ma, float *power_mw);

/**
 * @brief  向 OLED 发送状态更新（未接 OLED 时直接返回，焊好排针接屏后即插即用）
 */
void Aurora_I2C_HeartbeatOled(AuroraFsmState_t state,
                              float yaw_deg,
                              float pitch_deg,
                              float current_ma);

/**
 * @brief 查询当前 I2C1 在线设备快照
 */
void Aurora_I2C_GetStatus(AuroraI2cStatus_t *status_out);

#ifdef __cplusplus
}
#endif

#endif /* __AURORA_I2C_DEV_H */
