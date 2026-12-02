"""
Project AURORA v2.2 — Python 协议模块单元测试 (test_protocol.py)

运行方式（在 aurora 虚拟环境下）：
    python Project_AURORA/analytics/test_protocol.py
"""

from protocol import (
    crc8_maxim,
    format_hex,
    pack_vision_frame,
    parse_vision_frame,
)


def run_tests() -> None:
    # 1. 验证 CRC-8/MAXIM 国际标准测试向量："123456789" -> 0xA1
    std_crc = crc8_maxim(b"123456789")
    assert std_crc == 0xA1, f"Expected 0xA1, got 0x{std_crc:02X}"
    print('[PASS] Test 1: CRC-8/MAXIM standard vector "123456789" == 0xA1')

    # 2. 验证中心锁定帧 (320, 240, 120, 120) 打包与解包，并核对小端字节序
    frame = pack_vision_frame(valid=True, cx=320, cy=240, box_w=120, box_h=120)
    print("       Center frame HEX:", format_hex(frame))
    assert frame[3] == 0x40 and frame[4] == 0x01, "CX=320 must be little-endian 40 01"

    res = parse_vision_frame(frame)
    assert res.ok and res.data is not None
    assert res.data.valid is True
    assert (res.data.cx, res.data.cy) == (320, 240)
    assert (res.data.box_w, res.data.box_h) == (120, 120)
    assert (res.data.err_x, res.data.err_y) == (0, 0)
    print("[PASS] Test 2: Pack & parse center target (320, 240) with little-endian check")

    # 3. 验证无人脸时强制归中且清零宽高
    empty = pack_vision_frame(valid=False, cx=500, cy=100, box_w=80, box_h=80)
    res_empty = parse_vision_frame(empty)
    assert res_empty.ok and res_empty.data is not None
    assert res_empty.data.valid is False
    assert (res_empty.data.cx, res_empty.data.cy) == (320, 240)
    assert (res_empty.data.box_w, res_empty.data.box_h) == (0, 0)
    print("[PASS] Test 3: Lost target safely resets to center (320, 240)")

    # 4. 验证抗干扰：篡改 1 bit 必须被 CRC 拦截；篡改帧尾必须被帧尾检查拦截
    corrupted = bytearray(frame)
    corrupted[3] ^= 0x01
    res_bad_crc = parse_vision_frame(corrupted)
    assert not res_bad_crc.ok and res_bad_crc.error and "CRC mismatch" in res_bad_crc.error
    print("[PASS] Test 4: Single-bit corruption rejected:", res_bad_crc.error)

    bad_tail = bytearray(frame)
    bad_tail[12] = 0x0E
    res_bad_tail = parse_vision_frame(bad_tail)
    assert not res_bad_tail.ok and res_bad_tail.error and "Invalid tail" in res_bad_tail.error
    print("[PASS] Test 5: Corrupted tail rejected before CRC:", res_bad_tail.error)

    print("\nAll Python protocol tests passed!")


if __name__ == "__main__":
    run_tests()
