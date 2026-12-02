"""
Project AURORA v2.2 — 网页人脸识别 <-> Python 虚拟云台 50 Hz 实时联调桥 (live_sim_bridge.py)

零外部依赖（仅用 Python 标准库 http.server + threading），同时完成两件事：
  1. 托管 Project_AURORA/web_vision/ 网页（替代 python -m http.server 8000）；
  2. 后台独立线程以严格 50 Hz (20 ms) 运行 AuroraController + VirtualGimbalPlant，
     实时接收网页发来的 13 字节二进制帧，走真实 CRC-8/MAXIM 校验并反馈虚拟云台角度与状态机。

启动方式（在 aurora 虚拟环境下）：
    python Project_AURORA/analytics/live_sim_bridge.py
然后在电脑 Chrome 打开：
    http://127.0.0.1:8000
"""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

from gimbal_sim import (
    AuroraController,
    FsmConfig,
    FsmState,
    GimbalPlantConfig,
    PidConfig,
    VirtualGimbalPlant,
)
from protocol import (
    CENTER_X,
    CENTER_Y,
    VIRTUAL_HEIGHT,
    VIRTUAL_WIDTH,
    VisionTarget,
    parse_vision_frame,
)

HOST = "127.0.0.1"
PORT = 8000
WEB_DIR = Path(__file__).resolve().parent.parent / "web_vision"

FSM_NAMES = {
    int(FsmState.IDLE): "IDLE (待机回中)",
    int(FsmState.SEARCH): "SEARCH (自动巡航)",
    int(FsmState.TRACK): "TRACK (闭环追踪)",
    int(FsmState.PREDICT): "PREDICT (丢失预测)",
    int(FsmState.PROTECT): "PROTECT (过流保护)",
}


class LiveSimEngine:
    """后台 50 Hz 虚拟云台引擎（模拟 STM32 FreeRTOS Control_Task）。"""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.plant = VirtualGimbalPlant(GimbalPlantConfig(), seed=42)
        self.controller = AuroraController(
            yaw_pid_cfg=PidConfig(
                kp=0.022, ki=0.008, kd=0.0012,
                deadband_px=4.0, integral_limit=60.0,
                output_limit_deg=4.5, lpf_alpha=0.35, enable_anti_windup=True,
            ),
            pitch_pid_cfg=PidConfig(
                kp=0.020, ki=0.007, kd=0.0010,
                deadband_px=4.0, integral_limit=60.0,
                output_limit_deg=4.0, lpf_alpha=0.35, enable_anti_windup=True,
            ),
            fsm_cfg=FsmConfig(enable_predict=True),
        )
        self.latest_target: VisionTarget | None = None
        self.last_rx_ts: float = 0.0
        self.stall_fault: bool = False
        self.rx_ok_cnt: int = 0
        self.rx_err_cnt: int = 0
        self._running = True

        self._thread = threading.Thread(target=self._control_loop_50hz, daemon=True)
        self._thread.start()

    def _control_loop_50hz(self) -> None:
        dt = 0.02  # 50 Hz
        px_per_deg_x = VIRTUAL_WIDTH / self.plant.cfg.fov_x_deg
        px_per_deg_y = VIRTUAL_HEIGHT / self.plant.cfg.fov_y_deg
        next_tick = time.perf_counter()
        while self._running:
            with self.lock:
                # 超过 0.5 秒没收到新帧（如摄像头暂停），视为无目标
                raw_target = (
                    self.latest_target
                    if (time.perf_counter() - self.last_rx_ts < 0.5)
                    else None
                )

                # 闭环反馈补偿：电脑摄像头固定在桌上不会跟着虚拟云台转，
                # 因此把固定摄像头看到的偏移转成“人脸真实世界角度”，再减去虚拟云台当前角度，
                # 还原“手机真正夹在旋转云台上”时摄像头看到的闭环误差！
                if raw_target is not None and raw_target.valid:
                    face_world_yaw = self.plant.cfg.yaw_center + raw_target.err_x / px_per_deg_x
                    face_world_pitch = self.plant.cfg.pitch_center + raw_target.err_y / px_per_deg_y
                    cl_err_x = int(round((face_world_yaw - self.plant.yaw_deg) * px_per_deg_x))
                    cl_err_y = int(round((face_world_pitch - self.plant.pitch_deg) * px_per_deg_y))
                    target = VisionTarget(
                        valid=True,
                        cx=CENTER_X + cl_err_x,
                        cy=CENTER_Y + cl_err_y,
                        box_w=raw_target.box_w,
                        box_h=raw_target.box_h,
                        err_x=cl_err_x,
                        err_y=cl_err_y,
                        crc8=raw_target.crc8,
                    )
                else:
                    target = raw_target

                ctrl_out = self.controller.step(
                    target=target,
                    dt=dt,
                    current_ma=self.plant.current_ma,
                )
                self.plant.step_physics(
                    ctrl_out["yaw_cmd"],
                    ctrl_out["pitch_cmd"],
                    dt=dt,
                    stall_fault=self.stall_fault,
                )

            next_tick += dt
            sleep_s = next_tick - time.perf_counter()
            if sleep_s > 0:
                time.sleep(sleep_s)
            else:
                next_tick = time.perf_counter()

    def on_rx_binary_frame(self, raw: bytes) -> dict:
        """收到网页发来的 13 字节二进制帧 -> 过 4 道校验门 -> 返回实时云台状态。"""
        parsed = parse_vision_frame(raw)
        with self.lock:
            if parsed.ok and parsed.data is not None:
                self.latest_target = parsed.data
                self.last_rx_ts = time.perf_counter()
                self.rx_ok_cnt += 1
            else:
                self.rx_err_cnt += 1
            return self.get_snapshot_unlocked(frame_ok=parsed.ok, error=parsed.error)

    def apply_control(self, cmd: dict) -> dict:
        with self.lock:
            if "stall_fault" in cmd:
                self.stall_fault = bool(cmd["stall_fault"])
            if cmd.get("reset"):
                self.stall_fault = False
                self.controller.reset_protection()
                self.controller.yaw_cmd = self.plant.cfg.yaw_center
                self.controller.pitch_cmd = self.plant.cfg.pitch_center
            return self.get_snapshot_unlocked(frame_ok=True, error=None)

    def get_snapshot_unlocked(self, frame_ok: bool, error: str | None) -> dict:
        state_id = int(self.controller.state)
        return {
            "ok": frame_ok,
            "error": error,
            "fsm_state": state_id,
            "fsm_name": FSM_NAMES.get(state_id, str(state_id)),
            "yaw_deg": round(self.plant.yaw_deg, 1),
            "pitch_deg": round(self.plant.pitch_deg, 1),
            "current_ma": round(self.plant.current_ma, 0),
            "stall_fault": self.stall_fault,
            "rx_ok_cnt": self.rx_ok_cnt,
            "rx_err_cnt": self.rx_err_cnt,
        }


