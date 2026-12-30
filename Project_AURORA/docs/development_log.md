# Project AURORA 开发日志（Development Log）

## 2026-11-16 ~ 2026-11-17 | Milestone 1：机械结构设计与 3D 打印件定稿

### 完成事项
1. **云台原始 STEP 模型清理**：将厂家二自由度云台模型中的 GBK 中文乱码名称全部替换为标准英文标识（`Assembly_2DOF_Gimbal_Counterbore_Mod`、`UZHIJIA_4_2_1` 等）。
2. **360° 阻尼转向盘与伸缩手机抓架建模**：
   - 设计了与 `UZHIJIA_4_2_1` 顶板（`25.0 mm` 宽、7 孔位）完全匹配的定子底座（`Part1_Turntable_Stator_Base`）；
   - 设计了一体式转子盘与后滑轨壳体（`Part2_Rotor_And_Back_Housing`），内置中心 `M4` 六角头防转槽与 6 处 `M3` 螺母防转槽；
   - 设计了带 6 处 `M3×10` 沉头孔和底部 L 型托槽的前封盖（`Part3_Front_Cover_And_Cradle`）；
   - 为左右伸缩夹臂（`Part4_Left_Clamp_Arm_UHook`、`Part5_Right_Clamp_Arm_UHook`）设计了孔底内置 U 型防脱倒钩（长边深入孔底 `2.0 mm` 且嵌入侧壁，短边回折防脱），配套 `Ø4.0×Ø3.0×43 mm` 空心滑杆与 `0.3×2.5×45 mm` 穿心拉簧。
3. **几何校验与 DFM 修复**：
   - 修正 `Part3` 底部托槽及 `Part4/Part5` 滑臂的左手坐标系法线翻转问题，确保全部 5 个 `.stl` 子壳体均为正体积、0 翻转法线、0 破边、0 退化面；
   - **2026-11-19 DFM 壁厚加固更新**：将 `Part4`/`Part5` 滑臂厚度从 `4.6 mm` 加厚至 `6.6 mm`（使 4 处 `Ø4.25 mm` 导杆孔前后/上下单侧壁厚由 `0.175 mm` 提升至 **`1.175 mm`** > `1.0 mm`），联动将 `Part2` 导轨槽深加高 `2.0 mm`（`5.0 → 7.0 mm`）、`Part3` 前盖及夹爪前段同步外移 `+2.0 mm`、前盖螺钉升级为 **`M3×12`**；
   - 通过 Bowyer-Watson 约束 Delaunay 三角剖分和射线穿孔检测确认全部通孔 100% 贯通；
   - 输出完整采购清单 `others/models/BOM_list.md` / `BOM_list.csv` 并同步至 `Project_AURORA/hardware/bill_of_materials.md`。

### 暂停与后续计划
- **状态**：2026-11-17 完成 3D 打印件（`9000HE` 树脂）核算与下单准备，项目暂告一段落。
- **恢复日期**：**2026-11-28** 恢复推进实物组装调试、`Project_AURORA` FPGA RTL 逻辑、MATLAB 仿真及 Python 人脸追踪软件开发。

---

## 2026-11-30 | 架构重构定稿：Project AURORA v2.2（无线嵌入式全栈版）

### 核心决策与变更
1. **主控与架构转型**：由原“PC OpenCV + FPGA 串口转 PWM”方案升级为商用级 **「Android 手机本地 AI（MediaPipe JS + Web Bluetooth）+ BLE 无线透传（DX-BT24-A）+ STM32F401CCU6（FreeRTOS）+ Altium 自研双电源载板」** 无线闭环架构，彻底去除日常运行中的电脑中转，实现零多余线束与高实时性。
2. **大电流双电源域规划**：基于云台总装模型实测规格（`Servo_S20C` 俯仰轴 + 20kg 偏航大舵机），在 `docs/architecture.md` 中确立 12V→6V/5A 舵机动力轨（串联 `INA219` 实时测流与堵转保护）与 5V/3.3V 逻辑轨物理隔离方案。
3. **仓库清理与文档同步**：
   - 清理旧的 0 字节 FPGA/MATLAB 占位目录（`rtl/`、`sim/`、`constraints/`、`matlab/`）；
   - 新建 `web_vision/`、`firmware_stm32/`、`hardware/pcb_altium/`、`analytics/` 四个工程目录；
   - 完成 `docs/architecture.md`、`docs/communication_protocol.md`、`hardware/electronic_bom.md` 及中英双语 `README` 定稿。

---

## 2026-12-01 ~ 12-02 | 阶段 1 Day 1：离线 Web AI 视觉追踪与协议闭环落地

### 完成事项
1. **通信协议规范定稿（`docs/communication_protocol.md`）**：
   - 锁定 13 字节视觉帧校验算法为 **CRC-8/MAXIM**（`Poly=0x31`，反射多项式 `0x8C`，标准测试向量 `"123456789" -> 0xA1`）；
   - 统一归一化坐标映射到 **`640×480` 虚拟坐标系**（中心恒为 `(320, 240)`），锁定 BLE 默认透传 UUID（`0xFFE0 / 0xFFE1`）。
2. **全离线 `web_vision/` 单页应用开发**：
   - 本地化托管 `@mediapipe/tasks-vision`（WASM 引擎）与 `blaze_face_short_range.tflite` 模型至 `web_vision/vendor/`（加入 `.gitignore`），实现 100% 离线免 VPN 秒开；
   - 模块化完成 `js/protocol.js`（13 字节小端编解码 + CRC8）、`js/vision.js`（摄像头管理 + 最大人脸锁定 + Canvas 准星/偏移线绘制）、`js/ble.js`（Web Bluetooth 30 Hz 防拥塞发包 + 无硬件模拟模式）、`js/app.js` 及暗黑移动端界面 `index.html / style.css`；
   - 编写并跑通 Node 自动化协议单测 `test_protocol.mjs`（4/4 通过）。
