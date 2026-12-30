"""
Project AURORA — STM32 50 Hz 串口遥测采集脚本 (record_telemetry.py)

支持自动识别两种固件遥测模式（无需手动切换脚本）：
  1. JustFloat 模式（当前固件默认，36 字节二进制帧：8 float32 + 00 00 80 7F）
     字段：filt_err_x, filt_err_y, yaw_deg, pitch_deg, pid_out_x, pid_out_y, current_ma, fsm_state
  2. CSV 模式（AURORA_TELEMETRY_MODE_CSV，11 列文本行）
     字段：timestamp_ms, fsm_state, target_valid, cx, cy, err_x, err_y, yaw_deg, pitch_deg, current_ma, power_mw

使用示例（在 aurora 虚拟环境下）：
  # 自动识别 COM 口与协议，录制 10 秒并保存到 analytics/output/raw/
  python Project_AURORA/analytics/record_telemetry.py --duration 10 --label test_run

  # 手动按 Ctrl+C 停止录制（适合完整跟拍工况）
  python Project_AURORA/analytics/record_telemetry.py --port COM3 --label track_walk
"""

from __future__ import annotations

import argparse
import csv
import math
import struct
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import serial
import serial.tools.list_ports

JUSTFLOAT_TAIL = b"\x00\x00\x80\x7f"
JUSTFLOAT_FRAME_LEN = 36  # 8 * 4B float32 + 4B tail
DEFAULT_SERVO_VOLT = 6.0

FSM_NAMES = {
    0: "IDLE",
    1: "SEARCH",
    2: "TRACK",
    3: "PREDICT",
    4: "PROTECT",
}

JUSTFLOAT_CSV_HEADER = [
    "timestamp_ms",
    "t_s",
    "fsm_state",
    "fsm_name",
    "filt_err_x",
    "filt_err_y",
    "yaw_deg",
    "pitch_deg",
    "pid_out_x",
    "pid_out_y",
    "current_ma",
    "power_mw",
    "source_mode",
]

STM32_CSV_HEADER = [
    "timestamp_ms",
    "t_s",
    "fsm_state",
    "fsm_name",
    "target_valid",
    "cx",
    "cy",
    "err_x",
    "err_y",
    "yaw_deg",
    "pitch_deg",
    "current_ma",
    "power_mw",
    "source_mode",
]


def auto_detect_port(preferred: Optional[str] = None) -> str:
    """优先使用指定端口；否则自动寻找 CH340/CP210x/FTDI USB-TTL 串口。"""
    if preferred:
        return preferred

    ports = list(serial.tools.list_ports.comports())
    if not ports:
        raise RuntimeError("未检测到任何串口设备，请检查 USB 转 TTL 是否已插好并安装驱动。")

    keywords = ("CH340", "CP210", "USB-SERIAL", "FTDI", "UART", "TTL")
    for p in ports:
        desc = f"{p.description} {p.hwid}".upper()
        if any(k in desc for k in keywords):
            return p.device
    return ports[0].device


def detect_protocol_mode(ser: serial.Serial, probe_sec: float = 1.5) -> tuple[str, bytes]:
    """嗅探串口数据流，自动判定是 JustFloat 二进制帧还是 CSV 文本行。"""
    buf = bytearray()
    deadline = time.perf_counter() + probe_sec
    while time.perf_counter() < deadline:
        chunk = ser.read(ser.in_waiting or 1)
        if chunk:
            buf.extend(chunk)
            if len(buf) >= 256:
                break

    if not buf:
        raise RuntimeError(
            "串口已打开，但在探测时间内未收到任何字节！\n"
            "请检查：\n"
            "  1. STM32 是否已上电运行（PC13 蓝灯 1 Hz 闪烁）；\n"
            "  2. USB-TTL 的 RXD 是否接在 STM32 PA2 (USART2_TX)，且已共地 GND；\n"
            "  3. 波特率是否匹配（默认 115200）。"
        )

    # 1) 检查是否包含 JustFloat 帧尾 (00 00 80 7F)
    tail_idx = buf.find(JUSTFLOAT_TAIL)
    if tail_idx != -1:
        return "justfloat", bytes(buf)

    # 2) 检查是否是合法的 11 列 CSV 文本行
    try:
        text = buf.decode("ascii", errors="ignore")
        for line in text.splitlines():
            parts = line.strip().split(",")
            if len(parts) == 11:
                int(parts[0])
                int(parts[1])
                float(parts[7])
                return "csv", bytes(buf)
    except ValueError:
        pass

    raise RuntimeError(
        f"收到 {len(buf)} 字节数据，但既不是 JustFloat 帧也不是 11 列 CSV。\n"
        f"前 32 字节 Hex: {buf[:32].hex(' ')}\n"
        "请确认波特率为 115200 且 RXD/GND 接触良好。"
    )


