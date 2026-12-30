<div align="center">

**English** | [中文](README_zh.md)

# Project AURORA — Wireless AI Face-Tracking 2-DOF Gimbal

**End-to-End Embedded Vision, Real-Time Servo Control, Custom Altium Dual-Rail PCB & 50 Hz Hardware Telemetry Analytics**

[![Status](https://img.shields.io/badge/Status-Complete%20(Milestones%201--8)-2ea44f?style=flat-square)](Project_AURORA/docs/development_log.md)
[![MCU](https://img.shields.io/badge/MCU-STM32F401%20FreeRTOS%20100Hz-0366d6?style=flat-square)](Project_AURORA/firmware_stm32/AURORA_Gimbal)
[![Vision](https://img.shields.io/badge/Vision-MediaPipe%20JS%2060fps%20PWA-8957e5?style=flat-square)](Project_AURORA/web_vision)
[![PCB](https://img.shields.io/badge/PCB-Altium%20AD26%20v3.0%200--DRC-f59e0b?style=flat-square)](Project_AURORA/hardware/pcb_altium)
[![Analytics](https://img.shields.io/badge/Telemetry-50Hz%20INA219%20NumPy%2FPandas-06b6d4?style=flat-square)](Project_AURORA/docs/test_results.md)

</div>

> **Project Status**: ✅ **Project Formally Concluded (Milestones 1–8 Complete & Archived)** — Full-stack hardware-to-analytics closure from 3D mechanical CAD & damped phone holder, offline `60 fps` on-device AI PWA (`sw.js` `v17`), `100 Hz` / `0.0476 µs` STM32 FreeRTOS servo control (`RTC` backup-register soft reset + anti-catapult `PREDICT`), manufacturing-verified Altium Designer 26 v3.0 dual-rail PCB reference archive, to `50 Hz` `INA219` live hardware telemetry & data-driven final acceptance ([`docs/test_results.md`](Project_AURORA/docs/test_results.md)).

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/gimbal_phone_holder_assembly.png" alt="CAD Assembly Render" width="100%"/><br/>
      <sub><b>CAD Design</b> — 2-DOF Gimbal & 360° Damped Telescopic Phone Holder</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_bench_full_setup_2026-12-30.jpg" alt="Final Physical Bench Setup" width="100%"/><br/>
      <sub><b>Real Hardware</b> — Assembled Gimbal + STM32 + BLE + XL4015 + INA219 Live Bench</sub>
    </td>
  </tr>
</table>

### Key Verified Performance Metrics (Final Hardware Acceptance)

| Subsystem | Metric | Measured Result |
| :--- | :--- | :--- |
| **Control Loop & PWM** | STM32F401 `TIM2` 32-bit PWM | **`100 Hz` / `21 MHz` (`0.0476 µs` res, `0.0064°/step`)** |
| **On-Device AI Vision** | Xiaomi 15 Pro Offline PWA (`v17`) | **`2448×3072 · 60 fps` (`6.8–20 ms`), `±75°` head-tilt lock (`0` drops)** |
| **Tracking Accuracy** | `5,440`-frame 11-col CSV (`49.80 Hz`) | **`RMSE 55.54 / 45.54 px`**, median radial **`22.56 px`**, **`56.11%`** in lock circle |
| **Steady-State Jitter** | 20 locked dwells (`39.84 s` total) | **`Yaw σ = 0.0454°` / `Pitch σ = 0.0129°`** (best dwell `0.0000°`) |
| **Power & Bus Rail** | `50 Hz` `INA219` High-Side Sensing | **`100.2 mA (0.59 W)` avg**, **`679.1 mA`** peak, **`0` dropouts**, **`5.87 V`** rail ($R_{\text{eff}} \approx 0.21\ \Omega$) |
| **Warm-Reset Surge** | `RTC` Backup-Reg Single-Axis Soft Return | Reset peak cut **`-76.1%`** (`1,327 mA → 316.9 mA`), **zero power hiccups** |
| **Altium PCB v3.0** | AD26 DRC & JLCPCB DFM Archive | **`45` parts / `26` nets**, **0 electrical DRC errors**, **JLCPCB DFM PASS** |

---

## 1. System Architecture Overview

Project AURORA eliminates tethered PC middlemen by adopting a commercial gimbal-grade **wireless heterogeneous architecture**:

- **On-Device Vision Brain (Android Phone in Gimbal)**: Runs an offline single-page PWA (`web_vision/`) in Chrome using **MediaPipe Face Detector (WASM SIMD)** at `30–60 fps` locally (`6.8–20 ms` inference) and streams 13-byte `CRC-8/MAXIM`-protected target frames over **Web Bluetooth (BLE)**.
- **Real-Time Control Brain (`STM32F401CCU6` + FreeRTOS)**: Receives BLE coordinates via `USART1 + DMA + IDLE` interrupt, executes a **5-state FSM** (`IDLE / SEARCH / TRACK / PREDICT / PROTECT`) with asymmetric LPF, velocity feedforward, anti-reversal Smith predictor, and 3rd-order jerk-limited S-curve at `100 Hz`, driving two 20 kg-class metal-gear servos via `21 MHz` sub-µs PWM.
- **Dual-Rail Power & High-Side Sensing**: Separates the **6.0V/5A servo power rail** (monitored by high-side `INA219` at `50 Hz`) from the **5V/3.3V logic rail**, paired with a manufacturing-verified **Altium Designer 26 v3.0** reference carrier PCB.
- **Quantitative Telemetry & Analytics (`CH340G` + Python)**: Dedicated `USART2` DMA port streams **`50 Hz` 11-column CSV** (and `VOFA+ JustFloat`) runtime data (`timestamp_ms`, FSM, raw pixel error, dual-axis angles, real-time `INA219` current & power) for **NumPy / Pandas / Matplotlib** diagnostics.

Detailed power tree, pinout, and binary protocols: [`architecture.md`](Project_AURORA/docs/architecture.md) · [`communication_protocol.md`](Project_AURORA/docs/communication_protocol.md) · [`hardware_wiring.md`](Project_AURORA/hardware/hardware_wiring.md).

---

## 2. Mechanical Engineering Highlights (Milestone 1)

* **Gimbal STEP Normalization**: Cleaned and normalized vendor 2-DOF gimbal STEP assembly (`Servo_2DOF_Gimbal_3D_Model.stp`, 20 kg-class `Servo_S20C` pitch + heavy-duty `270°` yaw servo).
* **360° Damped Rotary & Telescopic Phone Holder**:
  * **Exact Bracket Interface**: Precision-mated to the top U-bracket (`UZHIJIA_4_2_1`) across all 7 holes (`0.000 mm` center offset) with a `25.4 mm` anti-rotation saddle slot.
  * **360° Stepless Damped Turntable**: Stator base (`Part1`), monolithic rotor/slide housing (`Part2`), `M4 × 25` center hex bolt, `Ø27 × Ø10 × 2.0 mm` silicone friction pad, wave spring washer, and nylon locknut for stepless portrait/landscape friction hold.
  * **Dual-Rod Telescopic Clamp**: Bi-directional sliding arms (`Part4` & `Part5`, `1.175 mm` reinforced bore walls) with integral bore-bottom U-hooks, `Ø4.0 × Ø3.0 × 43 mm` hollow stainless guide tubes, and coaxial `0.3 × 2.5 × 45 mm` tension springs (supports `64–92 mm` phone widths).
* **DFM & Mesh Verification**: Watertight 2-manifold B-Reps, positive volumes, zero inverted normals, and verified through-hole clearance across all 5 printable `.stl` parts. Full BOMs: [`others/models/BOM_list.md`](others/models/BOM_list.md) · [`electronic_bom.md`](Project_AURORA/hardware/electronic_bom.md).

---

## 3. On-Device Offline AI Vision & PWA (Milestones 2, 6 & 8 — `sw.js` `v17`)

* **"Strict-Acquire, Relaxed-Hold" 6-Keypoint Pipeline (`web_vision/js/vision.js`)**:
  * **Strict Acquisition (Unlocked)**: Combines **6-keypoint facial anatomy verification (`validateFaceAnatomy`)**, **`2.5×` lossless Zoom-Verify** on small/uncertain candidates, **`12×12` YCbCr soft skin scoring**, and **3-frame spatial confirmation** (`eff ≥ 0.68`) to reject chairs/sockets/shadows while preserving 3–4.5 m range.
  * **Relaxed Hold (`v17`, Locked & `1.5 s` Short-Term Memory)**: Once locked on a real human face, dynamically relaxes near-target hold to support **`±75°` head tilt**, deep 3/4 side profiles (no hard single-ear rejection), lowered confidence floor (`raw ≥ 0.28` / `eff ≥ 0.32`), 1–2 frame motion-blur coasting, box-center fallback on extreme tilt, and **1-frame instant re-lock** — achieving **0 dropouts** across frontal + head-tilt + side-profile acceptance tests.
* **`60 fps / 6.8–20 ms` Full-Res Engine (`vision.js`, `app.js`, `style.css`)**: Runs local `@mediapipe/tasks-vision` WASM SIMD (`CPU` proven ~2× faster & more stable than Adreno 830 WebGL `GPU`, with `4 s` auto-fallback) at native `2448×3072` `4:3` FOV with `384/256 px` offscreen scaling, landscape split-screen UI, `BroadcastChannel` multi-tab camera lock, and a true-circle green hysteresis crosshair (`26.5 px` unlock / `12.0 px` lock).
* **13-Byte `CRC-8/MAXIM` Protocol & Standalone Offline PWA (`protocol.js`, `ble.js`, `sw.js` `v17`)**: Unified `640 × 480` virtual coordinate framing (`test_protocol.mjs`, 4/4 passing), up to `~45 Hz` congestion-free BLE streaming (`0xFFE0 / 0xFFE1`), and full offline execution on Xiaomi 15 Pro.

> 🎬 **Live Phone Screen Recording (`2448×3072 · 60 fps / 6.8 ms`, `BLE 已连接`, `6点验真 97%`)**: [`pwa_v26_ble_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/pwa_v26_ble_tracking_demo_2026-12-28.mp4)

---

## 4. Python 50 Hz Virtual Gimbal Simulation & Live Web Bridge (Milestone 3)

![50 Hz Virtual Gimbal Multi-Scenario A/B Simulation Report](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **Bit-Exact JS ↔ Python Protocol Parity (`analytics/protocol.py`, `test_protocol.py`)**: 1:1 Python port of `CRC-8/MAXIM` and 13-byte little-endian framing (`AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`, 5/5 unit tests passing).
* **50 Hz Control Core & 4-Scenario A/B Benchmark (`analytics/gimbal_sim.py`, `run_sim.py`)**: Models a 2-DOF 20 kg servo plant with LPF, anti-windup PID, and 5-state FSM across step, sine, occlusion/search, and `>3.5 A` stall protection.
* **Live Closed-Loop Browser-to-Python Bridge (`analytics/live_sim_bridge.py`)**: Zero-dependency `ThreadingHTTPServer` + 50 Hz control thread driving the virtual gimbal directly from live Chrome face-tracking frames.

---

## 5. STM32F401 FreeRTOS Real-Time Firmware Core (Milestones 4, 6 & 8)

* **`100 Hz` & `21 MHz` Sub-Microsecond PWM (`AURORA_Gimbal.ioc`, `tim.c`, `Core/Src/`)**: Runs `STM32F401CCU6` at **`84 MHz`**, driving 32-bit **`TIM2 CH1/CH2` (`PA0/PA1`) at `21 MHz (PSC=3)` / `100 Hz (ARR=209999)` for `0.0476 µs` resolution (`0.0064°/step` on 270° Yaw)** alongside `USART1` (`PB6/PB7` DMA+IDLE BLE), `USART2` (`PA2/PA3` `50 Hz` 11-col CSV DMA), `I2C1` (`PB8/PB9`, `400 kHz`), and `PB1` `EXTI1` E-stop.
* **Damped `100 Hz` S-Curve Control, Anti-Catapult `PREDICT` & Data-Calibrated Limits (`aurora_control.h/.c`)**:
  * **Zero-Oscillation Tracking**: Pairs 3rd-order jerk-limited S-curve (`AURORA_JERK_ACC_ALPHA = 0.46`) + velocity feedforward + anti-reversal clamped Smith predictor (`235 / 265 px`) + 1-tick hard-anchor dead-stop + independent Pitch snap (`±10 px`) + return-to-center hysteresis (`26.5 / 12.0 px`).
  * **Hardware-Calibrated Safe Travel**: Yaw `270°` (`[5°, 265°]`, centered `135°`); Pitch tightened from `±90°` to **`[-72°, +78°]`** (`150°` span) to stop `3.5°` before the `81.5°` measured mechanical hard stop.
  * **Anti-Catapult `PREDICT`**: `AURORA_PREDICT_DECAY = 0.935f` with clamped initial coast velocities (`Yaw ≤ 110 °/s`, `Pitch ≤ 45 °/s`), gently settling within `~0.4 s` (`≤ 8.3°` actual coast) instead of overshooting `135°` into walls.
* **4-Task FreeRTOS + `RTC` Warm-Reset Single-Axis Soft Return (`freertos.c`, `aurora_comm.c`, `aurora_i2c_dev.c`)**:
  * `Control_Task` (`100 Hz`, highest priority) continuously mirrors live angles into `STM32F401` backup registers (`RTC->BKP0R / BKP1R`); on warm `NRST` reset, boots with **0° instantaneous step** and executes **sequential single-axis soft return** (Yaw at `35 °/s` first, then Pitch at `20 °/s`), while cold power-on staggers Yaw/Pitch by `400 ms`.
  * `Monitor_Task` upgraded to **`50 Hz` (`20 ms`) `INA219` sampling** (`0x40`, `0.1 mA/LSB`), synced 1:1 with `Telemetry_Task` (`50 Hz` 11-column CSV DMA).

> 🎬 **Live 3rd-Person Physical Gimbal Wireless Tracking Demo**: [`gimbal_live_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/gimbal_live_tracking_demo_2026-12-28.mp4)

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg" alt="Early Dual-Servo Bring-Up" width="100%"/><br/>
      <sub><b>Stage 2 Bring-Up</b> — 6.0V XL4015 Rail & Dual 20 kg Servo Bench</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg" alt="VOFA+ Live BLE Tracking Waveforms" width="100%"/><br/>
      <sub><b>VOFA+ Live Tuning</b> — 50 Hz Wireless BLE Closed-Loop Waveforms</sub>
    </td>
  </tr>
</table>

---

## 6. Custom Altium Dual-Rail Carrier PCB v3.0 & SI/PI Archive (Milestone 7 — Reference & Simulation Only)

![Altium Designer 26 2-Layer Dual-Rail Carrier PCB Auto-Layout & Dual GND Pour](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

> **Engineering Decision — Archived for Reference & Simulation (No Physical Fab)**: The bench prototype already achieves full end-to-end functional and telemetry verification; custom one-off PCB fabrication + SMT (`¥75–¥140+`) adds no extra algorithmic value, so the verified v3.0 Altium project (`PCB_Project/` & `JLCPCB_SMT/`) is preserved strictly as a **manufacturing-checked reference, revision baseline, and 2D/3D/SI-PI simulation archive**.

* **v3.0 Reference Hardware (`Principle_Graph.SchDoc`, `AURORA_Carrier.PcbDoc`, `JLCPCB_SMT/`)**: **45 electrical components** (34 Top SMD + 11 direct-solder THT/bare PTH) + 4 corner `Ø3.20 mm` M3 holes, **26 nets** on `100.0 × 90.0 mm` 2-layer FR-4, featuring onboard TI `TPS563201DDCR` `12V → 5.0V` buck + `SS54` anti-backfeed, dual `12V` (`DC-005 || J1`), outward `+Y` SWD header, bare direct-solder PTH pads, **10 embedded AP214 `.step` 3D bodies**, standalone `.kicad_pcb` / `.glb` previews, **0 AD26 electrical DRC errors**, and **JLCPCB automated DFM PASS**.

---

## 7. Real-Hardware 50 Hz INA219 Telemetry & Data-Driven Closing Acceptance (Milestone 8 Complete)

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_wiring_ina219_telemetry_2026-12-30.jpg" alt="INA219 & CH340G Live Telemetry Wiring" width="100%"/><br/>
      <sub><b>Hardware Instrumentation</b> — High-Side INA219 (`PB8/PB9`), CH340G USB-TTL (`PA2`), ST-Link V2, DX-BT24 BLE & XL4015</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_bench_full_setup_2026-12-30.jpg" alt="Complete Final Telemetry Bench" width="100%"/><br/>
      <sub><b>End-to-End Analytics Bench</b> — Live 50 Hz 11-Column CSV Capture into Python (`NumPy / Pandas / Matplotlib`)</sub>
    </td>
  </tr>
</table>

### Data-Driven Root-Cause Analysis & Iterative Closure
Using [`record_telemetry.py`](Project_AURORA/analytics/record_telemetry.py), [`analyze_telemetry.py`](Project_AURORA/analytics/analyze_telemetry.py), and [`generate_test_report.py`](Project_AURORA/analytics/generate_test_report.py), live `50 Hz` `INA219` telemetry diagnosed and closed **4 concrete hardware/firmware issues**:

1. **Upstream `1.80 s` Power-Supply OCP Hiccups**: Telemetry revealed `1,051–1,499 mA` dual-axis step spikes on Reset followed by `0.0 mA` total rail dropouts every exact `1.80 s`. Adding **`RTC` backup-register angle memory + sequential single-axis soft return (`Yaw 35 °/s → Pitch 20 °/s`)** slashed Reset peak current by **`76.1%`** (`1,326.6 mA → 316.9 mA`, mean `104.1 mA`) with **0 dropouts**.
2. **Mechanical Pitch Hard-Stop Calibration**: Frame-aligned current profiling pinpointed mechanical bracket contact at **`~81.5°`** (`92.7 → 417.9 → 728.8 → 1,380.2 mA`). Setting `AURORA_PITCH_MAX_DEG = 78.0°` eliminated stall dropouts while retaining `150°` (`[-72°, +78°]`) vertical travel.
3. **Eliminating `PREDICT` Blind Over-Spin**: Data caught `AURORA_PREDICT_DECAY = 0.992` coasting up to `135°` into the wall after brief fast-pan dropouts. Tightening decay to **`0.935`** with initial speed clamping cut max coast to **`8.3°` (Yaw) / `6.2°` (Pitch)** for crisp re-acquisition.
4. **Head-Tilt & Side-Profile Lock Retention (`v17`)**: Splitting strict acquisition vs. relaxed locked hold (`±75°` tilt, `0.32` near-target confidence, `1.5 s` 1-frame re-lock) yielded **0 dropouts** across frontal lock and heavy head-tilt/side-profile tests.

### Final Standardized Acceptance Results (`final_acceptance_20261230.csv` — `5,440` Frames / `109.23 s`)

| Operating Regime | Frames | Duration | Mean Current | Median | P95 | Peak Current | Avg Power |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`TRACK` Locked Dwell (`\|err\| ≤ 26.5 px`)** | `2,190` | `43.80 s` | **`79.6 mA`** | `72.4 mA` | `149.3 mA` | `383.2 mA` | **`0.47 W`** |
| **`TRACK` Active Slewing (`\|err\| > 26.5 px`)** | `1,713` | `34.26 s` | **`141.4 mA`** | `115.6 mA` | `351.8 mA` | `679.1 mA` | **`0.82 W`** |
| **`SEARCH` Sinusoidal Patrol** | `1,159` | `23.18 s` | **`82.3 mA`** | `65.1 mA` | `191.0 mA` | `444.4 mA` | **`0.48 W`** |
| **`PREDICT` Anti-Catapult Hold** | `228` | `4.56 s` | **`83.9 mA`** | `70.2 mA` | `268.2 mA` | `493.8 mA` | **`0.49 W`** |
| **`IDLE` Single-Axis Soft Reset** | `150` | `3.00 s` | **`104.1 mA`** | `85.1 mA` | `250.3 mA` | **`316.9 mA`** | **`0.61 W`** |
| **Overall Full-Session Total** | **`5,440`** | **`109.23 s`** | **`100.2 mA`** | **`78.4 mA`** | **`258.8 mA`** | **`679.1 mA`** | **`0.59 W`** |

- **Estimated Runtime**: `63.85 J` over `109.23 s` → **`~22.2 hours`** continuous runtime on a `2S 2000 mAh (14.8 Wh)` LiPo at 88% buck efficiency.
- **Measured 6V Rail Impedance**: Fitting `4,207` real `V_bus = P / I` samples yields $V_{\text{bus}} \approx 5.90\text{ V} - 0.21\ \Omega \cdot I$ (`5.87 V` mean, `5.86 V` high-load median, `5.72 V` P05). Full report: [`docs/test_results.md`](Project_AURORA/docs/test_results.md).

![Final Acceptance 109.2s 50Hz 4-Panel Time-Series Report](Project_AURORA/analytics/output/reports/final_acceptance_20261230_report.png)

![Final Acceptance NumPy/Pandas Deep Engineering Dashboard](Project_AURORA/analytics/output/reports/final_acceptance_20261230_deep_analysis.png)

---

## 8. Repository Structure

```text
phoneholder_project/
├── README.md                              # Project overview (English)
├── README_zh.md                           # Project overview (Chinese)
├── .gitignore                             # Git ignore rules (excludes build outputs & web_vision/vendor/)
├── others/models/                         # Milestone 1: 3D CAD, printable STLs & mechanical BOM
│   ├── BOM_list.md / BOM_list.csv         # Full mechanical BOM, 7-hole alignment & assembly guide
│   ├── 01_Full_Assembly_STP/              # Full gimbal + phone holder STEP assemblies
│   ├── 02_3D_Print_STL/                   # 5 verified print-ready STL files
│   ├── 03_Individual_Part_STP/            # Individual millimeter-unit STEP parts
│   └── 04_Scripts_And_Archive/            # Parametric Python STEP/STL generator & audit scripts
└── Project_AURORA/                        # Embedded control, PCB, web AI vision & telemetry analytics
    ├── requirements.txt                   # Python dependencies (pyserial, numpy, pandas, matplotlib)
    ├── web_vision/                        # Milestones 2, 6 & 8: Offline MediaPipe JS + Web BLE PWA (v17)
    │   ├── index.html / style.css         # Mobile-first dark telemetry UI & landscape split-screen
    │   ├── manifest.webmanifest / sw.js   # Installable PWA manifest & offline Service Worker (v17)
    │   ├── test_protocol.mjs              # Node automated unit tests for CRC-8/MAXIM & framing
    │   └── js/                            # protocol.js, vision.js (strict-acquire/relaxed-hold), ble.js, app.js
    ├── firmware_stm32/                    # Milestones 4, 6 & 8: STM32CubeIDE + FreeRTOS 4-task firmware
    │   └── AURORA_Gimbal/Core/            # aurora_protocol, aurora_control, aurora_comm (CSV/JustFloat DMA),
    │                                      # aurora_i2c_dev (50 Hz INA219) & freertos.c (RTC warm-reset soft return)
    ├── analytics/                         # Milestones 3 & 8: Simulation + Live Hardware Telemetry Suite
    │   ├── protocol.py / test_protocol.py # CRC-8/MAXIM 13-byte cross-platform codec & unit tests
    │   ├── gimbal_sim.py / run_sim.py     # 2-DOF virtual gimbal plant & 4-scenario A/B simulation
    │   ├── live_sim_bridge.py             # Live closed-loop Web Vision <-> 50 Hz Python virtual gimbal bridge
    │   ├── record_telemetry.py            # Auto-COM, dual-mode (CSV/JustFloat) 50 Hz serial logger
    │   ├── analyze_telemetry.py           # NumPy/Pandas/Matplotlib 4-panel time-series & V_bus analyzer
    │   ├── generate_test_report.py        # Deep engineering dashboard (bullseye, CDF, boxplot, impedance) & MD builder
    │   └── output/                        # Simulation plots + raw/ & reports/ final acceptance archive
    ├── hardware/                          # BOMs, wiring reference & Altium PCB v3.0 reference archive
    │   ├── bill_of_materials.md           # Mechanical & 3D-print BOM
    │   ├── electronic_bom.md              # Electronic modules, passives & tools BOM
    │   ├── hardware_wiring.md             # Breadboard & carrier-board wiring reference
    │   └── pcb_altium/                    # Milestones 5 & 7: Altium AD26 v3.0 reference/simulation archive
    │       ├── PCB_Project/               # .PrjPcb, .SchDoc, .PcbLib (10 STEP 3D), .PcbDoc, SI/PI report & DRC
    │       ├── JLCPCB_SMT/                # Archived v3.0 Gerber.zip, 2D/3D previews (.kicad_pcb/.glb), BOM/CPL
    │       └── tests/verify_aurora_pcb.py # Automated geometry, netlist, silkscreen & SMT parity checker
    └── docs/                              # Architecture, protocol, dev log, test results & live demo media
        ├── architecture.md                # Dual-rail power tree, STM32 pinout & FreeRTOS task design
        ├── communication_protocol.md      # 13-byte BLE vision frame & VOFA+/CSV telemetry spec
        ├── development_log.md             # Full chronological engineering log (Milestones 1–8)
        ├── test_results.md                # Final 50 Hz quantitative tracking, power & V_bus acceptance report
        ├── final_bench_full_setup_2026-12-30.jpg        # Final complete gimbal + telemetry bench hero photo
        ├── final_wiring_ina219_telemetry_2026-12-30.jpg # Live INA219 + CH340G + ST-Link + XL4015 wiring closeup
        ├── pwa_v26_ble_tracking_demo_2026-12-28.mp4     # Phone screen recording (60 fps / 6.8 ms, 6-pt verify)
        ├── gimbal_live_tracking_demo_2026-12-28.mp4     # 3rd-person live wireless gimbal tracking demo
        └── gimbal_phone_holder_assembly.png             # Mechanical CAD assembly render
```

---

## 9. Development Roadmap & Milestones (All Complete)

- [x] **Milestone 1 — Mechanical CAD & Architecture**: 2-DOF gimbal STEP normalization, 360° damped telescopic phone holder (5 verified `.stl` parts), BOMs, and dual-rail wireless architecture.
- [x] **Milestone 2 — Offline Web AI Vision & Standalone PWA**: Offline MediaPipe JS face tracker, locked 13-byte `CRC-8/MAXIM` protocol (`test_protocol.mjs`), Web Bluetooth transport, and offline Android PWA.
- [x] **Milestone 3 — Python 50 Hz Virtual Gimbal & Live Bridge**: Bit-exact JS↔Python codec parity, 4-scenario A/B simulation, and live browser-to-Python closed-loop bridge.
- [x] **Milestone 4 — STM32F401 FreeRTOS Firmware Core**: `84 MHz` HSE, `TIM2` PWM, `USART1/2` DMA+IDLE, `I2C1`, 4-task FreeRTOS architecture, and USB DFU bring-up.
- [x] **Milestone 5 — Altium 2-Layer Dual-Rail PCB v2.3**: Hardware-calibrated schematic/footprint/auto-routing scripts + JLCPCB Economic SMT package (`100%` automated verification).
- [x] **Milestone 6 — Assembled Gimbal, `100 Hz` Sub-µs Control & v2.6 Vision**: Full physical assembly, `21 MHz` (`0.0476 µs`) PWM, 3rd-order jerk S-curve + anti-reversal Smith predictor + 1-tick dead-stop, `60 fps` 6-keypoint PWA, and dual-perspective demo videos.
- [x] **Milestone 7 — Altium Carrier PCB v3.0 Reference & Simulation Archive**: Onboard `12V→5V` `TPS563201` + anti-backfeed, outward SWD, 10 embedded AP214 `.step` 3D bodies, `0` AD26 electrical DRC errors, and JLCPCB DFM PASS (archived for reference & simulation).
- [x] **Milestone 8 — Real-Hardware `50 Hz` INA219 Telemetry, Data-Driven Optimization & Final Acceptance**: `50 Hz` `INA219` + 11-column CSV DMA + Python `NumPy/Pandas/Matplotlib` analytics; eliminated `1.80 s` Reset power hiccups (`-76.1%` peak via `RTC` single-axis soft return), calibrated `[-72°, +78°]` Pitch limits, fixed `PREDICT` coast (`≤ 8.3°`), and upgraded `v17` `±75°` head-tilt vision (`0` drops, `0.59 W` avg, `55.5 / 45.5 px` RMSE). **Project complete.**