3. **跨端真机实测与关键排错记录**：
   - **电脑 Chrome** 通过 `http://localhost:8000` 零报错跑通；
   - **小米 15 Pro（Android Chrome）** 通过 USB `adb reverse tcp:8000 tcp:8000` + `http://127.0.0.1:8000` 成功直连；
   - **关键坑点修复**：在骁龙 8 Elite / Adreno GPU 上 MediaPipe WebGL `GPU` 后端存在静默返回空检测的兼容问题，切换为优先使用 **`CPU` (WASM SIMD)** 后端并将暗光置信度调至 `0.35` 后，小米 15 Pro 识别完全正常；
   - **PWA 脱离电脑离线运行**：新增 `manifest.webmanifest`、`sw.js`（Service Worker 预缓存全部代码及 9.5 MB WASM/模型）与配套应用图标，在小米 15 Pro（开启 Chrome 桌面快捷方式权限后）成功安装至桌面，拔掉 USB 线实现 100% 脱离电脑离线运行。

---

## 2026-12-02 | Milestone 3（阶段 1 Day 2）：Python 50 Hz 虚拟云台闭环仿真与网页实时联调

### 完成事项
1. **Day 1 代码体系复盘与 Miniconda 环境落地**：
   - 完成 `web_vision/` 全链路数据流（`protocol.js` → `vision.js` → `ble.js` → `app.js` → `sw.js`）精读，配置 Miniconda `aurora` 虚拟环境（Python 3.11 + `numpy` / `pandas` / `matplotlib` / `pyserial`）。
2. **Python 跨端协议复现与逐字节一致性验证（`analytics/protocol.py`、`test_protocol.py`）**：
   - 1:1 复现 `CRC-8/MAXIM` 与 13 字节小端帧编解码，5 项单元测试全部通过；
   - 中心帧 `(320, 240, 120, 120)` 打包结果 `AA 55 01 40 01 F0 00 78 00 78 00 D6 0D` 及单比特篡改报错（`got 0xD6, expected 0x95`）与 JS 端 **100% 逐字节一致**。
3. **2-DOF 虚拟云台 50 Hz 控制核心与多工况 A/B 仿真（`analytics/gimbal_sim.py`、`run_sim.py`）**：
   - 建立 20kg 舵机一阶惯性延迟/限速/机械限位物理模型，实现一阶低通滤波 + 死区抗积分饱和 PID + **5 状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）**；
   - 跑通 4 组典型工况（阶跃响应、正弦移动追踪、0.8 s 短时遮挡 + 3.5 s 丢失切换、堵转过流 `>3.5 A` 持续 1 s 触发保护与人工复位），生成 A/B 对比图 `analytics/output/aurora_sim_ab_report.png` 与 50 Hz CSV 遥测样本 `analytics/output/sim_telemetry_50hz.csv`。
4. **网页人脸识别 ↔ Python 虚拟云台 50 Hz 实时闭环联调（`analytics/live_sim_bridge.py`）**：
   - 用零依赖标准库 `ThreadingHTTPServer` + 独立 50 Hz 控制线程接收 Chrome 真实 13 字节二进制帧，实时验包 CRC8 并驱动虚拟云台；
   - **关键工程修复**：在 `live_sim_bridge.py` 中加入固定摄像头视场角闭环反馈补偿（将固定摄像头偏移映射为世界角度再减去虚拟云台当前角度），彻底解决开环测试中角度易冲顶限位的问题；
   - **视觉抗误检升级**：将 `web_vision/js/vision.js` 置信度阈值由 `0.35` 提升至 `0.60`，并增加最小尺寸（`≥8%`）与人脸长宽比（`0.55~1.6`）三重过滤，显著消除背景杂物误检；同步升级 `sw.js` 缓存版本至 `v2`。

---

## 2026-12-08 ~ 12-09 | 阶段 1 推进：STM32F401 FreeRTOS 固件骨架与首次真机 Bring-up

### 完成事项
1. **STM32 开发工具链搭建**：完成独立版 `STM32CubeMX 6.19.0`（`STM32Cube FW_F4 V1.28.3`）、`STM32CubeIDE 2.3.0` 与 `STM32CubeProgrammer 2.24.0` 全套环境部署。
2. **全引脚外设与时钟树定型（`firmware_stm32/AURORA_Gimbal/AURORA_Gimbal.ioc`）**：
   - 严格对照 `docs/architecture.md` 配置 `STM32F401CCU6`：外部 `25 MHz` HSE 经 PLL 倍频至 **`84 MHz`**、`SYS` SWD (`PA13/PA14`) + `TIM1` 时基、`FreeRTOS CMSIS_V2`；
   - `TIM2 CH1/CH2` (`PA0/PA1`) 配置为精确 `50 Hz` 舵机 PWM（`PSC=83, ARR=19999, Pulse=1500 µs`）；
   - `USART1` (`PA9/PA10`) 开启 `DMA2_Stream2` 循环接收与全局中断（接 BLE），`USART2` (`PA2/PA3`) 开启 `DMA1_Stream6` 发送（接 VOFA+ 遥测）；
   - `I2C1` (`PB6/PB7`) 配置为 `400 kHz Fast Mode`（OLED + INA219）；
   - GPIO 配置完成 `PC13` 心跳灯、`PB12` 故障灯、`PB0` 上拉模式键及 `PB1` 上拉下降沿 `EXTI1` 急停中断（优先级 `5`）。
3. **首次硬件真机点亮（Bring-up）**：
   - 在 `Core/Src/freertos.c` 的 `StartDefaultTask` 中加入 `PC13` 板载蓝灯 `500 ms` 周期翻转逻辑，在 STM32CubeIDE 中实现 `0 errors` 编译；
   - 在未焊排针状态下，通过板载 Type-C 接口进入 **USB DFU (`STM32 BOOTLOADER`, Device ID `0x433`)** 成功将 `AURORA_Gimbal.elf` 刷入片内 Flash，实测板载蓝灯以 `1 Hz` 稳定闪烁，验证外部 `25 MHz` 晶振、84 MHz 时钟树与 FreeRTOS 调度器全部正常工作。

### 下一步计划
- 将已验证的 CRC-8/MAXIM 协议解析、5 状态机与抗饱和 PID 移植为 C 模块写入 `AURORA_Gimbal`；待电烙铁到货焊接排针后，正式进入面包板 BLE + 舵机闭环硬件联调。

