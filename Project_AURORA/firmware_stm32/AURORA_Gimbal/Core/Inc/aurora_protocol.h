/**
 * @file    aurora_protocol.h
 * @brief   Project AURORA v2.2 — 13 字节视觉帧协议与 CRC-8/MAXIM 校验模块
 *
 * 与 web_vision/js/protocol.js 及 analytics/protocol.py 100% 逐字节对齐：
 *   [0]     HEAD_0  = 0xAA
 *   [1]     HEAD_1  = 0x55
 *   [2]     STATUS  = 0x00 (无人脸) | 0x01 (锁定人脸)
 *   [3..4]  CX      = uint16_t 小端 (0 ~ 640, 中心 320)
 *   [5..6]  CY      = uint16_t 小端 (0 ~ 480, 中心 240)
 *   [7..8]  BOX_W   = uint16_t 小端 (0 ~ 640)
 *   [9..10] BOX_H   = uint16_t 小端 (0 ~ 480)
 *   [11]    CRC8    = CRC-8/MAXIM(buf[2..10], 共 9 字节)
 *   [12]    TAIL    = 0x0D
 */

#ifndef __AURORA_PROTOCOL_H
#define __AURORA_PROTOCOL_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* 虚拟坐标系常量（统一 640x480，中心恒为 320, 240） */
#define AURORA_VIRTUAL_WIDTH    640U
#define AURORA_VIRTUAL_HEIGHT   480U
#define AURORA_CENTER_X         320
#define AURORA_CENTER_Y         240

/* 13 字节二进制视觉帧常量 */
#define AURORA_FRAME_LEN        13U
#define AURORA_FRAME_HEAD_0     0xAAU
#define AURORA_FRAME_HEAD_1     0x55U
#define AURORA_FRAME_TAIL       0x0DU
#define AURORA_CRC8_POLY_REF    0x8CU  /* CRC-8/MAXIM 反射多项式 (0x31 反转) */

/**
 * @brief 解码后的人脸视觉目标结构体
 */
typedef struct
{
  bool     valid;   /*!< true = 锁定人脸 (STATUS==0x01); false = 无人脸 */
  uint16_t cx;      /*!< 人脸中心 X 坐标 (0 ~ 640) */
  uint16_t cy;      /*!< 人脸中心 Y 坐标 (0 ~ 480) */
  uint16_t box_w;   /*!< 人脸框宽度 */
  uint16_t box_h;   /*!< 人脸框高度 */
  int16_t  err_x;   /*!< 偏航像素误差: cx - 320 */
  int16_t  err_y;   /*!< 俯仰像素误差: cy - 240 */
  uint8_t  crc8;    /*!< 该帧携带的 CRC8 校验字节 */
} AuroraVisionTarget_t;

/**
 * @brief 帧解析错误码
 */
typedef enum
{
  AURORA_PARSE_OK = 0,
  AURORA_PARSE_ERR_LEN,
  AURORA_PARSE_ERR_HEADER,
  AURORA_PARSE_ERR_TAIL,
  AURORA_PARSE_ERR_CRC
} AuroraParseStatus_t;

/**
 * @brief  计算 CRC-8/MAXIM 校验值（Poly=0x31, 反射 0x8C, Init=0x00）
 * @param  data 指向输入字节数组
 * @param  len  字节长度
 * @retval 8 位 CRC 校验值（"123456789" -> 0xA1）
 */
uint8_t Aurora_CRC8_Maxim(const uint8_t *data, size_t len);

/**
 * @brief  解析并四关校验 13 字节视觉二进制帧（长度 -> 帧头 -> 帧尾 -> CRC8）
 * @param  buf      接收缓冲区指针
 * @param  len      接收到的字节数
 * @param  out      解析成功时写入目标结构体（失败时不修改 out）
 * @retval AURORA_PARSE_OK 或对应错误码
 */
AuroraParseStatus_t Aurora_ParseVisionFrame(const uint8_t *buf, size_t len, AuroraVisionTarget_t *out);

/**
 * @brief  开机协议自检：验证标准测试向量 "123456789"->0xA1 及中心帧解析/篡改检测
 * @retval true = 全部通过; false = 自检失败
 */
bool Aurora_Protocol_SelfTest(void);

#ifdef __cplusplus
}
#endif

#endif /* __AURORA_PROTOCOL_H */
