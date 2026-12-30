**English** | [中文](README_zh.md)

# Project AURORA — Wireless AI Face-Tracking 2-DOF Gimbal

**End-to-End Embedded Vision & Real-Time Servo Tracking Gimbal** *(Android On-Device MediaPipe AI + BLE + STM32F4 FreeRTOS + Custom Altium Dual-Rail PCB + Python Telemetry Analytics)*

> **Project Status**: ✅ **Project Complete (Milestones 1–8 Archived)** — Full end-to-end mechanical gimbal + 360° damped phone-holder assembly, **STM32F401 `100 Hz` + `21 MHz` sub-µs PWM (`0.0476 µs`) real-time controller** (with `RTC` backup-register warm-reset single-axis soft return, data-calibrated `[-72°, +78°]` Pitch limits, anti-catapult `PREDICT`, and `50 Hz` `INA219` + 11-column CSV DMA telemetry), **offline mobile PWA (`sw.js` `v17` strict-acquire / relaxed-hold tracking supporting `±75°` head tilt & side profiles at `60 fps`)**, **Altium Designer 26 v3.0 Dual-Rail Carrier PCB** (0 electrical DRC errors, JLCPCB auto-DFM PASS, archived for reference & simulation), and **Milestone 8 real-hardware `NumPy / Pandas / Matplotlib` 50 Hz telemetry analytics & closing acceptance report** (`5,440` frames / `109.23 s`, `0` power hiccups, `100.2 mA / 0.59 W` avg power, `679.1 mA` peak, `55.54 / 45.54 px` RMSE, `56.11%` outer-circle lock, `5.87 V` avg bus rail, see [`docs/test_results.md`](Project_AURORA/docs/test_results.md)).

![2-DOF Gimbal & Damped Telescopic Phone Holder Assembly](Project_AURORA/docs/gimbal_phone_holder_assembly.png)

---

## 1. System Architecture Overview (v2.2)

Project AURORA eliminates tethered PC middlemen by adopting a commercial gimbal-grade **wireless heterogeneous architecture**:

- **On-Device Vision Brain (Android Phone in Gimbal)**: Runs a lightweight single-page web app (`web_vision/`) in Chrome using **MediaPipe Face Detector (JS)** at 30–60 fps locally (5–10 ms inference) and streams 13-byte CRC8-protected target frames over **Web Bluetooth (BLE)**.
- **Real-Time Control Brain (`STM32F401CCU6` + FreeRTOS)**: Receives BLE coordinates via `UART1 + DMA + IDLE` interrupt, executes a **5-state FSM** (`IDLE / SEARCH / TRACK / PREDICT / PROTECT`) with low-pass/Kalman filtering and **anti-windup PID** at 50 Hz, and drives two 20 kg-class metal-gear servos via hardware PWM.
- **Custom Dual-Rail Carrier PCB (Altium Designer)**: Separates the **6V/5A servo power rail** (with `1000 µF` bulk buffering and high-side `INA219` current/power sensing for stall protection) from the **5V/3.3V logic rail**, integrating a `0.96"` OLED status display and E-stop/mode buttons.
- **Quantitative Telemetry & Analytics (VOFA+ & Python)**: Dedicated `UART2` debug/telemetry port streams 50 Hz runtime data (pixel error, PID terms, real-time servo current/power) for live **VOFA+** waveform tuning and **Python** A/B benchmark analysis (RMSE, overshoot, settling time, P99 latency, and power draw).

Detailed schematics, pinout, power tree, and binary protocols are documented in [`architecture.md`](Project_AURORA/docs/architecture.md) and [`communication_protocol.md`](Project_AURORA/docs/communication_protocol.md).

---

## 2. Mechanical Engineering Highlights (Milestone 1 Complete)