---

## 2026-12-09 | Milestone 4：STM32F401CCU6 FreeRTOS 实时控制固件核心完成与真机自检通过

### 完成事项
1. **协议与 50 Hz 控制核心 C 移植（`aurora_protocol.c/.h`、`aurora_control.c/.h`）**：
   - 1:1 移植 `CRC-8/MAXIM`（`Poly=0x31`，反射 `0x8C`）与 13 字节小端视觉帧四关校验，内建开机自检向量（`"123456789" -> 0xA1`、中心帧 `CRC8=0xD6`、单比特篡改拦截）；
   - 移植一阶低通滤波（`alpha=0.35`）、死区抗积分饱和 PID、5 状态机（`IDLE / SEARCH / TRACK / PREDICT / PROTECT`）及 `0°~180° -> 500~2500 µs` 舵机脉宽换算；
   - 在 `gpio.c` `USER CODE` 区接入 `PB1 (EXTI1)` 急停中断 150 ms 防抖回调、`PB0` 模式键读取与 `PB12` 故障灯驱动。
2. **双串口 DMA + IDLE 空闲中断驱动（`aurora_comm.c/.h`）**：
   - `USART1`（`DMA2_Stream2` Circular + `IDLE` 中断）实现零阻塞 BLE 接收、环形缓冲回卷拷贝、无锁队列与滑动窗口解包（免疫 BLE 粘包/拆包），并具备错误自恢复；
   - `USART2`（`DMA1_Stream6` Normal）实现 50 Hz 非阻塞 `VOFA+ JustFloat`（36 字节二进制）与 `CSV`（定点整数格式化）双模式遥测输出。
3. **STM32CubeMX 配置与 FreeRTOS 4 任务总装（`AURORA_Gimbal.ioc`、`freertos.c`）**：
   - 完成 4 个实时任务（`Control_Task` 50 Hz 最高优先级、`Vision_Rx_Task` 二值信号量事件唤醒、`Monitor_Task` 10 Hz、`Telemetry_Task` 50 Hz）及 `stateMutex` 互斥锁 + `visionRxSem` 二值信号量总装，接入 `TIM2` 两路硬件 PWM 输出。
4. **I2C1 安全接口层与真机验证（`aurora_i2c_dev.c/.h`）**：
   - 实现 `OLED (0x3C)` 与 `INA219 (0x40)` 上电 `10 ms` 短超时非阻塞探测（未焊排针/未接外设时零开销跳过，接入即插即用）；
   - 全部核心模块通过 `gcc -std=c11 -Wall -Wextra -Werror` 本机单测与 STM32CubeIDE `0 errors` 编译，经 Type-C **USB DFU** 刷入 `STM32F401CCU6` 真机实测，`PC13` 板载蓝灯保持稳定 `1 Hz` 闪烁，确认 4 任务调度与开机协议自检全部通过。

### 下一步计划
- 待焊接排针后，按「`USART2` VOFA+ 波形验证 → `USART1` BLE 手机人脸追踪 → 独立 6V 舵机供电 + `INA219` 闭环实测」顺序进入阶段 2 面包板硬件联调。

---

## 2026-12-17 | 阶段 2 关键突破：硬件焊接调压、BLE 无线 AI 人脸追踪全链路闭环跑通

### 完成事项
1. **核心板排针焊接与电源整定**：
   - 完成 `STM32F401CCU6`（BlackPill）两侧排针及尾部 4-pin SWD 排针焊接；
   - 完成 `XL4015E1`（5A 可调降压模块）四端焊盘接线，通过 `12V` 输入与电压表空载将输出端稳定整定至 `6.0V`（待后续接入 20kg 舵机动力轨）。
2. **打通 `USART2` 50 Hz `VOFA+ JustFloat` 实时波形遥测**：
   - 将核心板 `A2 (USART2_TX)`、`A3 (USART2_RX)`、`GND` 交叉接入 USB 转 TTL（`COM3`，`115200 bps`，`JustFloat` 协议）；
   - 成功接收到 50 Hz 连续 8 通道浮点遥测流，在 VOFA+ 1.5.2 中观察到无视觉目标时状态机自动切入 `STATE_SEARCH (fsm_state = 1.0)`，偏航指令 `yaw_cmd_deg` 围绕 `90°` 输出平滑正弦巡航波形：

   ![2026-12-17 VOFA+ 50 Hz 巡航波形实测](vofa+_2026-12-17_20-05-00.png)

3. **`DX-BT24` BLE 模块 AT 配置（`9600 → 115200`）**：
   - 通过 USB 转 TTL 与 VOFA+ `RawData` 确认模块固件为 `DX-BT24 V2.3.1`（`+NAME=BT24`，出厂默认 `+BAUD=3` 即 `9600 bps`）；
   - 发送 `AT+BAUD7` + `AT+RESET` 将透传波特率修改并持久化至 **`115200 bps`**，匹配 STM32 `USART1`。
4. **引脚重映射与 `USART1` DMA 抗热插拔加固**：
   - 排查 `PA10` 硬件异常后，将 `USART1`（BLE）无冲突重映射至 **`PB6 (TX) / PB7 (RX)`**（开启 `GPIO_PULLUP` 内部上拉），并将 `I2C1` 顺延至 **`PB8 (SCL) / PB9 (SDA)`**，完整保留 `PA11/PA12` 给 USB DFU，同步更新 `usart.c`、`i2c.c`、`AURORA_Gimbal.ioc` 及 `docs/architecture.md`；
   - 代码全量审查并修复 2 项隐患：在 `aurora_comm.c` 启动与错误回调中补全 `ORE/IDLE` 标志清理并将 `s_dma_old_pos` 补全 `volatile`；新增 `Aurora_Comm_EnsureVisionRxActive()` 并在 `Vision_Rx_Task` 中以 `200 ms` 周期巡检 DMA/IDLE 健康态，彻底防止面包板热插拔毛刺导致接收静默死锁。
