/**
 * @file    aurora_i2c_dev.c
 * @brief   Project AURORA v2.2 — I2C1 (OLED 0x3C + INA219 0x40) 非阻塞探测与驱动实现
 */

#include "aurora_i2c_dev.h"
#include "i2c.h"
#include <stddef.h>

/* STM32 HAL 要求 8 位地址格式 = (7 位地址 << 1) */
#define OLED_ADDR_8BIT     ((uint16_t)(AURORA_I2C_ADDR_OLED_7BIT << 1U))
#define INA219_ADDR_8BIT   ((uint16_t)(AURORA_I2C_ADDR_INA219_7BIT << 1U))

/* INA219 常用寄存器地址 */
#define INA219_REG_CONFIG       0x00U
#define INA219_REG_BUS_VOLT     0x02U
#define INA219_REG_POWER        0x03U
#define INA219_REG_CURRENT      0x04U
#define INA219_REG_CALIBRATION  0x05U

/* 默认标定参数（适配常见 0.1 Ω 采样电阻，Current_LSB = 0.1 mA/bit，Power_LSB = 2 mW/bit） */
#define INA219_CALIB_VALUE      4096U
#define INA219_CONFIG_32V_2A    0x399FU

static AuroraI2cStatus_t s_i2c_status = { false, false };

static bool ina219_write_reg16(uint8_t reg, uint16_t val)
{
  uint8_t buf[2];
  /* INA219 内部寄存器为大端序 (Big-Endian: 高字节在前) */
  buf[0] = (uint8_t)((val >> 8U) & 0xFFU);
  buf[1] = (uint8_t)(val & 0xFFU);
  return (HAL_I2C_Mem_Write(&hi2c1,
                            INA219_ADDR_8BIT,
                            reg,
                            I2C_MEMADD_SIZE_8BIT,
                            buf,
                            2U,
                            AURORA_I2C_TIMEOUT_MS) == HAL_OK);
}

static bool ina219_read_reg16(uint8_t reg, uint16_t *val_out)
{
  uint8_t buf[2] = {0};
  if (HAL_I2C_Mem_Read(&hi2c1,
                       INA219_ADDR_8BIT,
                       reg,
                       I2C_MEMADD_SIZE_8BIT,
                       buf,
                       2U,
                       AURORA_I2C_TIMEOUT_MS) != HAL_OK)
  {
    return false;
  }
  *val_out = (uint16_t)(((uint16_t)buf[0] << 8U) | buf[1]);
  return true;
}

static bool oled_send_cmd(uint8_t cmd)
{
  /* SSD1306 I2C 协议：控制字节 0x00 表示后续为命令，0x40 表示显存数据 */
  uint8_t pkt[2] = { 0x00U, cmd };
  return (HAL_I2C_Master_Transmit(&hi2c1,
                                  OLED_ADDR_8BIT,
                                  pkt,
                                  2U,
                                  AURORA_I2C_TIMEOUT_MS) == HAL_OK);
}

void Aurora_I2C_Init(AuroraI2cStatus_t *status_out)
{
  /* 1. 探测 INA219 (0x40) 是否回 ACK */
  if (HAL_I2C_IsDeviceReady(&hi2c1, INA219_ADDR_8BIT, 2U, AURORA_I2C_TIMEOUT_MS) == HAL_OK)
  {
    bool ok_cal = ina219_write_reg16(INA219_REG_CALIBRATION, INA219_CALIB_VALUE);
    bool ok_cfg = ina219_write_reg16(INA219_REG_CONFIG, INA219_CONFIG_32V_2A);
    s_i2c_status.ina219_online = (ok_cal && ok_cfg);
  }
  else
  {
    s_i2c_status.ina219_online = false;
  }

  /* 2. 探测 SSD1306 OLED (0x3C) 是否回 ACK */
  if (HAL_I2C_IsDeviceReady(&hi2c1, OLED_ADDR_8BIT, 2U, AURORA_I2C_TIMEOUT_MS) == HAL_OK)
  {
    /* 基础点亮序列（待接屏后可扩展字库页面渲染） */
    bool ok = oled_send_cmd(0xAEU); /* Display OFF */
    ok = ok && oled_send_cmd(0x8DU); /* Charge Pump */
    ok = ok && oled_send_cmd(0x14U); /* Enable Charge Pump */
    ok = ok && oled_send_cmd(0xAFU); /* Display ON */
    s_i2c_status.oled_online = ok;
  }
  else
  {
    s_i2c_status.oled_online = false;
  }

  if (status_out != NULL)
  {
    *status_out = s_i2c_status;
  }
}

bool Aurora_I2C_ReadPower(float *current_ma, float *power_mw)
{
  if (current_ma != NULL) *current_ma = 0.0f;
  if (power_mw != NULL)   *power_mw   = 0.0f;

  if (!s_i2c_status.ina219_online)
  {
    return false;
  }

  uint16_t raw_cur = 0U;
  uint16_t raw_pwr = 0U;
  if (!ina219_read_reg16(INA219_REG_CURRENT, &raw_cur) ||
      !ina219_read_reg16(INA219_REG_POWER, &raw_pwr))
  {
    return false;
  }

  /* Current 寄存器为有符号 16 位补码 (0.1 mA/LSB)，Power 为无符号 (2.0 mW/LSB) */
  int16_t signed_cur = (int16_t)raw_cur;
  if (current_ma != NULL) *current_ma = (float)signed_cur * 0.1f;
  if (power_mw != NULL)   *power_mw   = (float)raw_pwr * 2.0f;
  return true;
}

void Aurora_I2C_HeartbeatOled(AuroraFsmState_t state,
                              float yaw_deg,
                              float pitch_deg,
                              float current_ma)
{
  (void)state;
  (void)yaw_deg;
  (void)pitch_deg;
  (void)current_ma;

  if (!s_i2c_status.oled_online)
  {
    return;
  }
  /* 焊好排针接入 0.96 寸 SSD1306 后，在此填入 128x64 显存帧缓冲刷新逻辑 */
}

void Aurora_I2C_GetStatus(AuroraI2cStatus_t *status_out)
{
  if (status_out != NULL)
  {
    *status_out = s_i2c_status;
  }
}