def _is_valid_justfloat_sample(vals: tuple[float, ...]) -> bool:
    if any(not math.isfinite(v) for v in vals):
        return False
    # 合理物理边界过滤，避免同步阶段误把随机字节当成帧
    err_x, err_y, yaw, pitch, _px, _py, cur_ma, fsm = vals
    if abs(err_x) > 1000.0 or abs(err_y) > 1000.0:
        return False
    if yaw < -30.0 or yaw > 360.0 or pitch < -180.0 or pitch > 180.0:
        return False
    if abs(cur_ma) > 20000.0:
        return False
    if fsm < -0.1 or fsm > 10.1:
        return False
    return True


def record_telemetry(
    port: Optional[str],
    baud: int,
    mode: str,
    duration: float,
    output_path: Path,
    servo_voltage: float = DEFAULT_SERVO_VOLT,
) -> dict:
    resolved_port = auto_detect_port(port)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[AURORA] 正在打开串口 {resolved_port} @ {baud} bps ...")
    ser = serial.Serial(resolved_port, baudrate=baud, timeout=0.1)
    try:
        ser.reset_input_buffer()
        if mode == "auto":
            detected_mode, _ = detect_protocol_mode(ser, probe_sec=2.0)
            mode = detected_mode
            print(f"[AURORA] 自动识别遥测协议: {mode.upper()}")
        else:
            print(f"[AURORA] 使用指定遥测协议: {mode.upper()}")

        # 清空探测阶段积压在串口缓存中的旧字节，并同步到下一帧边界后再起表
        ser.reset_input_buffer()
        sync_buf = bytearray()
        sync_deadline = time.perf_counter() + 1.0
        while time.perf_counter() < sync_deadline:
            chunk = ser.read(ser.in_waiting or 1)
            if not chunk:
                continue
            sync_buf.extend(chunk)
            if mode == "justfloat":
                pos = sync_buf.rfind(JUSTFLOAT_TAIL)
                if pos != -1:
                    del sync_buf[: pos + 4]
                    break
            else:
                pos = sync_buf.rfind(b"\n")
                if pos != -1:
                    del sync_buf[: pos + 1]
                    break

        header = JUSTFLOAT_CSV_HEADER if mode == "justfloat" else STM32_CSV_HEADER
        start_perf = time.perf_counter()
        last_print = start_perf
        prev_stm32_ts: Optional[int] = None
        acc_stm32_ms: float = 0.0
        frame_count = 0
        bad_frames = 0
        latest_summary = ""

        buf = sync_buf

        dur_hint = f"{duration:.1f} 秒" if duration > 0 else "持续录制（按 Ctrl+C 结束）"
        print(f"[AURORA] 开始采集 -> {output_path} ({dur_hint})")

        with output_path.open("w", newline="", encoding="utf-8", buffering=1) as f:
            writer = csv.writer(f)
            writer.writerow(header)
            f.flush()

            while True:
                now = time.perf_counter()
                elapsed = now - start_perf
                if duration > 0 and elapsed >= duration:
                    break

                chunk = ser.read(ser.in_waiting or 1)
                if chunk:
                    buf.extend(chunk)

                if mode == "justfloat":
                    while True:
                        idx = buf.find(JUSTFLOAT_TAIL)
                        if idx == -1:
                            # 防止无帧尾时缓冲区无限膨胀
                            if len(buf) > 4096:
                                del buf[:-JUSTFLOAT_FRAME_LEN]
                            break

                        frame_end = idx + 4
                        if idx < 32:
                            # 残缺头部帧，丢弃直到当前帧尾之后
                            del buf[:frame_end]
                            bad_frames += 1
                            continue

                        payload = bytes(buf[idx - 32 : idx])
                        del buf[:frame_end]
                        vals = struct.unpack("<8f", payload)
                        if not _is_valid_justfloat_sample(vals):
                            bad_frames += 1
                            continue

                        err_x, err_y, yaw, pitch, pid_x, pid_y, cur_ma, fsm_f = vals
                        fsm_int = int(round(fsm_f))
                        fsm_name = FSM_NAMES.get(fsm_int, f"UNK_{fsm_int}")
                        t_s = time.perf_counter() - start_perf
                        ts_ms = int(round(t_s * 1000.0))
                        est_pwr_mw = cur_ma * servo_voltage

                        writer.writerow([
                            ts_ms,
                            f"{t_s:.4f}",
                            fsm_int,
                            fsm_name,
                            f"{err_x:.3f}",
                            f"{err_y:.3f}",
                            f"{yaw:.3f}",
                            f"{pitch:.3f}",
                            f"{pid_x:.4f}",
                            f"{pid_y:.4f}",
                            f"{cur_ma:.2f}",
                            f"{est_pwr_mw:.2f}",
                            "justfloat",
                        ])
                        frame_count += 1
                        latest_summary = (
                            f"FSM={fsm_name:<7s} | Err=({err_x:+6.1f},{err_y:+6.1f})px | "
                            f"Yaw={yaw:6.2f}° Pitch={pitch:+6.2f}° | I={cur_ma:6.1f}mA (~{est_pwr_mw/1000:.2f}W)"
                        )
                else:
                    # CSV 模式：按 \n 切行
                    while True:
                        nl = buf.find(b"\n")
                        if nl == -1:
                            if len(buf) > 4096:
                                buf.clear()
                            break
                        raw_line = bytes(buf[:nl]).decode("ascii", errors="ignore").strip()
                        del buf[: nl + 1]
                        if not raw_line:
                            continue
                        parts = raw_line.split(",")
                        if len(parts) != 11:
                            bad_frames += 1
                            continue
                        try:
                            ts_ms = int(parts[0])
                            fsm_int = int(parts[1])
                            valid = int(parts[2])
                            cx = int(parts[3])
                            cy = int(parts[4])
                            err_x = int(parts[5])
                            err_y = int(parts[6])
                            yaw = float(parts[7])
                            pitch = float(parts[8])
                            cur_ma = float(parts[9])
                            pwr_mw = float(parts[10])
                        except ValueError:
                            bad_frames += 1
                            continue

                        if prev_stm32_ts is None:
                            acc_stm32_ms = 0.0
                        else:
                            delta_ms = ts_ms - prev_stm32_ts
                            if 0 <= delta_ms <= 5000:
                                acc_stm32_ms += float(delta_ms)
                            else:
                                # STM32 热复位导致 HAL_GetTick() 归零：用宿主机单调时钟补齐复位间隙，保持时间轴严格递增
                                acc_stm32_ms = (time.perf_counter() - start_perf) * 1000.0
                        prev_stm32_ts = ts_ms
                        t_s = acc_stm32_ms / 1000.0
                        fsm_name = FSM_NAMES.get(fsm_int, f"UNK_{fsm_int}")

                        writer.writerow([
                            ts_ms,
                            f"{t_s:.4f}",
                            fsm_int,
                            fsm_name,
                            valid,
                            cx,
                            cy,
                            err_x,
                            err_y,
                            f"{yaw:.2f}",
                            f"{pitch:.2f}",
                            f"{cur_ma:.2f}",
                            f"{pwr_mw:.2f}",
                            "csv",
                        ])
                        frame_count += 1
                        latest_summary = (
                            f"FSM={fsm_name:<7s} | V={valid} Err=({err_x:+4d},{err_y:+4d})px | "
                            f"Yaw={yaw:6.1f}° Pitch={pitch:+5.1f}° | I={cur_ma:6.1f}mA P={pwr_mw/1000:.2f}W"
                        )

                if now - last_print >= 0.5 and frame_count > 0:
                    hz = frame_count / max(elapsed, 1e-3)
                    print(f"  [{elapsed:5.1f}s | {frame_count:5d} 帧 | {hz:4.1f} Hz] {latest_summary}")
                    f.flush()
                    last_print = now

    except KeyboardInterrupt:
        print("\n[AURORA] 收到 Ctrl+C，停止录制并安全落盘...")
    finally:
        ser.close()

    total_elapsed = max(time.perf_counter() - start_perf, 1e-6)
    avg_hz = frame_count / total_elapsed
    print(
        f"[AURORA] 采集完成：{frame_count} 帧（丢弃残帧 {bad_frames}），"
        f"耗时 {total_elapsed:.2f} s，平均速率 {avg_hz:.2f} Hz -> {output_path}"
    )
    return {
        "port": resolved_port,
        "mode": mode,
        "frames": frame_count,
        "bad_frames": bad_frames,
        "duration_s": total_elapsed,
        "avg_hz": avg_hz,
        "output_path": str(output_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Project AURORA STM32 50 Hz 串口遥测录制工具")
    parser.add_argument("--port", default=None, help="串口号（如 COM3）；留空则自动识别 CH340/CP2102")
    parser.add_argument("--baud", type=int, default=115200, help="波特率（默认 115200）")
    parser.add_argument(
        "--mode",
        choices=["auto", "justfloat", "csv"],
        default="auto",
        help="遥测协议模式（默认 auto 自动识别）",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="录制时长（秒）；设为 0 表示持续录制直到 Ctrl+C（默认 10 秒）",
    )
    parser.add_argument("--label", default="session", help="工况标签，用于生成文件名（如 track_walk）")
    parser.add_argument("--out", default=None, help="自定义输出 CSV 路径（优先级高于 --label）")
    parser.add_argument(
        "--servo-voltage",
        type=float,
        default=DEFAULT_SERVO_VOLT,
        help="JustFloat 模式下估算功率所用的舵机母线电压 (V)，默认 6.0V",
    )
    args = parser.parse_args()

    if args.out:
        out_path = Path(args.out)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_label = "".join(c if (c.isalnum() or c in "-_") else "_" for c in args.label)
        out_dir = Path(__file__).resolve().parent / "output" / "raw"
        out_path = out_dir / f"{ts}_{safe_label}.csv"

    try:
        record_telemetry(
            port=args.port,
            baud=args.baud,
            mode=args.mode,
            duration=args.duration,
            output_path=out_path,
            servo_voltage=args.servo_voltage,
        )
        return 0
    except Exception as exc:
        print(f"[AURORA ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