5. **面包板搭建与全链路无线 AI 人脸追踪闭环实测通过**：
   - 先通过 PC `COM3` 向 `PB7` 注入 25 Hz 大偏移测试帧（`CX=500, CY=100`，`errX=+180, errY=-140`），硬件实测完整验证 **`SEARCH(1) → TRACK(2) → PREDICT(3)`** 状态切换、抗饱和 PID 输出及 `165° / 45°` 软限位保护；
   - 接入 `DX-BT24` 后，使用 Android 手机离线 PWA（`web_vision/`，47 fps MediaPipe 本地人脸检测）通过 BLE 无线连接 STM32，在 VOFA+ 实时观测到 `fsm_state = 2.0 (STATE_TRACK)`、`errX / errY` 与 `Yaw / Pitch` 双轴目标角度随人脸移动同步追踪：

   ![2026-12-17 面包板 STM32F401 + DX-BT24 + USB-TTL 硬件接线实拍](breadboard_ble_bringup_2026-12-17.jpg)

   ![2026-12-17 手机 BLE 无线 AI 人脸追踪 VOFA+ 50 Hz 实时波形](vofa+_ble_track_2026-12-17.jpg)

### 下一步计划
- 接上已调准 `6.0V` 的 `XL4015E1` 动力轨与两颗 20kg 裸舵机（`PA0 / PA1`），实测空载回中、跟随方向及（可选 `INA219` `PB8/PB9`）过流保护；
- 完成 3D 打印手机抓架与二自由度云台机械总装，结合 VOFA+ 波形做实机 PID 调参。

---

## 2026-12-19 | 阶段 2 实机跑通：双 20kg 舵机 `6.0V` 上电闭环与丝滑度控制优化

### 完成事项
1. **二自由度云台双 20kg 舵机首次全链路实机驱动**：
   - 完成 `XL4015E1`（`6.0V` 独立动力轨）与 `STM32F401CCU6` 共地接线及两路硬件 PWM（`PA0` Yaw、`PA1` Pitch）接入，通过指针式电压表实测舵机运行全程 `6.0V` 输出稳定无跌落；
   - 接入 `DX-BT24` BLE 模块与 `ST-Link V2`，实测手机端离线 MediaPipe AI 无线驱动二自由度云台双轴正常运转。

   ![2026-12-19 二自由度云台 6.0V 独立供电与 STM32 + BLE 实机联调台架](gimbal_servo_bringup_2026-12-19.jpg)

2. **双轴真实物理行程对齐（`aurora_control.h` / `aurora_control.c` / `freertos.c` / `aurora_comm.c`）**：
   - 将下舵机（Yaw）由原 `180°` 映射升级为 **`270°` 专用映射**（`AURORA_YAW_SERVO_SPAN_DEG = 270.0f`，`0° ~ 270° → 500 ~ 2500 µs`，中位 `135° = 1500 µs`），消除此前实际物理转角与角速度被放大 `1.5×` 的问题；
   - 将上舵机（Pitch）定义为以图中垂直朝上为 **`0°`（`1500 µs`）**、软限位 **`-45° ~ +45°`**（总行程 `90°`，`AURORA_PITCH_SERVO_SPAN_DEG` 参数化可配）；
   - 同步更新 `freertos.c` 开机 PWM 自检与初始回中，并修复 `aurora_comm.c` CSV 格式化在 `-0.x°` 负俯仰角下丢失负号的细节。

3. **实机丝滑度优化（消除低速“咔咔”阶梯感）**：
   - 针对实机测试中金属齿舵机轻微阶梯顿挫，升级 `aurora_control.c`（并同步至 `analytics/gimbal_sim.py`）：
     - 将硬死区改为 **连续软死区（`±8 px`）**，扣除死区偏置并在死区内衰减积分/微分，彻底消除死区边界 D 项突跳；
     - 新增 **D 项一阶低通滤波（`d_lpf_alpha = 0.25`）**、降低输入 LPF 截止频率（`0.35 → 0.22`），抑制 BLE `≤30 Hz` 与控制环 `50 Hz` 拍频产生的阶梯噪声；
     - 新增 **最终角度输出一阶平滑（`out_lpf_alpha = 0.35`）** 与更柔和的跟踪限速（`2.0° / 20 ms = 100°/s`），且 `PREDICT → TRACK` 恢复时保留 LPF 历史无缝衔接；
   - 全部固件改动通过本机 `gcc -std=c11 -Wall -Wextra -Werror` 控制单测，刷机实测云台运动丝滑顺畅；同步补全 `hardware/hardware_wiring.md` 实测接线参考文档。

### 下一步计划
- 安装 3D 打印 360° 阻尼伸缩手机抓架，完成真机夹持闭环跟随与实载 PID 微调；
- 启动阶段 3：绘制 Altium 双层双电源载板（集成 `INA219` 测流、`1000µF` 储能滤波与 `OLED` 接口），彻底告别面包板飞线。

---

## 2026-12-25 ~ 12-26 | Milestone 5（阶段 3）：Altium Designer 26 双电源载板原理图、封装库、SI/PI 解析优化与全自动布局布线落地

### 完成事项
1. **现成模块插装载板原理图（`hardware/pcb_altium/PCB_Project/Principle_Graph.SchDoc`）**：
   - 严格对照面包板实测接线（`hardware_wiring.md`）与物料清单（`electronic_bom.md`）完成 “板插” 载板原理图，承载 `STM32F401CCU6`（BlackPill）、`DX-BT24` BLE、`XL4015` 6V 降压、`Mini360/LM2596` 5V 降压、`0.96 寸 OLED`、`INA219`、`USB-TTL` 与 `ST-Link V2`；
   - 共计 **40 个器件 / 139 个逻辑引脚 / 26 条网络（23 条命名网络 + `NetLED1_A..NetLED3_A`）**；实现双电源域物理隔离（`J1` `DC-005` → `SW1` → `D1` `SS54` → `12V_IN` 分两路至 `6V_RAW` → `INA219` 高边串联 → `6V_SERVO` 与 `+5V`/`+3V3` 逻辑轨），全板 `GND` 共地，USB-TTL `VCC` 与 ST-Link `3V3` 配置 `No-ERC` 防倒灌；贴片阻容/LED 均标为 `0805`，接插件/电解电容/按键/开关均为直插封装。
