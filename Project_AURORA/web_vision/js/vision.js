/**
 * Project AURORA v2.2 — 离线视觉检测模块 (vision.js)
 *
 * 职责：
 *   1. 从本地 ./vendor/ 加载 MediaPipe FaceDetector（100% 离线，不依赖 VPN）
 *   2. 管理手机/电脑摄像头开关与前后摄切换
 *   3. 每帧识别画面中“面积最大”的人脸，映射到 640×480 虚拟坐标系
 *   4. 在 <canvas> 上绘制中心准星、人脸框与偏移连线
 */

import { FaceDetector, FilesetResolver } from '../vendor/vision_bundle.mjs';
import {
  VIRTUAL_WIDTH,
  VIRTUAL_HEIGHT,
  CENTER_X,
  CENTER_Y,
} from './protocol.js';

export class VisionEngine {
  constructor() {
    this.detector = null;
    this.stream = null;
    this.lastVideoTime = -1;
    this.delegate = 'GPU';
  }

  /**
   * 初始化本地 MediaPipe 人脸检测器（仅需调用一次）
   */
  async init() {
    if (this.detector) return;

    const vision = await FilesetResolver.forVisionTasks('./vendor/wasm');

    // 优先使用 CPU (WASM SIMD)：避开部分 Android Adreno GPU 的 WebGL 纹理兼容问题，
    // 在骁龙 8 Elite / 现代电脑上依然能跑出 5~10ms 高帧率；若失败再回退 GPU
    for (const delegate of ['CPU', 'GPU']) {
      try {
        this.detector = await FaceDetector.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath: './vendor/models/blaze_face_short_range.tflite',
            delegate,
          },
          runningMode: 'VIDEO',
          minDetectionConfidence: 0.60,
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
   * 打开摄像头并绑定到 <video> 元素
   * @param {HTMLVideoElement} videoEl
   * @param {'user' | 'environment'} facingMode - 'user'=前置, 'environment'=后置
   */
  async startCamera(videoEl, facingMode = 'user') {
    this.stopCamera(videoEl);

    this.stream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: { ideal: facingMode },
        width: { ideal: 640 },
        height: { ideal: 480 },
      },
      audio: false,
    });

    videoEl.srcObject = this.stream;
    await new Promise((resolve) => {
      videoEl.onloadedmetadata = () => resolve();
    });
    await videoEl.play();
    this.lastVideoTime = -1;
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
  }

  /**
   * 对当前视频帧执行一次人脸检测，并输出 640×480 虚拟坐标
   *
   * @param {HTMLVideoElement} videoEl
   * @param {boolean} mirror - 是否处于水平镜像模式
   * @returns {object | null} 若当前视频帧未更新则返回 null
   */
  detectFrame(videoEl, mirror = true) {
    if (!this.detector || videoEl.readyState < 2 || videoEl.videoWidth === 0) {
      return null;
    }
    if (videoEl.currentTime === this.lastVideoTime) {
      return null; // 同一帧画面不重复推理，节省电量
    }
    this.lastVideoTime = videoEl.currentTime;

    const t0 = performance.now();
    const result = this.detector.detectForVideo(videoEl, t0);
    const inferMs = performance.now() - t0;

    const vw = videoEl.videoWidth;
    const vh = videoEl.videoHeight;
    // 过滤明显误检：排除过小噪点（< 8% 画面）与极端长宽比的非人脸物体
    const detections = (result.detections || []).filter((d) => {
      const b = d.boundingBox;
      if (!b || b.width <= 0 || b.height <= 0) return false;
      const ratio = b.width / b.height;
      return b.width / vw >= 0.08 && b.height / vh >= 0.08 && ratio >= 0.55 && ratio <= 1.6;
    });

    // 无人脸：返回安全默认状态
    if (detections.length === 0) {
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
        rawBox: null,
      };
    }

    // 多人入镜时，自动锁定画面中“面积最大”（离镜头最近）的人脸
    let best = detections[0];
    let bestArea = best.boundingBox.width * best.boundingBox.height;
    for (let i = 1; i < detections.length; i++) {
      const b = detections[i].boundingBox;
      const area = b.width * b.height;
      if (area > bestArea) {
        best = detections[i];
        bestArea = area;
      }
    }

    const box = best.boundingBox;
    const score = best.categories?.[0]?.score ?? 0;

    // 1) 先把真实视频像素归一化到 0.0 ~ 1.0
    let normCx = (box.originX + box.width / 2) / vw;
    const normCy = (box.originY + box.height / 2) / vh;
    const normW = box.width / vw;
    const normH = box.height / vh;

    // 2) 若开启镜像，则水平翻转 X 方向（让坐标与画面左右保持一致）
    if (mirror) {
      normCx = 1 - normCx;
    }

    // 3) 统一映射到 640×480 虚拟坐标系
    const cx = Math.round(normCx * VIRTUAL_WIDTH);
    const cy = Math.round(normCy * VIRTUAL_HEIGHT);
    const boxW = Math.round(normW * VIRTUAL_WIDTH);
    const boxH = Math.round(normH * VIRTUAL_HEIGHT);

    return {
      valid: true,
      cx,
      cy,
      boxW,
      boxH,
      errX: cx - CENTER_X,
      errY: cy - CENTER_Y,
      score,
      inferMs,
      rawBox: box,
    };
  }

  /**
   * 在叠加层 <canvas> 上绘制中心十字准星、人脸框与偏移向量
   */
  drawOverlay(canvasEl, videoEl, target, mirror = true) {
    const vw = videoEl.videoWidth;
    const vh = videoEl.videoHeight;
    if (!vw || !vh) return;

    if (canvasEl.width !== vw || canvasEl.height !== vh) {
      canvasEl.width = vw;
      canvasEl.height = vh;
    }

    const ctx = canvasEl.getContext('2d');
    ctx.clearRect(0, 0, vw, vh);

    // 1. 绘制画面正中绿色十字准星
    const midX = vw / 2;
    const midY = vh / 2;
    ctx.strokeStyle = 'rgba(0, 255, 160, 0.75)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(midX - 18, midY);
    ctx.lineTo(midX + 18, midY);
    ctx.moveTo(midX, midY - 18);
    ctx.lineTo(midX, midY + 18);
    ctx.stroke();

    if (!target || !target.valid || !target.rawBox) return;

    // 2. 计算人脸框在画布上的位置（镜像模式下水平翻转 X）
    const b = target.rawBox;
    const drawX = mirror ? vw - b.originX - b.width : b.originX;
    const drawY = b.originY;
    const faceCx = drawX + b.width / 2;
    const faceCy = drawY + b.height / 2;

    // 3. 绘制误差偏移连线（中心 -> 人脸中心）
    ctx.strokeStyle = '#ffaa00';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(midX, midY);
    ctx.lineTo(faceCx, faceCy);
    ctx.stroke();

    // 4. 绘制人脸框与中心红点
    ctx.strokeStyle = '#00e5ff';
    ctx.lineWidth = 3;
    ctx.strokeRect(drawX, drawY, b.width, b.height);

    ctx.fillStyle = '#ff3b30';
    ctx.beginPath();
    ctx.arc(faceCx, faceCy, 5, 0, Math.PI * 2);
    ctx.fill();

    // 5. 框上方标注置信度与误差
    ctx.fillStyle = '#00e5ff';
    ctx.font = 'bold 14px monospace';
    const label = `FACE ${(target.score * 100).toFixed(0)}%  dX:${target.errX} dY:${target.errY}`;
    ctx.fillText(label, drawX, Math.max(18, drawY - 8));
  }
}
