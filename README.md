**English** | [中文](README_zh.md)

# Project AURORA — Wireless AI Face-Tracking 2-DOF Gimbal

**End-to-End Embedded Vision & Real-Time Servo Tracking Gimbal** *(Android On-Device MediaPipe AI + BLE + STM32F4 FreeRTOS + Custom Altium Dual-Rail PCB + Python Telemetry Analytics)*

> **Project Status**: 🚀 Active Development — Milestones 1–5 (3D-Printable Mechanical Holder, Offline MediaPipe PWA, Python 50 Hz Simulation & Live Bridge, `STM32F401CCU6` FreeRTOS 4-Task Firmware, and Altium Designer 26 `100 × 90 mm` Dual-Rail Carrier PCB with SI/PI Analysis & Automated Layout/Routing) are complete; **Phase 2 live wireless gimbal actuation (`Android Offline PWA → DX-BT24 BLE @ 115200 → STM32F401 → XL4015 6.0V Rail → Dual 20 kg Servos`) and Phase 3 PCB design (0 electrical/routing/clearance/drill/antenna DRC errors in AD26) are verified**. Next up: caliper-checking the 4 module footprints, ordering JLCPCB fabrication, soldering/integrating the carrier board, and running Phase 4 quantitative telemetry benchmarks.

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

## 3. On-Device Offline AI Vision & PWA Highlights (Milestone 2 Complete)

* **100% Offline MediaPipe Face Tracking (`web_vision/js/vision.js`)**: Hosts `@mediapipe/tasks-vision` WASM runtime and `blaze_face_short_range.tflite` locally under `web_vision/vendor/` (gitignored), prioritizing **WASM SIMD (`CPU`)** to bypass Android Adreno WebGL texture quirks while automatically locking onto the largest face and rendering a live crosshair, bounding box, and pixel error vector.
* **Locked 13-Byte Binary Protocol (`web_vision/js/protocol.js`)**: Standardizes camera detections into a `640 × 480` virtual coordinate space (center `(320, 240)`), packs little-endian `uint16` fields with **CRC-8/MAXIM** (`Poly=0x31`, reflected `0x8C`), and ships with automated Node unit tests (`test_protocol.mjs`, 4/4 passing).
* **Throttled Web Bluetooth & Standalone PWA (`ble.js`, `manifest.webmanifest`, `sw.js`)**: Streams at ~30 Hz over configurable BLE GATT UUIDs (`0xFFE0 / 0xFFE1`) with an automatic no-hardware simulation monitor; Service Worker precaches all code, WASM, and model assets so **Xiaomi 15 Pro** runs completely detached from a PC as an installable home-screen app.

---

## 4. Python 50 Hz Virtual Gimbal Simulation & Live Web Bridge (Milestone 3 Complete)

