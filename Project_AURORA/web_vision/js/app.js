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
const videoStageEl = document.getElementById('videoStage');
const videoEl = document.getElementById('video');
const canvasEl = document.getElementById('overlay');
const stageHintEl = document.getElementById('stageHint');
const btnStart = document.getElementById('btnStart');
const btnSwitchCam = document.getElementById('btnSwitchCam');
const btnBle = document.getElementById('btnBle');
const chkMirror = document.getElementById('chkMirror');
const selectRes = document.getElementById('selectRes');
const selectDelegate = document.getElementById('selectDelegate');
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

// Python 50Hz 虚拟云台联调面板元素（仅在使用 live_sim_bridge.py 时自动激活）
const simPanel = document.getElementById('simPanel');
const simRxInfo = document.getElementById('simRxInfo');
const simFsm = document.getElementById('simFsm');
const simCurrent = document.getElementById('simCurrent');
const simYawText = document.getElementById('simYawText');
const simYawFill = document.getElementById('simYawFill');
const simPitchText = document.getElementById('simPitchText');
const simPitchFill = document.getElementById('simPitchFill');
const btnSimStall = document.getElementById('btnSimStall');
const btnSimReset = document.getElementById('btnSimReset');

// 实例化核心模块
const vision = new VisionEngine();
const ble = new BleClient({
  minIntervalMs: 22, // 最高 ~45 Hz 节流发送（匹配 100 Hz STM32，且有防拥塞保护绝不堆积延迟）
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

// 跨标签页摄像头互斥通道：新标签页启动摄像头时，自动通知旧标签页立即释放硬件前摄
const TAB_ID = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const camLockChannel =
  typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('aurora-camera-lock') : null;
if (camLockChannel) {
  camLockChannel.onmessage = (ev) => {
    if (ev.data?.type === 'acquire-camera' && ev.data.tabId !== TAB_ID && running) {
      stopTracking();
      setLog('摄像头已被新打开的 AURORA 标签页接管，当前页已自动释放');
    }
  };
}

// 本地 Python 虚拟云台桥接状态（离线 PWA 时自动静默关闭，零报错）
let simBridgeEnabled = true;
let simBridgeSending = false;
let simBridgeLastTs = 0;
let simStallActive = false;

function updateSimUI(snap) {
  simPanel.classList.remove('hidden');
  simRxInfo.textContent = `CRC8 接收: ${snap.rx_ok_cnt} OK / ${snap.rx_err_cnt} ERR`;
  simFsm.textContent = snap.fsm_name;
  simFsm.className =
    snap.fsm_state === 4
      ? 'card-value danger'
      : snap.fsm_state === 2
        ? 'card-value ok'
        : 'card-value warn';

  simCurrent.textContent = `${snap.current_ma} mA`;
  simCurrent.className = snap.current_ma >= 3500 ? 'card-value danger' : 'card-value';

  simYawText.textContent = `${snap.yaw_deg.toFixed(1)}°`;
  simPitchText.textContent = `${snap.pitch_deg.toFixed(1)}°`;

  // Yaw 范围 15~165°，Pitch 范围 45~135° 映射为进度条百分比
  const yawPct = Math.max(0, Math.min(100, ((snap.yaw_deg - 15) / 150) * 100));
  const pitchPct = Math.max(0, Math.min(100, ((snap.pitch_deg - 45) / 90) * 100));
  simYawFill.style.width = `${yawPct.toFixed(1)}%`;
  simPitchFill.style.width = `${pitchPct.toFixed(1)}%`;

  simStallActive = Boolean(snap.stall_fault);
  btnSimStall.textContent = simStallActive ? '解除模拟堵转' : '模拟堵转过流 (>3.5A)';
}

async function sendToSimBridge(frame) {
  if (!simBridgeEnabled || simBridgeSending || ble.isConnected()) return;
  const now = performance.now();
  if (now - simBridgeLastTs < 40) return; // 25 Hz 节流发给本地 Python 桥
  simBridgeLastTs = now;
  simBridgeSending = true;
  try {
    const res = await fetch('/api/frame', {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: frame,
    });
    if (!res.ok) {
      simBridgeEnabled = false;
      return;
    }
    const snap = await res.json();
    updateSimUI(snap);
  } catch {
    simBridgeEnabled = false;
  } finally {
    simBridgeSending = false;
  }
}

function setLog(msg) {
  valLog.textContent = msg;
}

function syncMirrorUI() {
  videoEl.classList.toggle('mirrored', chkMirror.checked);
}

function syncStageAspect(vw, vh) {
  if (videoStageEl && vw > 0 && vh > 0) {
    videoStageEl.style.aspectRatio = `${vw} / ${vh}`;
  }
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

    // 4. 发送给 BLE 模块（未连硬件时自动走模拟计数，并顺手推给本地 Python 虚拟云台桥）
    ble.sendFrame(frame).catch((err) => setLog(`BLE 发送异常: ${err.message}`));
    sendToSimBridge(frame);

    // 5. 刷新界面仪表盘（含实际相机像素与关键点锚定状态）
    if (target.videoWidth && target.videoHeight) {
      syncStageAspect(target.videoWidth, target.videoHeight);
    }
    if (target.valid) {
      const modeTag = `6点验真${target.usedRoiZoom ? '·远距ROI' : ''}`;
      valStatus.textContent = `${modeTag} (${(target.score * 100).toFixed(0)}%)`;
      valStatus.className = 'card-value ok';
    } else {
      valStatus.textContent = '未检测到人脸';
      valStatus.className = 'card-value warn';
    }
    const resStr = target.videoWidth ? `${target.videoWidth}×${target.videoHeight}` : '--';
    valPerf.textContent = `${resStr} · ${currentFps}fps / ${target.inferMs.toFixed(1)}ms (${vision.delegate})`;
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
    const wantDelegate = selectDelegate?.value || 'CPU';
    setLog(`正在加载离线 AI 引擎 (${wantDelegate})...`);
    const actualDelegate = await vision.init(wantDelegate);
    if (selectDelegate && actualDelegate !== wantDelegate) {
      selectDelegate.value = actualDelegate;
      setLog(`${wantDelegate} 不兼容/超时，已自动回退 ${actualDelegate} 极速模式，正在打开摄像头...`);
    } else {
      setLog(`正在打开${facingMode === 'user' ? '前置' : '后置'}摄像头...`);
    }
    if (camLockChannel) {
      camLockChannel.postMessage({ type: 'acquire-camera', tabId: TAB_ID });
      await new Promise((r) => setTimeout(r, 120));
    }
    const camInfo = await vision.startCamera(videoEl, facingMode, selectRes?.value || 'max');
    syncStageAspect(camInfo.width, camInfo.height);

    running = true;
    stageHintEl.classList.add('hidden');
    btnStart.textContent = '停止摄像头';
    btnStart.classList.remove('btn-primary');
    btnStart.classList.add('btn-danger');
    btnSwitchCam.disabled = false;
    setLog(
      `运行中（${camInfo.width}×${camInfo.height}@${camInfo.fps}fps · ${vision.delegate} · 本地离线）`
    );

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
  window.addEventListener('pagehide', () => {
  if (running) stopTracking();
});

syncMirrorUI();
  try {
    setLog(`正在切换为${facingMode === 'user' ? '前置' : '后置'}摄像头...`);
    if (camLockChannel) {
      camLockChannel.postMessage({ type: 'acquire-camera', tabId: TAB_ID });
      await new Promise((r) => setTimeout(r, 120));
    }
    const camInfo = await vision.startCamera(videoEl, facingMode, selectRes?.value || 'max');
    syncStageAspect(camInfo.width, camInfo.height);
    setLog(`已切换${facingMode === 'user' ? '前置' : '后置'}（${camInfo.width}×${camInfo.height}）`);
  } catch (err) {
    setLog(`切换摄像头失败: ${err.message}`);
  }
});

if (selectRes) {
  selectRes.addEventListener('change', async () => {
    if (!running) return;
    try {
      setLog(`正在切换分辨率至 ${selectRes.value}...`);
      const camInfo = await vision.startCamera(videoEl, facingMode, selectRes.value);
      syncStageAspect(camInfo.width, camInfo.height);
      setLog(`分辨率已切换：${camInfo.width}×${camInfo.height}@${camInfo.fps}fps`);
    } catch (err) {
      setLog(`分辨率切换失败: ${err.message}`);
    }
  });
}

if (selectDelegate) {
  selectDelegate.addEventListener('change', async () => {
    const want = selectDelegate.value;
    // 未启动摄像头时仅记录选择，避免提前并发初始化与点击「启动摄像头」撞车卡死
    if (!running) {
      setLog(`已选择 ${want} 后端，点击「启动摄像头」后生效`);
      return;
    }
    const wasRunning = running;
    running = false;
    if (rafId) cancelAnimationFrame(rafId);
    selectDelegate.disabled = true;
    try {
      setLog(`正在切换 AI 后端至 ${want}...`);
      const actual = await vision.init(want);
      selectDelegate.value = actual;
      setLog(
        actual === want
          ? `AI 推理后端已切换为 ${actual}（若 GPU 不出框切回 CPU 即可）`
          : `${want} 初始化超时或不兼容，已自动切回 ${actual} 极速模式`
      );
    } catch (err) {
      setLog(`后端切换失败: ${err.message}`);
    } finally {
      selectDelegate.disabled = false;
      if (wasRunning && vision.detector) {
        running = true;
        loop();
      }
    }
  });
}

// 仅在手机真实发生横/竖屏方向切换时重适配摄像头（避免地址栏伸缩触发误重启）
let lastIsPortrait = window.innerHeight > window.innerWidth;
let orientTimer = null;
window.addEventListener('resize', () => {
  const nowIsPortrait = window.innerHeight > window.innerWidth;
  if (nowIsPortrait === lastIsPortrait) return;
  lastIsPortrait = nowIsPortrait;
  if (!running) return;
  clearTimeout(orientTimer);
  orientTimer = setTimeout(async () => {
    try {
      if (camLockChannel) {
      camLockChannel.postMessage({ type: 'acquire-camera', tabId: TAB_ID });
      await new Promise((r) => setTimeout(r, 120));
    }
    const camInfo = await vision.startCamera(videoEl, facingMode, selectRes?.value || 'max');
      syncStageAspect(camInfo.width, camInfo.height);
    } catch {
      // 忽略偶发重连冲突
    }
  }, 350);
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

// 虚拟云台联调按钮：模拟堵转过流 / 保护复位
btnSimStall.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stall_fault: !simStallActive }),
    });
    if (res.ok) updateSimUI(await res.json());
  } catch (err) {
    setLog(`仿真控制异常: ${err.message}`);
  }
});

btnSimReset.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reset: true }),
    });
    if (res.ok) updateSimUI(await res.json());
  } catch (err) {
    setLog(`仿真复位异常: ${err.message}`);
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
      await navigator.serviceWorker.register('./sw.js', { updateViaCache: 'none' });
      await navigator.serviceWorker.ready;
      if (!running) {
        setLog('✅ 离线缓存已全部就绪！现在可「添加到主屏幕」并安全拔线独立使用');
      }
    } catch (err) {
      console.warn('ServiceWorker register failed:', err);
    }
  });
}
window.addEventListener('pagehide', () => {
  if (running) stopTracking();
});

syncMirrorUI();
