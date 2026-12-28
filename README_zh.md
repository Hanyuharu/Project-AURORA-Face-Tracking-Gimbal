[English](README.md) | **中文**

# Project AURORA — 无线 AI 人脸追踪二自由度云台

**全栈嵌入式视觉与实时舵机追踪云台** *（Android 手机本地 MediaPipe AI + BLE 无线透传 + STM32F4 FreeRTOS + Altium 自研双电源载板 + Python 遥测数据分析）*

> **项目当前状态**：🚀 持续开发中 — **Milestone 1–6 及 12-28 实机深度精调已全部完成**：机械总装实机落地；**STM32 固件升级至 `100 Hz` + `21 MHz` 亚微秒 PWM（`0.0476 µs`）+ 三阶加加速度丝滑提速 + 速度前馈 + 防反冲 Smith 预估 + 1 拍零滑行死刹 + 纵向独立到位秒锁（`±10 px`）+ 迟滞双圆归心（`26.5 px / 12.0 px`）**；**手机离线 PWA 升级至 v2.6（`sw.js` `v15`，6 关键点面部拓扑防误检 + 远距 `2.5×` 无损变焦验真 + 跨标签页前摄自动释放 + 小米 15 Pro 全分辨率 `60 fps / 6.8~20 ms` 实测）**，已附双视角无线实机跟拍演示视频；同时 Altium v2.3 双电源载板与嘉立创经济型 SMT 下单包 100% 校验通过。下一步：收到打样载板手焊 10 处排母/排针与 `1000 µF` 电容装机 → 阶段 4 量化遥测 A/B 分析报告。

![二自由度云台与阻尼伸缩手机抓架总装图](Project_AURORA/docs/gimbal_phone_holder_assembly.png)

---

## 1. 系统架构总览（v2.2 无线全栈版）

本项目对标商用手机稳定器架构，彻底省去日常使用时的电脑中转与多余线束，采用 **“手机本地 AI 感知 + BLE 无线透传 + MCU 强实时控制”** 闭环：

- **视觉感知端（夹在云台上的 Android 手机）**：在手机 Chrome 浏览器中运行轻量单页应用（`web_vision/`），调用本地 **MediaPipe Face Detector (JS)** 以 30~60 fps 进行人脸检测（推理耗时仅 5~10 ms），通过 **Web Bluetooth API** 无线发送 13 字节带 CRC8 校验的目标帧。
- **实时控制端（`STM32F401CCU6` + FreeRTOS）**：通过 `UART1 + DMA + 空闲中断` 零阻塞接收 BLE 坐标帧，以 50 Hz 固定周期运行 **5 状态有限状态机（待机 / 巡航 / 追踪 / 丢失惯性预测 / 过流保护）** 与 **滤波 + 抗积分饱和 PID**，输出两路精准 PWM 驱动 20kg 级金属齿大舵机。
- **自研双电源载板（Altium Designer）**：将 **6V/5A 大电流舵机轨**（含 `1000 µF` 储能滤波及串联 `INA219` 实时测流/堵转保护）与 **5V/3.3V 逻辑轨** 物理隔离，集成 `0.96` 寸 OLED 状态显示与模式/急停按键。
- **量化调试与数据分析（VOFA+ & Python）**：板载独立 `UART2` 遥测接口，支持 **VOFA+** 实时波形调参，以及 50 Hz CSV 日志落盘，用 Python 完成多组控制算法的 **RMSE、超调量、调节时间、P99 延迟分布与功耗** A/B 对比分析报告。

详细电源树、STM32 精确引脚表及二进制通信协议见 [`architecture.md`](Project_AURORA/docs/architecture.md) 与 [`communication_protocol.md`](Project_AURORA/docs/communication_protocol.md)。

---

## 2. 机械结构成果（Milestone 1 已完成）

