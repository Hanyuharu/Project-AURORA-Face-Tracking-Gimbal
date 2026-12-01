**English** | [中文](README_zh.md)

# Project AURORA — Wireless AI Face-Tracking 2-DOF Gimbal

**End-to-End Embedded Vision & Real-Time Servo Tracking Gimbal** *(Android On-Device MediaPipe AI + BLE + STM32F4 FreeRTOS + Custom Altium Dual-Rail PCB + Python Telemetry Analytics)*

> **Project Status**: 🚀 Active Development — Milestone 1 (Mechanical CAD & 3D-Printable Holder) completed; **2026-12-02** completed Stage 1 Day 1 (`web_vision/` offline MediaPipe AI + CRC-8/MAXIM 13-byte protocol + standalone PWA verified on PC Chrome & Xiaomi 15 Pro).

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

## 3. Repository Structure

```text
phoneholder_project/
├── README.md                              # Project overview (English)
├── README_zh.md                           # Project overview (Chinese)
├── .gitignore                             # Git ignore rules
├── others/models/                         # Milestone 1: 3D CAD, printable STLs & mechanical BOM
│   ├── BOM_list.md                        # Full mechanical BOM, 7-hole alignment & assembly guide
│   ├── BOM_list.csv                       # Excel-ready BOM table
│   ├── 01_Full_Assembly_STP/              # Full gimbal + phone holder STEP assemblies
│   ├── 02_3D_Print_STL/                   # 5 verified print-ready STL files
│   ├── 03_Individual_Part_STP/            # Individual millimeter-unit STEP parts
│   └── 04_Scripts_And_Archive/            # Parametric Python STEP/STL generator & audit scripts
└── Project_AURORA/                        # Embedded control, PCB, web AI vision & analytics
    ├── requirements.txt                   # Python dependencies for simulation & telemetry analysis
    ├── web_vision/                        # Android Chrome single-page AI tracker (MediaPipe JS + Web BLE)
    ├── firmware_stm32/                    # STM32CubeIDE + FreeRTOS firmware (DMA, PID, FSM, INA219, OLED)
    ├── analytics/                         # Python virtual gimbal PID simulation & CSV benchmark scripts
    ├── hardware/                          # Mechanical BOM, electronic BOM, wiring & Altium PCB project
    │   ├── bill_of_materials.md           # Mechanical & 3D-print BOM
    │   ├── electronic_bom.md              # Electronic modules, PCB passives & tools BOM
    │   ├── hardware_wiring.md             # Breadboard & carrier-board wiring reference
    │   └── pcb_altium/                    # Altium Designer schematics, 2-layer PCB & Gerbers
    └── docs/                              # Architecture, binary protocol, dev log & test results
        ├── architecture.md                # Dual-rail power tree, STM32 pinout & FreeRTOS task design
        ├── communication_protocol.md      # 13-byte BLE vision frame & VOFA+/CSV telemetry spec
        ├── development_log.md             # Chronological engineering log
        ├── test_results.md                # Quantitative A/B tracking & power analysis report
        └── gimbal_phone_holder_assembly.png
```

---

## 4. Development Roadmap (Software-First -> Breadboard -> PCB -> Analytics)

1. **Phase 1 — Software & Simulation**: Build the Android Chrome MediaPipe + Web Bluetooth tracker (`web_vision/`), verify filtering/anti-windup PID in Python simulation (`analytics/`), and scaffold the STM32CubeIDE FreeRTOS firmware (`firmware_stm32/`).
2. **Phase 2 — Breadboard Hardware-in-the-Loop**: Assemble the 3D-printed holder onto the 2-DOF gimbal, tune the `6.0V` servo supply, and validate live wireless BLE face tracking + **VOFA+** PID tuning on breadboard.
3. **Phase 3 — Custom Altium 2-Layer PCB**: Design schematics & 2-layer layout with isolated `6V/5A` servo rail, `INA219` current sensing, and OLED interface; fabricate, solder, and integrate into a wire-free unit.
4. **Phase 4 — Quantitative Benchmark & Documentation**: Record 50 Hz telemetry logs across controlled A/B tests, generate RMSE/overshoot/latency/power plots in [`test_results.md`](Project_AURORA/docs/test_results.md), and publish final demo media.
