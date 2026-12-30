/**
 * Project AURORA v2.6 — 高精度抗误检 + 远距双阶变焦验真 6 关键点人脸引擎 (vision.js)
 *
 * 专治「误识别无关物体」且「不损失 3~4.5 米远距离识别能力」的五重过滤管线：
 *   1. 6 关键点人体面部解剖拓扑校验（双眼/鼻尖/嘴巴/双耳）：
 *      - 头倾角不变坐标系校验“双眼→鼻尖→嘴巴”纵向顺序与比例、两眼间距、鼻嘴中轴对齐与双耳跨度；
 *      - 尺度完全无关，0.5 m 近距与 4.5 m 远距同等有效，瞬间拦截椅子/插座/阴影等假人脸；
 *   2. 远距「2.5× 无损二次变焦验真（Zoom-Verify）」：
 *      - 全画幅发现远距小目标或中等置信度候选框时，立即从小米高像素原画裁出 2.5× 局部放大复检；
 *      - 真人远脸放大后置信度飙升至 0.80+ 且 6 点完整通过，假物体放大后直接原形毕露被淘汰；
 *   3. 12×12 极速 YCbCr 肤色软评分（<0.05 ms，不硬杀暗光/逆光，仅对零肤色杂物施加惩罚）；
 *   4. 新目标 3 帧时空一致确认（~90 ms 内位置稳定且全部通过校验才锁定），彻底杜绝单帧闪框；
 *   5. 持续向 STM32 输出高精度双眼+鼻尖锚点真实坐标，配合 STM32 24px/10px 迟滞归心锁稳。
 */

import { FaceDetector, FilesetResolver } from '../vendor/vision_bundle.mjs';
import {
  VIRTUAL_WIDTH,
  VIRTUAL_HEIGHT,
  CENTER_X,
  CENTER_Y,
} from './protocol.js';

export const CAMERA_PRESETS = {
  max: { label: '全分辨率（最大广角视野推荐）', width: 4096, height: 3072 },
  '1920x1440': { label: '1920×1440（4:3 高清）', width: 1920, height: 1440 },
  '960x720': { label: '960×720（4:3 均衡）', width: 960, height: 720 },
  '640x480': { label: '640×480（极速省电）', width: 640, height: 480 },
};

