<div align="center">

[English](README.md) | **中文**

# Project AURORA — 无线 AI 人脸追踪二自由度云台

**全栈嵌入式视觉、100 Hz 亚微秒实时舵机控制、Altium 双电源载板与 50 Hz 实机遥测数据分析闭环**

[![状态](https://img.shields.io/badge/状态-项目圆满收官%20(M1--M8)-2ea44f?style=flat-square)](Project_AURORA/docs/development_log.md)
[![主控](https://img.shields.io/badge/MCU-STM32F401%20FreeRTOS%20100Hz-0366d6?style=flat-square)](Project_AURORA/firmware_stm32/AURORA_Gimbal)
[![视觉](https://img.shields.io/badge/视觉-MediaPipe%20JS%2060fps%20离线PWA-8957e5?style=flat-square)](Project_AURORA/web_vision)
[![PCB](https://img.shields.io/badge/PCB-Altium%20AD26%20v3.0%20零DRC-f59e0b?style=flat-square)](Project_AURORA/hardware/pcb_altium)
[![数据分析](https://img.shields.io/badge/遥测分析-50Hz%20INA219%20NumPy%2FPandas-06b6d4?style=flat-square)](Project_AURORA/docs/test_results.md)

</div>

> **项目当前状态**：✅ **全栈圆满收官（Milestone 1–8 全部归档）** — 完整打通「3D 机械结构与阻尼抓架 → 手机端全离线 `60 fps` AI 视觉 PWA（`v17`）→ STM32F401 `100 Hz` / `0.0476 µs` FreeRTOS 实时控制（`RTC` 备份寄存器热复位单轴软回中 + 防甩飞 `PREDICT`）→ Altium Designer 26 v3.0 双电源载板参考/仿真归档 → `50 Hz` `INA219` 实机遥测与 `NumPy / Pandas` 数据驱动闭环优化验收」（详见 [`docs/test_results.md`](Project_AURORA/docs/test_results.md)）。

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/gimbal_phone_holder_assembly.png" alt="二自由度云台与阻尼抓架CAD总装" width="100%"/><br/>
      <sub><b>机械 CAD 设计</b> — 二自由度云台与 360° 阻尼伸缩手机抓架总装</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_bench_full_setup_2026-12-30.jpg" alt="实体云台与全套遥测台架实拍" width="100%"/><br/>
      <sub><b>实体总装台架</b> — 3D 打印阻尼抓架 + STM32 + BLE + XL4015 + INA219 实测现场</sub>
    </td>
  </tr>
</table>

### 终版核心实测性能指标总览

| 子系统 | 核心指标 | 终版实测结果 |
| :--- | :--- | :--- |
| **实时控制与 PWM** | STM32F401 32 位 `TIM2` 硬件 PWM | **`100 Hz` / `21 MHz`（`0.0476 µs` 分辨率，Yaw 达 `0.0064°/步`）** |
| **手机端离线 AI** | 小米 15 Pro 离线 PWA（`sw.js` `v17`） | **`2448×3072 · 60 fps`（`6.8~20 ms`），`±75°` 歪头/侧脸 0 丢锁** |
| **闭环追踪精度** | `5,440` 帧 11 列 CSV（`49.80 Hz`） | **`RMSE 55.54 / 45.54 px`**，中位径向误差 **`22.56 px`**，外圆锁稳 **`56.11%`** |
| **静态锁稳抖动** | 20 段连续锁稳（累计 `39.84 s`） | **`Yaw σ = 0.0454°` / `Pitch σ = 0.0129°`**（最佳段 **`0.0000°`**） |
| **实测功耗与母线** | `50 Hz` `INA219` 高边实时监测 | **均值 `100.2 mA (0.59 W)`**，峰值 **`679.1 mA`**，**`0` 次掉电**，母线 **`5.87 V`**（$R_{\text{eff}} \approx 0.21\ \Omega$） |
| **热复位防浪涌** | `RTC` 备份寄存器分时单轴软回中 | 复位峰值电流直降 **`-76.1%`**（`1,327 mA → 316.9 mA`），彻底消除 `1.80 s` 电源打嗝 |
| **Altium PCB v3.0** | AD26 原生 DRC 与嘉立创 DFM 归档 | **`45` 器件 / `26` 网络**，**0 电气 DRC 违例**，**嘉立创自动审核 PASS** |

---

## 1. 系统架构总览

本项目对标商用手机稳定器，彻底省去日常运行中的电脑中转与多余线束，采用 **“手机本地 AI 感知 + BLE 无线透传 + MCU 强实时控制 + 50 Hz 遥测闭环分析”** 异构架构：

- **视觉感知端（夹在云台上的 Android 手机）**：Chrome 离线 PWA（`web_vision/`）运行本地 **MediaPipe Face Detector（WASM SIMD）**，以 `30~60 fps` 实时检测并经 **Web Bluetooth** 无线透传 13 字节 `CRC-8/MAXIM` 二进制帧。
- **实时控制端（`STM32F401CCU6` + FreeRTOS）**：`USART1 + DMA + IDLE` 零阻塞收包，以 `100 Hz` 周期运行 **5 状态有限状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）**、三阶加加速度平滑、速度前馈与防反冲 Smith 预估控制，输出 `21 MHz` 亚微秒级 PWM 驱动双 20 kg 金属齿舵机。
- **双电源域隔离与高边测流**：**6.0V/5A 舵机动力轨**（串联 `INA219` `50 Hz` 实时测流/测功率）与 **5V/3.3V 逻辑轨** 物理隔离，并完成制造级 **Altium Designer 26 v3.0** 双层载板参考归档。
- **量化遥测与数据分析（`CH340G` + Python）**：独立 `USART2` DMA 通道以 **`50 Hz` 输出 11 列完整 `CSV`**（亦兼容 `VOFA+ JustFloat`），配合 `pyserial + NumPy + Pandas + Matplotlib` 实现一键录制、故障溯源与多维度性能评估。

详细设计规范：[`architecture.md`](Project_AURORA/docs/architecture.md) · [`communication_protocol.md`](Project_AURORA/docs/communication_protocol.md) · [`hardware_wiring.md`](Project_AURORA/hardware/hardware_wiring.md)。

---

## 2. 机械结构与 3D 打印成果（Milestone 1）

* **二自由度云台模型标准化**：清理原厂 STEP 装配体（`Servo_2DOF_Gimbal_3D_Model.stp`，含 `Servo_S20C` 20 kg 俯仰舵机与 `270°` 偏航大舵机）乱码并统一英文命名。
* **360° 阻尼旋转可伸缩手机抓架**：
  * 与顶板 `UZHIJIA_4_2_1` 7 孔（`0.000 mm` 同轴误差）及 `25.4 mm` 防转抱边槽精确配合；
  * **360° 无级阻尼转向盘**：`Part1` 定子 + `Part2` 一体转子滑轨壳体 + `M4×25` 中心轴 + `Ø27×Ø10×2 mm` 硅胶阻尼垫片 + 波形弹垫与尼龙防松螺母，支持横/竖屏及任意角度无级悬停；
  * **双导杆伸缩夹臂**：`Part4 / Part5`（`1.175 mm` 加厚孔壁 + 孔底 U 型拉簧防脱倒钩）配 `Ø4×Ø3×43 mm` 空心不锈钢管与穿心拉簧，兼容 `64~92 mm` 手机宽度。
* **DFM 几何校验**：全部 5 个可打印 `.stl` 均通过水密流形、正体积、零翻转法线与通孔穿透校验。采购清单见 [`others/models/BOM_list.md`](others/models/BOM_list.md) 与 [`electronic_bom.md`](Project_AURORA/hardware/electronic_bom.md)。

---

## 3. 手机端全离线 AI 视觉与独立 PWA（Milestone 2 / 6 / 8 — `sw.js` `v17`）

* **「严进宽守」6 关键点防误检抗歪头管线（`web_vision/js/vision.js`）**：
  * **未锁定寻人（严进）**：结合 **6 关键点面部解剖拓扑校验（`validateFaceAnatomy`）**、远距/可疑框 **`2.5×` 原画无损变焦验真（Zoom-Verify）**、**`12×12` YCbCr 肤色软评分** 与 **3 帧时空一致确认（`eff ≥ 0.68`）**，彻底拦截椅背/插座/阴影误检并保持 3~4.5 米远距锁定；
  * **已锁定跟人（`v17` 宽守 + `1.5 s` 短时记忆）**：锁住真人后对原位置近邻自动切换宽守态，支持 **`±75°` 大幅歪头**、大幅半侧脸（取消单耳遮挡硬杀）、置信度下探至 **`0.28 / 0.32`**、1~2 帧运动模糊锚点保持、极端歪头人脸框中心降级续锁与 **1 帧秒重锁**——终版实测正面与大歪头/侧脸段 **0 次丢锁**。
* **`60 fps / 6.8~20 ms` 极速全分辨率引擎（`vision.js`、`app.js`、`style.css`）**：本地托管 `@mediapipe/tasks-vision` WASM SIMD（小米 15 Pro 真机实测 `CPU` 较 Adreno 830 WebGL `GPU` 快近一倍且更稳，内置 `4 s` 超时回退），请求原生 `2448×3072` 最广角视野并经 `384/256 px` 离屏推理提速 `6.25×`；配套横屏分栏 UI、`BroadcastChannel` 跨标签页自动释放前摄及标准正圆绿叉迟滞区（`26.5 / 12.0 px`）。
* **13 字节 `CRC-8/MAXIM` 协议与离线独立 PWA（`protocol.js`、`ble.js`、`sw.js` `v17`）**：统一 `640×480` 虚拟坐标系（`test_protocol.mjs` 4/4 通过）、最高 `~45 Hz` 防拥塞 BLE 透传，离线缓存拔线独立运行。

> 🎬 **手机端实机跟拍录屏（`2448×3072 · 60 fps / 6.8 ms`、`BLE 已连接`、`6点验真 97%`）**：[`pwa_v26_ble_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/pwa_v26_ble_tracking_demo_2026-12-28.mp4)

---

## 4. Python 50 Hz 虚拟云台仿真与实时联调桥（Milestone 3）

![50 Hz 虚拟云台多工况 A/B 对比仿真报告](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **JS ↔ Python 协议逐字节一致（`analytics/protocol.py`、`test_protocol.py`）**：1:1 复现 `CRC-8/MAXIM` 与 13 字节小端编解码（中心帧 HEX `AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`，5/5 单测通过）。
* **50 Hz 控制核心与 4 工况 A/B 仿真（`analytics/gimbal_sim.py`、`run_sim.py`）**：构建 2-DOF 20 kg 舵机物理模型，完成阶跃、正弦、遮挡预测/巡航及 `>3.5 A` 堵转保护 4 组 A/B 对比。
* **网页人脸 ↔ Python 虚拟云台实时联调桥（`analytics/live_sim_bridge.py`）**：零依赖 `ThreadingHTTPServer` + 50 Hz 线程直接接收浏览器真实二进制帧，在无硬件环境下完成全链路闭环验证。

---

## 5. STM32F401 FreeRTOS 实时控制固件核心（Milestone 4 / 6 / 8）

* **`100 Hz` + `21 MHz` 亚微秒 PWM 外设架构（`AURORA_Gimbal.ioc`、`tim.c`、`Core/Src/`）**：`STM32F401CCU6` 主频 **`84 MHz`**，32 位 **`TIM2 CH1/CH2`（`PA0/PA1`）运行于 `21 MHz (PSC=3)` / `100 Hz (ARR=209999)`，脉宽分辨率达 `0.0476 µs`（Yaw 达 `0.0064°/步`）**；配合 `USART1`（`PB6/PB7` DMA+IDLE 接 BLE）、`USART2`（`PA2/PA3` `50 Hz` 11 列 CSV DMA）、`I2C1`（`PB8/PB9` `400 kHz`）及 `PB1` `EXTI1` 急停。
* **零自激强阻尼 `100 Hz` 控制、防甩飞 `PREDICT` 与数据标定限位（`aurora_control.h/.c`）**：
  * **丝滑死刹闭环**：三阶加加速度平滑 S 曲线（`AURORA_JERK_ACC_ALPHA = 0.46`）+ 速度前馈 + 防反冲钳位 Smith 预估（`235 / 265 px`）+ 1 拍零滑行死刹 + 纵向独立秒锁（`±10 px`）+ 迟滞双圆归心（`26.5 / 12.0 px`）；
  * **实测标定安全行程**：Yaw `270°`（`[5°, 265°]`，中位 `135°`）；Pitch 由 `±90°` 精准定界为 **`[-72°, +78°]`**（总行程 `150°`），卡在 `81.5°` 机械碰壁前 `3.5°` 停稳；
  * **防甩飞 `PREDICT`**：`AURORA_PREDICT_DECAY = 0.935f` 并限幅初速（`Yaw ≤ 110 °/s`、`Pitch ≤ 45 °/s`），丢脸后 `~0.4 s` 内温和刹稳（实测最大滑行仅 `8.3°`），原地等重锁、彻底杜绝高速甩飞 `135°`。
* **FreeRTOS 4 任务 + `RTC` 备份寄存器热复位单轴软回中（`freertos.c`、`aurora_comm.c`、`aurora_i2c_dev.c`）**：
  * `Control_Task`（`100 Hz` 最高优先级）实时将当前双轴角写入 `RTC->BKP0R / BKP1R`；按 `NRST` 热复位后 **0° 阶跃起播**，走 **分时单轴软回中（先 `35 °/s` 回 `Yaw`，到位后再 `20 °/s` 轻抬 `Pitch`）**；冷上电则 `400 ms` 双轴错峰启动；
  * `Monitor_Task` 升级为 **`50 Hz (20 ms)` `INA219` 高速采样**（`0x40`、`0.1 mA/LSB`），与 `Telemetry_Task`（`50 Hz` 11 列 CSV DMA）1:1 同步。

> 🎬 **第三视角实体云台同步无线跟拍演示视频**：[`gimbal_live_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/gimbal_live_tracking_demo_2026-12-28.mp4)

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg" alt="阶段2双舵机6V联调" width="100%"/><br/>
      <sub><b>阶段 2 联调</b> — XL4015 6.0V 独立供电与双 20 kg 舵机首次闭环</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg" alt="VOFA+ 无线跟拍50Hz实时波形" width="100%"/><br/>
      <sub><b>VOFA+ 波形调参</b> — 手机 BLE 无线跟拍 50 Hz 实时闭环曲线</sub>
    </td>
  </tr>
</table>

---

## 6. Altium 自研双电源载板 v3.0 与 SI/PI 工程（Milestone 7 — 参考与仿真归档）

![Altium Designer 26 双层双电源载板全自动布局布线与双面 GND 铺铜成品](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

> **工程决策：不打实物板，仅作完整参考与仿真归档** — 现有实机台架已完整跑通控制闭环与全部数据分析验收，单台 DIY 打板加贴片（`¥75 ~ ¥140+`）无额外算法收益，故 v3.0 完整工程（`PCB_Project/` 与 `JLCPCB_SMT/`）作为已通过制造级审查的**参考、修正基线与 2D/3D/SI-PI 仿真归档**保留。

* **v3.0 最终参考版（`Principle_Graph.SchDoc`、`AURORA_Carrier.PcbDoc`、`JLCPCB_SMT/`）**：`100.0 × 90.0 mm` 2 层 FR-4，含 **45 个电气器件**（34 顶层贴片 + 11 裸穿孔直插）+ 4 颗四角 M3 孔、**26 条网络**，集成板载 `TPS563201DDCR` `12V→5V` 同步降压 + `SS54` 防倒灌、双 12V 输入（`DC-005 || J1`）、SWD 朝外布局、**10 个内嵌 AP214 `.step` 3D 实体**、独立 `.kicad_pcb / .glb` 预览，通过 **AD26 原生 DRC 0 电气违例** 与 **嘉立创自动 DFM 审核 PASS**。

---

## 7. 实机 50 Hz INA219 遥测闭环与数据驱动终版验收（Milestone 8 已完成）

<table>
  <tr>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_wiring_ina219_telemetry_2026-12-30.jpg" alt="INA219 与 CH340G 实测接线特写" width="100%"/><br/>
      <sub><b>遥测接线特写</b> — 高边串联 INA219 (`PB8/PB9`)、CH340G USB-TTL (`PA2`)、ST-Link V2、DX-BT24 与 XL4015</sub>
    </td>
    <td align="center" width="50%">
      <img src="Project_AURORA/docs/final_bench_full_setup_2026-12-30.jpg" alt="全套实机采集分析桌面" width="100%"/><br/>
      <sub><b>全链路实采台架</b> — 50 Hz 11 列 CSV 实时落盘接入 Python (`NumPy / Pandas / Matplotlib`) 分析</sub>
    </td>
  </tr>
</table>

### 数据驱动的问题定位与 4 项精准修复
依托自研采集与诊断套件 [`record_telemetry.py`](Project_AURORA/analytics/record_telemetry.py)、[`analyze_telemetry.py`](Project_AURORA/analytics/analyze_telemetry.py) 和 [`generate_test_report.py`](Project_AURORA/analytics/generate_test_report.py)，从实机 `50 Hz` `INA219` 波形中精准定位并根治了 **4 项真实硬件/算法痛点**：

1. **根治 Reset 上举 `1.80 s` 电源过流打嗝**：波形抓出复位瞬间双轴阶跃抽大电流（`1,051~1,499 mA`）触发上游电源精准 `1.80 s` 周期完全断电（`0.0 mA`）；通过 **`RTC` 备份寄存器记忆角位 + 单轴分时软回中（先 `35 °/s` 回 Yaw、再 `20 °/s` 轻抬 Pitch）**，将 Reset 峰值电流直降 **`76.1%`**（`1,326.6 mA → 316.9 mA`，均值 `104.1 mA`），实现 **0 掉电**。
2. **数据精准标定 Pitch 机械碰壁点**：逐帧对齐电流发现 **`~81.5°`** 开始碰壁堵转（`92.7 → 417.9 → 728.8 → 1,380.2 mA`）；将软限位定界为 **`[-72°, +78°]`**，直抵 `+78.0°` 全程零堵转。
3. **根治 `PREDICT` 高速丢脸甩飞 `135°`**：将 `AURORA_PREDICT_DECAY` 由 `0.992` 收敛至 **`0.935`** 并限幅初速，实测最大滑行仅 **`8.3° (Yaw) / 6.2° (Pitch)`**，`0.4 s` 即刹稳待重锁。
4. **手机视觉 `v17`「严进宽守」防歪头丢锁**：已锁态放宽至 **`±75°` 歪头、大侧脸、置信度 `0.32`** 及 `1.5 s` 1 帧秒重锁，实测正面锁稳与大歪头/侧脸测试 **0 次丢锁**。

### 终版标准工况验收数据总表（`final_acceptance_20261230.csv` — `5,440` 帧 / `109.23 s`）

| 运行工况 | 帧数 | 时长 | 平均电流 | 中位数 | P95 电流 | 峰值电流 | 平均功率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`TRACK` 锁稳驻留（`\|err\| ≤ 26.5 px`）** | `2,190` | `43.80 s` | **`79.6 mA`** | `72.4 mA` | `149.3 mA` | `383.2 mA` | **`0.47 W`** |
| **`TRACK` 动态追焦（`\|err\| > 26.5 px`）** | `1,713` | `34.26 s` | **`141.4 mA`** | `115.6 mA` | `351.8 mA` | `679.1 mA` | **`0.82 W`** |
| **`SEARCH` 自动正弦巡航** | `1,159` | `23.18 s` | **`82.3 mA`** | `65.1 mA` | `191.0 mA` | `444.4 mA` | **`0.48 W`** |
| **`PREDICT` 防甩刹停** | `228` | `4.56 s` | **`83.9 mA`** | `70.2 mA` | `268.2 mA` | `493.8 mA` | **`0.49 W`** |
| **`IDLE` 单轴分时软复位** | `150` | `3.00 s` | **`104.1 mA`** | `85.1 mA` | `250.3 mA` | **`316.9 mA`** | **`0.61 W`** |
| **全量合计** | **`5,440`** | **`109.23 s`** | **`100.2 mA`** | **`78.4 mA`** | **`258.8 mA`** | **`679.1 mA`** | **`0.59 W`** |

- **能耗与续航**：`109.23 s` 总耗能 `63.85 J`（均值 `0.59 W`），若配 `2S 2000 mAh (14.8 Wh)` 锂电池（88% 效率）理论连续跟拍续航约 **`22.2 小时`**。
- **6V 母线真实带载特性**：用 `4,207` 个 `INA219` 实测 `V_bus = P / I` 点线性拟合得 $V_{\text{bus}} \approx 5.90\text{ V} - 0.21\ \Omega \cdot I$（均值 **`5.87 V`**，高载中位 **`5.86 V`**，P05 **`5.72 V`**）。完整报告见 [`docs/test_results.md`](Project_AURORA/docs/test_results.md)。

![终版 109.2s 50Hz 四联时序诊断图](Project_AURORA/analytics/output/reports/final_acceptance_20261230_report.png)

![终版 NumPy/Pandas 四联深度工程分析图](Project_AURORA/analytics/output/reports/final_acceptance_20261230_deep_analysis.png)

---

## 8. 仓库目录结构

```text
phoneholder_project/
├── README.md                              # 英文版项目首页（GitHub 默认展示）
├── README_zh.md                           # 中文版项目说明（本文档）
├── .gitignore                             # Git 忽略规则（已排除编译产物与 web_vision/vendor/）
├── others/models/                         # Milestone 1：3D CAD 模型、可打印 STL 与机械 BOM
│   ├── BOM_list.md / BOM_list.csv         # 机械五金 BOM、7 孔核对表与组装指南
│   ├── 01_Full_Assembly_STP/              # 完整云台 + 手机抓架 STEP 总装
│   ├── 02_3D_Print_STL/                   # 5 个已校验可直接打印的 STL 文件
│   ├── 03_Individual_Part_STP/            # 各零件独立 STEP 文件（毫米单位）
│   └── 04_Scripts_And_Archive/            # 参数化建模与几何校验 Python 脚本
└── Project_AURORA/                        # 嵌入式控制、自研 PCB、手机 AI 视觉与数据分析工程
    ├── requirements.txt                   # Python 依赖（pyserial / numpy / pandas / matplotlib）
    ├── web_vision/                        # Milestone 2 / 6 / 8：全离线 MediaPipe JS + Web BLE PWA（v17）
    │   ├── index.html / style.css         # 适配手机竖/横屏分栏的暗黑遥测界面
    │   ├── manifest.webmanifest / sw.js   # PWA 配置与离线 Service Worker（aurora-vision-v17）
    │   ├── test_protocol.mjs              # CRC-8/MAXIM 与 13 字节帧 Node 单元测试
    │   └── js/                            # protocol.js / vision.js（严进宽守）/ ble.js / app.js
    ├── firmware_stm32/                    # Milestone 4 / 6 / 8：STM32CubeIDE + FreeRTOS 4 任务固件
    │   └── AURORA_Gimbal/Core/            # aurora_protocol、aurora_control、aurora_comm (11列 CSV DMA)、
    │                                      # aurora_i2c_dev (50 Hz INA219) 与 freertos.c (RTC 热复位软回中)
    ├── analytics/                         # Milestone 3 & 8：虚拟仿真 + 实机 50 Hz 遥测采集与深度分析套件
    │   ├── protocol.py / test_protocol.py # CRC-8/MAXIM 13 字节跨端编解码与单元测试
    │   ├── gimbal_sim.py / run_sim.py     # 2-DOF 虚拟云台模型与 4 工况 A/B 仿真
    │   ├── live_sim_bridge.py             # 网页人脸识别 <-> 50 Hz 虚拟云台实时联调桥
    │   ├── record_telemetry.py            # 自动寻口、兼容 CSV/JustFloat 双模式的 50 Hz 串口录制工具
    │   ├── analyze_telemetry.py           # NumPy/Pandas/Matplotlib 4 联时序分析与母线压降计算
    │   ├── generate_test_report.py        # 4 联深度工程图（靶心/CDF/箱线图/内阻拟合）与报告生成器
    │   └── output/                        # 仿真报告图 + raw/ 与 reports/ 终版实测归档
    ├── hardware/                          # 机械 BOM、电子 BOM、接线参考与 Altium PCB v3.0 归档
    │   ├── bill_of_materials.md           # 机械与 3D 打印件 BOM
    │   ├── electronic_bom.md              # 电子模块、元器件、线材与工具 BOM
    │   ├── hardware_wiring.md             # 面包板与载板接线参考
    │   └── pcb_altium/                    # Milestone 5 & 7：Altium AD26 v3.0 载板参考/仿真归档
    │       ├── PCB_Project/               # .PrjPcb、.SchDoc、.PcbLib (10 个 STEP 3D)、.PcbDoc、SI/PI 报告与 DRC
    │       ├── JLCPCB_SMT/                # 归档的 v3.0 Gerber.zip、2D/3D 预览(.kicad_pcb/.glb)、BOM/CPL
    │       └── tests/verify_aurora_pcb.py # 自动化几何、网表、丝印与 SMT 一致性校验脚本
    └── docs/                              # 架构文档、通信协议、开发日志、终版验收报告与实拍素材
        ├── architecture.md                # 双电源域、STM32 引脚分配表与 FreeRTOS 任务设计
        ├── communication_protocol.md      # 13 字节 BLE 视觉协议与 VOFA+/CSV 遥测规范
        ├── development_log.md             # 完整工程开发日志（Milestone 1–8）
        ├── test_results.md                # 终版 50 Hz 追踪精度、功耗与母线压降量化验收报告
        ├── final_bench_full_setup_2026-12-30.jpg        # 终版全套云台与遥测台架实拍全景图
        ├── final_wiring_ina219_telemetry_2026-12-30.jpg # INA219 + CH340G + ST-Link + XL4015 通电接线特写
        ├── pwa_v26_ble_tracking_demo_2026-12-28.mp4     # 手机端 60 fps / 6.8 ms BLE 跟拍录屏演示
        ├── gimbal_live_tracking_demo_2026-12-28.mp4     # 第三视角实体云台同步无线跟拍演示视频
        └── gimbal_phone_holder_assembly.png             # 机械 CAD 总装渲染图
```

---

## 9. 开发路线图与里程碑（全部收官）

- [x] **Milestone 1 — 机械结构与架构定稿**：二自由度云台 STEP 标准化、360° 阻尼伸缩手机抓架（5 个验证通过 `.stl`）、BOM 与双电源无线架构。
- [x] **Milestone 2 — 离线 Web AI 视觉与独立 PWA**：本地 MediaPipe JS、`CRC-8/MAXIM` 13 字节协议与 Node 单测、Web Bluetooth 透传及安卓离线 PWA。
- [x] **Milestone 3 — Python 50 Hz 虚拟云台仿真与实时联调桥**：JS↔Python 协议逐字节一致、4 工况 A/B 仿真与浏览器直连 Python 实时闭环桥。
- [x] **Milestone 4 — STM32F401 FreeRTOS 实时控制固件核心**：`84 MHz` HSE、`TIM2` PWM、`USART1/2` DMA+IDLE、`I2C1`、4 任务 FreeRTOS 与 USB DFU 真机点亮。
- [x] **Milestone 5 — Altium 双层双电源载板 v2.3**：实板精校原理图/封装/自动布线脚本与嘉立创经济型 SMT 归档（自动化校验 100% PASS）。
- [x] **Milestone 6 — 实体总装、`100 Hz` 亚微秒死刹控制与 v2.6 视觉**：机械总装落地、`21 MHz`（`0.0476 µs`）PWM、三阶平滑 + 防反冲 Smith 预估 + 1 拍死刹、`60 fps` 6 点验真 PWA 与双视角实拍视频。
- [x] **Milestone 7 — Altium 载板 v3.0 参考与仿真归档**：板载 `12V→5V` `TPS563201` + 防倒灌、SWD 朝外、10 个内嵌 AP214 `.step` 3D 模型、AD26 原生 DRC 0 电气违例、嘉立创 DFM PASS（仅作参考与仿真归档）。
- [x] **Milestone 8 — 实机 `50 Hz` `INA219` 遥测闭环、数据驱动优化与终版验收**：`50 Hz` `INA219` + 11 列 CSV DMA + Python `NumPy/Pandas/Matplotlib` 诊断套件；彻底根除 `1.80 s` 复位电源打嗝（`RTC` 单轴软回中峰值降 `76.1%` 至 `316.9 mA`）、标定 `[-72°, +78°]` 限位、修掉 `PREDICT` 甩飞（`≤ 8.3°`）、升级 `v17` `±75°` 歪头宽守锁脸（`0` 丢锁、均值 `0.59 W`、`RMSE 55.5 / 45.5 px`）。**项目圆满收官。**