* **云台模型整理**：修复原厂二自由度云台 STEP 模型（`Servo_2DOF_Gimbal_3D_Model.stp`，含 `Servo_S20C` 20kg 级俯仰双轴舵机与底座大舵机）的 GBK 乱码，统一标准化英文零件名。
* **360° 阻尼旋转可伸缩手机抓架**：
  * 与云台顶板 `UZHIJIA_4_2_1` 7 孔（`0.000 mm` 圆心误差）及 `25.0 mm` 抱边槽精确配合；
  * 内置 **360° 无级阻尼转向盘**（`Part1` 定子 + `Part2` 转子 + `M4×25` 中心轴 + `Ø27×Ø10×2 mm` 硅胶垫片 + 波形弹垫与防松螺母），支持横竖屏及任意角度悬停；
  * 设计 **双向伸缩夹臂**（`Part4` & `Part5` 孔底内置防脱 U 型倒钩、`1.175 mm` 加厚孔壁 + `Ø4×Ø3×43 mm` 空心滑杆 + 穿心拉簧），兼容 `64 ~ 92 mm` 手机宽度。
* **DFM 校验**：5 个 `.stl` 文件全部通过水密性、正体积、零翻转法线与通孔射线穿透验证。完整采购清单见 [`others/models/BOM_list.md`](others/models/BOM_list.md) 与 [`Project_AURORA/hardware/electronic_bom.md`](Project_AURORA/hardware/electronic_bom.md)。

---

## 3. 手机端全离线 AI 视觉与独立 PWA 成果（Milestone 2 & Milestone 6 升级至 v2.6）

* **五重高精度防误检与远距 `2.5×` 变焦验真（`web_vision/js/vision.js`）**：本地托管 `@mediapipe/tasks-vision` WASM SIMD（小米 15 Pro Chrome DevTools 真机实测 `CPU` 较 Adreno 830 WebGL `GPU` 快近一倍且更稳，内置 `GPU` `4 s` 超时自动回退）与 `blaze_face_short_range.tflite`；构建 **6 关键点面部解剖拓扑校验（`validateFaceAnatomy`，尺度与歪头不变）+ 远距/可疑目标 `2.5×` 原画无损二次变焦验真 + `12×12` YCbCr 肤色软评分 + 3 帧时空一致确认**，彻底杜绝椅背/插座等误检且保持 3~4.5 米远距锁定能力。
* **全分辨率 `60 fps / 6.8~20 ms` 极速引擎与跨标签页防抢占（`vision.js`、`app.js`、`style.css`）**：默认请求小米 15 Pro 最高原生 `4:3` 分辨率（`2448×3072`）与最小物理 `zoom`，离屏送检画布压缩至 `384 / 256 px`（减少 6.25 倍 WASM 像素拷贝）、低速平滑下限提至 `0.58` 砍掉 `~40 ms` 刹停滞后；新增**横屏专属分栏 UI**、**`BroadcastChannel` 跨标签页自动释放前摄** 与横/竖屏**标准正圆绿叉迟滞区（外圆 `26.5 px` / 内圆 `12.0 px`，与 STM32 1:1 同步）**。
* **13 字节协议与 45 Hz 无线独立 PWA（`protocol.js`、`ble.js`、`sw.js` `v15`）**：统一映射至 `640×480` 虚拟坐标系并附 **CRC-8/MAXIM** 校验（`test_protocol.mjs` 4/4 通过）；Web Bluetooth 上限 `~45 Hz` 防拥塞透传，Service Worker 采用 `no-cache` 联网即时更新 + 全量离线缓存，拔线独立运行。