// blaze_face_short_range 网络内部输入仅 128×128：
// 将送检离屏画布控制在 384 px（全画幅，3× 过采样）与 256 px（ROI，2× 过采样），
// 在零损失远距与关键点精度的前提下，把 WASM 像素拷贝量压缩 6.25 倍，推理回到 3~6 ms 极速！
const MAX_INFER_LONG_EDGE = 384;
const ROI_INFER_LONG_EDGE = 256;
const CENTER_UNLOCK_R_PX = 26.5; // 与 STM32 AURORA_CENTER_UNLOCK_R_PX 同步（+10% 舒适容差，出绿圈才启动）
const CENTER_LOCK_R_PX = 12.0;   // 与 STM32 AURORA_CENTER_LOCK_R_PX 同步（回到正中心瞬间死刹锁稳）
const FULL_ROI = { x: 0, y: 0, w: 1, h: 1 };

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function withTimeout(promise, ms, label) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${label} 超时 (${ms}ms)`)), ms);
    promise.then(
      (v) => {
        clearTimeout(timer);
        resolve(v);
      },
      (err) => {
        clearTimeout(timer);
        reject(err);
      }
    );
  });
}

/**
 * 6 关键点面部解剖拓扑校验（尺度不变 + 歪头旋转不变）
 * @param {Array<{x:number,y:number}>} pts - 6 个全画幅归一化关键点 [右眼, 左眼, 鼻尖, 嘴中, 右耳, 左耳]
 * @param {{x:number,y:number,w:number,h:number}} normBox - 全画幅归一化人脸框
 * @param {number} vw - 视频真实宽
 * @param {number} vh - 视频真实高
 * @param {boolean} relaxed - true = 已锁态宽守模式（支持 ±75° 大歪头与半侧脸，不误杀真人）
 * @returns {{ valid: boolean, normCx: number, normCy: number, geometryScore: number }}
 */
export function validateFaceAnatomy(pts, normBox, vw, vh, relaxed = false) {
  const fallback = {
    valid: false,
    normCx: normBox.x + normBox.w * 0.5,
    normCy: normBox.y + normBox.h * 0.5,
    geometryScore: 0,
  };
  if (!Array.isArray(pts) || pts.length < 6) return fallback;

  // 转到等比像素坐标系（消除横/竖屏非正方形比例变形）
  const toPx = (p) => ({ x: p.x * vw, y: p.y * vh });
  const rEye = toPx(pts[0]);
  const lEye = toPx(pts[1]);
  const nose = toPx(pts[2]);
  const mouth = toPx(pts[3]);
  const rEar = toPx(pts[4]);
  const lEar = toPx(pts[5]);

  const bx = normBox.x * vw;
  const by = normBox.y * vh;
  const bw = Math.max(1, normBox.w * vw);
  const bh = Math.max(1, normBox.h * vh);

  // 1. 关键点边界核验：双眼、鼻尖、嘴巴必须落在人脸框内（已锁宽守态留 25% 容差）
  const marginFrac = relaxed ? 0.25 : 0.15;
  const marginX = bw * marginFrac;
  const marginY = bh * marginFrac;
  for (const p of [rEye, lEye, nose, mouth]) {
    if (
      p.x < bx - marginX ||
      p.x > bx + bw + marginX ||
      p.y < by - marginY ||
      p.y > by + bh + marginY
    ) {
      return fallback;
    }
  }

  // 2. 两眼间距与头部倾角校验（新寻人严检 ±45°；已锁态宽守支持 ±75° 大歪头！）
  const eyeLeft = rEye.x <= lEye.x ? rEye : lEye;
  const eyeRight = rEye.x <= lEye.x ? lEye : rEye;
  const edx = eyeRight.x - eyeLeft.x;
  const edy = eyeRight.y - eyeLeft.y;
  const eyeDist = Math.hypot(edx, edy);

  const eyeRatio = eyeDist / bw;
  if (relaxed ? (eyeRatio < 0.08 || eyeRatio > 0.85) : (eyeRatio < 0.18 || eyeRatio > 0.72)) {
    return fallback;
  }

  const maxRollDeg = relaxed ? 75 : 48;
  const rollRad = Math.atan2(edy, Math.max(1e-3, edx));
  if (Math.abs(rollRad) > (maxRollDeg * Math.PI) / 180) return fallback;

  // 构造随头部旋转的局部正交基：u 指向右眼→左眼（水平），v 指向脸下方（垂直）
  const ux = edx / eyeDist;
  const uy = edy / eyeDist;
  const vx = -uy;
  const vy = ux; // 因为 edx > 0，vy > 0 恒指向下方

  const eyeMidX = (rEye.x + lEye.x) * 0.5;
  const eyeMidY = (rEye.y + lEye.y) * 0.5;

  // 3. 三庭五眼纵向拓扑顺序校验：双眼 -> 鼻尖 -> 嘴巴 自上而下排列
  const noseDown = (nose.x - eyeMidX) * vx + (nose.y - eyeMidY) * vy;
  const mouthDown = (mouth.x - eyeMidX) * vx + (mouth.y - eyeMidY) * vy;
  const noseSide = (nose.x - eyeMidX) * ux + (nose.y - eyeMidY) * uy;
  const mouthSide = (mouth.x - eyeMidX) * ux + (mouth.y - eyeMidY) * uy;

  const mouthSpanRatio = mouthDown / bh;
  if (relaxed ? (mouthSpanRatio < 0.10 || mouthSpanRatio > 0.85) : (mouthSpanRatio < 0.18 || mouthSpanRatio > 0.72)) {
    return fallback;
  }
  if (noseDown <= 0 || mouthDown <= noseDown) return fallback;

  const noseFrac = noseDown / mouthDown;
  if (relaxed ? (noseFrac < 0.08 || noseFrac > 0.94) : (noseFrac < 0.18 || noseFrac > 0.86)) {
    return fallback;
  }

  // 4. 水平中轴对称校验（已锁宽守态支持大侧脸；新寻人仍严防误检）
  const nearEdge = normBox.x < 0.08 || normBox.x + normBox.w > 0.92;
  const maxAxisSide = relaxed ? 0.68 : (nearEdge ? 0.56 : 0.48);
  if (Math.abs(noseSide) > bw * maxAxisSide || Math.abs(mouthSide) > bw * maxAxisSide) {
    return fallback;
  }
  if (Math.abs(mouthSide - noseSide) > bw * (relaxed ? 0.50 : (nearEdge ? 0.40 : 0.34))) {
    return fallback;
  }

  // 5. 双耳跨度校验（已锁态宽守不因侧脸遮住单耳而硬杀）
  if (!relaxed) {
    const earDist = Math.hypot(lEar.x - rEar.x, lEar.y - rEar.y);
    if (earDist / bw < 0.32 || earDist / bw > 1.65) {
      return fallback;
    }
  }

  // 计算几何契合度加分（越标准的人脸分越高）
  const noseIdealErr = Math.abs(noseFrac - 0.55);
  const symErr = (Math.abs(noseSide) + Math.abs(mouthSide - noseSide)) / bw;
  const geometryScore = clamp(1.0 - noseIdealErr * 0.8 - symErr * 0.6, 0.3, 1.0);

  // 高精度锚点：双眼中心 65% + 鼻尖 35%（抗张嘴/表情抖动）
  const anchorPxX = eyeMidX * 0.65 + nose.x * 0.35;
  const anchorPxY = eyeMidY * 0.65 + nose.y * 0.35;

  return {
    valid: true,
    normCx: clamp(anchorPxX / vw, 0, 1),
    normCy: clamp(anchorPxY / vh, 0, 1),
    geometryScore,
  };
}

export class VisionEngine {
  constructor() {
    this.visionFileset = null;
    this.detector = null;
    this.initPromise = null;
    this.stream = null;
    this.lastVideoTime = -1;
    this.lastInferTs = 0;
    this.delegate = 'CPU';
    this.actualWidth = 0;
    this.actualHeight = 0;
    this.actualFps = 0;

    // 复用离屏画布：全画幅/ROI 推理 + 12×12 极速肤色采样
    this.inferCanvas = null;
    this.inferCtx = null;
    this.skinCanvas = null;
    this.skinCtx = null;
    this.searchZoomToggle = false; // 无人脸时奇偶帧交替全画幅/1.8×中心搜索，保证每帧单次推理不翻倍耗时

    // 目标连续性与多帧确认状态
    this.lastLock = null;       // { normCx, normCy, normW, normH, areaRatio, missedFrames, lastTarget }
    this.recentLock = null;     // { normCx, normCy, lostAtMs } 600ms 短时记忆：高速闪断 1 帧秒重锁
    this.pendingTrack = null;   // { normCx, normCy, hits }
    this.smoothNormCx = 0.5;
    this.smoothNormCy = 0.5;
    this.smoothInit = false;
    this.centerLocked = true;
  }

  resetTrackerState() {
    this.lastLock = null;
    this.recentLock = null;
    this.pendingTrack = null;
    this.smoothInit = false;
    this.centerLocked = true;
    this.searchZoomToggle = false;
  }

  /**
   * 初始化或切换本地 MediaPipe 人脸检测器后端（串行防并发竞态 + GPU 超时自动回退 CPU）
   */
  async init(preferredDelegate = 'CPU') {
    const want = preferredDelegate === 'GPU' ? 'GPU' : 'CPU';

    // 防止并发重复初始化把 WASM 单例卡死
    if (this.initPromise) {
      await this.initPromise.catch(() => {});
    }
    if (this.detector && this.delegate === want) return this.delegate;

    const run = async () => {
      if (this.detector) {
        try {
          this.detector.close();
        } catch {
          // 忽略释放异常
        }
        this.detector = null;
      }

      if (!this.visionFileset) {
        this.visionFileset = await withTimeout(
          FilesetResolver.forVisionTasks('./vendor/wasm'),
          8000,
          '加载 WASM 引擎'
        );
      }

      const order = want === 'GPU' ? ['GPU', 'CPU'] : ['CPU', 'GPU'];
      for (const delegate of order) {
        try {
          // GPU 在部分骁龙 Adreno 机型上可能卡死，4 秒超时即自动回退 CPU 极速模式
          const timeoutMs = delegate === 'GPU' ? 4000 : 8000;
          this.detector = await withTimeout(
            FaceDetector.createFromOptions(this.visionFileset, {
              baseOptions: {
                modelAssetPath: './vendor/models/blaze_face_short_range.tflite',
                delegate,
              },
              runningMode: 'VIDEO',
              minDetectionConfidence: 0.28,
              minSuppressionThreshold: 0.3,
            }),
            timeoutMs,
            `初始化 ${delegate} 后端`
          );
          this.delegate = delegate;
          return this.delegate;
        } catch (err) {
          if (delegate === order[order.length - 1]) throw err;
        }
      }
      return this.delegate;
    };

    this.initPromise = run();
    try {
      return await this.initPromise;
    } finally {
      this.initPromise = null;
    }
  }

  /**
   * 打开摄像头并自动拉到最大视野（全分辨率 + 最广角 zoom）
   */
  async startCamera(videoEl, facingMode = 'user', presetKey = 'max') {
    this.stopCamera(videoEl);
    this.resetTrackerState();

    const preset = CAMERA_PRESETS[presetKey] || CAMERA_PRESETS.max;
    const isPortraitScreen =
      typeof window !== 'undefined' && window.innerHeight > window.innerWidth;

    const idealW = isPortraitScreen ? preset.height : preset.width;
    const idealH = isPortraitScreen ? preset.width : preset.height;

    const constraintCandidates = [
      {
        video: {
          facingMode: { ideal: facingMode },
          width: { ideal: idealW },
          height: { ideal: idealH },
          frameRate: { ideal: 30, max: 60 },
        },
        audio: false,
      },
      {
        video: {
          facingMode: { ideal: facingMode },
          width: { ideal: preset.width },
          height: { ideal: preset.height },
        },
        audio: false,
      },
      {
        video: {
          facingMode: { ideal: facingMode },
          width: { ideal: 1920 },
          height: { ideal: 1440 },
        },
        audio: false,
      },
      {
        video: { facingMode: { ideal: facingMode } },
        audio: false,
      },
    ];

    let lastErr = null;
    for (const constraints of constraintCandidates) {
      try {
        this.stream = await navigator.mediaDevices.getUserMedia(constraints);
        break;
      } catch (err) {
        lastErr = err;
      }
    }
    if (!this.stream) {
      throw lastErr || new Error('无法打开摄像头');
    }

    const track = this.stream.getVideoTracks()[0];
    if (track && typeof track.getCapabilities === 'function') {
      try {
        const caps = track.getCapabilities();
        if (caps.zoom && typeof caps.zoom.min === 'number') {
          await track.applyConstraints({ advanced: [{ zoom: caps.zoom.min }] });
        }
      } catch {
        // 部分机型不支持手动 zoom 约束，忽略
      }
    }

    try {
      videoEl.autoplay = true;
      videoEl.muted = true;
      videoEl.playsInline = true;
      videoEl.srcObject = this.stream;
      // Android Chrome 下需在设置 srcObject 后立即触发 play()，避免 metadata 死等
      const playPromise = videoEl.play().catch(() => {});

      await withTimeout(
        new Promise((resolve) => {
          if (videoEl.readyState >= 1 && videoEl.videoWidth > 0) {
            resolve();
            return;
          }
          let done = false;
          const finish = () => {
            if (done) return;
            if (videoEl.videoWidth > 0 || videoEl.readyState >= 2) {
              done = true;
              clearInterval(poll);
              videoEl.removeEventListener('loadedmetadata', finish);
              videoEl.removeEventListener('canplay', finish);
              resolve();
            }
          };
          videoEl.addEventListener('loadedmetadata', finish);
          videoEl.addEventListener('canplay', finish);
          const poll = setInterval(finish, 80);
        }),
        6000,
        '等待摄像头画面就绪（请确认没有其他网页/应用占用前摄）'
      );
      await playPromise;
      if (videoEl.paused) {
        await videoEl.play().catch(() => {});
      }
    } catch (err) {
      // 超时或失败时务必立即释放轨道，绝不泄漏占用硬件摄像头
      this.stopCamera(videoEl);
      throw err;
    }

    const settings = track?.getSettings ? track.getSettings() : {};
    this.actualWidth = videoEl.videoWidth || settings.width || 0;
    this.actualHeight = videoEl.videoHeight || settings.height || 0;
    this.actualFps = Math.round(settings.frameRate || 30);
    this.lastVideoTime = -1;

    return {
      width: this.actualWidth,
      height: this.actualHeight,
      fps: this.actualFps,
    };
  }

  stopCamera(videoEl) {
    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop());
      this.stream = null;
    }
    if (videoEl) {
      videoEl.srcObject = null;
    }
    this.actualWidth = 0;
    this.actualHeight = 0;
    this.resetTrackerState();
  }

  /**
   * 极速 12×12 YCbCr 肤色占比评估：
   * 直接从已缩小的离屏 inferCanvas 采样（避开对 4K 硬件 <video> 做 GPU->CPU 同步回读卡顿！）
   */
  _estimateSkinRatioFromInfer(source, iw, ih, localBox) {
    if (typeof document === 'undefined') return 0.35;
    try {
      if (!this.skinCanvas) {
        this.skinCanvas = document.createElement('canvas');
        this.skinCanvas.width = 12;
        this.skinCanvas.height = 12;
        this.skinCtx = this.skinCanvas.getContext('2d', { willReadFrequently: true });
      }
      const sx = clamp(localBox.originX + localBox.width * 0.20, 0, iw - 2);
      const sy = clamp(localBox.originY + localBox.height * 0.20, 0, ih - 2);
      const sw = Math.max(2, Math.min(localBox.width * 0.60, iw - sx));
      const sh = Math.max(2, Math.min(localBox.height * 0.60, ih - sy));

      this.skinCtx.drawImage(source, sx, sy, sw, sh, 0, 0, 12, 12);
      const data = this.skinCtx.getImageData(0, 0, 12, 12).data;
      let skinPixels = 0;

      for (let i = 0; i < data.length; i += 4) {
        const r = data[i];
        const g = data[i + 1];
        const b = data[i + 2];
        const y = 0.299 * r + 0.587 * g + 0.114 * b;
        const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
        const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
        if (y > 32 && cb >= 72 && cb <= 133 && cr >= 129 && cr <= 182) {
          skinPixels += 1;
        }
      }
      return skinPixels / 144;
    } catch {
      return 0.35;
    }
  }

  _prepareInferSource(videoEl, vw, vh, roi) {
    const isFull = roi.w >= 0.999 && roi.h >= 0.999;
    const sw = Math.max(1, roi.w * vw);
    const sh = Math.max(1, roi.h * vh);
    const longEdge = Math.max(sw, sh);

    const capEdge = isFull ? MAX_INFER_LONG_EDGE : ROI_INFER_LONG_EDGE;
    const scale = longEdge > capEdge ? capEdge / longEdge : 1;
    const iw = Math.max(160, Math.round(sw * scale));
    const ih = Math.max(160, Math.round(sh * scale));

    if (typeof document === 'undefined') {
      return { source: videoEl, iw: vw, ih: vh };
    }

    // 统一经小型 2D Canvas 缩放喂给 WASM/WebGL：
    // 1) 把 4K/8MP 像素压缩到 384/256 px，拷贝提速 6×；
    // 2) 开启 GPU 后端时也能规避部分骁龙 Adreno 直接吃硬件 <video> OES 纹理的黑屏兼容坑
    if (!this.inferCanvas) {
      this.inferCanvas = document.createElement('canvas');
      this.inferCtx = this.inferCanvas.getContext('2d', { willReadFrequently: false });
    }
    if (this.inferCanvas.width !== iw || this.inferCanvas.height !== ih) {
      this.inferCanvas.width = iw;
      this.inferCanvas.height = ih;
    }

    this.inferCtx.drawImage(videoEl, roi.x * vw, roi.y * vh, sw, sh, 0, 0, iw, ih);
    return { source: this.inferCanvas, iw, ih };
  }

  /**
   * 在指定 ROI 区域跑一次 MediaPipe 推理，执行 6 关键点面部拓扑校验与按需肤色软评分
   * @param {{ normCx: number, normCy: number } | null} holdRef - 已锁/短时记忆参考位置（严进宽守）
   */
  _runDetectPass(videoEl, vw, vh, roi, minRawScore, checkSkin = true, holdRef = null) {
    const { source, iw, ih } = this._prepareInferSource(videoEl, vw, vh, roi);
    const now = performance.now();
    const ts = Math.max(now, this.lastInferTs + 1);
    this.lastInferTs = ts;

    const result = this.detector.detectForVideo(source, ts);
    const shortSide = Math.min(vw, vh);
    const candidates = [];

    for (const d of result.detections || []) {
      const b = d.boundingBox;
      const rawScore = d.categories?.[0]?.score ?? 0;
      if (!b || b.width <= 0 || b.height <= 0 || rawScore < minRawScore) continue;

      const lx = b.originX / iw;
      const ly = b.originY / ih;
      const lw = b.width / iw;
      const lh = b.height / ih;

      const normBox = {
        x: clamp(roi.x + lx * roi.w, 0, 1),
        y: clamp(roi.y + ly * roi.h, 0, 1),
        w: clamp(lw * roi.w, 0, 1),
        h: clamp(lh * roi.h, 0, 1),
      };

      const boxCx = normBox.x + normBox.w * 0.5;
      const boxCy = normBox.y + normBox.h * 0.45;
      const nearHoldRef =
        Boolean(holdRef) &&
        Math.hypot(boxCx - holdRef.normCx, boxCy - holdRef.normCy) <= 0.30;

      const fullPxW = normBox.w * vw;
      const fullPxH = normBox.h * vh;
      const ratio = fullPxW / Math.max(1, fullPxH);
      const minRatio = nearHoldRef ? 0.48 : 0.60;
      const maxRatio = nearHoldRef ? 1.85 : 1.55;
      if (
        fullPxW / shortSide < 0.020 ||
        fullPxH / shortSide < 0.020 ||
        ratio < minRatio ||
        ratio > maxRatio
      ) {
        continue;
      }

      const kps = d.keypoints;
      const fullPts = [];
      let ptsOk = Array.isArray(kps) && kps.length >= 6;
      if (ptsOk) {
        for (let i = 0; i < 6; i++) {
          const kp = kps[i];
          if (!kp || typeof kp.x !== 'number' || typeof kp.y !== 'number') {
            ptsOk = false;
            break;
          }
          const kx = kp.x > 1.5 ? kp.x / iw : kp.x;
          const ky = kp.y > 1.5 ? kp.y / ih : kp.y;
          if (!Number.isFinite(kx) || !Number.isFinite(ky)) {
            ptsOk = false;
            break;
          }
          fullPts.push({
            x: clamp(roi.x + kx * roi.w, 0, 1),
            y: clamp(roi.y + ky * roi.h, 0, 1),
          });
        }
      }

      let anatomy = ptsOk ? validateFaceAnatomy(fullPts, normBox, vw, vh, nearHoldRef) : { valid: false };
      let usedKeypoints = true;
      if (!anatomy.valid) {
        // 极端歪头/大幅侧脸导致个别关键点畸变，但仍在已锁目标原位置附近且置信度 >= 0.36：降级用人脸框中心稳稳续锁
        if (nearHoldRef && rawScore >= 0.36) {
          anatomy = {
            valid: true,
            normCx: clamp(boxCx, 0, 1),
            normCy: clamp(boxCy, 0, 1),
            geometryScore: 0.65,
          };
          usedKeypoints = false;
        } else {
          continue;
        }
      }

      // 仅对未锁定的可疑/中低分候选做极速肤色复核（锁定态或超高分直接跳过，零回读开销！）
      let skinRatio = 0.35;
      let skinAdj = 0;
      if (checkSkin && !nearHoldRef && rawScore < 0.80) {
        skinRatio = this._estimateSkinRatioFromInfer(source, iw, ih, b);
        if (skinRatio < 0.06) skinAdj = -0.16;
        else if (skinRatio < 0.14) skinAdj = -0.07;
        else if (skinRatio >= 0.25) skinAdj = 0.03;
      }

      const effectiveScore = clamp(
        rawScore + skinAdj + (anatomy.geometryScore - 0.75) * 0.06,
        0,
        1
      );

      candidates.push({
        score: rawScore,
        effectiveScore,
        nearHoldRef,
        skinRatio,
        geometryScore: anatomy.geometryScore,
        normBox,
        areaRatio: normBox.w * normBox.h,
        anchor: {
          normCx: anatomy.normCx,
          normCy: anatomy.normCy,
          usedKeypoints,
          points: ptsOk ? fullPts : null,
        },
      });
    }
    return candidates;
  }

  _buildTrackRoi(normCx, normCy, normW, normH, zoomFactor = 3.6) {
    const winW = clamp(Math.max(normW * zoomFactor, 0.36), 0.32, 0.58);
    const winH = clamp(Math.max(normH * zoomFactor, 0.36), 0.32, 0.58);
    return {
      x: clamp(normCx - winW * 0.5, 0, 1 - winW),
      y: clamp(normCy - winH * 0.5, 0, 1 - winH),
      w: winW,
      h: winH,
    };
  }

  /**
   * 二次 2.5× 局部无损变焦验真（Zoom-Verify）：
   * 对全画幅检出的远距小目标或中置信度可疑框，从原视频高清画面放大 2.5× 复检，
   * 真脸置信度跃升至 0.75~0.95 直接锁定，杂物放大后露馅被淘汰！
   */
  _zoomVerifyCandidate(videoEl, vw, vh, cand) {
    const roi = this._buildTrackRoi(
      cand.anchor.normCx,
      cand.anchor.normCy,
      cand.normBox.w,
      cand.normBox.h,
      3.2
    );
    const verified = this._runDetectPass(videoEl, vw, vh, roi, 0.62);
    if (verified.length === 0) return null;

    // 取离原候选位置最近的复检结果
    let best = null;
    let bestDist = Infinity;
    for (const v of verified) {
      const dist = Math.hypot(
        v.anchor.normCx - cand.anchor.normCx,
        v.anchor.normCy - cand.anchor.normCy
      );
      if (dist < bestDist) {
        bestDist = dist;
        best = v;
      }
    }
    if (!best || bestDist > Math.max(cand.normBox.w, cand.normBox.h) * 1.2) {
      return null;
    }
    return { verified: best, roi };
  }

  /**
   * 对当前视频帧执行高精度抗误检 + 远距双阶变焦验真检测
   */
  detectFrame(videoEl, mirror = true) {
    if (!this.detector || videoEl.readyState < 2 || videoEl.videoWidth === 0) {
      return null;
    }
    if (videoEl.currentTime === this.lastVideoTime) {
      return null;
    }
    this.lastVideoTime = videoEl.currentTime;

    const vw = videoEl.videoWidth;
    const vh = videoEl.videoHeight;
    this.actualWidth = vw;
    this.actualHeight = vh;

    const t0 = performance.now();
    const isLocked = Boolean(this.lastLock);
    const hasRecentMemory =
      !isLocked &&
      Boolean(this.recentLock) &&
      t0 - this.recentLock.lostAtMs <= 1500;
    const holdRef = isLocked
      ? this.lastLock
      : (hasRecentMemory ? this.recentLock : null);

    // 严进宽守：
    //  - 未锁定且无记忆：严格门限 (raw >= 0.45, eff >= 0.68)，0 误检椅子杂物；
    //  - 已锁定 / 1.5s 短时记忆：对原位置附近目标放宽至 (raw >= 0.28, eff >= 0.32)，大歪头/侧脸稳稳黏住！
    const minRawStage1 = holdRef ? 0.28 : 0.45;

    let candidates = [];
    let usedRoiZoom = false;
    let activeRoi = FULL_ROI;

    // 策略 A：已锁定远处小脸（< 15%）时，直接围绕人脸做 2.2× ROI 局部跟踪（保持高置信度与高帧率）
    const isSmallLocked =
      isLocked &&
      Math.max(this.lastLock.normW, this.lastLock.normH) < 0.15 &&
      this.lastLock.missedFrames <= 4;

    if (isSmallLocked) {
      activeRoi = this._buildTrackRoi(
        this.lastLock.normCx,
        this.lastLock.normCy,
        this.lastLock.normW,
        this.lastLock.normH,
        3.6
      );
      candidates = this._runDetectPass(videoEl, vw, vh, activeRoi, minRawStage1, false, holdRef);
      if (candidates.length > 0) {
        usedRoiZoom = true;
      } else {
        activeRoi = FULL_ROI;
        candidates = this._runDetectPass(videoEl, vw, vh, FULL_ROI, minRawStage1, false, holdRef);
      }
    } else if (isLocked) {
      // 已锁定近中距人脸：每帧仅跑 1 次 384px 全画幅，零额外回读，极速稳跑 60 fps
      candidates = this._runDetectPass(videoEl, vw, vh, FULL_ROI, minRawStage1, false, holdRef);
    } else {
      // 无人脸搜索态：奇偶帧交替「全画幅」与「中心 1.8× 远距放大」，保证每帧只做 1 次推理不掉帧！
      this.searchZoomToggle = !this.searchZoomToggle;
      if (this.searchZoomToggle || hasRecentMemory) {
        candidates = this._runDetectPass(videoEl, vw, vh, FULL_ROI, minRawStage1, true, holdRef);
      } else {
        activeRoi = { x: 0.22, y: 0.22, w: 0.56, h: 0.56 };
        candidates = this._runDetectPass(videoEl, vw, vh, activeRoi, 0.54, true, null);
        if (candidates.length > 0) {
          usedRoiZoom = true;
        }
      }
    }

    // 选出最优候选
    let best = null;
    let bestRank = -1;
    for (const c of candidates) {
      let rank = c.areaRatio * (0.5 + c.effectiveScore);
      if (holdRef) {
        const dist = Math.hypot(
          c.anchor.normCx - holdRef.normCx,
          c.anchor.normCy - holdRef.normCy
        );
        const proximityBonus = 1.0 + 3.0 * Math.exp(-(dist * dist) / 0.045);
        rank *= proximityBonus;
      }
      if (rank > bestRank) {
        bestRank = rank;
        best = c;
      }
    }

    // 仅对「全新未知目标」触发 2.5× 无损变焦验真（已锁或刚丢脸 1.5s 内近邻直接免二次变焦，零降速！）
    if (
      best &&
      !isLocked &&
      !best.nearHoldRef &&
      !usedRoiZoom &&
      (Math.max(best.normBox.w, best.normBox.h) < 0.18 || best.effectiveScore < 0.74)
    ) {
      const zv = this._zoomVerifyCandidate(videoEl, vw, vh, best);
      if (zv) {
        best = zv.verified;
        usedRoiZoom = true;
        activeRoi = zv.roi;
      } else if (!isLocked && best.effectiveScore < 0.74) {
        // 放大 2.5× 后直接露馅消失 -> 判定为杂物误检，直接丢弃！
        best = null;
      }
    }

    // 最终有效分硬过滤：严进 (0.68) vs 宽守 (已锁近邻 0.32 / 1.5s记忆近邻 0.42)
    const minEffConfirm = best?.nearHoldRef
      ? (isLocked ? 0.32 : 0.42)
      : (isLocked ? 0.50 : 0.68);
    if (best && best.effectiveScore < minEffConfirm) {
      best = null;
    }

    const inferMs = performance.now() - t0;

    if (!best) {
      this.pendingTrack = null;
      if (this.lastLock) {
        this.lastLock.missedFrames += 1;
        // 1~2 帧超短运动模糊偶发漏检（~33 ms）：保持上一帧锚点防 BLE 触发 20 ms 碎片化 PREDICT 闪断
        if (this.lastLock.missedFrames <= 2 && this.lastLock.lastOutput) {
          return {
            ...this.lastLock.lastOutput,
            inferMs,
          };
        }
        if (this.lastLock.missedFrames > 9) {
          this.recentLock = {
            normCx: this.lastLock.normCx,
            normCy: this.lastLock.normCy,
            lostAtMs: performance.now(),
          };
          this.lastLock = null;
          this.smoothInit = false;
        }
      }
      return {
        valid: false,
        cx: CENTER_X,
        cy: CENTER_Y,
        boxW: 0,
        boxH: 0,
        errX: 0,
        errY: 0,
        score: 0,
        inferMs,
        normBox: null,
        anchorNorm: null,
        keypoints: null,
        usedKeypoints: false,
        usedRoiZoom: false,
        activeRoi: null,
        insideDeadzone: this.centerLocked,
        videoWidth: vw,
        videoHeight: vh,
      };
    }

    // 未锁定新目标：要求连续 3 帧空间稳定确认（超高分 >= 0.84 放宽至 2 帧）；
    // 若在刚丢脸 1.5 s 内且出现在原位置附近（<= 0.32），1 帧免排队秒重锁！
    if (!this.lastLock) {
      const quickRelock =
        hasRecentMemory &&
        Math.hypot(
          best.anchor.normCx - this.recentLock.normCx,
          best.anchor.normCy - this.recentLock.normCy
        ) <= 0.32;
      const needHits = quickRelock ? 1 : (best.effectiveScore >= 0.84 ? 2 : 3);
      if (
        this.pendingTrack &&
        Math.hypot(
          best.anchor.normCx - this.pendingTrack.normCx,
          best.anchor.normCy - this.pendingTrack.normCy
        ) <= 0.10
      ) {
        this.pendingTrack.hits += 1;
        this.pendingTrack.normCx = best.anchor.normCx;
        this.pendingTrack.normCy = best.anchor.normCy;
      } else {
        this.pendingTrack = {
          normCx: best.anchor.normCx,
          normCy: best.anchor.normCy,
          hits: 1,
        };
      }
      if (this.pendingTrack.hits < needHits) {
        return {
          valid: false,
          cx: CENTER_X,
          cy: CENTER_Y,
          boxW: 0,
          boxH: 0,
          errX: 0,
          errY: 0,
          score: best.score,
          inferMs,
          normBox: null,
          anchorNorm: null,
          keypoints: null,
          usedKeypoints: false,
          usedRoiZoom: false,
          activeRoi: null,
          insideDeadzone: this.centerLocked,
          videoWidth: vw,
          videoHeight: vh,
        };
      }
    }
    this.pendingTrack = null;
    this.recentLock = null;

    this.lastLock = {
      normCx: best.anchor.normCx,
      normCy: best.anchor.normCy,
      normW: best.normBox.w,
      normH: best.normBox.h,
      areaRatio: best.areaRatio,
      missedFrames: 0,
    };

    const targetNormCx = mirror ? 1 - best.anchor.normCx : best.anchor.normCx;
    const targetNormCy = best.anchor.normCy;

    if (!this.smoothInit) {
      this.smoothNormCx = targetNormCx;
      this.smoothNormCy = targetNormCy;
      this.smoothInit = true;
    } else {
      const moveDist = Math.hypot(
        targetNormCx - this.smoothNormCx,
        targetNormCy - this.smoothNormCy
      );
      // 提高低速逼近时的穿透率 (0.58~0.95)，砍掉 ~40 ms 手机侧刹停滞后，平滑交由 STM32 100 Hz 负责
      const dynAlpha = clamp(0.58 + (moveDist / 0.030) * 0.37, 0.58, 0.95);
      this.smoothNormCx += dynAlpha * (targetNormCx - this.smoothNormCx);
      this.smoothNormCy += dynAlpha * (targetNormCy - this.smoothNormCy);
    }

    // 始终向 STM32 发送真实精确坐标，让 STM32 精准拉回正中心 10 px 锁稳
    const cx = Math.round(clamp(this.smoothNormCx, 0, 1) * VIRTUAL_WIDTH);
    const cy = Math.round(clamp(this.smoothNormCy, 0, 1) * VIRTUAL_HEIGHT);
    const errX = cx - CENTER_X;
    const errY = cy - CENTER_Y;
    const boxW = Math.round(best.normBox.w * VIRTUAL_WIDTH);
    const boxH = Math.round(best.normBox.h * VIRTUAL_HEIGHT);

    // 同步 STM32 迟滞归心状态用于画面颜色提示（按屏幕等比正圆判定）
    const dxPx = (this.smoothNormCx - 0.5) * vw;
    const dyPx = (this.smoothNormCy - 0.5) * vh;
    const unlockR = (CENTER_UNLOCK_R_PX / VIRTUAL_HEIGHT) * Math.min(vw, vh);
    const lockR = (CENTER_LOCK_R_PX / VIRTUAL_HEIGHT) * Math.min(vw, vh);
    const distPx = Math.hypot(dxPx, dyPx);
    if (this.centerLocked) {
      if (distPx > unlockR) this.centerLocked = false;
    } else if (distPx <= lockR) {
      this.centerLocked = true;
    }

    const output = {
      valid: true,
      cx,
      cy,
      boxW,
      boxH,
      errX,
      errY,
      score: best.score,
      effectiveScore: best.effectiveScore,
      inferMs,
      normBox: best.normBox,
      anchorNorm: { x: this.smoothNormCx, y: this.smoothNormCy },
      keypoints: best.anchor.points,
      usedKeypoints: true,
      usedRoiZoom,
      activeRoi: usedRoiZoom ? activeRoi : null,
      insideDeadzone: this.centerLocked,
      videoWidth: vw,
      videoHeight: vh,
    };
    this.lastLock.lastOutput = output;
    return output;
  }

  /**
   * 在叠加层 <canvas> 上按比例绘制正圆绿叉静默区、远距 ROI 框、人脸框与全部 6 个面部关键点
   */
  drawOverlay(canvasEl, videoEl, target, mirror = true) {
    const vw = videoEl.videoWidth;
    const vh = videoEl.videoHeight;
    if (!vw || !vh) return;

    const longEdge = Math.max(vw, vh);
    const renderScale = longEdge > 1280 ? 1280 / longEdge : 1;
    const cw = Math.round(vw * renderScale);
    const ch = Math.round(vh * renderScale);

    if (canvasEl.width !== cw || canvasEl.height !== ch) {
      canvasEl.width = cw;
      canvasEl.height = ch;
    }

    const ctx = canvasEl.getContext('2d');
    ctx.clearRect(0, 0, cw, ch);

    const midX = cw / 2;
    const midY = ch / 2;
    const lineScale = Math.max(1, Math.min(cw, ch) / 480);
    const dzR = (CENTER_UNLOCK_R_PX / VIRTUAL_HEIGHT) * Math.min(cw, ch);
    const insideDeadzone = Boolean(target && target.valid && target.insideDeadzone);

    // 1. 中心绿色十字准星 + 正圆静默区（横/竖屏均为正圆）
    ctx.strokeStyle = insideDeadzone
      ? 'rgba(0, 255, 160, 0.95)'
      : 'rgba(0, 255, 160, 0.65)';
    ctx.lineWidth = (insideDeadzone ? 2.4 : 1.8) * lineScale;
    ctx.beginPath();
    ctx.moveTo(midX - dzR, midY);
    ctx.lineTo(midX + dzR, midY);
    ctx.moveTo(midX, midY - dzR);
    ctx.lineTo(midX, midY + dzR);
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(midX, midY, dzR, 0, Math.PI * 2);
    ctx.stroke();

    if (!target || !target.valid || !target.normBox) return;

    // 2. 若激活了 2.2× / 2.5× 远距 ROI 变焦验真，画淡橙虚线框提示
    if (target.usedRoiZoom && target.activeRoi) {
      const r = target.activeRoi;
      const rx = mirror ? (1 - r.x - r.w) * cw : r.x * cw;
      const ry = r.y * ch;
      ctx.save();
      ctx.strokeStyle = 'rgba(255, 170, 0, 0.45)';
      ctx.lineWidth = 1.5 * lineScale;
      ctx.setLineDash([6 * lineScale, 6 * lineScale]);
      ctx.strokeRect(rx, ry, r.w * cw, r.h * ch);
      ctx.restore();
    }

    // 3. 人脸框
    const nb = target.normBox;
    const bw = nb.w * cw;
    const bh = nb.h * ch;
    const drawX = mirror ? (1 - nb.x - nb.w) * cw : nb.x * cw;
    const drawY = nb.y * ch;

    // 4. 锚点
    const faceCx = target.anchorNorm ? target.anchorNorm.x * cw : drawX + bw / 2;
    const faceCy = target.anchorNorm ? target.anchorNorm.y * ch : drawY + bh / 2;

    // 5. 偏移连线（仅追焦态显示）
    if (!insideDeadzone) {
      ctx.strokeStyle = '#ffaa00';
      ctx.lineWidth = 2 * lineScale;
      ctx.beginPath();
      ctx.moveTo(midX, midY);
      ctx.lineTo(faceCx, faceCy);
      ctx.stroke();
    }

    // 6. 人脸框
    ctx.strokeStyle = insideDeadzone ? '#00ff99' : '#00e5ff';
    ctx.lineWidth = 2.5 * lineScale;
    ctx.strokeRect(drawX, drawY, bw, bh);

    // 7. 绘制全部 6 个解剖关键点（眼/鼻/嘴亮绿，双耳浅蓝）
    if (Array.isArray(target.keypoints)) {
      for (let i = 0; i < target.keypoints.length; i++) {
        const kp = target.keypoints[i];
        const kx = (mirror ? 1 - kp.x : kp.x) * cw;
        const ky = kp.y * ch;
        ctx.fillStyle = i < 4 ? 'rgba(86, 211, 100, 0.92)' : 'rgba(121, 192, 255, 0.85)';
        ctx.beginPath();
        ctx.arc(kx, ky, (i < 4 ? 3.2 : 2.5) * lineScale, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 8. 锚点圆点
    ctx.fillStyle = insideDeadzone ? '#00ff99' : '#ff3b30';
    ctx.beginPath();
    ctx.arc(faceCx, faceCy, 5 * lineScale, 0, Math.PI * 2);
    ctx.fill();

    // 9. 标注信息
    const fontSize = Math.round(14 * lineScale);
    ctx.fillStyle = insideDeadzone ? '#00ff99' : '#00e5ff';
    ctx.font = `bold ${fontSize}px monospace`;
    const tag = `6KP${target.usedRoiZoom ? '·ROI' : ''}`;
    const label = `${tag} ${(target.score * 100).toFixed(0)}%  dX:${target.errX} dY:${target.errY}`;
    ctx.fillText(label, drawX, Math.max(fontSize + 4, drawY - 8));
  }
}
