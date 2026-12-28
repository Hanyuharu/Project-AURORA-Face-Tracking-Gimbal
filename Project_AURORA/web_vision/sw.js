/**
 * Project AURORA v2.2 — PWA 离线缓存 Service Worker (sw.js)
 *
 * 策略：
 *   - 安装时预缓存全部网页代码 + 本地 MediaPipe WASM 与人脸模型
 *   - vendor/ 大体积二进制走 Cache-First（秒开、零流量）
 *   - 网页/JS 代码走 Network-First + 断网回退缓存（开发调试改代码立即生效，断网也能离线启动）
 */

const CACHE_NAME = 'aurora-vision-v15';

const PRECACHE_ASSETS = [
  './',
  './index.html',
  './style.css',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png',
  './js/app.js',
  './js/protocol.js',
  './js/vision.js',
  './js/ble.js',
  './vendor/vision_bundle.mjs',
  './vendor/wasm/vision_wasm_internal.js',
  './vendor/wasm/vision_wasm_internal.wasm',
  './vendor/models/blaze_face_short_range.tflite',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((oldKey) => caches.delete(oldKey))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;

  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;

  // vendor/ 下的 WASM 和模型文件体积大且不变，优先直接读本地缓存
  if (url.pathname.includes('/vendor/')) {
    event.respondWith(
      caches.match(event.request).then(
        (cached) =>
          cached ||
          fetch(event.request).then((res) => {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(event.request, copy));
            return res;
          })
      )
    );
    return;
  }

  // 网页与业务脚本：有网强制向服务器校验最新（跳过磁盘旧缓存），断网/脱离电脑时无缝读缓存
  event.respondWith(
    fetch(event.request, { cache: 'no-cache' })
      .then((res) => {
        const copy = res.clone();
        caches.open(CACHE_NAME).then((c) => c.put(event.request, copy));
        return res;
      })
      .catch(async () => {
        const cached = await caches.match(event.request, { ignoreSearch: true });
        if (cached) return cached;
        if (event.request.mode === 'navigate') {
          return caches.match('./index.html');
        }
        return Response.error();
      })
  );
});
