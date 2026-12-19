# Project AURORA v2 — 系统架构与硬件设计总览（Embedded Edition）

> **架构版本**：v2.2（Android 手机端本地 AI 视觉 + BLE 无线直连 + STM32F401 FreeRTOS + Altium 自研双层载板）  
> **适用对象**：Android 手机（Chrome + MediaPipe JS + Web Bluetooth）+ BLE 透传模块 + STM32F401CCU6（主控 MCU）+ 20kg 级 2-DOF 金属舵机云台  
> **设计目标**：对标商用云台的**纯无线、零冗余**实时人脸追踪系统，具备大电流双电源保护、FreeRTOS 多任务实时控制、VOFA+ 波形调试与 Python 全链路数据分析闭环。

---

## 1. 顶层无线协同架构

本系统彻底去掉日常运行中的电脑中转，采用与商用手机稳定器一致的 **“手机本地 AI 感知 + BLE 无线透传 + MCU 强实时控制”** 架构：

```mermaid
flowchart LR
    subgraph PHONE["视觉大脑：Android 手机 (夹在云台抓架上)"]
        CAM["手机摄像头 30~60fps"] --> MP["Chrome 网页: MediaPipe JS\n本地人脸检测 (5~10ms)"]
        MP --> WBT["Web Bluetooth API\n13字节二进制帧 + CRC8"]
    end

    subgraph PCB["Altium 自研双层扩展载板"]
        PWR12["12V/3A DC 输入 + 防反接"] --> DC6["6V/5A DC-DC + 1000uF 滤波"]
        PWR12 --> DC5["5V/2A DC-DC"]
        DC5 --> LDO33["3.3V LDO"]
        DC6 --> INA["INA219 电流/功率监测"]
        INA --> SERVO_PWR["舵机大电流供电轨 (6V)"]
        BLE["BLE 蓝牙模块\n(DX-BT24 / JDY-23)"]
    end

    subgraph MCU["实时小脑：STM32F401CCU6 (FreeRTOS)"]
        RX["Vision_Rx_Task\nUART1 + DMA + IDLE"] --> FSM["5状态机 FSM"]
        FSM --> CTRL["Control_Task (50Hz)\n滤波 + 抗饱和 PID"]
        CTRL --> PWM["TIM2 2路 50Hz PWM"]
        MON["Monitor_Task (10Hz)\nINA219 过流保护 + OLED"]
        TEL["Telemetry_Task (50Hz)\nUART2 + DMA 遥测"]
    end

    WBT -->|BLE 无线蓝牙| BLE
    BLE -->|UART1 115200bps| RX
    PWM --> GIMBAL["2-DOF 20kg 舵机云台\n(Yaw + Pitch)"]
    SERVO_PWR --> GIMBAL
    INA -->|I2C1| MON
    MON -->|I2C1| OLED["0.96寸 OLED 屏幕"]
    TEL -.->|仅调参/实验时插 USB-TTL| PC["PC: VOFA+ 实时波形\n& Python 数据分析"]
```

---

## 2. 双电源域设计（电源树与防干扰要点）

根据云台总装模型（`Servo_S20C_4_2_1` 俯仰轴 + `DUOJI_5_1_1` 偏航轴），两颗 20kg 级大舵机在带手机转动或堵转时，瞬时峰值电流可达 **3A ~ 5A**。因此 PCB **必须采用双电源域隔离设计**，防止舵机大电流拉低电压导致 MCU 复位：

