# Project AURORA v2 — 通信协议规范（Communication Protocol）

本系统包含两条独立 UART 通信链路，均采用 **硬件 DMA** 收发，确保零阻塞与低延迟。

---

## 1. 链路一：Android 手机 (Web Bluetooth) → BLE 模块 → STM32（视觉坐标二进制帧）

- **物理层**：Android Chrome（Web Bluetooth API）→ BLE 透传模块（`DX-BT24` / `JDY-23`）→ STM32 `UART1`（`PA10`），串口波特率 **`115200 bps`**（注意模块默认可能是 `9600 bps`，上电可用 AT 指令改为 `115200` 或直接在 STM32 侧匹配默认波特率），`8N1`。
- **发送频率**：`25 ~ 30 Hz`（BLE 单次写入 13 字节，远低于 20 字节默认 MTU 上限，不拆包、低延迟）。
- **帧格式**：定长 **13 字节**，小端字节序（Little-Endian）。

| 字节索引 | 字段名 | 类型 | 数值 / 说明 |
| :---: | :--- | :--- | :--- |
| `0` | `HEAD_0` | `uint8` | 固定帧头 `0xAA` |
| `1` | `HEAD_1` | `uint8` | 固定帧头 `0x55` |
| `2` | `STATUS` | `uint8` | `0x00` = 未检测到人脸；`0x01` = 锁定人脸（有效目标） |
| `3..4` | `CX` | `uint16` | 人脸框中心 X 坐标（像素，范围 `0 ~ 320` 或 `0 ~ 640`） |
| `5..6` | `CY` | `uint16` | 人脸框中心 Y 坐标（像素，范围 `0 ~ 240` 或 `0 ~ 480`） |
| `7..8` | `BOX_W` | `uint16` | 人脸框宽度（像素，用于评估目标远近） |
| `9..10` | `BOX_H` | `uint16` | 人脸框高度（像素） |
| `11` | `CRC8` | `uint8` | 对字节 `[2..10]` 计算的 CRC-8/MAXIM（或累加和取低 8 位校验） |
| `12` | `TAIL` | `uint8` | 固定帧尾 `0x0D` |

### 接收端容错机制（STM32 侧）
1. 使用 `HAL_UARTEx_ReceiveToIdle_DMA()` 接收完整一帧。
2. 依次校验：长度 `== 13` → `HEAD == 0xAA 0x55` → `TAIL == 0x0D` → `CRC8` 一致。
3. 任一校验失败直接丢弃该帧并递增错误计数器 `vision_err_cnt`（在 OLED/遥测中可见），绝不污染控制状态。

---

## 2. 链路二：STM32 → PC（遥测与波形调试）

- **物理层**：UART2（STM32 `PA2` → USB 转 TTL RX），波特率 **`115200 bps`**（可提速至 `460800 bps`），`8N1`。
- **发送频率**：固定 **`50 Hz`**（每 `20 ms` 由 `Telemetry_Task` 通过 DMA 发送一帧）。
- **双模式切换**（通过固件宏 `#define TELEMETRY_MODE` 一键切换）：

### 模式 A：VOFA+ `JustFloat` 模式（用于 PID 实时调参看波形）
- 直接发送 **8 个 IEEE-754 单精度浮点数（32 字节）+ 4 字节帧尾 `{0x00, 0x00, 0x80, 0x7F}`**：
  1. `err_x`：偏航像素误差
  2. `err_y`：俯仰像素误差
  3. `yaw_angle`：当前偏航目标角度（°）
  4. `pitch_angle`：当前俯仰目标角度（°）
  5. `pid_out_x`：偏航 PID 输出增量
  6. `pid_out_y`：俯仰 PID 输出增量
  7. `servo_current_ma`：INA219 实测舵机总电流（mA）
  8. `fsm_state`：当前状态机编号（`0~4`）

### 模式 B：CSV 文本日志模式（用于 Python 数据分析与 A/B 实验）
- 每行一条逗号分隔记录，以 `\r\n` 结尾，PC 端 Python 脚本直接落盘为 `.csv`：

```csv
timestamp_ms,fsm_state,target_valid,cx,cy,err_x,err_y,yaw_deg,pitch_deg,current_ma,power_mw
1020,2,1,168,115,8,-5,91.2,89.4,420.5,2523.0
1040,2,1,164,118,4,-2,91.8,89.1,385.0,2310.0
```
