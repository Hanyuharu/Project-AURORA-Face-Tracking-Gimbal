[English](README.md) | **中文**

# Project AURORA — 无线 AI 人脸追踪二自由度云台

**全栈嵌入式视觉与实时舵机追踪云台** *（Android 手机本地 MediaPipe AI + BLE 无线透传 + STM32F4 FreeRTOS + Altium 自研双电源载板 + Python 遥测数据分析）*

> **项目当前状态**：🚀 持续开发中 — Milestone 1（机械结构与 3D 打印件）、Milestone 2（`web_vision/` 离线 MediaPipe AI + 独立 PWA）、Milestone 3（Python 50 Hz 虚拟云台仿真与网页联调）、Milestone 4（`STM32F401CCU6` FreeRTOS 4 任务实时固件）与 **Milestone 5（Altium Designer 26 `100 × 90 mm` 双电源载板原理图、封装库、SI/PI 解析报告与全自动布局布线，AD26 原生 DRC 17 项电气/布线/间距/钻孔/天线规则全 `0` 违例）** 均已完成；阶段 2 硬件联调亦已跑通无线双 20kg 舵机闭环。下一步：游标卡尺核对 4 处实物模块孔距 → 嘉立创免费打样焊接装机 → 阶段 4 量化遥测分析。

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

## 3. 手机端全离线 AI 视觉与独立 PWA 成果（Milestone 2 已完成）

* **100% 离线 MediaPipe 人脸追踪（`web_vision/js/vision.js`）**：将 `@mediapipe/tasks-vision` WASM 引擎与 `blaze_face_short_range.tflite` 模型本地托管于 `web_vision/vendor/`（已入 `.gitignore`），优先使用 **WASM SIMD (`CPU`)** 避开部分 Android Adreno GPU 的 WebGL 纹理兼容坑，自动锁定画面中面积最大的人脸并实时绘制中心准星、蓝框与偏移连线。
* **13 字节二进制通信协议（`web_vision/js/protocol.js`）**：将所有摄像头坐标统一映射至 **`640×480` 虚拟坐标系**（中心恒为 `(320, 240)`），按小端序打包 `uint16` 并附加 **CRC-8/MAXIM** 校验（`Poly=0x31`，反射 `0x8C`），配套 Node 自动化单元测试（`test_protocol.mjs`，4/4 通过）。
* **Web Bluetooth 透传与脱离电脑独立 PWA（`ble.js`、`manifest.webmanifest`、`sw.js`）**：默认兼容 `0xFFE0 / 0xFFE1`、30 Hz 节流防拥塞，无硬件时自动进入模拟报文监控模式；通过 Service Worker 预缓存全部代码与 9.5 MB WASM/模型，已在 **电脑 Chrome 与小米 15 Pro** 真机验证通过，拔掉 USB 线即可从手机桌面一键离线启动。

---

## 4. Python 50 Hz 虚拟云台仿真与网页实时闭环联调（Milestone 3 已完成）

![50 Hz 虚拟云台多工况 A/B 对比仿真报告](Project_AURORA/analytics/output/aurora_sim_ab_report.png)

* **JS ↔ Python 跨端协议逐字节一致（`analytics/protocol.py`、`test_protocol.py`）**：1:1 复现 `CRC-8/MAXIM` 与 13 字节小端编解码，中心帧打包 HEX（`AA 55 01 40 01 F0 00 78 00 78 00 D6 0D`）及单比特篡改校验与 JS 端完全一致（5/5 单测通过）。
* **50 Hz 控制核心与多工况 A/B 仿真（`analytics/gimbal_sim.py`、`run_sim.py`）**：建立 20kg 舵机一阶惯性/限速/限位物理模型，验证 **一阶低通滤波 + 死区抗积分饱和 PID + 5 状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）** 在阶跃响应、正弦追踪、0.8 s 短时遮挡预测、3.5 s 丢失巡航及 `>3.5 A` 堵转保护 4 组工况下的闭环表现，并导出 50 Hz CSV 遥测样本。
* **网页人脸识别 ↔ 虚拟云台实时联调（`analytics/live_sim_bridge.py`）**：零依赖标准库搭建本地 50 Hz 联调桥，实时接收 Chrome 发出的真实 13 字节二进制帧，结合固定摄像头闭环视场角补偿与三重防误检过滤（置信度 `0.60` + 最小尺寸 + 长宽比），在浏览器中直观演示云台跟随、捂脸 `PREDICT/SEARCH` 切换及过流保护复位。

---

## 5. STM32F401 FreeRTOS 实时控制固件核心（Milestone 4 已完成）