![50 Hz Virtual Gimbal Multi-Scenario A/B Simulation Report](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **Bit-Exact JS ↔ Python Protocol Parity (`analytics/protocol.py`, `test_protocol.py`)**: 1:1 Python port of `CRC-8/MAXIM` and 13-byte little-endian framing; center target frame HEX (`AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`) and single-bit corruption rejection match the JS implementation byte-for-byte (5/5 unit tests passing).
* **50 Hz Control Core & Multi-Scenario A/B Benchmark (`analytics/gimbal_sim.py`, `run_sim.py`)**: Models a 2-DOF 20 kg servo plant (first-order lag, slew-rate & mechanical limits) paired with first-order LPF, deadband anti-windup PID, and the **5-state FSM (`IDLE / SEARCH / TRACK / PREDICT / PROTECT`)** across step response, sinusoidal tracking, 0.8 s occlusion / 3.5 s target-loss recovery, and `>3.5 A` stall protection, exporting a 50 Hz CSV telemetry sample.
* **Live Closed-Loop Web-to-Python Bridge (`analytics/live_sim_bridge.py`)**: Zero-dependency `ThreadingHTTPServer` + 50 Hz control thread that ingests real 13-byte binary frames from Chrome, applies fixed-webcam FOV closed-loop feedback compensation, and upgrades `vision.js` with triple false-positive filtering (`0.60` confidence, `≥8%` minimum size, and `0.55–1.6` aspect ratio).

---

## 5. STM32F401 FreeRTOS Real-Time Firmware Core (Milestone 4 Complete)

* **Full Peripheral & Clock Architecture (`AURORA_Gimbal.ioc`, `Core/Src/`)**: Configured `STM32F401CCU6` at **`84 MHz`** from the external `25 MHz` HSE crystal with `TIM1` HAL timebase, `TIM2 CH1/CH2` (`PA0/PA1`) exact `50 Hz` servo PWM (`1 µs/tick`, `500–2500 µs`), `USART1` (`DMA2_Stream2` circular + `IDLE`) for BLE, `USART2` (`DMA1_Stream6`) for telemetry, `I2C1` (`400 kHz` open-drain), and `PB1` falling-edge `EXTI1` hardware E-stop.
* **Bit-Exact C Protocol & Smoothed 50 Hz Control Core (`aurora_protocol.c`, `aurora_control.c`)**: 1:1 C port of `CRC-8/MAXIM` 13-byte framing (with power-on self-test for `"123456789" -> 0xA1`, center frame `CRC8=0xD6`, and single-bit tamper rejection), upgraded on hardware with **per-axis physical travel mapping (`270°` Yaw centered at `135°`, `±45°` Pitch around vertical `0°`)**, **continuous soft deadband (`±8 px`)**, **low-pass filtered derivative + output command smoothing**, and the **5-state FSM (`IDLE / SEARCH / TRACK / PREDICT / PROTECT`)**.
* **4-Task FreeRTOS & Zero-Blocking DMA/I2C (`freertos.c`, `aurora_comm.c`, `aurora_i2c_dev.c`)**: Decoupled `Control_Task` (50 Hz highest priority via `osDelayUntil`), `Vision_Rx_Task` (event-driven via `visionRxSem` binary semaphore with sliding-window sticky/split BLE packet recovery and `200 ms` DMA self-healing watchdog), `Monitor_Task` (10 Hz buttons + non-blocking 10 ms `OLED`/`INA219` I2C probe), and `Telemetry_Task` (50 Hz `VOFA+ JustFloat` / fixed-point `CSV` DMA output) synchronized via `stateMutex`; verified live end-to-end with **Android Offline PWA → `DX-BT24` BLE (`PB6/PB7`) → `STM32F401` → `XL4015` `6.0V` Dual 20 kg Gimbal Servos**.

![2026-12-19 Live 6.0V Dual-Servo Gimbal Bench Bring-Up with STM32F401 and BLE](Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg)

![Live Wireless BLE AI Face Tracking 50 Hz VOFA+ Waveforms](Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg)

---

## 6. Custom Altium Dual-Rail Carrier PCB & SI/PI Engineering (Milestone 5 Complete)

![2026-12-26 Altium Designer 26 2-Layer Dual-Rail Carrier PCB Auto-Layout & Dual GND Pour](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

* **Modular Plug-In Schematic (`Principle_Graph.SchDoc`)**: Carrier-board design strictly matching `hardware_wiring.md` and `electronic_bom.md` — **40 components, 139 logical pins, 26 nets** (23 named + `NetLED1_A..3_A`) with isolated `12V_IN → XL4015 6V_RAW → INA219 → 6V_SERVO` power rail and `Mini360 +5V / +3V3` logic rail, shared `GND`, `No-ERC` backfeed guards on USB-TTL/SWD power pins, `0805` SMD passives/LEDs, and THT module sockets.
* **Scripted AD26 Footprint Library & 0-Error ECO (`Create_AURORA_Footprints.pas/.PrjScr` → `AURORA.PcbLib`)**: One-click DelphiScript generates all **15/15 verified footprints** (including polarity-keyed `0805_LED`, `DO-214AC(SMA)`, `DC-005_THT`, `SW_POWER_THT`, `HDR-1x3/1x4/1x6/1x20_2.54mm_THT`, and `XL4015`/`Mini360`/`INA219` modules); synced `LED1–LED3` to `0805_LED` for 100% pin parity and clean ECO import into `AURORA_Carrier.PcbDoc`.
* **Analytical SI/PI Optimization (`AURORA_SI_PI_Analysis_Report.md`)**: IPC-2221 sizing of `2.50 mm` high-current trunks (`3.70 °C` rise @ 3 A, `11.81 °C < 12 °C` rise and `80.21 mV < 100 mV` drop @ 5 A), 2-layer microstrip impedance (`Z0 = 125.42 Ω` with `100 Ω` series PWM termination), `3W` crosstalk spacing, I2C pull-up edge analysis, `C1–C11` decoupling/`f_SRF`, and JLCPCB 2-layer manufacturing rules matched 1:1 with the script.
* **Automated 2-Layer Layout, Routing & Dual GND Pour (`AutoLayoutRoute_AURORA.pas/.PrjScr`)**: Builds a **`100.0 × 90.0 mm`** JLCPCB free-tier 2-layer board with exact **`15.24 mm`** non-mirrored BlackPill spacing, **`5.10 mm`** power-domain separation, **186 tracks, 40 vias** (3 parallel 5 A `6V_SERVO` transition vias + 22 GND stitching vias), full dual-sided `GND` solid pours, and idempotent `TInterfaceList` re-run cleanup — hardened live against AD26 `26.12.2` SDK constraints (read-only rule props, `TPolySegment` init, `eReliefConnectToPlane`, `NameAutoposition`, and `(25.4, 25.4) mm` default Main Board Region origin alignment).
* **Verification & Native AD26 DRC**: Passed automated Python black-box geometry/netlist/parity audit (`tests/verify_aurora_pcb.py`) and native AD26 `Tools → Design Rule Check` (`Design Rule Check - AURORA_Carrier.drc`) with **0 violations across all 17 electrical, short-circuit, unrouted-net, clearance, width, hole-size, hole-to-hole, solder-mask-sliver, board-edge, and net-antenna rules** (only 13 cosmetic silkscreen-text clearances remain before fabrication export).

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
    │   └── pcb_altium/                    # Milestone 5: Altium Designer 26 project, SI/PI report & automation scripts
    │       ├── PCB_Project/               # PCB_Project.PrjPcb, Principle_Graph.SchDoc, AURORA.PcbLib, AURORA_Carrier.PcbDoc
    │       │                              # AURORA_SI_PI_Analysis_Report.md, AD26 .pas/.PrjScr scripts & DRC outputs
    │       └── tests/verify_aurora_pcb.py # Automated geometry, netlist parity & JLCPCB rule checker
    └── docs/                              # Architecture, binary protocol, dev log & test results
        ├── architecture.md                # Dual-rail power tree, STM32 pinout & FreeRTOS task design
        ├── communication_protocol.md      # 13-byte BLE vision frame & VOFA+/CSV telemetry spec
        ├── development_log.md             # Chronological engineering log
        ├── test_results.md                # Quantitative A/B tracking & power analysis report
        └── gimbal_phone_holder_assembly.png
```

---

## 8. Development Roadmap & Milestones

- [x] **Milestone 1 — Mechanical CAD & Architecture (`milestone-1`)**: 2-DOF gimbal STEP normalization, 360° damped telescopic phone holder STLs, mechanical/electronic BOMs, and v2.2 dual-rail wireless architecture.
- [x] **Milestone 2 — Offline Web AI Vision & PWA (`milestone-2`)**: Offline MediaPipe JS face tracker, locked 13-byte `CRC-8/MAXIM` protocol with Node unit tests, Web Bluetooth transport + simulator, and standalone PWA verified on PC Chrome & Xiaomi 15 Pro.
- [x] **Milestone 3 — Python 50 Hz Virtual Gimbal & Live Closed-Loop Web Bridge (`milestone-3`)**: Bit-exact JS↔Python protocol verification, 2-DOF 50 Hz LPF/anti-windup PID/5-state FSM A/B simulation report, and live browser-to-Python closed-loop bridge with false-positive filtering.
- [x] **Milestone 4 — STM32F401 FreeRTOS Real-Time Firmware Core (`milestone-4`)**: Complete `STM32F401CCU6` peripheral setup (84 MHz HSE, `TIM2` 50 Hz PWM, `USART1/2` DMA, `I2C1`, `EXTI1`), 4-task FreeRTOS architecture (`Control / Vision_Rx / Monitor / Telemetry`) with `stateMutex` & `visionRxSem`, bit-exact C port of `CRC-8/MAXIM` + LPF/anti-windup PID/5-state FSM, `VOFA+ JustFloat`/CSV DMA telemetry, non-blocking `OLED`/`INA219` I2C probe, and USB DFU bare-board self-test verified (`1 Hz` heartbeat).
- [x] **Phase 2 — Breadboard Hardware & Dual-Servo Bring-Up (Core Verified)**: Completed BlackPill soldering, load-verified `XL4015` `6.0V` rail, live `DX-BT24` wireless AI tracking + **VOFA+** 50 Hz loop, dual 20 kg servo actuation (`270°` Yaw / `±45°` vertical-zero Pitch), and smooth control upgrades; loaded phone-holder fine-tuning follows mechanical clamp mounting.
- [x] **Milestone 5 — Custom Altium 2-Layer Dual-Rail PCB (`milestone-5`)**: Completed modular plug-in schematic (`40` comps / `139` pins / `26` nets), scripted `15/15` AD26 footprint library (`AURORA.PcbLib`), SI/PI analytical report, `100 × 90 mm` automated layout/routing/dual GND pours (`AutoLayoutRoute_AURORA.pas`), Python parity suite, and **0-electrical-error** native AD26 DRC; caliper check & JLCPCB fabrication order are next.
- [ ] **Phase 4 — Quantitative Benchmark & Documentation**: Record 50 Hz telemetry logs across controlled A/B tests, generate RMSE/overshoot/latency/power plots in [`test_results.md`](Project_AURORA/docs/test_results.md), and publish final demo media.