2. **AD26 一键封装库生成与 0 报错 ECO 导入（`Create_AURORA_Footprints.pas/.PrjScr` → `AURORA.PcbLib`）**：
   - 编写 Altium DelphiScript 一键生成全部 **15/15 个封装**（含区分正负极 `A/K` 焊盘的 `0805_LED` 与 `DO-214AC(SMA)`、`CAP_ELEC_D8_P3.5_THT`、`CAP_ELEC_D10_P5_THT`、`HDR-1x3/1x4/1x6/1x20_2.54mm_THT`、`MOD_INA219_6P_TERM_THT`、`SW_TACT_6x6mm_THT`、`DC-005_THT`、`SW_POWER_THT`、`MOD_XL4015_4P_THT`、`MOD_Mini360_4P_THT`）；
   - 同步将原理图中 `LED1~LED3` 映射至 `0805_LED`，完成 40 器件 / 139 引脚 100% 匹配校验，并在 AD26 中以 **0 错误** 通过 `Design → Update PCB Document` ECO 导入至 `AURORA_Carrier.PcbDoc`。
3. **SI/PI 解析计算与 JLCPCB 双层板规则报告（`AURORA_SI_PI_Analysis_Report.md`）**：
   - 基于 IPC-2221 完成 `12V_IN / 6V_RAW / 6V_SERVO / GND` 载流温升与压降推导（`2.50 mm` 干线 3A 温升 `3.70 °C`、5A 温升 `11.81 °C < 12 °C`、压降 `80.21 mV < 100 mV`）；
   - 完成双层板微带线特征阻抗（`Z0 = 125.42 Ω` 与 `R1=R2=100 Ω` 源端匹配）、`3W` 串扰间距、I2C 上拉边沿、`C1~C11` 退耦与 `f_SRF` 及过孔载流计算，参数与脚本写入的 AD26 规则 100% 一致。
4. **AD26 全自动布局、布线、规则与双面 GND 铺铜脚本（`AutoLayoutRoute_AURORA.pas/.PrjScr` + `verify_aurora_pcb.py`）**：
   - 定义 **`100.00 × 90.00 mm`** 双层板（契合 JLCPCB 免费打样上限），40/40 器件无碰撞自动布局（BlackPill `U1_L`/`U1_R` 平行非镜像间距精确 **`15.24 mm`**，大电流动力域与逻辑域物理隔离 **`5.10 mm`**）；
   - 26/26 网络 100% 自动布通（`186` 段走线 + `40` 颗过孔，含 `6V_SERVO` 3 颗并联 5A 换层过孔与 22 颗 GND 缝合过孔 + 双面 `GND` 实体覆铜），并配套无依赖 Python 自动化几何/连通性/报告一致性验证套件 `tests/verify_aurora_pcb.py`。
5. **AD26 `26.12.2` 真机脚本调试与原生 DRC 验收**：
   - 在本机 AD26 实跑中逐一排查并修复全部脚本兼容与布局问题：初始化 `TPolySegment`（`Seg := Board.BoardOutline.Segments[0]`）、移除 AD26 SDK 只读属性赋值（`Rule.Priority` 与 `BoardOutlineClearance.Gap`）、修正枚举名 `eReliefConnect → eReliefConnectToPlane` 与 `NameAutoPos → NameAutoposition`、将板框/图元/铺铜整体对齐至 AD26 默认板区域原点 `(25.4, 25.4) mm`（消除 `1000 mil` 覆铜裁剪与 4 根飞线）、补全 `+5V` 换层过孔 `TopLayer` 短线消除 `Net Antennae`，并将重跑清理容器由 `TList` 改为 `TInterfaceList` 实现真正幂等重跑；
   - AD26 原生 `Tools → Design Rule Check` 报告（`Project Outputs for PCB_Project/Design Rule Check - AURORA_Carrier.drc/.html`）实测：**全部 17 项电气、短路、未布通、安全间距（含大电流 `15.748 mil`）、线宽、钻孔、孔距、阻焊桥、板边间距与天线规则均为 `0` 违例**（仅余 13 条不影响电气与打样的位号丝印边距提示）。

   ![2026-12-26 Altium 2层双电源载板全自动布局布线与覆铜成品](aurora_pcb_2layer_layout_2026-12-26.png)

### 下一步计划
- 在 AD26 中按 `JLCPCB_SMT/README_JLCPCB_SMT.md` 重建封装、ECO 更新并运行 v2.3 自动化脚本，确认原生 DRC 全项 `0` 违例后导出 Gerber + NC Drill 与 `BOM.csv / CPL.csv` 提交嘉立创「打板 + 经济型单面 SMT」一条龙下单；
- 收到板子后手焊 10 处直插排母/排针与 `XL4015` 粗线装机验电，正式进入阶段 4：录制多组工况 50 Hz 遥测 CSV，生成定量 A/B 追踪精度与功耗分析报告写入 `test_results.md`。

---

## 2026-12-26（晚）| Milestone 5 实板校准升级：v2.3「方案 A + 嘉立创经济型 SMT 一条龙」载板重构

### 实测排雷与核心重构
1. **实物带尺高清照像素标定排雷（避免打样报废）**：
   - **`STM32F401CCU6` 实板校准**：发现手头核心板并非 20 针 `15.24 mm` 窄版，而是每边 **`19` 针**、排距 **`17.78 mm`（7 格 = 700 mil）**、板体 `59.3 × 24.3 mm`、Micro-USB 端单边非对称供电（左排 `1=V3, 2=GND, 3=PB12..19=PB9`；右排 `1=V5, 2=GND..14=PA0..19=VBAT`），且尾部 4 针 SWD 为水平向外 90° 弯针；
   - **`XL4015` 实板校准**：实测四角焊盘中心距 **`49.5 × 20.4 mm`**（原预设 `47.0 × 17.0 mm` 偏小 `2.5–3.4 mm`），极性左进右出、上正下负完全一致；
   - **`INA219` & `DX-BT24` BLE 校准**：确认 `INA219`（`6P 2.54 mm`、`R100 0.1 Ω`、`25.4 × 22.4 mm`）与 `DX-BT24`（`STATE/RXD/TXD/GND/5V/3.3V`）与原载板 100% 电气兼容。
