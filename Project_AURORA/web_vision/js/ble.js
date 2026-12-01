/**
 * Project AURORA v2.2 — Web Bluetooth 透传模块 (ble.js)
 *
 * 职责：
 *   1. 连接 DX-BT24 / JDY-23 / HM-10 等 BLE 串口透传模块（默认 0xFFE0 / 0xFFE1）
 *   2. 以最高 ~30 Hz 节流发送 13 字节二进制帧，自动丢弃来不及发出的旧帧防止延迟堆积
 *   3. 硬件未到货时无缝运行在“本地模拟模式”，不影响视觉与协议报文监控
 */

/**
 * 将用户输入的 UUID 字符串解析为 Web Bluetooth 可接受的格式
 * 支持 "0xFFE0"、"FFE0"（16-bit 短 UUID）或完整 128-bit UUID
 */
function parseUuid(input) {
  const s = String(input).trim().toLowerCase();
  if (/^(0x)?[0-9a-f]{4}$/.test(s)) {
    return parseInt(s.replace(/^0x/, ''), 16);
  }
  return s;
}

export class BleClient {
  constructor({ minIntervalMs = 33, onStatusChange = null } = {}) {
    this.device = null;
    this.characteristic = null;
    this.minIntervalMs = minIntervalMs; // 33ms ≈ 30 Hz
    this.lastSendMs = 0;
    this.isWriting = false;
    this.txCount = 0;
    this.onStatusChange = onStatusChange;
  }

  /**
   * 检查当前浏览器是否支持 Web Bluetooth API
   */
  isSupported() {
    return typeof navigator !== 'undefined' && 'bluetooth' in navigator;
  }

  /**
   * 当前是否已连接 BLE 设备
   */
  isConnected() {
    return Boolean(this.device?.gatt?.connected && this.characteristic);
  }

  /**
   * 弹出浏览器蓝牙选择框并连接透传特征
   */
  async connect(serviceUuid = '0xFFE0', charUuid = '0xFFE1') {
    if (!this.isSupported()) {
      throw new Error('当前浏览器不支持 Web Bluetooth（请使用 Android Chrome 或桌面 Chrome）');
    }

    const svc = parseUuid(serviceUuid);
    const chr = parseUuid(charUuid);

    this._emitStatus('正在搜索 BLE 设备...');
    this.device = await navigator.bluetooth.requestDevice({
      acceptAllDevices: true,
      optionalServices: [svc],
    });

    this.device.addEventListener('gattserverdisconnected', () => {
      this.characteristic = null;
      this._emitStatus('蓝牙已断开（已切回模拟模式）');
    });

    this._emitStatus(`正在连接 ${this.device.name || 'BLE 设备'}...`);
    const server = await this.device.gatt.connect();
    const service = await server.getPrimaryService(svc);
    this.characteristic = await service.getCharacteristic(chr);

    this._emitStatus(`已连接: ${this.device.name || 'BLE 模块'}`);
  }

  /**
   * 主动断开蓝牙连接
   */
  disconnect() {
    if (this.device?.gatt?.connected) {
      this.device.gatt.disconnect();
    }
    this.characteristic = null;
    this._emitStatus('未连接（模拟模式）');
  }

  /**
   * 发送一帧 13 字节数据（带 30 Hz 节流与防拥塞保护）
   * @param {Uint8Array} frame
   * @returns {Promise<{ sent: boolean, mode: 'ble' | 'sim' }>}
   */
  async sendFrame(frame) {
    const now = performance.now();
    if (now - this.lastSendMs < this.minIntervalMs) {
      return { sent: false, mode: this.isConnected() ? 'ble' : 'sim' };
    }
    this.lastSendMs = now;

    // 未连硬件：直接走模拟模式，照常计数以便界面展示实时报文
    if (!this.isConnected()) {
      this.txCount += 1;
      return { sent: true, mode: 'sim' };
    }

    // 上一帧蓝牙写入尚未结束，直接跳过本帧，宁丢旧帧不积压延迟
    if (this.isWriting) {
      return { sent: false, mode: 'ble' };
    }

    this.isWriting = true;
    try {
      if (this.characteristic.properties.writeWithoutResponse) {
        await this.characteristic.writeValueWithoutResponse(frame);
      } else {
        await this.characteristic.writeValue(frame);
      }
      this.txCount += 1;
      return { sent: true, mode: 'ble' };
    } finally {
      this.isWriting = false;
    }
  }

  _emitStatus(text) {
    if (typeof this.onStatusChange === 'function') {
      this.onStatusChange(text, this.isConnected());
    }
  }
}