| 电源轨 | 来源 | 输出规格 | 供电对象 | 关键电路设计要点（Altium 画图必看） |
| :--- | :--- | :---: | :--- | :--- |
| **`VIN_12V`** | 外部 12V 3A 适配器 | `12V / 3A` | 整板总输入 | DC-005 插座 → 防反接保护（SS54 肖特基或 PMOS）→ 船型开关 → 470µF 输入滤波电容 |
| **`VCC_6V_SERVO`** | 12V → 大电流 DC-DC 降压 | `6.0V / 5A` | 两颗 20kg 大舵机 | **独立大电流轨**；串入 `INA219` 采样电阻监测总电流；舵机接口旁并联 `1000µF 电解电容 + 100nF 陶瓷电容`；**PCB 走线宽度 ≥ 2.5 mm** |
| **`VCC_5V_SYS`** | 12V → 5V/2A DC-DC 降压 | `5.0V / 2A` | MaixCAM、STM32 核心板 5V 引脚 | 与舵机 6V 轨物理隔离，仅在电源总地处单点/大面积铺铜共地 |
| **`VCC_3V3`** | 5V → AMS1117-3.3 LDO（或核心板自带） | `3.3V / 0.8A` | OLED 屏幕、INA219、按键上拉、状态灯 | 输出端配 `10µF + 100nF` 退耦电容 |

> **新手友好提示**：在 Altium 双层板上，DC-DC 部分既可以直接画芯片外围电路（如 `TPS5450` / `XL4015`），也可以采用 **“成品大电流降压模块直插排母”** 的稳妥做法（先保证 100% 不烧板，原理图上仍保留完整滤波、防反接与 INA219 测流回路）。

---

## 3. STM32F401CCU6（BlackPill）精确引脚分配表

所有引脚均已按 STM32F401CCU6 官方数据手册核对，**零复用冲突**，可直接作为 Altium 原理图网络标签与 STM32CubeMX 配置依据：

| 功能模块 | STM32 引脚 | 外设复用 | 方向 | 原理图网络标签 | 备注 |
| :--- | :---: | :--- | :---: | :--- | :--- |
| **偏航轴舵机 (Yaw)** | `PA0` | `TIM2_CH1` | 输出 | `PWM_YAW` | 50 Hz PWM（270° 舵机：`0°~270° → 500~2500 µs`，中位 `135°`），串 `100Ω` 保护电阻 |
| **俯仰轴舵机 (Pitch)** | `PA1` | `TIM2_CH2` | 输出 | `PWM_PITCH` | 50 Hz PWM（垂直朝上 `0° = 1500 µs`，软限位 `-45°~+45°`），串 `100Ω` 保护电阻 |
| **遥测 & VOFA+ TX** | `PA2` | `USART2_TX` | 输出 | `TEL_UART2_TX` | 接 USB 转 TTL 的 RX（DMA1 Stream6） |
| **遥测 & VOFA+ RX** | `PA3` | `USART2_RX` | 输入 | `TEL_UART2_RX` | 接 USB 转 TTL 的 TX（预留在线调参） |
| **视觉接收 (BLE 模块)** | `PB7` | `USART1_RX` | 输入 | `VIS_UART1_RX` | 接 BLE 模块 TX（DMA2 Stream2 + IDLE 中断） |
| **视觉发送 (BLE 模块)** | `PB6` | `USART1_TX` | 输出 | `VIS_UART1_TX` | 接 BLE 模块 RX（支持 AT 配置或状态回传） |
| **I2C 总线时钟** | `PB8` | `I2C1_SCL` | 双向 | `I2C1_SCL` | 共挂 OLED (`0x3C`) + INA219 (`0x40`)，加 `4.7kΩ` 上拉 |
| **I2C 总线数据** | `PB9` | `I2C1_SDA` | 双向 | `I2C1_SDA` | 共挂 OLED (`0x3C`) + INA219 (`0x40`)，加 `4.7kΩ` 上拉 |
| **模式切换按键** | `PB0` | `GPIO_Input` | 输入 | `KEY_MODE` | 内部上拉，按下接地（切换 追踪/手动/巡航） |
| **急停/回中按键** | `PB1` | `GPIO_EXTI1` | 输入 | `KEY_ESTOP` | 下降沿外部中断，按下立即回中或解除保护 |
| **故障/过流指示灯** | `PB12` | `GPIO_Output` | 输出 | `LED_FAULT` | 高电平亮红灯（串 `1kΩ` 电阻） |
| **系统心跳灯** | `PC13` | `GPIO_Output` | 输出 | `LED_HEARTBEAT` | BlackPill 板载蓝灯，1 Hz 闪烁指示 FreeRTOS 存活 |
| **烧录调试接口** | `PA13 / PA14` | `SWDIO / SWCLK` | 专用 | `SWD` | 严禁复用，专供 ST-Link V2 单步调试 |