2. **方案 A 精简与嘉立创基础库经济型 SMT 一条龙落地**：
   - 精简移除 14 个非必需器件（`SW1`、`Mini360 U3`、`C7`、`R3/LED2`、`OLED J5/C10`、`SW2/SW3/R7/R8`、`U1_SWD/J7`、`C2`），逻辑端由核心板 Micro-USB 供电并经 `V5→BLE`、`V3→INA219` 分配，整板收敛为 **28 个电气器件（10 处手焊直插 + 18 颗顶层嘉立创基础库贴片，0 换料费）+ 4 颗四角 `Ø3.20 mm` M3 非金属化安装孔 / 103 引脚 / 20 网络**；
   - `J1` 升级为通用 `5.08 mm` 2P 大孔（`1.6 mm` 钻孔，兼容直接焊现有 18AWG 12V 线或焊 KF301-2P 绿端子）；`6V_SERVO` 新增 `C12/C13`（`2 × 22 µF/25V 0805` 嘉立创基础库 `C45783`）贴片保底储能并保留可选直插 `C1 1000 µF`；STM32 尾部下方留出 `≥ 12.0 mm` 净空直插 ST-Link 弯针。
3. **全链路文件同步与自动化验证 100% PASS**：
   - 同步更新 `Principle_Graph.SchDoc`、`Create_AURORA_Footprints.pas`（18 封装）、`AutoLayoutRoute_AURORA.pas`（保留全部 AD26 `26.12.2` 兼容项、清零 28 处位号丝印压线、增加四角 M3 孔及 `R = 3.55 mm` 八边形 Keep-Out 隔离环）、去除 `AutoLayoutRoute_AURORA.PrjScr` 的 UTF-8 BOM、更新 `AURORA_SI_PI_Analysis_Report.md` 与 `tests/verify_aurora_pcb.py`，并生成 `JLCPCB_SMT/{BOM.csv, CPL.csv, README_JLCPCB_SMT.md}`；
   - `python Project_AURORA/hardware/pcb_altium/tests/verify_aurora_pcb.py` 与 `--self-test` 全部 **5/5 PASS（0 错误）**。

---

## 2026-12-27 ~ 12-28 | Milestone 6：云台实体装机、100 Hz 亚微秒 Smith 预估丝滑闭环与手机 v2.5 广角远距视觉升级

### 完成事项
1. **云台机械总装与真实硬件边界实测排雷**：
   - 完成 3D 打印 360° 阻尼背板手机支架（`Part1~Part3` + `Ø27×Ø10×2.0 mm` 硅胶阻尼垫片 + `M4×25` 外六角主轴 + 波形弹垫 + `M4` 尼龙防松螺母阻尼整定）与二自由度金属云台装机联调；
   - 实机标定双轴真实物理边界：下舵机为无机械挡块防扫齿设计的 **`270°` 位置定位舵机**（`0°~270° → 500~2500 µs`，中位 `135°`，含 `90°` 电位器物理盲区），上舵机为 **`±90°`**（`180°` 满量程，垂直零度 `0° = 1500 µs`）；
   - 硬件供电故障复现与精准定位：实测定位**细杜邦线在 20 kg 舵机抬手机瞬时大电流下的严重压降**，以及无 `1000 µF` 储能电容时复位瞬间 `6.0V` 轨瞬态拉低触发供电打嗝现象，改用粗线直连 `XL4015` 后显著改善，并为即将装机的 Altium v2.3 双电源载板提供直接实测佐证。
2. **STM32 实时控制核心深度升级（`aurora_control.h/.c`、`tim.c`、`freertos.c`）**：
   - **彻底根治真实视觉/BLE 链路延时振荡**：移除增量外环内的冗余积分项（`ki = 0` 杜绝 `1/s²` 双重积分振荡）与 `kd = 0`（消除 `20~30 Hz` BLE 重复帧微分毛刺）；
   - **`100 Hz` + `21 MHz` 亚微秒级硬件 PWM**：利用 STM32F401 的 32 位 `TIM2` 将分频调整为 `PSC = 3 (21 MHz)`、`ARR = 209999 (100 Hz)`，脉宽分辨率由 `1 µs` 暴力提升 **21 倍至 `0.0476 µs`**（270° 舵机达 `0.0064°/步`），同步将 `Control_Task` 升至 `100 Hz (10 ms)` 并保留 `AURORA_CTRL_FREQ_HZ (100U / 50U)` 一键兼容开关；
   - **Smith 延时预估提前收油 + 非对称 S 曲线 + 远距 Turbo**：在闭环中扣除近 `~120 ms` 自身已走行程（`pred_err = eff_err - lead_px * vel`），配合非对称 S 曲线速度规划、远距 `1.35×` 渐进提速与 `AURORA_TRACK_SPEED_SCALE = 0.95f` 一键速度倍率，实现高响应、低冲击且零振荡的丝滑跟拍；
   - **巡航、预测与圆形中心静默区**：`STATE_SEARCH` 纵轴目标角改为 **`45°`** 提升寻人概率；`STATE_PREDICT` 延长至 **`2.5 s`**、衰减系数放宽至 **`0.992`** 增强短时遮挡/转身续跟能力；新增 **`R = 22 px` 中心圆形静默区**（圆内双轴彻底静默不微抖，出圆径向连续启动）；全部改动通过 `gcc -std=c11 -Wall -Wextra -Werror` 180 ms 延时闭环单测。