* **Gimbal STEP Normalization**: Cleaned and normalized vendor 2-DOF gimbal STEP assembly (`Servo_2DOF_Gimbal_3D_Model.stp`, 20 kg-class `Servo_S20C` pitch + standard heavy-duty yaw servo).
* **360° Damped Rotary & Telescopic Phone Holder**:
  * **Exact Bracket Interface**: Precision-mated to the top U-bracket (`UZHIJIA_4_2_1`) across all 7 holes (`0.000 mm` center offset) with `25.4 mm` anti-rotation saddle slot.
  * **360° Stepless Damped Turntable**: Stator base (`Part1`), monolithic rotor/slide housing (`Part2`), `M4 × 25` center hex bolt, `Ø27 × Ø10 × 2.0 mm` silicone friction pad, wave spring washer, and nylon locknut for adjustable portrait/landscape/tilted friction hold.
  * **Dual-Rod Telescopic Clamp**: Bi-directional sliding arms (`Part4` & `Part5`, `1.175 mm` bore walls) with integral bore-bottom U-hooks, `Ø4.0 × Ø3.0 × 43 mm` hollow stainless guide tubes, and coaxial `0.3 × 2.5 × 45 mm` tension springs (supports `64–92 mm` phone widths).
* **DFM & Mesh Verification**: Watertight 2-manifold B-Reps, positive volumes, zero inverted normals, and verified through-hole clearance across all 5 printable `.stl` parts. Full hardware BOMs are in [`others/models/BOM_list.md`](others/models/BOM_list.md) and [`Project_AURORA/hardware/electronic_bom.md`](Project_AURORA/hardware/electronic_bom.md).

---

## 3. On-Device Offline AI Vision & PWA Highlights (Milestone 2 & Milestone 6 — v2.6)

* **5-Stage Anti-False-Positive & Long-Range Zoom-Verify Pipeline (`web_vision/js/vision.js`)**: Hosts `@mediapipe/tasks-vision` WASM SIMD (`CPU`, proven ~2× faster & more stable than Adreno 830 WebGL `GPU` via live Chrome DevTools profiling, with `4 s` auto-fallback) and `blaze_face_short_range.tflite` locally; combines **tilt-invariant 6-keypoint facial anatomy verification (`validateFaceAnatomy`)**, **`2.5×` lossless Zoom-Verify** on small/uncertain candidates, **`12×12` YCbCr soft skin scoring**, and **3-frame spatial confirmation** to eliminate false triggers on background objects while preserving 3–4.5 m range.
* **`60 fps / 6.8~20 ms` Full-Res Speed & True-Circle Return-to-Center UI (`vision.js`, `app.js`, `style.css`)**: Requests **maximum native `4:3` sensor resolution (`2448×3072`) + minimum hardware `zoom`** on Xiaomi 15 Pro with `384/256 px` offscreen inference scaling (6.25× less WASM copy) and low-latency coordinate smoothing (`dynAlpha ≥ 0.58`); adds a **responsive landscape split-screen UI**, **`BroadcastChannel` multi-tab camera handoff**, and a true-circle green crosshair (`26.5 px` unlock / `12.0 px` lock, synced 1:1 with STM32).
* **13-Byte Protocol & 45 Hz Standalone PWA (`protocol.js`, `ble.js`, `sw.js` `v15`)**: Maps detections into `640 × 480` virtual coordinates with **CRC-8/MAXIM** (`test_protocol.mjs`, 4/4 passing), streams up to ~45 Hz congestion-free over Web Bluetooth (`0xFFE0 / 0xFFE1`), and runs 100% offline on Xiaomi 15 Pro with `no-cache` online revalidation.