* **全外设与时钟树定型（`AURORA_Gimbal.ioc`、`Core/Src/`）**：外部 `25 MHz` HSE 倍频至 **`84 MHz`**、`TIM1` HAL 时基、`TIM2 CH1/CH2`（`PA0/PA1`）精确 `50 Hz` 舵机 PWM（`1 µs/tick`，`500 ~ 2500 µs`）、`USART1`（`DMA2_Stream2` 环形 + `IDLE` 空闲中断接 BLE）、`USART2`（`DMA1_Stream6` 发遥测）、`I2C1`（`400 kHz` 开漏）及 `PB1` 下降沿 `EXTI1` 硬件急停中断。
* **三端一致 C 协议与 50 Hz 丝滑控制核心（`aurora_protocol.c`、`aurora_control.c`）**：1:1 移植 `CRC-8/MAXIM` 13 字节四关校验（内建 `"123456789" -> 0xA1`、中心帧 `0xD6` 与单比特篡改开机自检）；针对实机升级为 **独立双轴行程映射（Yaw `270°` 中位 `135°`、Pitch 垂直零度 `±45°`）**、**连续软死区（`±8 px`）**、**带低通滤波的 D 项 + 二次输出平滑** 与 **5 状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）**。
* **FreeRTOS 4 任务与零阻塞 DMA / I2C 接口（`freertos.c`、`aurora_comm.c`、`aurora_i2c_dev.c`）**：解耦实现 `Control_Task`（`osDelayUntil` 严格 50 Hz 最高优先级）、`Vision_Rx_Task`（`visionRxSem` 二值信号量事件唤醒 + 滑动窗口免疫 BLE 拆包/粘包 + `200 ms` DMA 自愈巡检）、`Monitor_Task`（10 Hz 按键扫描 + `10 ms` 短超时非阻塞探测 `OLED 0x3C` / `INA219 0x40`）与 `Telemetry_Task`（50 Hz `VOFA+ JustFloat` / 定点 `CSV` DMA 发送），通过 `stateMutex` 互斥锁保护共享状态；已实机跑通 **Android 手机离线 PWA → `DX-BT24` BLE (`PB6/PB7`) → `STM32F401` → `XL4015` `6.0V` 双 20kg 舵机云台** 无线追踪闭环。

![2026-12-19 二自由度云台 6.0V 独立供电与 STM32 + BLE 实机联调台架](Project_AURORA/docs/gimbal_servo_bringup_2026-12-19.jpg)

![手机 BLE 无线 AI 人脸追踪 VOFA+ 50 Hz 实时波形](Project_AURORA/docs/vofa+_ble_track_2026-12-17.jpg)

---

## 6. Altium 自研双电源载板与 SI/PI 工程成果（Milestone 5 已完成）

![2026-12-26 Altium Designer 26 双层双电源载板全自动布局布线与双面 GND 铺铜成品](Project_AURORA/docs/aurora_pcb_2layer_layout_2026-12-26.png)

* **现成模块插装载板原理图（`Principle_Graph.SchDoc`）**：严格基于 `hardware_wiring.md` 与 `electronic_bom.md` 搭建 “板插” 载板——**40 个器件 / 139 个逻辑引脚 / 26 条网络**（23 条命名网络 + `NetLED1_A..3_A`），实现 `12V_IN → XL4015 6V_RAW → INA219 → 6V_SERVO` 舵机动力轨与 `Mini360 +5V / +3V3` 逻辑轨物理隔离、全板共地、USB-TTL/SWD 电源 `No-ERC` 防倒灌；贴片阻容/LED 统一 `0805`，其余模块/接插件/按键/开关均为直插封装。
* **AD26 一键封装库与 0 报错 ECO 导入（`Create_AURORA_Footprints.pas/.PrjScr` → `AURORA.PcbLib`）**：通过 DelphiScript 一键生成全部 **15/15 个封装**（含区分正负极 `A/K` 的 `0805_LED` 与 `DO-214AC(SMA)`、`DC-005_THT`、`SW_POWER_THT`、`HDR-1x3/1x4/1x6/1x20_2.54mm_THT` 及 `XL4015`/`Mini360`/`INA219` 模块封装），同步 `LED1–LED3` 至 `0805_LED` 并以 **0 错误** 完成 ECO 导入 `AURORA_Carrier.PcbDoc`。
* **SI/PI 解析计算与工艺报告（`AURORA_SI_PI_Analysis_Report.md`）**：按 IPC-2221 完成 `2.50 mm` 大电流干线载流温升与压降推导（3 A 温升 `3.70 °C`、5 A 温升 `11.81 °C < 12 °C`、压降 `80.21 mV < 100 mV`）、双层微带线阻抗（`Z0 = 125.42 Ω` 与 `100 Ω` 源端 PWM 匹配）、`3W` 串扰、I2C 上拉边沿、`C1~C11` 退耦与 `f_SRF` 计算，规则参数与脚本 100% 一致。
* **全自动双层布局布线与双面 GND 覆铜（`AutoLayoutRoute_AURORA.pas/.PrjScr`）**：构建 **`100.0 × 90.0 mm`** 嘉立创免费打样黄金尺寸双层板，BlackPill `U1_L`/`U1_R` 平行非镜像精确间距 **`15.24 mm`**、动力域与逻辑域隔离 **`5.10 mm`**、**186 段走线 + 40 颗过孔**（含 `6V_SERVO` 3 颗并联 5 A 换层过孔 + 22 颗 GND 缝合过孔）、全板双面 `GND` 实体覆铜与 `TInterfaceList` 幂等重跑清理；已完成 AD26 `26.12.2` 真机兼容调试（`TPolySegment` 初始化、只读规则属性、`eReliefConnectToPlane`、`NameAutoposition` 与 `(25.4, 25.4) mm` 板区域原点对齐）。
* **自动化验证与 AD26 原生 DRC 验收**：通过无依赖 Python 黑盒校验套件（`tests/verify_aurora_pcb.py`）与 AD26 原生 `Tools → Design Rule Check`（`Design Rule Check - AURORA_Carrier.drc`）验证——**全部 17 项电气、短路、未布通、间距、线宽、钻孔、孔距、阻焊桥、板边与天线规则均为 `0` 违例**（仅余 13 条不影响电气与打样的位号丝印边距提示）。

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
    │   └── pcb_altium/                    # Milestone 5：Altium Designer 26 双层载板工程、SI/PI 报告与脚本
    │       ├── PCB_Project/               # PCB_Project.PrjPcb、Principle_Graph.SchDoc、AURORA.PcbLib、AURORA_Carrier.PcbDoc
    │       │                              # AURORA_SI_PI_Analysis_Report.md、AD26 .pas/.PrjScr 脚本与 DRC 报告
    │       └── tests/verify_aurora_pcb.py # 自动化几何、网表一致性与 JLCPCB 规则校验脚本
    └── docs/                              # 架构文档、通信协议、开发日志与实验报告
        ├── architecture.md                # 双电源域、STM32 引脚分配表与 FreeRTOS 任务设计
        ├── communication_protocol.md      # 13 字节 BLE 视觉协议与 VOFA+/CSV 遥测规范
        ├── development_log.md             # 工程开发日志
        ├── test_results.md                # Python 追踪精度与功耗数据分析报告
        └── gimbal_phone_holder_assembly.png
