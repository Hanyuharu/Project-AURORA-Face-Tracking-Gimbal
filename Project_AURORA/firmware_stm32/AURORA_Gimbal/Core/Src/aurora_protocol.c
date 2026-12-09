/**
 * @file    aurora_protocol.c
 * @brief   Project AURORA v2.2 — 13 字节视觉帧协议与 CRC-8/MAXIM 实现
 */

#include "aurora_protocol.h"

uint8_t Aurora_CRC8_Maxim(const uint8_t *data, size_t len)
{
  uint8_t crc = 0x00U;
  if (data == NULL)
  {
    return 0x00U;
  }

  for (size_t i = 0; i < len; i++)
  {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8U; bit++)
    {
      if ((crc & 0x01U) != 0U)
      {
        crc = (uint8_t)((crc >> 1U) ^ AURORA_CRC8_POLY_REF);
      }
      else
      {
        crc >>= 1U;
      }
    }
  }
  return crc;
}

AuroraParseStatus_t Aurora_ParseVisionFrame(const uint8_t *buf, size_t len, AuroraVisionTarget_t *out)
{
  if (buf == NULL || out == NULL || len != AURORA_FRAME_LEN)
  {
    return AURORA_PARSE_ERR_LEN;
  }

  /* 第 1 关：校验帧头 0xAA 0x55 */
  if (buf[0] != AURORA_FRAME_HEAD_0 || buf[1] != AURORA_FRAME_HEAD_1)
  {
    return AURORA_PARSE_ERR_HEADER;
  }

  /* 第 2 关：校验帧尾 0x0D */
  if (buf[12] != AURORA_FRAME_TAIL)
  {
    return AURORA_PARSE_ERR_TAIL;
  }

  /* 第 3 关：校验载荷 [2..10] 共 9 字节的 CRC-8/MAXIM */
  uint8_t expected_crc = Aurora_CRC8_Maxim(&buf[2], 9U);
  if (buf[11] != expected_crc)
  {
    return AURORA_PARSE_ERR_CRC;
  }

  /* 全部通过：按小端序 (Little-Endian) 解包 uint16 字段 */
  uint8_t  status = buf[2];
  uint16_t cx     = (uint16_t)((uint16_t)buf[3] | ((uint16_t)buf[4] << 8U));
  uint16_t cy     = (uint16_t)((uint16_t)buf[5] | ((uint16_t)buf[6] << 8U));
  uint16_t box_w  = (uint16_t)((uint16_t)buf[7] | ((uint16_t)buf[8] << 8U));
  uint16_t box_h  = (uint16_t)((uint16_t)buf[9] | ((uint16_t)buf[10] << 8U));

  out->valid = (status == 0x01U);
  out->cx    = cx;
  out->cy    = cy;
  out->box_w = box_w;
  out->box_h = box_h;
  out->err_x = (int16_t)((int32_t)cx - AURORA_CENTER_X);
  out->err_y = (int16_t)((int32_t)cy - AURORA_CENTER_Y);
  out->crc8  = buf[11];

  return AURORA_PARSE_OK;
}

bool Aurora_Protocol_SelfTest(void)
{
  /* 测试 1：标准向量 "123456789" 的 CRC-8/MAXIM 必须为 0xA1 */
  static const uint8_t std_vec[9] = {
    '1', '2', '3', '4', '5', '6', '7', '8', '9'
  };
  if (Aurora_CRC8_Maxim(std_vec, sizeof(std_vec)) != 0xA1U)
  {
    return false;
  }

  /* 测试 2：中心帧 (320, 240, 120, 120) 必须与 JS/Python 逐字节一致 (CRC=0xD6) */
  static const uint8_t center_frame[AURORA_FRAME_LEN] = {
    0xAAU, 0x55U, 0x01U,
    0x40U, 0x01U,  /* CX = 320 (0x0140 小端) */
    0xF0U, 0x00U,  /* CY = 240 (0x00F0 小端) */
    0x78U, 0x00U,  /* BOX_W = 120 */
    0x78U, 0x00U,  /* BOX_H = 120 */
    0xD6U,         /* CRC8 */
    0x0DU          /* TAIL */
  };
  AuroraVisionTarget_t parsed;
  if (Aurora_ParseVisionFrame(center_frame, sizeof(center_frame), &parsed) != AURORA_PARSE_OK)
  {
    return false;
  }
  if (!parsed.valid || parsed.cx != 320U || parsed.cy != 240U || parsed.err_x != 0 || parsed.err_y != 0)
  {
    return false;
  }

  /* 测试 3：单比特篡改必须被 CRC 拦截 */
  uint8_t tampered[AURORA_FRAME_LEN];
  for (size_t i = 0; i < AURORA_FRAME_LEN; i++)
  {
    tampered[i] = center_frame[i];
  }
  tampered[3] ^= 0x01U; /* 翻转 CX 最低位 */
  if (Aurora_ParseVisionFrame(tampered, sizeof(tampered), &parsed) != AURORA_PARSE_ERR_CRC)
  {
    return false;
  }

  return true;
}
