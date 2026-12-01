/**
 * Project AURORA v2.2 — 视觉通信协议模块 (protocol.js)
 *
 * 13 字节定长二进制帧（小端字节序 Little-Endian）：
 *   [0]     HEAD_0  = 0xAA
 *   [1]     HEAD_1  = 0x55
 *   [2]     STATUS  = 0x00 (无人脸) | 0x01 (锁定人脸)
 *   [3..4]  CX      = uint16 (0 ~ 640, 中心 320)
 *   [5..6]  CY      = uint16 (0 ~ 480, 中心 240)
 *   [7..8]  BOX_W   = uint16 (0 ~ 640)
 *   [9..10] BOX_H   = uint16 (0 ~ 480)
 *   [11]    CRC8    = CRC-8/MAXIM(bytes[2..10])
 *   [12]    TAIL    = 0x0D
 */

export const VIRTUAL_WIDTH = 640;
export const VIRTUAL_HEIGHT = 480;
export const CENTER_X = VIRTUAL_WIDTH / 2;   // 320
export const CENTER_Y = VIRTUAL_HEIGHT / 2;  // 240

export const FRAME_LEN = 13;
export const HEAD_0 = 0xAA;
export const HEAD_1 = 0x55;
export const TAIL = 0x0D;

/**
 * 将数值限制在 [min, max] 整数范围内，防止越界溢出 uint16。
 */
function clampUint(value, min, max) {
  const n = Math.round(Number(value) || 0);
  return Math.max(min, Math.min(max, n));
}

/**
 * 计算 CRC-8/MAXIM 校验值（Poly=0x31, 反射多项式 0x8C, Init=0x00）
 * 与 Python / STM32 C 端实现完全一致。
 *
 * @param {Uint8Array} bytes - 需要校验的字节序列
 * @param {number} start - 起始索引（含）
 * @param {number} end - 结束索引（不含）
 * @returns {number} 0x00 ~ 0xFF
 */
export function crc8Maxim(bytes, start = 0, end = bytes.length) {
  let crc = 0x00;
  for (let i = start; i < end; i++) {
    crc ^= bytes[i];
    for (let bit = 0; bit < 8; bit++) {
      // 低位优先（LSB-first）：若最低位为 1，右移后异或反射多项式 0x8C
      if (crc & 0x01) {
        crc = (crc >>> 1) ^ 0x8C;
      } else {
        crc = crc >>> 1;
      }
    }
  }
  return crc & 0xFF;
}

/**
 * 将人脸目标信息打包为 13 字节二进制帧。
 *
 * @param {object} target
 * @param {boolean} target.valid - 是否检测到有效人脸
 * @param {number} [target.cx=320] - 中心 X（虚拟坐标系 0~640）
 * @param {number} [target.cy=240] - 中心 Y（虚拟坐标系 0~480）
 * @param {number} [target.boxW=0] - 人脸框宽（0~640）
 * @param {number} [target.boxH=0] - 人脸框高（0~480）
 * @returns {Uint8Array} 长度恒为 13 的字节数组
 */
export function packVisionFrame({ valid, cx = CENTER_X, cy = CENTER_Y, boxW = 0, boxH = 0 }) {
  const buf = new Uint8Array(FRAME_LEN);
  const view = new DataView(buf.buffer);

  buf[0] = HEAD_0;
  buf[1] = HEAD_1;
  buf[2] = valid ? 0x01 : 0x00;

  // 若未检测到人脸，坐标归零/回中，避免残留旧坐标
  const safeCx = valid ? clampUint(cx, 0, VIRTUAL_WIDTH) : CENTER_X;
  const safeCy = valid ? clampUint(cy, 0, VIRTUAL_HEIGHT) : CENTER_Y;
  const safeW  = valid ? clampUint(boxW, 0, VIRTUAL_WIDTH) : 0;
  const safeH  = valid ? clampUint(boxH, 0, VIRTUAL_HEIGHT) : 0;

  // 第三个参数 true 表示小端字节序（Little-Endian），与 STM32 ARM Cortex-M4 一致
  view.setUint16(3, safeCx, true);
  view.setUint16(5, safeCy, true);
  view.setUint16(7, safeW, true);
  view.setUint16(9, safeH, true);

  // 对载荷字节 [2..10] 共 9 字节计算 CRC8
  buf[11] = crc8Maxim(buf, 2, 11);
  buf[12] = TAIL;

  return buf;
}

/**
 * 解码并校验 13 字节二进制帧（模拟 STM32 接收端逻辑）。
 *
 * @param {Uint8Array} buf
 * @returns {{ ok: boolean, error?: string, data?: object }}
 */
export function parseVisionFrame(buf) {
  if (!(buf instanceof Uint8Array) || buf.length !== FRAME_LEN) {
    return { ok: false, error: `Invalid length: expected ${FRAME_LEN}` };
  }
  if (buf[0] !== HEAD_0 || buf[1] !== HEAD_1) {
    return { ok: false, error: 'Invalid header (expected AA 55)' };
  }
  if (buf[12] !== TAIL) {
    return { ok: false, error: 'Invalid tail (expected 0D)' };
  }

  const expectedCrc = crc8Maxim(buf, 2, 11);
  if (buf[11] !== expectedCrc) {
    return {
      ok: false,
      error: `CRC mismatch: got 0x${buf[11].toString(16).toUpperCase()}, expected 0x${expectedCrc.toString(16).toUpperCase()}`
    };
  }

  const view = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  const valid = buf[2] === 0x01;
  const cx = view.getUint16(3, true);
  const cy = view.getUint16(5, true);
  const boxW = view.getUint16(7, true);
  const boxH = view.getUint16(9, true);

  return {
    ok: true,
    data: {
      valid,
      cx,
      cy,
      boxW,
      boxH,
      errX: cx - CENTER_X,
      errY: cy - CENTER_Y,
      crc8: buf[11],
    },
  };
}

/**
 * 将 Uint8Array 格式化为大写十六进制字符串，方便在界面上观察报文。
 * 例如: "AA 55 01 40 01 F0 00 78 00 78 00 XX 0D"
 */
export function formatHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).toUpperCase().padStart(2, '0')).join(' ');
}
