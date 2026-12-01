/**
 * 协议模块单元测试（直接用 Node 运行：node Project_AURORA/web_vision/test_protocol.mjs）
 */
import assert from 'node:assert/strict';
import {
  crc8Maxim,
  packVisionFrame,
  parseVisionFrame,
  formatHex,
} from './js/protocol.js';

// 1. 验证 CRC-8/MAXIM 国际标准测试向量："123456789" -> 0xA1
const stdInput = new TextEncoder().encode('123456789');
const stdCrc = crc8Maxim(stdInput);
assert.equal(stdCrc, 0xA1, `Expected 0xA1, got 0x${stdCrc.toString(16)}`);
console.log('[PASS] Test 1: CRC-8/MAXIM standard vector "123456789" === 0xA1');

// 2. 验证正常锁定人脸的打包与反向解码
const frame = packVisionFrame({ valid: true, cx: 320, cy: 240, boxW: 120, boxH: 120 });
console.log('       Center frame HEX:', formatHex(frame));
const parsed = parseVisionFrame(frame);
assert.equal(parsed.ok, true);
assert.deepEqual(parsed.data, {
  valid: true,
  cx: 320,
  cy: 240,
  boxW: 120,
  boxH: 120,
  errX: 0,
  errY: 0,
  crc8: frame[11],
});
console.log('[PASS] Test 2: Pack & parse center target (320, 240)');

// 3. 验证未检测到人脸时的默认安全值
const emptyFrame = packVisionFrame({ valid: false, cx: 500, cy: 100, boxW: 80, boxH: 80 });
const parsedEmpty = parseVisionFrame(emptyFrame);
assert.equal(parsedEmpty.ok, true);
assert.equal(parsedEmpty.data.valid, false);
assert.equal(parsedEmpty.data.cx, 320);
assert.equal(parsedEmpty.data.cy, 240);
assert.equal(parsedEmpty.data.boxW, 0);
console.log('[PASS] Test 3: Lost target safely resets to center (320, 240) with valid=false');

// 4. 验证抗干扰能力：人为篡改 1 bit 后必须被 CRC 拦截
const corrupted = new Uint8Array(frame);
corrupted[3] ^= 0x01; // 翻转 CX 低字节的最低 1 位
const parsedBad = parseVisionFrame(corrupted);
assert.equal(parsedBad.ok, false);
assert.match(parsedBad.error, /CRC mismatch/);
console.log('[PASS] Test 4: Single-bit corruption detected and rejected:', parsedBad.error);

console.log('\nAll protocol tests passed!');