class BridgeHandler(SimpleHTTPRequestHandler):
    """同时提供静态网页托管与 /api/frame、/api/control 接口。"""

    engine: LiveSimEngine  # 由 main() 注入

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b""

        if self.path == "/api/frame":
            snap = self.engine.on_rx_binary_frame(body)
            self._send_json(200, snap)
            return

        if self.path == "/api/control":
            try:
                cmd = json.loads(body.decode("utf-8")) if body else {}
            except json.JSONDecodeError:
                self._send_json(400, {"ok": False, "error": "Invalid JSON"})
                return
            snap = self.engine.apply_control(cmd)
            self._send_json(200, snap)
            return

        self._send_json(404, {"ok": False, "error": "Not found"})

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args) -> None:
        # 屏蔽高频 /api/frame 刷屏日志，只保留网页加载日志
        if args and isinstance(args[0], str) and "/api/" in args[0]:
            return
        super().log_message(format, *args)


def main() -> None:
    engine = LiveSimEngine()
    BridgeHandler.engine = engine
    handler_cls = partial(BridgeHandler, directory=str(WEB_DIR))
    server = ThreadingHTTPServer((HOST, PORT), handler_cls)

    print("=" * 68)
    print("Project AURORA v2.2 — 网页人脸识别 <-> Python 虚拟云台 50Hz 实时联调桥")
    print("=" * 68)
    print(f"  1. 网页目录 : {WEB_DIR}")
    print(f"  2. 访问地址 : http://{HOST}:{PORT}")
    print("  3. 操作建议 : 打开 Chrome 访问上方地址 -> 启动摄像头 -> 左右晃头 / 捂脸 1s 测试状态机")
    print("  4. 退出方式 : 按 Ctrl + C")
    print("=" * 68)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止虚拟云台联调桥...")
    finally:
        engine._running = False
        server.server_close()


if __name__ == "__main__":
    main()