```

---

## 8. 开发路线图与里程碑（Milestones）

- [x] **Milestone 1 — 机械结构与 v2.2 架构定稿（`milestone-1`）**：二自由度云台 STEP 模型清理、360° 阻尼伸缩手机抓架 5 个可打印 STL、机械与电子 BOM 及双电源无线架构定稿。
- [x] **Milestone 2 — 离线 Web AI 视觉与独立 PWA（`milestone-2`）**：全离线 MediaPipe JS 人脸检测、`CRC-8/MAXIM` 13 字节协议与 Node 单测、Web Bluetooth 透传/模拟监控，以及在电脑 Chrome 与小米 15 Pro 上验证通过的脱离电脑独立 PWA。
- [x] **Milestone 3 — Python 50 Hz 虚拟云台仿真与网页实时闭环联调（`milestone-3`）**：完成 JS↔Python 跨端协议一致性验证、2-DOF 虚拟云台 50 Hz 滤波/抗饱和 PID/5 状态机 A/B 仿真出图，以及浏览器人脸识别直连 Python 虚拟云台的实时闭环联调与抗误检优化。
- [x] **Milestone 4 — STM32F401 FreeRTOS 实时控制固件核心（`milestone-4`）**：完成 `STM32F401CCU6` 全外设配置（84 MHz HSE、`TIM2` 50 Hz PWM、`USART1/2` DMA、`I2C1`、`EXTI1`）、4 任务 FreeRTOS 架构（`Control / Vision_Rx / Monitor / Telemetry` + `stateMutex` + `visionRxSem`）、`CRC-8/MAXIM` 协议与滤波/抗饱和 PID/5 状态机 C 移植、`VOFA+ JustFloat`/CSV 遥测、非阻塞 `OLED`/`INA219` 探测及 USB DFU 真机 `1 Hz` 自检验证。
- [x] **阶段 2 — 面包板硬件与双舵机实机闭环（已完成核心联调）**：完成核心板排针焊接、`XL4015` `6.0V` 稳压实测、`DX-BT24` BLE `115200 bps` 手机无线 AI 追踪、双 20kg 舵机（`270°` Yaw / 垂直零度 `±45°` Pitch）实机驱动与连续软死区/输出平滑优化；后续装上 3D 打印抓架后微调实载 PID。
- [x] **Milestone 5 — Altium 自研双层双电源载板（`milestone-5`）**：完成现成模块插装原理图（`40` 器件 / `139` 引脚 / `26` 网络）、`15/15` AD26 一键封装库（`AURORA.PcbLib`）、SI/PI 解析报告、`100 × 90 mm` 全自动布局布线与双面 GND 铺铜脚本（`AutoLayoutRoute_AURORA.pas`）、Python 校验套件及 **AD26 原生 DRC 17 项电气规则全 `0` 违例**；下一步卡尺核对实物孔距并提交嘉立创打样。
- [ ] **阶段 4 — 量化数据分析与作品集收尾**：录制多组工况 50 Hz 遥测 CSV，用 Python 生成 RMSE/超调量/延迟/功耗对比报告写入 [`test_results.md`](Project_AURORA/docs/test_results.md)，拍摄无线跟拍演示视频。
