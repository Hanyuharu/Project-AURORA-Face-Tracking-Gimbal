"""
Project AURORA v2.2 — 视觉通信协议模块 (protocol.py)

与 web_vision/js/protocol.js 100% 对齐的 13 字节定长二进制帧（小端字节序 Little-Endian）：
  [0]     HEAD_0  = 0xAA
  [1]     HEAD_1  = 0x55
  [2]     STATUS  = 0x00 (无人脸) | 0x01 (锁定人脸)
  [3..4]  CX      = uint16 (0 ~ 640, 中心 320)
  [5..6]  CY      = uint16 (0 ~ 480, 中心 240)
  [7..8]  BOX_W   = uint16 (0 ~ 640)
  [9..10] BOX_H   = uint16 (0 ~ 480)
  [11]    CRC8    = CRC-8/MAXIM(bytes[2..10])
  [12]    TAIL    = 0x0D
"""

from __future__ import annotations

from dataclasses import dataclass
import struct

VIRTUAL_WIDTH = 640
VIRTUAL_HEIGHT = 480
CENTER_X = VIRTUAL_WIDTH // 2   # 320
CENTER_Y = VIRTUAL_HEIGHT // 2  # 240

FRAME_LEN = 13
HEAD_0 = 0xAA
HEAD_1 = 0x55
TAIL = 0x0D

# 小端序打包格式：'<BHHHH' 表示
#   '<' = 小端序 (Little-Endian)
#   'B' = uint8  (STATUS)
#   'H' = uint16 (CX, CY, BOX_W, BOX_H 各占 2 字节)
_PAYLOAD_STRUCT = struct.Struct("<BHHHH")


@dataclass(frozen=True)
class VisionTarget:
    """解码后的人脸目标数据结构。"""
    valid: bool
    cx: int
    cy: int
    box_w: int
    box_h: int
    err_x: int
    err_y: int
    crc8: int


@dataclass(frozen=True)
class ParseResult:
    """帧解码结果（与 JS 版 { ok, data, error } 保持一致）。"""
    ok: bool
    data: VisionTarget | None = None
    error: str | None = None


def _clamp_uint(value: float, low: int, high: int) -> int:
    """四舍五入并限制在 [low, high] 整数范围内，防止 uint16 溢出。"""
    n = int(round(value))
    return max(low, min(high, n))


def crc8_maxim(data: bytes | bytearray, start: int = 0, end: int | None = None) -> int:
    """
    计算 CRC-8/MAXIM 校验值（Poly=0x31, 反射多项式 0x8C, Init=0x00）。
    标准测试向量：b"123456789" -> 0xA1。
    """
    if end is None:
        end = len(data)

    crc = 0x00
    for i in range(start, end):
        crc ^= data[i]
        for _ in range(8):
            if crc & 0x01:
                crc = (crc >> 1) ^ 0x8C
            else:
                crc >>= 1
    return crc & 0xFF


def pack_vision_frame(
    valid: bool,
    cx: float = CENTER_X,
    cy: float = CENTER_Y,
    box_w: float = 0,
    box_h: float = 0,
) -> bytes:
    """将人脸目标打包为定长 13 字节二进制帧。"""
    status = 0x01 if valid else 0x00

    # 未检测到人脸时强制归中并清零宽高，避免残留旧坐标
    safe_cx = _clamp_uint(cx, 0, VIRTUAL_WIDTH) if valid else CENTER_X
    safe_cy = _clamp_uint(cy, 0, VIRTUAL_HEIGHT) if valid else CENTER_Y
    safe_w = _clamp_uint(box_w, 0, VIRTUAL_WIDTH) if valid else 0
    safe_h = _clamp_uint(box_h, 0, VIRTUAL_HEIGHT) if valid else 0

    payload = _PAYLOAD_STRUCT.pack(status, safe_cx, safe_cy, safe_w, safe_h)
    crc = crc8_maxim(payload)

    return bytes([HEAD_0, HEAD_1]) + payload + bytes([crc, TAIL])


def parse_vision_frame(buf: bytes | bytearray) -> ParseResult:
    """解码并校验 13 字节二进制帧（四关校验：长度 -> 帧头 -> 帧尾 -> CRC8）。"""
    if not isinstance(buf, (bytes, bytearray)) or len(buf) != FRAME_LEN:
        return ParseResult(ok=False, error=f"Invalid length: expected {FRAME_LEN}")

    if buf[0] != HEAD_0 or buf[1] != HEAD_1:
        return ParseResult(ok=False, error="Invalid header (expected AA 55)")

    if buf[12] != TAIL:
        return ParseResult(ok=False, error="Invalid tail (expected 0D)")

    expected_crc = crc8_maxim(buf, 2, 11)
    if buf[11] != expected_crc:
        return ParseResult(
            ok=False,
            error=f"CRC mismatch: got 0x{buf[11]:02X}, expected 0x{expected_crc:02X}",
        )

    status, cx, cy, box_w, box_h = _PAYLOAD_STRUCT.unpack_from(buf, 2)
    return ParseResult(
        ok=True,
        data=VisionTarget(
            valid=(status == 0x01),
            cx=cx,
            cy=cy,
            box_w=box_w,
            box_h=box_h,
            err_x=cx - CENTER_X,
            err_y=cy - CENTER_Y,
            crc8=buf[11],
        ),
    )


def format_hex(data: bytes | bytearray) -> str:
    """将字节序列格式化为大写十六进制字符串，例如 'AA 55 01 40 01 ...'。"""
    return " ".join(f"{b:02X}" for b in data)