> 🎬 **Live Phone Screen Recording (2026-12-28 — `2448×3072 · 60 fps / 6.8 ms`, `BLE 已连接`, `6点验真 97%`)**: [`pwa_v26_ble_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/pwa_v26_ble_tracking_demo_2026-12-28.mp4)

---

## 4. Python 50 Hz Virtual Gimbal Simulation & Live Web Bridge (Milestone 3 Complete)

![50 Hz Virtual Gimbal Multi-Scenario A/B Simulation Report](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **Bit-Exact JS ↔ Python Protocol Parity (`analytics/protocol.py`, `test_protocol.py`)**: 1:1 Python port of `CRC-8/MAXIM` and 13-byte little-endian framing; center target frame HEX (`AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`) and single-bit corruption rejection match the JS implementation byte-for-byte (5/5 unit tests passing).
* **50 Hz Control Core & Multi-Scenario A/B Benchmark (`analytics/gimbal_sim.py`, `run_sim.py`)**: Models a 2-DOF 20 kg servo plant (first-order lag, slew-rate & mechanical limits) paired with first-order LPF, deadband anti-windup PID, and the **5-state FSM (`IDLE / SEARCH / TRACK / PREDICT / PROTECT`)** across step response, sinusoidal tracking, 0.8 s occlusion / 3.5 s target-loss recovery, and `>3.5 A` stall protection, exporting a 50 Hz CSV telemetry sample.
* **Live Closed-Loop Web-to-Python Bridge (`analytics/live_sim_bridge.py`)**: Zero-dependency `ThreadingHTTPServer` + 50 Hz control thread that ingests real 13-byte binary frames from Chrome, applies fixed-webcam FOV closed-loop feedback compensation, and upgrades `vision.js` with triple false-positive filtering (`0.60` confidence, `≥8%` minimum size, and `0.55–1.6` aspect ratio).

---

## 5. STM32F401 FreeRTOS Real-Time Firmware Core (Milestone 4 & Milestone 6 — 100 Hz Sub-µs Control)

* **`100 Hz` & `21 MHz` Sub-Microsecond PWM Peripheral Architecture (`AURORA_Gimbal.ioc`, `tim.c`, `Core/Src/`)**: Runs `STM32F401CCU6` at **`84 MHz`** from `25 MHz` HSE, driving 32-bit **`TIM2 CH1/CH2` (`PA0/PA1`) at `21 MHz (PSC=3)` / `100 Hz (ARR=209999)` for `0.0476 µs` resolution (21× finer than `1 µs`, `0.0064°/step` on 270° Yaw, with 1-macro `100U/50U` fallback)** alongside `USART1` (`PB6/PB7` DMA+IDLE BLE), `USART2` (DMA telemetry), `I2C1` (`PB8/PB9`, `400 kHz`), and `PB1` `EXTI1` E-stop.
* **Jerk-Smoothed `100 Hz` Tracking & Zero-Creep Dead-Stop Braking (`aurora_protocol.c`, `aurora_control.c`)**: Bit-exact `CRC-8/MAXIM` 13-byte parser with power-on self-test; hardware-calibrated travel (`270°` mechanical-stopless Yaw centered at `135°`, `±90°` Pitch around vertical `0°`); pairs **3rd-order jerk-limited acceleration S-curve (`AURORA_JERK_ACC_ALPHA = 0.46`) + velocity feedforward + `1.65×` far-error turbo (up to `395 °/s`)** with **anti-reversal clamped Smith predictor (`235 / 265 px`), asymmetric fast-arrival LPF, 1-tick hard-anchor dead-stop (`cmd = out, vel = 0`), independent Pitch vertical snap (`±10 px`), return-to-center hysteresis (`26.5 px` unlock / `12.0 px` lock), `45°` patrol tilt, and `2.5 s` inertia prediction (`0.992` decay)** — verified at `0.07°` Yaw / `0°` Pitch overshoot and `0` hunting reversals under `120 ms` simulated BLE delay.
* **4-Task FreeRTOS & Live Assembled Closed-Loop Verification (`freertos.c`, `aurora_comm.c`, `aurora_i2c_dev.c`)**: `Control_Task` (`100 Hz` highest priority via `osDelayUntil`), `Vision_Rx_Task` (`visionRxSem` event-driven + sliding-window packet recovery + `200 ms` DMA watchdog), `Monitor_Task` (10 Hz buttons + non-blocking `OLED`/`INA219` I2C probe), and `Telemetry_Task` (50 Hz `VOFA+ JustFloat` / `CSV` DMA), verified end-to-end on the assembled gimbal with Xiaomi 15 Pro v2.6 offline PWA.

> 🎬 **Live 3rd-Person Physical Gimbal Wireless Tracking Demo (2026-12-28)**: [`gimbal_live_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/gimbal_live_tracking_demo_2026-12-28.mp4)