> 🎬 **2026-12-28 手机端实时录屏演示（`2448×3072 · 60 fps / 6.8 ms`、`BLE 已连接`、`6点验真 97%`）**：[`pwa_v26_ble_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/pwa_v26_ble_tracking_demo_2026-12-28.mp4)

---

## 4. Python 50 Hz 虚拟云台仿真与网页实时闭环联调（Milestone 3 已完成）

![50 Hz 虚拟云台多工况 A/B 对比仿真报告](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **JS ↔ Python 跨端协议逐字节一致（`analytics/protocol.py`、`test_protocol.py`）**：1:1 复现 `CRC-8/MAXIM` 与 13 字节小端编解码，中心帧打包 HEX（`AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`）及单比特篡改校验与 JS 端完全一致（5/5 单测通过）。
* **50 Hz 控制核心与多工况 A/B 仿真（`analytics/gimbal_sim.py`、`run_sim.py`）**：建立 20kg 舵机一阶惯性/限速/限位物理模型，验证 **一阶低通滤波 + 死区抗积分饱和 PID + 5 状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）** 在阶跃响应、正弦追踪、0.8 s 短时遮挡预测、3.5 s 丢失巡航及 `>3.5 A` 堵转保护 4 组工况下的闭环表现，并导出 50 Hz CSV 遥测样本。
* **网页人脸识别 ↔ 虚拟云台实时联调（`analytics/live_sim_bridge.py`）**：零依赖标准库搭建本地 50 Hz 联调桥，实时接收 Chrome 发出的真实 13 字节二进制帧，结合固定摄像头闭环视场角补偿与三重防误检过滤（置信度 `0.60` + 最小尺寸 + 长宽比），在浏览器中直观演示云台跟随、捂脸 `PREDICT/SEARCH` 切换及过流保护复位。

---

## 5. STM32F401 FreeRTOS 实时控制固件核心（Milestone 4 & Milestone 6 实机丝滑升级）

* **全外设与 `100 Hz` 亚微秒 PWM 架构（`AURORA_Gimbal.ioc`、`tim.c`、`Core/Src/`）**：外部 `25 MHz` HSE 倍频至 **`84 MHz`**、`TIM1` HAL 时基、32 位 **`TIM2 CH1/CH2`（`PA0/PA1`）升级至 `21 MHz (PSC=3)` / `100 Hz (ARR=209999)` 亚微秒 PWM（`0.0476 µs` 分辨率，精度提升 21 倍，保留 `100U/50U` 一键切换）**、`USART1`（`PB6/PB7`，`DMA2_Stream2` 环形 + `IDLE` 接 BLE）、`USART2`（`DMA1_Stream6` 发遥测）、`I2C1`（`PB8/PB9`，`400 kHz`）及 `PB1` 下降沿 `EXTI1` 急停。
* **三阶丝滑提速 + 防反冲瞬时死刹 `100 Hz` 控制核心（`aurora_protocol.c`、`aurora_control.c`）**：1:1 移植 `CRC-8/MAXIM` 13 字节四关校验与开机自检；实机标定双轴行程（无挡块防扫齿 **Yaw `270°`** 中位 `135°`、**Pitch `±90°`** 垂直零度 `0°`）；结合 **三阶加加速度平滑（`AURORA_JERK_ACC_ALPHA = 0.46`）+ 速度前馈 + 远距 `1.65×` Turbo（最高 `395 °/s`）+ 防反冲钳位 Smith 延时预估（`235 / 265 px`）+ 非对称快感知滤波 + 进圆 1 拍硬锚定死刹（`cmd = out, vel = 0`）+ 纵向独立到位秒锁（`±10 px`）+ 迟滞双圆归心（`26.5 / 12.0 px`）+ `45°` 巡航与 `2.5 s` 惯性预测**，在 `120 ms` 延时闭环仿真中达成 Yaw 过冲 `0.07°`、Pitch 零过冲、反向修正 `0` 次与 `0.0000°` 锁稳精度。
* **FreeRTOS 4 任务与零阻塞 DMA / I2C 接口（`freertos.c`、`aurora_comm.c`、`aurora_i2c_dev.c`）**：解耦实现 `Control_Task`（`osDelayUntil` 严格 `100 Hz` 最高优先级）、`Vision_Rx_Task`（`visionRxSem` 事件唤醒 + 滑动窗口免疫拆包/粘包 + `200 ms` DMA 自愈巡检）、`Monitor_Task`（10 Hz 按键 + 非阻塞探测 `OLED 0x3C` / `INA219 0x40`）与 `Telemetry_Task`（50 Hz `VOFA+ JustFloat` / `CSV` DMA 发送），已实机跑通 **小米 15 Pro v2.6 离线 PWA → `DX-BT24` BLE → `STM32F401` → `XL4015` `6.0V` 实体总装云台** 无线极速死刹闭环。

> 🎬 **2026-12-28 第三视角实体云台同步无线跟拍演示视频**：[`gimbal_live_tracking_demo_2026-12-28.mp4`](Project_AURORA/docs/gimbal_live_tracking_demo_2026-12-28.mp4)

![2026-12-28 STM32F401 面包板与 ST-Link / 双舵机粗线实机调试接线](Project_AURORA/docs/stm32_breadboard_wiring_2026-12-28.jpg)

![2026-12-19 二自由度云台 6.0V 独立供电与 STM32 + BLE 实机联调台架](Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg)

![手机 BLE 无线 AI 人脸追踪 VOFA+ 50 Hz 实时波形](Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg)

---

## 6. Altium 自研双电源载板与 SI/PI 工程成果（Milestone 5 已完成）

![2026-12-26 Altium Designer 26 双层双电源载板全自动布局布线与双面 GND 铺铜成品](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

* **v2.3 实板校准 + 嘉立创经济型 SMT 一条龙方案（`Principle_Graph.SchDoc`、`JLCPCB_SMT/`）**：对照带直尺实拍照片像素标定，由 v2.2 精简重构为 **28 个电气器件（10 处直插手焊 + 18 颗顶层嘉立创基础库贴片，0 换料费）+ 4 颗四角 `Ø3.20 mm` M3 非金属化安装孔 / 103 引脚 / 20 网络**；精准修正 `STM32` 为实板 **`19 针 × 2`、`17.78 mm` 排距（Micro-USB 朝顶边、尾部留 `≥12 mm` 水平 SWD 插线净空、Micro-USB 供逻辑轨）**、`XL4015` 为 **`49.5 × 20.4 mm`** 大焊盘、`J1` 为 `5.08 mm` 2P 通用大孔、新增 `C12/C13` `22µF/25V` 贴片保底储能并保留 `C1 1000µF` 预留孔；配套直接可上传嘉立创的 `JLCPCB_SMT/{BOM.csv, CPL.csv, README_JLCPCB_SMT.md}`。
* **AD26 一键封装库、全自动布局布线与全量自动化校验（`Create_AURORA_Footprints.pas`、`AutoLayoutRoute_AURORA.pas`、`verify_aurora_pcb.py`）**：一键生成 **18 个封装**（新增 `HDR-1x19_2.54mm_THT`、`TERM_1x2_5.08mm_THT`、`1206` 并更新 `MOD_XL4015_4P_THT`）；构建 **`100.0 × 90.0 mm`** 2 层板（动力/逻辑域隔离 **`5.47 mm`**、`2.50 mm` 粗铜干线 + 3 颗并联 `6V_SERVO` 换层过孔 + 23 颗 GND 缝合过孔 + 双面 `GND` 覆铜 + 四角 M3 八边形 Keep-Out 隔离环 + 全部 28 个位号丝印零压线），通过无依赖 Python 自动化校验套件（`verify_aurora_pcb.py` 与 `--self-test`）5/5 全量 PASS。

---

## 7. 仓库目录结构

```text
phoneholder_project/
├── README.md                              # 英文版项目首页（GitHub 默认展示）
├── README_zh.md                           # 中文版项目说明（本文档）
├── .gitignore                             # Git 忽略规则（已排除 web_vision/vendor/）
├── others/models/                         # Milestone 1：3D CAD 模型、可打印 STL 与机械 BOM
│   ├── BOM_list.md                        # 机械五金 BOM、7 孔核对表与组装指南
│   ├── BOM_list.csv                       # Excel 采购表格
│   ├── 01_Full_Assembly_STP/              # 完整云台 + 手机抓架 STEP 总装
│   ├── 02_3D_Print_STL/                   # 5 个已校验可直接打印的 STL 文件
│   ├── 03_Individual_Part_STP/            # 各零件独立 STEP 文件（毫米单位）
│   └── 04_Scripts_And_Archive/            # 参数化建模与几何校验 Python 脚本
└── Project_AURORA/                        # 嵌入式控制、自研 PCB、手机 AI 视觉与数据分析工程
    ├── requirements.txt                   # Python 仿真与遥测数据分析依赖
    ├── web_vision/                        # Milestone 2：全离线 MediaPipe JS + Web BLE 独立 PWA
    │   ├── index.html / style.css         # 适配手机与电脑的暗黑遥测界面
    │   ├── manifest.webmanifest / sw.js   # PWA 桌面应用配置与离线缓存 Service Worker
    │   ├── test_protocol.mjs              # CRC-8/MAXIM 与 13 字节帧 Node 单元测试
    │   └── js/                            # 模块化代码：protocol.js / vision.js / ble.js / app.js
    ├── firmware_stm32/                    # Milestone 4：STM32CubeIDE + FreeRTOS 4 任务实时控制固件（AURORA_Gimbal/）
    │   └── AURORA_Gimbal/Core/            # aurora_protocol、aurora_control、aurora_comm (DMA/IDLE)、aurora_i2c_dev 与 freertos.c
    ├── analytics/                         # Milestone 3：Python 协议单测、50 Hz 虚拟云台仿真与实时联调桥
    │   ├── protocol.py / test_protocol.py # CRC-8/MAXIM 13 字节跨端编解码与单元测试
    │   ├── gimbal_sim.py                  # 2-DOF 虚拟云台模型、一阶滤波、抗饱和 PID 与 5 状态机
    │   ├── run_sim.py                     # 4 组工况 A/B 对比实验与 50 Hz CSV 遥测导出
    │   ├── live_sim_bridge.py             # 网页人脸识别 <-> 50 Hz 虚拟云台实时闭环联调桥
    │   └── output/                        # A/B 对比波形图与 50 Hz CSV 样本
    ├── hardware/                          # 机械 BOM、电子件 BOM、接线说明与 Altium PCB 工程
    │   ├── bill_of_materials.md           # 机械与 3D 打印件 BOM
    │   ├── electronic_bom.md              # 电子模块、PCB 元器件、线材与工具 BOM
    │   ├── hardware_wiring.md             # 面包板与载板接线参考
    │   └── pcb_altium/                    # Milestone 5：Altium Designer 26 v2.3 双层载板工程、SI/PI 报告、脚本与嘉立创 SMT
    │       ├── PCB_Project/               # PCB_Project.PrjPcb、Principle_Graph.SchDoc、AURORA.PcbLib、AURORA_Carrier.PcbDoc
    │       │                              # AURORA_SI_PI_Analysis_Report.md、AD26 .pas/.PrjScr 脚本与 DRC 报告
    │       ├── JLCPCB_SMT/                # 嘉立创基础库经济型 SMT 下单包：BOM.csv、CPL.csv 与操作指引
    │       └── tests/verify_aurora_pcb.py # 自动化几何、网表、丝印、M3 与嘉立创 SMT 一致性校验脚本
    └── docs/                              # 架构文档、通信协议、开发日志、实验报告与实机演示素材
        ├── architecture.md                # 双电源域、STM32 引脚分配表与 FreeRTOS 任务设计
        ├── communication_protocol.md      # 13 字节 BLE 视觉协议与 VOFA+/CSV 遥测规范
        ├── development_log.md             # 工程开发日志
        ├── test_results.md                # Python 追踪精度与功耗数据分析报告
        ├── stm32_breadboard_wiring_2026-12-28.jpg       # STM32F401 + ST-Link + 6V 双舵机实拍接线图
        ├── pwa_v26_ble_tracking_demo_2026-12-28.mp4     # 手机端 60 fps / 6.8 ms BLE 跟拍录屏演示
        ├── gimbal_live_tracking_demo_2026-12-28.mp4     # 第三视角实体云台同步无线跟拍演示视频
        └── gimbal_phone_holder_assembly.png
```

---

## 8. 开发路线图与里程碑（Milestones）

- [x] **Milestone 1 — 机械结构与 v2.2 架构定稿（`milestone-1`）**：二自由度云台 STEP 模型清理、360° 阻尼伸缩手机抓架 5 个可打印 STL、机械与电子 BOM 及双电源无线架构定稿。
- [x] **Milestone 2 — 离线 Web AI 视觉与独立 PWA（`milestone-2`）**：全离线 MediaPipe JS 人脸检测、`CRC-8/MAXIM` 13 字节协议与 Node 单测、Web Bluetooth 透传/模拟监控，以及在电脑 Chrome 与小米 15 Pro 上验证通过的脱离电脑独立 PWA。
- [x] **Milestone 3 — Python 50 Hz 虚拟云台仿真与网页实时闭环联调（`milestone-3`）**：完成 JS↔Python 跨端协议一致性验证、2-DOF 虚拟云台 50 Hz 滤波/抗饱和 PID/5 状态机 A/B 仿真出图，以及浏览器人脸识别直连 Python 虚拟云台的实时闭环联调与抗误检优化。
- [x] **Milestone 4 — STM32F401 FreeRTOS 实时控制固件核心（`milestone-4`）**：完成 `STM32F401CCU6` 全外设配置（84 MHz HSE、`TIM2` 50 Hz PWM、`USART1/2` DMA、`I2C1`、`EXTI1`）、4 任务 FreeRTOS 架构（`Control / Vision_Rx / Monitor / Telemetry` + `stateMutex` + `visionRxSem`）、`CRC-8/MAXIM` 协议与滤波/抗饱和 PID/5 状态机 C 移植、`VOFA+ JustFloat`/CSV 遥测、非阻塞 `OLED`/`INA219` 探测及 USB DFU 真机 `1 Hz` 自检验证。
- [x] **阶段 2 — 面包板硬件与双舵机实机闭环（已完成核心联调）**：完成核心板排针焊接、`XL4015` `6.0V` 稳压实测、`DX-BT24` BLE `115200 bps` 手机无线 AI 追踪、双 20kg 舵机（`270°` Yaw / 垂直零度 `±45°` Pitch）实机驱动与连续软死区/输出平滑优化；后续装上 3D 打印抓架后微调实载 PID。
- [x] **Milestone 5 — Altium 自研双层双电源载板 v2.3（`milestone-5`）**：完成实板精校原理图（`28` 器件 + `4` M3 孔 / `103` 引脚 / `20` 网络，`19` 针 `17.78 mm` STM32、`49.5 × 20.4 mm` XL4015、`5.08 mm` `12V` 输入）、`18` 封装脚本、全自动布局布线（含丝印零压线与 M3 隔离环）、**嘉立创基础库经济型 SMT `BOM.csv` / `CPL.csv`** 及 100% PASS 自动化校验。
- [x] **Milestone 6 — 实体总装、`100 Hz` 亚微秒死刹控制与 v2.6 6 点防误检视觉（`milestone-6` + 12-28 精调）**：完成 360° 阻尼背板手机支架与云台实体总装；实测标定双轴行程（`270°` Yaw / `±90°` Pitch）并定位杜邦线压降与供电打嗝根因；STM32 升级至 **`100 Hz` + `21 MHz` 亚微秒 PWM（`0.0476 µs`）+ 三阶加加速度平滑提速 + 速度前馈 + 防反冲 Smith 预估 + 1 拍零滑行死刹 + 纵向独立秒锁（`±10 px`）+ 迟滞双圆归心（`26.5 / 12.0 px`）+ `45°` 巡航与 `2.5 s` 惯性预测**；手机 PWA 升级至 **v2.6（`sw.js` `v15`：6 关键点面部拓扑防误检 + 远距 `2.5×` 变焦验真 + `60 fps / 6.8~20 ms` 全分辨率跟拍 + 跨标签页自动释放前摄）**，并归档实拍接线照与双视角同步无线跟拍演示视频。
- [ ] **阶段 4 — 载板装机、量化数据分析与作品集收尾**：手焊 v2.3 载板 10 处排母/排针与 `1000 µF` 电容，录制多组工况 50 Hz 遥测 CSV，用 Python 生成 RMSE/超调量/延迟/功耗对比报告写入 [`test_results.md`](Project_AURORA/docs/test_results.md)，拍摄无线跟拍演示视频。
