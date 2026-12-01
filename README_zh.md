[English](README.md) | **中文**

# Project AURORA — 无线 AI 人脸追踪二自由度云台

**全栈嵌入式视觉与实时舵机追踪云台** *（Android 手机本地 MediaPipe AI + BLE 无线透传 + STM32F4 FreeRTOS + Altium 自研双电源载板 + Python 遥测数据分析）*

> **项目当前状态**：🚀 持续开发中 — Milestone 1（机械结构建模与 3D 打印件定稿）已完成；**2026-12-02** 完成阶段 1 Day 1（`web_vision/` 全离线 MediaPipe AI + `CRC-8/MAXIM` 13 字节协议 + 脱离电脑独立 PWA，已在 PC Chrome 与小米 15 Pro 真机验证通过）。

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

## 3. 仓库目录结构

```text
phoneholder_project/
├── README.md                              # 英文版项目首页（GitHub 默认展示）
├── README_zh.md                           # 中文版项目说明（本文档）
├── .gitignore                             # Git 忽略规则
├── others/models/                         # Milestone 1：3D CAD 模型、可打印 STL 与机械 BOM
│   ├── BOM_list.md                        # 机械五金 BOM、7 孔核对表与组装指南
│   ├── BOM_list.csv                       # Excel 采购表格
│   ├── 01_Full_Assembly_STP/              # 完整云台 + 手机抓架 STEP 总装
│   ├── 02_3D_Print_STL/                   # 5 个已校验可直接打印的 STL 文件
│   ├── 03_Individual_Part_STP/            # 各零件独立 STEP 文件（毫米单位）
│   └── 04_Scripts_And_Archive/            # 参数化建模与几何校验 Python 脚本
└── Project_AURORA/                        # 嵌入式控制、自研 PCB、手机 AI 视觉与数据分析工程
    ├── requirements.txt                   # Python 仿真与遥测数据分析依赖
    ├── web_vision/                        # Android Chrome 单页 AI 视觉追踪（MediaPipe JS + Web BLE）
    ├── firmware_stm32/                    # STM32CubeIDE + FreeRTOS 固件（DMA、PID、FSM、INA219、OLED）
    ├── analytics/                         # Python 虚拟云台 PID 仿真与 CSV 数据分析脚本
    ├── hardware/                          # 机械 BOM、电子件 BOM、接线说明与 Altium PCB 工程
    │   ├── bill_of_materials.md           # 机械与 3D 打印件 BOM
    │   ├── electronic_bom.md              # 电子模块、PCB 元器件、线材与工具 BOM
    │   ├── hardware_wiring.md             # 面包板与载板接线参考
    │   └── pcb_altium/                    # Altium Designer 原理图、双层 PCB 与 Gerber
    └── docs/                              # 架构文档、通信协议、开发日志与实验报告
        ├── architecture.md                # 双电源域、STM32 引脚分配表与 FreeRTOS 任务设计
        ├── communication_protocol.md      # 13 字节 BLE 视觉协议与 VOFA+/CSV 遥测规范
        ├── development_log.md             # 工程开发日志
        ├── test_results.md                # Python 追踪精度与功耗数据分析报告
        └── gimbal_phone_holder_assembly.png
```

---

## 4. 开发路线图（先软后硬 → 面包板实测 → 自研 PCB → 数据分析）

1. **阶段 1：纯软件开发与仿真** — 完成手机端 MediaPipe + Web Bluetooth 网页（`web_vision/`）、Python 虚拟云台 PID/滤波仿真（`analytics/`）与 STM32CubeIDE FreeRTOS 工程骨架（`firmware_stm32/`）。
2. **阶段 2：面包板硬件联调闭环** — 组装 3D 打印抓架与二自由度云台，调准 `6.0V` 舵机供电，在面包板上跑通手机 BLE 无线人脸追踪 + **VOFA+** 实时波形调参。
3. **阶段 3：Altium 自研双层 PCB 制板集成** — 绘制双电源域原理图与双层 PCB（集成 `INA219` 测流与 OLED 接口），嘉立创打样、焊接验电并装机告别飞线。
4. **阶段 4：量化数据分析与作品集收尾** — 录制多组工况 50 Hz 遥测 CSV，用 Python 生成 RMSE/超调量/延迟/功耗对比报告写入 [`test_results.md`](Project_AURORA/docs/test_results.md)，拍摄无线跟拍演示视频。