![2026-12-28 STM32F401CCU6 Breadboard, ST-Link V2 & Thick-Wire 6V Dual-Servo Bench Setup](Project_AURORA/docs/stm32_breadboard_wiring_2026-12-28.jpg)

![2026-12-19 Live 6.0V Dual-Servo Gimbal Bench Bring-Up with STM32F401 and BLE](Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg)

![Live Wireless BLE AI Face Tracking 50 Hz VOFA+ Waveforms](Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg)

---

## 6. Custom Altium Dual-Rail Carrier PCB v3.0 & SI/PI Engineering (Milestone 7 — Reference & Simulation Archive)

![2026-12-26 Altium Designer 26 2-Layer Dual-Rail Carrier PCB Auto-Layout & Dual GND Pour](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

> **Engineering Decision — Why Physical PCB Fabrication Is Unnecessary (Archive Only)**
> - **Full End-to-End Hardware Already Verified**: The assembled 2-DOF gimbal + 360° damped phone holder + `STM32F401CCU6` + `XL4015` 6V rail + `DX-BT24` BLE + Xiaomi 15 Pro v2.6 PWA already runs the complete `100 Hz` wireless tracking loop stably on the existing breadboard/bench setup.
> - **Low Cost-Effectiveness for One-Off Prototyping**: Low-volume PCB fabrication plus LCSC MOQ component packs or Economic SMT assembly adds `¥75–¥140+` in non-essential hardware spend without unlocking new algorithmic capability or learning value beyond what the bench setup (or a `¥2` perfboard) already provides.
> - **Intended Role of This PCB Directory**: The v3.0 Altium project (`PCB_Project/` & `JLCPCB_SMT/`) is therefore **intentionally NOT fabricated** — it is preserved exclusively as a **verified engineering reference, revision baseline, and 2D/3D/SI-PI simulation archive** for anyone who wishes to inspect, simulate, or iterate on the design later.

* **v3.0 Final Reference Design (`Principle_Graph.SchDoc`, `AURORA_Carrier.PcbDoc`, `JLCPCB_SMT/`)**: Upgraded from v2.3 (`28` parts / `20` nets) to **45 electrical components (34 Top-side SMD + 11 direct-solder THT/bare PTH) + 4 corner `Ø3.20 mm` M3 NPTH holes, 26 nets** on a clean **`100.0 × 90.0 mm`** 2-layer FR-4 board:
  * **Onboard `12V → 5.0V` Sync Buck + Anti-Backfeed**: Adds TI `TPS563201DDCR` (`C116592`) + `10 µH / 3.2 A` shielded inductor (`C408412`) + `D2` (`SS54`) anti-backfeed diode so the board can run off a single 12V input without a USB tether while protecting host PC USB/ST-Link ports.
  * **Dual 12V Input & Outward ST-Link**: Adds `DC-005` (`5.5 × 2.1 mm`) in parallel with `J1` bare 12V pads; rotates the `19P × 2` (`17.78 mm` pitch) STM32 footprint 180° so the 4-pin SWD header faces **outward at the top edge (`+Y`)**; converts module sockets (`STM32`, `INA219`, `DX-BT24`, `J1`) to **bare direct-solder plated through-holes (`Ø1.05 mm` / `Ø1.60 mm`)**.
* **Scripted AD26 3D STEP Library, Automated Routing & Manufacturing-Grade Verification (`Create_AURORA_Footprints.pas`, `AutoLayoutRoute_AURORA.pas`, `3D_Models/`)**: Embeds **10 ISO-10303-21 AP214 `.step` 3D component bodies** directly into `AURORA.PcbLib` alongside standalone 2D (`AURORA_v3.0_2D_Preview.kicad_pcb`) and 3D (`AURORA_v3.0_3D_Assembly.glb`) previews; replaces Keep-Out M3 octagons with a native `1.50 mm` clearance rule (`IsPad And (Name = 'M3')`) for a clean 4-segment `GKO` outline; verified with **0 electrical/routing/clearance/width/drill errors in native Altium Designer 26 DRC** and **automated JLCPCB DFM pass** on `AURORA_v3.0_Gerber.zip`.

---

## 7. Repository Structure

```text
phoneholder_project/
├── README.md                              # Project overview (English)
├── README_zh.md                           # Project overview (Chinese)
├── .gitignore                             # Git ignore rules (excludes web_vision/vendor/)
├── others/models/                         # Milestone 1: 3D CAD, printable STLs & mechanical BOM
│   ├── BOM_list.md                        # Full mechanical BOM, 7-hole alignment & assembly guide
│   ├── BOM_list.csv                       # Excel-ready BOM table
│   ├── 01_Full_Assembly_STP/              # Full gimbal + phone holder STEP assemblies
│   ├── 02_3D_Print_STL/                   # 5 verified print-ready STL files
│   ├── 03_Individual_Part_STP/            # Individual millimeter-unit STEP parts
│   └── 04_Scripts_And_Archive/            # Parametric Python STEP/STL generator & audit scripts
└── Project_AURORA/                        # Embedded control, PCB, web AI vision & analytics
    ├── requirements.txt                   # Python dependencies for simulation & telemetry analysis
    ├── web_vision/                        # Milestone 2: Offline MediaPipe JS + Web BLE standalone PWA
    │   ├── index.html / style.css         # Mobile-first dark telemetry UI
    │   ├── manifest.webmanifest / sw.js   # Installable PWA manifest & offline Service Worker
    │   ├── test_protocol.mjs              # Node automated unit tests for CRC-8/MAXIM & framing
    │   └── js/                            # Modular ES code: protocol.js, vision.js, ble.js, app.js
    ├── firmware_stm32/                    # Milestone 4: STM32CubeIDE + FreeRTOS 4-task real-time firmware (AURORA_Gimbal/)
    │   └── AURORA_Gimbal/Core/            # aurora_protocol, aurora_control, aurora_comm (DMA/IDLE), aurora_i2c_dev & freertos.c
    ├── analytics/                         # Milestone 3: Python protocol tests, 50 Hz virtual gimbal & live bridge
    │   ├── protocol.py / test_protocol.py # CRC-8/MAXIM 13-byte cross-platform codec & unit tests
    │   ├── gimbal_sim.py                  # 2-DOF virtual gimbal plant, LPF, anti-windup PID & 5-state FSM
    │   ├── run_sim.py                     # 4-scenario A/B benchmark & 50 Hz CSV telemetry export
    │   ├── live_sim_bridge.py             # Live closed-loop Web Vision <-> 50 Hz Python virtual gimbal bridge
    │   └── output/                        # A/B comparison waveform plots & 50 Hz CSV sample
    ├── hardware/                          # Mechanical BOM, electronic BOM, wiring & Altium PCB project
    │   ├── bill_of_materials.md           # Mechanical & 3D-print BOM
    │   ├── electronic_bom.md              # Electronic modules, PCB passives & tools BOM
    │   ├── hardware_wiring.md             # Breadboard & carrier-board wiring reference
    │   └── pcb_altium/                    # Milestones 5 & 7: Altium Designer 26 v3.0 reference/simulation PCB archive (not fabricated)
    │       ├── PCB_Project/               # PCB_Project.PrjPcb, Principle_Graph.SchDoc, AURORA.PcbLib, AURORA_Carrier.PcbDoc
    │       │                              # 3D_Models/*.step, AURORA_SI_PI_Analysis_Report.md, AD26 .pas/.PrjScr scripts & DRC outputs
    │       ├── JLCPCB_SMT/                # Archived v3.0 Gerber.zip, 2D/3D previews (.kicad_pcb/.glb), BOM/CPL & DIY reference lists
    │       └── tests/verify_aurora_pcb.py # Automated geometry, netlist, Silk-to-Silk, M3 & JLCPCB SMT parity checker
    └── docs/                              # Architecture, protocol, dev log, test results & live demo media
        ├── architecture.md                # Dual-rail power tree, STM32 pinout & FreeRTOS task design
        ├── communication_protocol.md      # 13-byte BLE vision frame & VOFA+/CSV telemetry spec
        ├── development_log.md             # Chronological engineering log
        ├── test_results.md                # Quantitative A/B tracking & power analysis report
        ├── stm32_breadboard_wiring_2026-12-28.jpg       # STM32F401 + ST-Link + 6V dual-servo bench photo
        ├── pwa_v26_ble_tracking_demo_2026-12-28.mp4     # Phone screen recording (60 fps / 6.8 ms, 6-pt verify)
        ├── gimbal_live_tracking_demo_2026-12-28.mp4     # 3rd-person live wireless gimbal tracking demo
        └── gimbal_phone_holder_assembly.png
```

---

## 8. Development Roadmap & Milestones

- [x] **Milestone 1 — Mechanical CAD & Architecture (`milestone-1`)**: 2-DOF gimbal STEP normalization, 360° damped telescopic phone holder STLs, mechanical/electronic BOMs, and v2.2 dual-rail wireless architecture.
- [x] **Milestone 2 — Offline Web AI Vision & PWA (`milestone-2`)**: Offline MediaPipe JS face tracker, locked 13-byte `CRC-8/MAXIM` protocol with Node unit tests, Web Bluetooth transport + simulator, and standalone PWA verified on PC Chrome & Xiaomi 15 Pro.
- [x] **Milestone 3 — Python 50 Hz Virtual Gimbal & Live Closed-Loop Web Bridge (`milestone-3`)**: Bit-exact JS↔Python protocol verification, 2-DOF 50 Hz LPF/anti-windup PID/5-state FSM A/B simulation report, and live browser-to-Python closed-loop bridge with false-positive filtering.
- [x] **Milestone 4 — STM32F401 FreeRTOS Real-Time Firmware Core (`milestone-4`)**: Complete `STM32F401CCU6` peripheral setup (84 MHz HSE, `TIM2` 50 Hz PWM, `USART1/2` DMA, `I2C1`, `EXTI1`), 4-task FreeRTOS architecture (`Control / Vision_Rx / Monitor / Telemetry`) with `stateMutex` & `visionRxSem`, bit-exact C port of `CRC-8/MAXIM` + LPF/anti-windup PID/5-state FSM, `VOFA+ JustFloat`/CSV DMA telemetry, non-blocking `OLED`/`INA219` I2C probe, and USB DFU bare-board self-test verified (`1 Hz` heartbeat).
- [x] **Phase 2 — Breadboard Hardware & Dual-Servo Bring-Up (Core Verified)**: Completed BlackPill soldering, load-verified `XL4015` `6.0V` rail, live `DX-BT24` wireless AI tracking + **VOFA+** 50 Hz loop, dual 20 kg servo actuation (`270°` Yaw / `±45°` vertical-zero Pitch), and smooth control upgrades; loaded phone-holder fine-tuning follows mechanical clamp mounting.
- [x] **Milestone 5 — Custom Altium 2-Layer Dual-Rail PCB v2.3 (`milestone-5`)**: Calibrated to real hardware (`28` components + `4` corner M3 holes, `103` pins, `20` nets, `19`-pin `17.78 mm` STM32, `49.5 × 20.4 mm` XL4015, `5.08 mm` `12V` input, `0` Silk-to-Silk overlaps) with **JLCPCB Economic Single-Sided SMT Basic-Library `BOM.csv` / `CPL.csv`** and 100% PASS automated verification.
- [x] **Milestone 6 — Assembled Gimbal Bring-Up, `100 Hz` Sub-µs Dead-Beat Control & v2.6 6-Keypoint Vision (`milestone-6` + 12-28 Tuning)**: Completed physical gimbal + 360° damped phone-holder assembly, verified true `270°` Yaw / `±90°` Pitch limits and diagnosed jumper-wire voltage sag & power-on hiccup; upgraded STM32 to **`100 Hz` + `21 MHz` sub-µs PWM (`0.0476 µs`) + 3rd-order jerk-smoothed acceleration + velocity feedforward + anti-reversal Smith predictor + 1-tick zero-creep dead-stop + independent Pitch snap (`±10 px`) + return-to-center hysteresis (`26.5 px / 12.0 px`) + `45°` patrol & `2.5 s` inertia prediction**; upgraded mobile PWA to **v2.6 (`sw.js` `v15`: 6-keypoint anatomy verification + `2.5×` Zoom-Verify + `60 fps / 6.8~20 ms` full-res tracking + multi-tab camera lock)**, archived with live dual-perspective demo videos & bench photos.
- [x] **Milestone 7 — Final Altium Carrier PCB v3.0 Reference & Simulation Archive (`milestone-7`)**: Redesigned to v3.0 (`45` components, `26` nets, onboard `12V → 5.0V` `TPS563201DDCR` sync buck + `D2` `SS54` anti-backfeed, dual 12V `DC-005 || J1`, 180°-rotated STM32 with outward SWD, direct-solder bare PTH pads, 10 embedded AP214 `.step` 3D bodies, clean 4-segment `GKO`, standalone 2D `.kicad_pcb` & 3D `.glb` previews); verified with **0 electrical/routing/clearance AD26 DRC violations** and **JLCPCB automated DFM PASS**. Physical fabrication is intentionally skipped as unnecessary — archived strictly for reference, future revision, and simulation.
- [x] **Milestone 8 — Real-Hardware `50 Hz` INA219 Telemetry, Data-Driven Optimization & Final Acceptance (`milestone-8`)**: Integrated `INA219` (`I2C1` `50 Hz`) + `CH340G` USB-TTL (`11`-column `50 Hz` CSV DMA) with full Python `pyserial / NumPy / Pandas / Matplotlib` capture & diagnostics (`record_telemetry.py`, `analyze_telemetry.py`, `generate_test_report.py`). Root-caused `1.80 s` upstream power-supply OCP hiccups and `81.5°` mechanical Pitch stop; implemented `RTC` backup-register warm-reset sequential single-axis soft return (cutting Reset peak current by `76%` to `316.9 mA`), `[-72°, +78°]` Pitch limits, anti-catapult `PREDICT` (`decay=0.935`, max coast `8.3°`), and `web_vision` `v17` strict-acquire / relaxed-hold tracking (`±75°` head tilt, `0` drops). Final `109.23 s` (`5,440` frames @ `49.80 Hz`) acceptance archived in [`docs/test_results.md`](Project_AURORA/docs/test_results.md): `0` power hiccups, `100.2 mA (0.59 W)` avg / `679.1 mA` peak, `5.87 V` measured 6V rail ($R_{\text{eff}} \approx 0.21\ \Omega$), `RMSE 55.54 / 45.54 px`, `22.56 px` median radial error, `56.11%` outer-circle lock. **Project formally concluded.**
