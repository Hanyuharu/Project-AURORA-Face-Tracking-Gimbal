/**
 * Project AURORA v2.2 — 主控入口 (app.js)
 *
 * 将三个独立模块串联成一个闭环：
 *   vision.js (识别人脸) -> protocol.js (打包13字节+CRC8) -> ble.js (无线发包/模拟监控)
 */

import { packVisionFrame, parseVisionFrame, formatHex } from './protocol.js';
import { VisionEngine } from './vision.js';
import { BleClient } from './ble.js';

// 页面元素引用
const videoEl = document.getElementById('video');
const canvasEl = document.getElementById('overlay');
const stageHintEl = document.getElementById('stageHint');
const btnStart = document.getElementById('btnStart');
const btnSwitchCam = document.getElementById('btnSwitchCam');
const btnBle = document.getElementById('btnBle');
const chkMirror = document.getElementById('chkMirror');
const inputServiceUuid = document.getElementById('inputServiceUuid');
const inputCharUuid = document.getElementById('inputCharUuid');

const bleBadge = document.getElementById('bleBadge');
const valStatus = document.getElementById('valStatus');
const valPerf = document.getElementById('valPerf');
const valCoord = document.getElementById('valCoord');
const valErr = document.getElementById('valErr');
const valHex = document.getElementById('valHex');
const valTxInfo = document.getElementById('valTxInfo');
const valLog = document.getElementById('valLog');

// 实例化核心模块
const vision = new VisionEngine();
const ble = new BleClient({
  minIntervalMs: 33, // 30 Hz 节流发送
  onStatusChange: (text, connected) => {
    setLog(text);
    bleBadge.textContent = connected ? 'BLE 已连接' : '模拟模式';
    bleBadge.className = connected ? 'pill pill-ble' : 'pill pill-sim';
    btnBle.textContent = connected ? '断开 BLE' : '连接 BLE 蓝牙';
  },
});

let running = false;
let rafId = null;
let facingMode = 'user'; // 'user'=前置, 'environment'=后置
let fpsFrameCount = 0;
let fpsLastTs = performance.now();
let currentFps = 0;

function setLog(msg) {
  valLog.textContent = msg;
}

function syncMirrorUI() {
  videoEl.classList.toggle('mirrored', chkMirror.checked);
}

/**
 * 主循环：每一帧执行「检测 -> 画框 -> 打包 -> 发包/刷新仪表盘」
 */
function loop() {
  if (!running) return;

  const mirror = chkMirror.checked;
  const target = vision.detectFrame(videoEl, mirror);

  if (target) {
    // 1. 更新 FPS（每 500 ms 统计一次）
    fpsFrameCount += 1;
    const now = performance.now();
    if (now - fpsLastTs >= 500) {
      currentFps = Math.round((fpsFrameCount * 1000) / (now - fpsLastTs));
      fpsFrameCount = 0;
      fpsLastTs = now;
    }

    // 2. 在画布上画准星、人脸框与偏移线
    vision.drawOverlay(canvasEl, videoEl, target, mirror);

    // 3. 打包 13 字节二进制帧，并用接收端函数自检 CRC8
    const frame = packVisionFrame(target);
    const check = parseVisionFrame(frame);

    // 4. 发送给 BLE 模块（未连硬件时自动走模拟计数）
    ble.sendFrame(frame).catch((err) => setLog(`BLE 发送异常: ${err.message}`));

    // 5. 刷新界面仪表盘
    if (target.valid) {
      valStatus.textContent = `锁定人脸 (${(target.score * 100).toFixed(0)}%)`;
      valStatus.className = 'card-value ok';
    } else {
      valStatus.textContent = '未检测到人脸';
      valStatus.className = 'card-value warn';
    }
    valPerf.textContent = `${currentFps} fps / ${target.inferMs.toFixed(1)} ms (${vision.delegate})`;
    valCoord.textContent = `CX: ${target.cx}, CY: ${target.cy}`;
    valErr.textContent = `errX: ${target.errX >= 0 ? '+' : ''}${target.errX}, errY: ${target.errY >= 0 ? '+' : ''}${target.errY}`;
    valHex.textContent = formatHex(frame);
    valTxInfo.textContent = `已发 ${ble.txCount} 帧 · ${check.ok ? 'CRC8 OK' : 'CRC8 ERR'}`;
  }

  rafId = requestAnimationFrame(loop);
}

async function startTracking() {
  try {
    btnStart.disabled = true;
    setLog('正在加载本地离线 MediaPipe 引擎...');
    await vision.init();

    setLog(`正在打开${facingMode === 'user' ? '前置' : '后置'}摄像头...`);
    await vision.startCamera(videoEl, facingMode);

    running = true;
    stageHintEl.classList.add('hidden');
    btnStart.textContent = '停止摄像头';
    btnStart.classList.remove('btn-primary');
    btnStart.classList.add('btn-danger');
    btnSwitchCam.disabled = false;
    setLog(`运行中（后端: ${vision.delegate}，本地离线模式）`);

    fpsFrameCount = 0;
    fpsLastTs = performance.now();
    loop();
  } catch (err) {
    setLog(`启动失败: ${err.message}`);
  } finally {
    btnStart.disabled = false;
  }
}

function stopTracking() {
  running = false;
  if (rafId) cancelAnimationFrame(rafId);
  vision.stopCamera(videoEl);

  const ctx = canvasEl.getContext('2d');
  ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);

  stageHintEl.classList.remove('hidden');
  btnStart.textContent = '启动摄像头';
  btnStart.classList.remove('btn-danger');
  btnStart.classList.add('btn-primary');
  btnSwitchCam.disabled = true;
  valStatus.textContent = '待机';
  valStatus.className = 'card-value muted';
  setLog('已停止摄像头');
}

// 绑定按钮事件
btnStart.addEventListener('click', () => {
  if (running) stopTracking();
  else startTracking();
});

btnSwitchCam.addEventListener('click', async () => {
  if (!running) return;
  facingMode = facingMode === 'user' ? 'environment' : 'user';
  // 切到后置摄像头时默认关闭镜像，切回前置默认开启
  chkMirror.checked = facingMode === 'user';
  syncMirrorUI();
  try {
    setLog(`正在切换为${facingMode === 'user' ? '前置' : '后置'}摄像头...`);
    await vision.startCamera(videoEl, facingMode);
    setLog(`已切换为${facingMode === 'user' ? '前置' : '后置'}摄像头`);
  } catch (err) {
    setLog(`切换摄像头失败: ${err.message}`);
  }
});

chkMirror.addEventListener('change', syncMirrorUI);

btnBle.addEventListener('click', async () => {
  if (ble.isConnected()) {
    ble.disconnect();
    return;
  }
  try {
    await ble.connect(inputServiceUuid.value, inputCharUuid.value);
  } catch (err) {
    setLog(`BLE 连接取消或失败: ${err.message}`);
  }
});

// 页面加载时检测 Web Bluetooth 可用性
if (!ble.isSupported()) {
  setLog('提示：当前浏览器不支持 Web Bluetooth，视觉追踪与模拟报文仍可正常运行');
}

// 注册 PWA Service Worker，等待所有离线文件真正缓存完毕后再提示可拔线
if ('serviceWorker' in navigator) {
  window.addEventListener('load', async () => {
    try {
      await navigator.serviceWorker.register('./sw.js');
      await navigator.serviceWorker.ready;
      if (!running) {
        setLog('✅ 离线缓存已全部就绪！现在可「添加到主屏幕」并安全拔线独立使用');
      }
    } catch (err) {
      console.warn('ServiceWorker register failed:', err);
    }
  });
}
syncMirrorUI();