---

## 4. 嵌入式固件架构（STM32 + FreeRTOS）

系统共划分 **4 个解耦的实时任务**，通过全局受保护结构体（Mutex 互斥锁）与二值信号量通信：

| 任务名称 | 优先级 | 执行周期 / 触发方式 | 核心职责 |
| :--- | :---: | :--- | :--- |
| **`Control_Task`** | **High (最高)** | 严格周期 `20 ms` (`50 Hz`) | 运行 5 状态机 FSM → 一阶低通/卡尔曼滤波 → 双轴抗积分饱和 PID → 角度限位保护 → 更新 `TIM2` PWM |
| **`Vision_Rx_Task`** | **AboveNormal** | 事件驱动（UART1 IDLE 信号量） | 从 DMA 环形缓冲提取 MaixCAM 数据帧 → 校验帧头与 CRC8 → 更新最新目标坐标与时间戳 |
| **`Monitor_Task`** | **Normal** | 周期 `100 ms` (`10 Hz`) | 读取 INA219 电流/电压/功率 → 判断舵机是否堵转过流（如 `> 3.5A` 持续 `1s`）→ 扫描按键 → 刷新 OLED 界面 |
| **`Telemetry_Task`** | **BelowNormal** | 周期 `20 ms` (`50 Hz`) | 打包当前系统时间戳、误差、PID 输出与电流数据，通过 `UART2 + DMA` 发给 VOFA+ / Python 脚本 |

### 5 状态有限状态机（FSM）

1. **`STATE_IDLE`（待机回中）**：上电默认状态，云台平滑归位到正中 `(Yaw=135°, Pitch=0°)`（均对应 `1500 µs`），等待按键或自动切入搜索。
2. **`STATE_SEARCH`（自动巡航）**：视野内超过 `3 s` 无人脸时，偏航轴以慢速正弦/三角波往复扫描寻找目标。
3. **`STATE_TRACK`（闭环追踪）**：收到有效人脸帧后立即切入，以 50 Hz 运行滤波 + 抗饱和 PID，将人脸锁定在画面中心。
4. **`STATE_PREDICT`（短时丢失预测）**：人脸被遮挡或移出视野的 `0 ~ 1.0 s` 内，按上一帧估计速度进行衰减惯性预测，避免云台瞬间乱晃；超时后平滑切回 `STATE_SEARCH`。
5. **`STATE_PROTECT`（安全保护）**：检测到 INA219 持续过流（舵机堵转）或按下 `KEY_ESTOP` 时，立即冻结/释放舵机输出、点亮红灯并在 OLED 报警，需人工按键复位。

---

## 5. 仓库目录映射（v2 嵌入式工程）

后续代码与文档将按以下结构归档在 `Project_AURORA/` 下：

- `hardware/electronic_bom.md`：完整电子件、传感器与焊接工具采购清单
- `hardware/pcb_altium/`：Altium Designer 原理图、PCB 工程与 Gerber 归档
- `docs/architecture.md`：本文档（系统架构与引脚总表）
- `docs/communication_protocol.md`：Web Bluetooth 视觉协议与 PC 遥测协议规范
- `docs/test_results.md`：Python 遥测数据分析报告（RMSE、超调量、延迟、功耗）
- `web_vision/`：Android 手机端单页 AI 视觉追踪网页（MediaPipe JS + Web Bluetooth）
- `firmware_stm32/`：STM32CubeIDE (FreeRTOS) 固件工程
- `analytics/`：Python 虚拟云台 PID 仿真、串口遥测采集与数据分析脚本
