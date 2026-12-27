/**
 * Project AURORA v2.5 — 离线全分辨率广角 + 远距智能 ROI 变焦人脸视觉引擎 (vision.js)
 *
 * 核心能力：
 *   1. 全分辨率最大视野模式（默认 'max' + 自动最小物理 zoom），榨干小米前摄广角 FOV；
 *   2. 远距智能 ROI 局部无损放大（专治 blaze_face_short_range 2~4.5 米远处小脸识别率低）：
 *      - 无人脸搜索时：全画幅未命中自动补跑一次中心 1.8× 局部放大扫描，把远处 7px 小脸放大到 13px+；
 *      - 锁定远处小脸后：自动切换为围绕人脸的 2.2× 跟踪 ROI 窗口（仅 1 次推理不掉帧），
 *        让远处小脸在模型输入层始终处于黄金尺寸，置信度暴涨且坐标精准反算回全画幅；
 *   3. 双眼+鼻尖关键点锚定 + 目标连续性粘性锁人 + 自适应速度平滑滤波。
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

const MAX_INFER_LONG_EDGE = 960;
const ROI_INFER_LONG_EDGE = 640;
const CENTER_DEADZONE_R_PX = 22; // 与 STM32 AURORA_CENTER_DEADZONE_R_PX (22 px) 1:1 同步
const FULL_ROI = { x: 0, y: 0, w: 1, h: 1 };

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

export class VisionEngine {
  constructor() {
    this.detector = null;
    this.stream = null;
    this.lastVideoTime = -1;
    this.lastInferTs = 0;
    this.delegate = 'CPU';
    this.actualWidth = 0;
    this.actualHeight = 0;
    this.actualFps = 0;

    // 复用离屏画布：支持全画幅降采样与远距局部 ROI 无损裁切放大
    this.inferCanvas = null;
    this.inferCtx = null;

    // 目标连续性与抗误检状态
    this.lastLock = null;       // { normCx, normCy, normW, normH, areaRatio, missedFrames }
    this.pendingFrames = 0;
    this.smoothNormCx = 0.5;
    this.smoothNormCy = 0.5;
    this.smoothInit = false;
  }

  resetTrackerState() {
    this.lastLock = null;
    this.pendingFrames = 0;
    this.smoothInit = false;
  }

  /**
   * 初始化本地 MediaPipe 人脸检测器（仅需调用一次）
   */
  async init() {
    if (this.detector) return;

    const vision = await FilesetResolver.forVisionTasks('./vendor/wasm');

    // 底层阈值设为 0.38 提升远距离召回，上层结合双帧确认与迟滞机制杜绝误检
    for (const delegate of ['CPU', 'GPU']) {
      try {
        this.detector = await FaceDetector.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: './vendor/models/blaze_face_short_range.tflite',
            delegate,
          },
          runningMode: 'VIDEO',
          minDetectionConfidence: 0.38,
          minSuppressionThreshold: 0.3,
        });
        this.delegate = delegate;
        return;
      } catch (err) {
        if (delegate === 'GPU') throw err;
      }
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

    videoEl.srcObject = this.stream;
    await new Promise((resolve) => {
      videoEl.onloadedmetadata = () => resolve();
    });
    await videoEl.play();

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

  /**
   * 关闭摄像头并释放硬件占用
   */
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
   * 将原视频的指定归一化区域 roi = { x, y, w, h } 裁切绘制到离屏画布并返回送检源
   */
  _prepareInferSource(videoEl, vw, vh, roi) {
    const isFull = roi.w >= 0.999 && roi.h >= 0.999;
    const sw = Math.max(1, roi.w * vw);
    const sh = Math.max(1, roi.h * vh);
    const longEdge = Math.max(sw, sh);

    if (isFull && longEdge <= 1280) {
      return { source: videoEl, iw: vw, ih: vh };
    }

    const capEdge = isFull ? MAX_INFER_LONG_EDGE : ROI_INFER_LONG_EDGE;
    const scale = longEdge > capEdge ? capEdge / longEdge : 1;
    const iw = Math.max(160, Math.round(sw * scale));
    const ih = Math.max(160, Math.round(sh * scale));

    if (!this.inferCanvas) {
      this.inferCanvas = document.createElement('canvas');
      this.inferCtx = this.inferCanvas.getContext('2d', { willReadFrequently: false });
    }
    if (this.inferCanvas.width !== iw || this.inferCanvas.height !== ih) {
      this.inferCanvas.width = iw;
      this.inferCanvas.height = ih;
    }

    const sx = roi.x * vw;
    const sy = roi.y * vh;
    this.inferCtx.drawImage(videoEl, sx, sy, sw, sh, 0, 0, iw, ih);
    return { source: this.inferCanvas, iw, ih };
  }

  /**
   * 在指定 ROI 区域跑一次 MediaPipe 推理，并将所有检测框与关键点精准反算回全画幅归一化坐标 [0..1]
   */
  _runDetectPass(videoEl, vw, vh, roi, minScore) {
    const { source, iw, ih } = this._prepareInferSource(videoEl, vw, vh, roi);
    const now = performance.now();
    const ts = Math.max(now, this.lastInferTs + 1);
    this.lastInferTs = ts;

    const result = this.detector.detectForVideo(source, ts);
    const shortSide = Math.min(vw, vh);
    const candidates = [];

    for (const d of result.detections || []) {
      const b = d.boundingBox;
      const score = d.categories?.[0]?.score ?? 0;
      if (!b || b.width <= 0 || b.height <= 0 || score < minScore) continue;

      // 局部归一化框 -> 全画幅归一化框 [0..1]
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

      // 按全画幅真实像素比例过滤（最小 2.0% 短边，支持 3.5~4.5 米远距识别）
      const fullPxW = normBox.w * vw;
      const fullPxH = normBox.h * vh;
      const ratio = fullPxW / Math.max(1, fullPxH);
      if (
        fullPxW / shortSide < 0.020 ||
        fullPxH / shortSide < 0.020 ||
        ratio < 0.45 ||
        ratio > 1.95
      ) {
        continue;
      }

      const anchor = this._extractFaceAnchor(d, iw, ih, roi, normBox);
      candidates.push({
        score,
        normBox,
        areaRatio: normBox.w * normBox.h,
        anchor,
      });
    }
    return candidates;
  }

  /**
   * 提取全画幅归一化人脸锚点（双眼中心 65% + 鼻尖 35%，缺失或越界则回退框中心）
   */
  _extractFaceAnchor(det, iw, ih, roi, normBox) {
    const boxCx = normBox.x + normBox.w * 0.5;
    const boxCy = normBox.y + normBox.h * 0.5;
    const kps = det.keypoints;

    if (!Array.isArray(kps) || kps.length < 3) {
      return { normCx: boxCx, normCy: boxCy, usedKeypoints: false, points: null };
    }

    const toFullNorm = (kp) => {
      if (!kp || typeof kp.x !== 'number' || typeof kp.y !== 'number') return null;
      const lx = kp.x > 1.5 ? kp.x / iw : kp.x;
      const ly = kp.y > 1.5 ? kp.y / ih : kp.y;
      if (!Number.isFinite(lx) || !Number.isFinite(ly)) return null;
      return {
        x: clamp(roi.x + lx * roi.w, 0, 1),
        y: clamp(roi.y + ly * roi.h, 0, 1),
      };
    };

    const rEye = toFullNorm(kps[0]);
    const lEye = toFullNorm(kps[1]);
    const nose = toFullNorm(kps[2]);
    if (!rEye || !lEye || !nose) {
      return { normCx: boxCx, normCy: boxCy, usedKeypoints: false, points: null };
    }

    const eyeMidX = (rEye.x + lEye.x) * 0.5;
    const eyeMidY = (rEye.y + lEye.y) * 0.5;
    const anchorX = eyeMidX * 0.65 + nose.x * 0.35;
    const anchorY = eyeMidY * 0.65 + nose.y * 0.35;

    const minX = normBox.x - normBox.w * 0.12;
    const maxX = normBox.x + normBox.w * 1.12;
    const minY = normBox.y - normBox.h * 0.12;
    const maxY = normBox.y + normBox.h * 1.12;
    if (anchorX < minX || anchorX > maxX || anchorY < minY || anchorY > maxY) {
      return { normCx: boxCx, normCy: boxCy, usedKeypoints: false, points: null };
    }

    return {
      normCx: clamp(anchorX, 0, 1),
      normCy: clamp(anchorY, 0, 1),
      usedKeypoints: true,
      points: [rEye, lEye, nose],
    };
  }

  /**
   * 计算围绕远距离小脸的局部放大 ROI 窗口（约 2.2× 放大）
   */
  _buildTrackRoi(lock) {
    const winW = clamp(Math.max(lock.normW * 3.8, 0.42), 0.38, 0.62);
    const winH = clamp(Math.max(lock.normH * 3.8, 0.42), 0.38, 0.62);
    return {
      x: clamp(lock.normCx - winW * 0.5, 0, 1 - winW),
      y: clamp(lock.normCy - winH * 0.5, 0, 1 - winH),
      w: winW,
      h: winH,
    };
  }

  /**
   * 对当前视频帧执行一次高精度 + 远距智能 ROI 放大检测，输出 640×480 虚拟坐标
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
    const minScore = isLocked ? 0.38 : 0.48;

    let candidates = [];
    let usedRoiZoom = false;
    let activeRoi = FULL_ROI;

    // 策略 A：若当前已锁定远距离小脸（宽或高 < 14%），优先直接跑 2.2× 局部 ROI 跟踪（单次推理高帧率！）
    const isSmallLocked =
      isLocked &&
      Math.max(this.lastLock.normW, this.lastLock.normH) < 0.14 &&
      this.lastLock.missedFrames <= 4;

    if (isSmallLocked) {
      activeRoi = this._buildTrackRoi(this.lastLock);
      candidates = this._runDetectPass(videoEl, vw, vh, activeRoi, minScore);
      if (candidates.length > 0) {
        usedRoiZoom = true;
      } else {
        // 局部窗口丢了，立刻退回全画幅兜底扫一遍
        activeRoi = FULL_ROI;
        candidates = this._runDetectPass(videoEl, vw, vh, FULL_ROI, minScore);
      }
    } else {
      // 策略 B：先跑全画幅（覆盖近处与边缘）
      candidates = this._runDetectPass(videoEl, vw, vh, FULL_ROI, minScore);
      // 若全画幅没找到人，自动补跑一次中心 1.8× 局部放大（专门捞出 3~4.5 米远处小脸）
      if (candidates.length === 0) {
        activeRoi = { x: 0.22, y: 0.22, w: 0.56, h: 0.56 };
        candidates = this._runDetectPass(videoEl, vw, vh, activeRoi, minScore);
        if (candidates.length > 0) {
          usedRoiZoom = true;
        }
      }
    }

    const inferMs = performance.now() - t0;

    if (candidates.length === 0) {
      this.pendingFrames = 0;
      if (this.lastLock) {
        this.lastLock.missedFrames += 1;
        if (this.lastLock.missedFrames > 10) {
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
        videoWidth: vw,
        videoHeight: vh,
      };
    }

    let best = null;
    let bestScore = -1;
    for (const c of candidates) {
      let rank = c.areaRatio;
      if (this.lastLock) {
        const dx = c.anchor.normCx - this.lastLock.normCx;
        const dy = c.anchor.normCy - this.lastLock.normCy;
        const dist = Math.hypot(dx, dy);
        const proximityBonus = 1.0 + 2.0 * Math.exp(-(dist * dist) / 0.04);
        rank = c.areaRatio * proximityBonus;
      }
      if (rank > bestScore) {
        bestScore = rank;
        best = c;
      }
    }

    // 未锁定时，若置信度 < 0.60 需连续 2 帧确认才锁人，杜绝远距杂物单帧误检
    if (!this.lastLock && best.score < 0.60) {
      this.pendingFrames += 1;
      if (this.pendingFrames < 2) {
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
          videoWidth: vw,
          videoHeight: vh,
        };
      }
    }
    this.pendingFrames = 0;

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
      const dynAlpha = clamp(0.32 + (moveDist / 0.035) * 0.56, 0.32, 0.88);
      this.smoothNormCx += dynAlpha * (targetNormCx - this.smoothNormCx);
      this.smoothNormCy += dynAlpha * (targetNormCy - this.smoothNormCy);
    }

    // 真实屏幕几何等比圆判定（横竖屏均为正圆，不拉伸成椭圆）
    const dxPx = (this.smoothNormCx - 0.5) * vw;
    const dyPx = (this.smoothNormCy - 0.5) * vh;
    const circleR = (CENTER_DEADZONE_R_PX / VIRTUAL_HEIGHT) * Math.min(vw, vh);
    const insideDeadzone = Math.hypot(dxPx, dyPx) <= circleR;

    const cx = insideDeadzone
      ? CENTER_X
      : Math.round(clamp(this.smoothNormCx, 0, 1) * VIRTUAL_WIDTH);
    const cy = insideDeadzone
      ? CENTER_Y
      : Math.round(clamp(this.smoothNormCy, 0, 1) * VIRTUAL_HEIGHT);
    const boxW = Math.round(best.normBox.w * VIRTUAL_WIDTH);
    const boxH = Math.round(best.normBox.h * VIRTUAL_HEIGHT);

    return {
      valid: true,
      cx,
      cy,
      boxW,
      boxH,
      errX: cx - CENTER_X,
      errY: cy - CENTER_Y,
      score: best.score,
      inferMs,
      normBox: best.normBox,
      anchorNorm: { x: this.smoothNormCx, y: this.smoothNormCy },
      keypoints: best.anchor.points,
      usedKeypoints: best.anchor.usedKeypoints,
      usedRoiZoom,
      activeRoi: usedRoiZoom ? activeRoi : null,
      insideDeadzone,
      videoWidth: vw,
      videoHeight: vh,
    };
  }

  /**
   * 在叠加层 <canvas> 上按比例绘制准星、远距 ROI 框、人脸框、眼鼻关键点与偏移向量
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
    // 统一按画布短边算正圆半径，横屏和竖屏都是标准正圆
    const dzR = (CENTER_DEADZONE_R_PX / VIRTUAL_HEIGHT) * Math.min(cw, ch);
    const insideDeadzone = Boolean(target && target.valid && target.insideDeadzone);

    // 1. 中心绿色十字准星 + 正圆静默区（横/竖屏均为正圆，圆内舵机静止不移动）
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

    // 2. 若当前激活了远距 2.2× ROI 局部变焦，画淡虚线框直观提示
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

    // 5. 偏移连线（仅在超出中心静默圆时绘制，圆内保持干净）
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

    // 7. 眼鼻关键点
    if (Array.isArray(target.keypoints)) {
      ctx.fillStyle = 'rgba(86, 211, 100, 0.9)';
      for (const kp of target.keypoints) {
        const kx = (mirror ? 1 - kp.x : kp.x) * cw;
        const ky = kp.y * ch;
        ctx.beginPath();
        ctx.arc(kx, ky, 3.2 * lineScale, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 8. 锚点圆点（圆内亮绿表示静默锁稳，圆外亮红表示正在追踪）
    ctx.fillStyle = insideDeadzone ? '#00ff99' : '#ff3b30';
    ctx.beginPath();
    ctx.arc(faceCx, faceCy, 5 * lineScale, 0, Math.PI * 2);
    ctx.fill();

    // 9. 标注信息
    const fontSize = Math.round(14 * lineScale);
    ctx.fillStyle = '#00e5ff';
    ctx.font = `bold ${fontSize}px monospace`;
    const tag = `${target.usedKeypoints ? 'KP' : 'BOX'}${target.usedRoiZoom ? '·ROI' : ''}`;
    const label = `${tag} ${(target.score * 100).toFixed(0)}%  dX:${target.errX} dY:${target.errY}`;
    ctx.fillText(label, drawX, Math.max(fontSize + 4, drawY - 8));
  }
}