3. **手机端离线 PWA 视觉引擎 v2.5 全面升级（`web_vision/`，`sw.js` `v9`）**：
   - **小米 15 Pro 前置摄像头全分辨率最大广角适配**：默认请求最高原生 `4:3` 全画幅分辨率并自动调用 `capabilities.zoom.min` 拉至最广角 FOV；大于 `1280 px` 时通过离屏画布等比缩放至 `960 px` 推理，兼顾 100% 广角视野与 `30~60 fps` 高帧率；BLE 节流上限提升至 `~45 Hz (22 ms)`；
   - **远距智能 ROI 无损局部变焦**：针对 `blaze_face_short_range` 远距小脸难识别痛点，新增无人脸中心 `1.8×` 补扫与小脸锁定后 `2.2×` 跟踪 ROI 局部放大（反算全画幅坐标 + 虚线框指示），显著拉长有效识别距离；
   - **关键点高精度锚定与横屏分栏 UI**：启用 MediaPipe **双眼中心 65% + 鼻尖 35%** 关键点锚定、目标连续性粘性锁人与自适应速度平滑；新增手机横屏专属左右分栏布局，并按画面短边绘制横/竖屏均为**标准正圆**的绿叉静默区（与 STM32 `22 px` 严格同步，圆内亮绿锁稳提示）；通过 `node test_protocol.mjs` 与全量语法校验并完成小米 15 Pro 真机离线缓存验证。

### 下一步计划
- 收到嘉立创 v2.3 双电源载板后完成 10 处直插手焊与 `C1 1000 µF` 储能电容装机，彻底消除上舵机复位与大负载瞬态压降；
- 进入阶段 4：录制多组工况 50 Hz 遥测 CSV，用 Python 生成定量 RMSE/超调量/延迟/功耗 A/B 对比报告写入 `test_results.md` 并拍摄最终演示视频。

---

## 2026-12-28（午）| 控制算法精调（极速三阶丝滑 + 防反冲瞬时死刹）与 Web Vision v2.6（6 关键点防误检 + 60 fps 实机验证）

### 完成事项
1. **STM32 `100 Hz` 控制核心精调升级（`aurora_control.h`、`aurora_control.c`）**：
   - **更快的追焦响应 + 速度前馈**：提升双轴追踪增益（`Yaw KP = 0.0115`、`Pitch KP = 0.0124`、最高速度上限 `3.95 °/拍` = `395 °/s`、远距 `>45 px` 渐进 `1.65×` Turbo），引入世界角速度前馈观测器（`Yaw FF = 0.54`、`Pitch FF = 0.36`）大幅压缩跟拍拖尾；
   - **三阶加加速度平滑 + 工况自适应输出滤波**：在加速段引入三阶 Jerk 平滑（`AURORA_JERK_ACC_ALPHA = 0.46`）配合柔顺输出滤波（`Yaw 0.68 / Pitch 0.76`），将 `30~37 Hz` 手机 BLE 坐标包融成无阶梯感的 `100 Hz` 连续运动曲线；刹车段立即旁路 Jerk 缓存并切至 `0.92` 直通（锁停 `1.00`）；
   - **防反冲 Smith 预估 + 零滑行瞬时死刹 + 纵向独立秒锁**：
     - 将 Smith 预测误差 `pred_err` 严格钳位为**绝不跨零反号**，彻底根治高速逼近中心时反向踢脚导致的来回小幅修正；前馈在进入 `70 px` 落点区或预估刹车时自动退场；
     - 引入**非对称快感知输入滤波**（误差向中心回落时滤波穿透率跳升至 `Yaw 0.78 / Pitch 0.88`）+ 原始/滤波双条件秒锁 + **进圆当拍硬锚定（`cmd = out, vel = 0`）**，消除 `cmd - out` 残余滑行前冲；
     - 针对上舵机承载 ~220 g 手机重力惯性，专项加强 Pitch 预估提前量（`265 px`）、最大减速度（`2.40 °/拍²`）并增加**纵向独立到位死刹（`±10 px` 内不等横向完成即原地锚定）**；
   - **迟滞双圆归心 + 判定圆扩大 10%**：同步升级为 **外圆启动 `26.5 px` / 内圆死刹 `12.0 px`**（锁稳态仅超出 `26.5 px` 才启动，启动后一直精准拉回 `12.0 px` 正中心才一拍锁停）；通过 `gcc -std=c11 -Wall -Wextra -Werror` `100 Hz` / `50 Hz` 双频闭环仿真验证（`120 ms` 延时 + `33 Hz` 阶梯发包 + `35 ms` 舵机惯性：`t90 = 0.42 s`、Yaw 过冲 `0.07°`、Pitch 过冲 `-1.14°` 零超调、45°/s 快走急停过冲 `-0.77°`、反向修正次数 `0`、稳态抖动 `0.0000°`）。
2. **手机端离线 AI 视觉 v2.6：6 关键点防误检 + 远距验真 + 60 fps 极速优化（`web_vision/`，`sw.js` `aurora-vision-v15`）**：
   - **五重防误检管线（不损失 3~4.5 米远距识别）**：实现头倾角与尺度不变的 **6 关键点面部解剖拓扑校验（`validateFaceAnatomy`：双眼/鼻尖/嘴中/双耳几何比例与中轴对称）**、远距/可疑框 **`2.5×` 原画无损二次变焦验真（Zoom-Verify）**、`12×12` YCbCr 肤色软评分与新目标 **3 帧时空一致确认**，彻底拦截椅背/插座/阴影误检；
   - **4~6× 推理提速与真机 CPU vs GPU 实测**：按 BlazeFace `128×128` 内部输入特性将离屏送检画布压缩至 `384 / 256 px`（减少 6.25 倍 WASM 拷贝量）、锁定后跳过肤色回读并采用无人脸奇偶帧交替搜索；通过 USB `adb` + Chrome DevTools 在小米 15 Pro 上完成真机实测对比，证实 229 KB 小模型下 **`CPU` WASM SIMD 实机达 `2448×3072 · 60 fps / 6.8~20 ms`（`6点验真 96~97%`）**，比 WebGL `GPU`（`27 fps / 37.8 ms`）快近一倍且更稳；
   - **工程可靠性全链路加固**：新增 `vision.init()` 串行互斥锁 + `visionFileset` 缓存 + `GPU` `4 s` 超时自动回退 `CPU`；新增 `BroadcastChannel('aurora-camera-lock')` 跨标签页自动释放硬件前摄 + `pagehide` 释放 + `<video autoplay>` 防死等；`sw.js` 升级为 `fetch(req, { cache: 'no-cache' })` + `updateViaCache: 'none'` 杜绝 HTTP 磁盘旧缓存；提高手机侧低速平滑下限至 `0.58` 砍掉 `~40 ms` 刹停滞后，并同步放大绿叉正圆至 `26.5 / 12.0 px`。
3. **实机台架照片与双视角无线跟拍演示视频归档**：
   - 硬件接线实拍：[`stm32_breadboard_wiring_2026-12-28.jpg`](stm32_breadboard_wiring_2026-12-28.jpg)（STM32F401CCU6 面包板 + ST-Link V2 + 6V 粗线双舵机联调）
   - 手机端录屏演示（`60 fps / 6.8 ms` + `BLE 已连接` + `6点验真 97%`）：[`pwa_v26_ble_tracking_demo_2026-12-28.mp4`](pwa_v26_ble_tracking_demo_2026-12-28.mp4)
   - 第三视角实体云台同步跟拍演示：[`gimbal_live_tracking_demo_2026-12-28.mp4`](gimbal_live_tracking_demo_2026-12-28.mp4)

   ![2026-12-28 STM32F401 面包板与 ST-Link / 双舵机粗线实机调试接线](stm32_breadboard_wiring_2026-12-28.jpg)

### 下一步计划
- 收到嘉立创 v2.3 双电源载板后完成 10 处直插手焊与 `C1 1000 µF` 储能电容装机；
- 进入阶段 4：录制多组工况 50 Hz 遥测 CSV，用 Python 生成定量 RMSE/超调量/延迟/功耗 A/B 对比报告写入 `test_results.md`，并按需迭代高阶控制特性（新帧触发卡尔曼观测器、`box_w` 远近自适应增益、记忆方向智能巡航）。

---

## 2026-12-30 | Milestone 8（项目收官）：实机 `50 Hz` `INA219` 遥测闭环分析、数据驱动软硬件协同优化与终版验收

### 完成事项
1. **`INA219` 高边测流 + `CH340G` 串口遥测全链路打通与 Python 分析工具链落地**：
   - 通过 ST-Link HotPlug 直读片内变量确认 `INA219 (0x40)` 在线且采样方向与 6V 母线自洽；
   - 新建 [`analytics/record_telemetry.py`](../analytics/record_telemetry.py)（自动寻口、自动兼容 `JustFloat` 与 11 列 `CSV`、支持 Reset 时间轴自动展开）、[`analytics/analyze_telemetry.py`](../analytics/analyze_telemetry.py)（`NumPy + Pandas + Matplotlib` 4 联诊断图 + 连续驻留段稳态抖动 + 实测 6V 母线压降计算）与 [`analytics/generate_test_report.py`](../analytics/generate_test_report.py)（2D 误差靶心、误差 CDF、分工况箱线图与供电内阻线性拟合）。
2. **基于实测数据的 4 项关键根因定位与精准修复**：
   - **根治 Reset 上举 `1.80 s` 周期掉电打嗝**：通过 `INA219` 波形抓出上游 12V 电源过流打嗝特征，利用 `STM32F401` 片内备份寄存器（`RTC->BKP0R / BKP1R`）记忆复位前真实角度，并改为 **单轴分时软回中**（先 `35 °/s` 回 `Yaw`，到位后再 `20 °/s` 轻抬 `Pitch`；冷上电 `400 ms` 双轴错峰），将 Reset 峰值电流由 `1,327 ~ 3,152 mA` 直降至 **`316.9 mA`**（降幅 `76%`）；
   - **数据标定 Pitch 软限位**：实测发现 `~81.5°` 顶到机械限位引发堵转，精准定界为 **`[-72°, +78°]`**（总行程 `150°`），`Monitor_Task` 同步提速至 `50 Hz` 采样并将 `USART2` 切为 **11 列完整 `CSV`**；
   - **根治 `PREDICT` 盲冲甩飞**：将 `AURORA_PREDICT_DECAY` 由 `0.992` 收敛至 **`0.935`** 并限幅初速，最大滑行角由 `135°` 压降至 **`8.3° (Yaw) / 6.2° (Pitch)`**；
   - **手机端 `web_vision` `v17`「严进宽守」防歪头丢锁**：未锁态维持严格 6 点 + `2.5×` 变焦验真防误检，已锁态放宽至 **`±75°` 歪头、侧脸、置信度 `0.32`** 及 1.5 s 短时记忆 1 帧秒重锁，实测正面与大幅歪头/侧脸段 0 丢锁。
3. **终版标准工况验收与项目收官归档（[`docs/test_results.md`](test_results.md)）**：
   - 清空历史临时测试数据后录制终版 11 列 CSV（`final_acceptance_20261230.csv`，**5,440 帧 / 109.23 s @ `49.80 Hz`**）：**`0` 次掉电打嗝**、全程平均 **`100.2 mA (0.59 W)`**（2S 2000 mAh 理论续航 **`22.2 h`**）、峰值 **`679.1 mA (3.89 W)`**、实测 6V 母线均值 **`5.87 V`**（$R_{\text{eff}} \approx 0.21\ \Omega$）、`RMSE_X = 55.54 px / RMSE_Y = 45.54 px`、中位径向误差 **`22.56 px`**、外圆锁稳占比 **`56.11%`**、稳态抖动 `Yaw σ = 0.0454° / Pitch σ = 0.0129°`；
   - 归档终版实机台架全景照、INA219/CH340G 通电接线特写与全套分析图表，同步更新 `README.md`、`README_zh.md`、`docs/test_results.md` 与本开发日志，**Project AURORA 全栈圆满收官**。

   ![2026-12-30 Project AURORA 终版全套云台与 50 Hz 遥测台架实拍全景](final_bench_full_setup_2026-12-30.jpg)

   ![2026-12-30 STM32F401 + INA219 + CH340G USB-TTL + ST-Link + XL4015 通电接线特写](final_wiring_ina219_telemetry_2026-12-30.jpg)

   ![2026-12-30 终版 109.2s 50 Hz 11 列 CSV 四联时序诊断图](../analytics/output/reports/final_acceptance_20261230_report.png)

   ![2026-12-30 终版 NumPy/Pandas 四联深度工程分析图](../analytics/output/reports/final_acceptance_20261230_deep_analysis.png)
