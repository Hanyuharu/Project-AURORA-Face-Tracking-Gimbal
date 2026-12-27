# Project AURORA v2.3 双电源载板 — SI/PI 解析计算、JLCPCB 经济型 SMT 与 2 层板布局布线工程报告

> **适用工程**：`d:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\`（`AURORA_Carrier.PcbDoc` / `Principle_Graph.SchDoc` / `AURORA.PcbLib`）与 `JLCPCB_SMT/`（`BOM.csv` / `CPL.csv` / `README_JLCPCB_SMT.md`）  
> **配套脚本契约**：`AutoLayoutRoute_AURORA.pas` & `AutoLayoutRoute_AURORA.PrjScr`（入口过程 `RunAURORAAutoLayoutAndRoute`）  
> **工程基准（v2.3 实测硬件定稿 — 方案 A + 嘉立创单面经济型 SMT）**：**28 个电气器件 + 4 颗四角 M3 非金属化安装孔**、**103 个逻辑引脚（103 个器件焊盘，其中 76 个已连接 + 27 个 No-ERC）**、**20 个 PCB 网络**（18 条命名网络 + `NetLED1_A` / `NetLED3_A`）。其中 **18 颗顶层贴片件全部选用嘉立创基础库（0 换料费）**，**10 处直插排母/排针/大焊盘手工焊接**。

---

## 1. 板层叠构、硬件实测校准与 JLCPCB 2 层板工艺对照表

### 1.1 实测硬件校准与架构精简（v2.2 → v2.3）
- **板框与安装孔**：`100.00 mm × 90.00 mm`（FR-4，`1.60 mm` 板厚，$h = 1.53\text{ mm}$，$\varepsilon_r = 4.5$，`1 oz` / $35\ \mu\text{m}$ 外层铜厚），严格满足 JLCPCB `≤ 100 mm × 100 mm` 免费打样窗口；四角配置 **`4` 颗 `Ø3.20 mm` M3 非金属化安装孔**（`(4.50, 4.50)`、`(95.50, 4.50)`、`(4.50, 85.50)`、`(95.50, 85.50)` mm），四周均敷设 `R = 3.55 mm` 八边形 `Keep-Out` 隔离环（铜皮退让 `≥ 3.605 mm > 3.50 mm`）。
- **实板测量精准校准**：
  - **`STM32F401CCU6` 核心板（`U1_L` / `U1_R`）**：实测为每边 **`19` 针**（`HDR-1x19_2.54mm_THT` × 2，排针跨度 `45.72 mm`），两排中心距 **`17.78 mm`**（`7 × 2.54 mm` = 700 mil），外框 `59.3 × 24.3 mm`，芯片朝上、**Micro-USB 朝顶边 `+Y`**；尾部 4 针水平弯针 SWD 朝下，下方预留 **`≥ 12.0 mm` 净空区**（`[67.60, 91.98] × [17.90, 29.90]`）供 ST-Link 杜邦线直插。逻辑域（`+5V / +3V3`）由核心板 Micro-USB 供电（`U1_R-1 V5 → +5V → J4 BLE`、`U1_L-1 V3 → +3V3 → U4 INA219 / R5 / R6`）。
  - **`XL4015` 5A 降压模块（`U2`）**：实测四角大焊盘孔距 **`49.5 × 20.4 mm`**（外框 `53.0 × 23.1 mm` → 丝印框 `54.0 × 24.0 mm`），焊盘 `3.2 mm` / 孔径 `1.6 mm`，左进右出、上正下负。
  - **`12V` 输入口（`J1`）**：采用 **`TERM_1x2_5.08mm_THT`**（`5.08 mm` 间距、`3.4 mm` 焊盘、`1.6 mm` 大孔），可直接穿焊现有 `18AWG` 12V 导线或焊 `KF301-2P` 绿端子。
  - **`INA219`（`U4`）与 `DX-BT24` BLE（`J4`）**：与实板 100% 兼容（`U4` `6P 2.54 mm`、`25.5 × 22.5 mm`；`J4` Pin 6 标注为 `3V3_NC` 悬空）。
  - **移除 14 个冗余器件**：`SW1`、`U3 (Mini360)`、`C7`、`R3`、`LED2`、`J5 (OLED)`、`C10`、`SW2`、`SW3`、`R7`、`R8`、`U1_SWD`、`J7`、`C2`；新增 **`C12 / C13`（`22uF/25V 0805` 嘉立创基础库 `C45783`）** 并联于 `6V_SERVO`（与可选直插 `C1 1000uF/16V` 形成双级储能）。
- **双电源域分区隔离**：
  - **高电流动力域 (`PWR`)**：`J1`、`D1`、`R9`、`LED1`、`U2`、`C3`、`C4`、`C1`、`C12`、`C13`、`C5`、`C6`、`J2`、`J3`。
  - **数字逻辑域 (`LOG`)**：`U1_L`、`U1_R`、`C9`、`C11`、`R5`、`R6`、`J4`、`C8`、`R4`、`LED3`、`J6`。
  - **受控跨域桥接器件 (`BRG`)**：`U4`（INA219）、`R1` / `R2`（`100 Ω` PWM 源端阻尼）。高电流动力器件与纯逻辑器件（含完整 `59.3 × 24.3 mm` STM32 实体框）最小隔离间距 **`5.470 mm ≥ 5.00 mm`**。

### 1.2 AD26 设计规则参数与 JLCPCB 标准 2 层板工艺对照表

| 规则类别 / AD26 规则名 | AD26 `TRuleKind` 枚举 | 作用域 (`Scope1` / `Scope2`) | 本工程设定值 | JLCPCB 标准 2 层板工艺上限 | 工程裕量与说明 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **板框尺寸** | `BoardOutline` | 整板 | **`100.00 × 90.00 mm`** | 特惠 `≤ 100 × 100 mm` | 符合免费打样窗口 |
| **高电流动力线宽** (`Width_Power_HighCurrent`) | `eRule_MaxMinWidth` | `InNet('12V_RAW') Or InNet('12V_IN') Or InNet('6V_RAW') Or InNet('6V_SERVO')` | **`Min = 0.60 mm`** / **`Fav = 2.50 mm`** / **`Max = 4.00 mm`** | 最小线宽 `0.127 mm` | 主干强制 **`2.50 mm`**；`0.80 mm` 仅用于 `0805` 旁路/指示短分支 |
| **高电流地回流线宽** (`Width_Power_GND`) | `eRule_MaxMinWidth` | `InNet('GND')` | **`Min = 0.25 mm`** / **`Fav = 2.50 mm`** / **`Max = 4.00 mm`** | 最小线宽 `0.127 mm` | 显式 `2.50 mm` 动力回流干线 + 双面实心覆铜双保 |
| **逻辑电源线宽** (`Width_Power_Logic`) | `eRule_MaxMinWidth` | `InNet('+5V') Or InNet('+3V3')` | **`Min = 0.50 mm`** / **`Fav = 0.80 mm`** / **`Max = 1.50 mm`** | 最小线宽 `0.127 mm` | `0.80 mm` 满足 `≤ 0.8 A` 温升 `< 2°C` |
| **默认信号线宽** (`Width`) | `eRule_MaxMinWidth` | `All` | **`Min = 0.25 mm`** / **`Fav = 0.30 mm`** / **`Max = 4.00 mm`** | 最小线宽 `0.127 mm` | `0.30 mm`（`~11.8 mil`）为工艺下限 `2.36×` |
| **高电流域安全间距** (`Clearance_HighCurrent_Domain`) | `eRule_Clearance` | `InNet('12V_RAW') Or ... Or InNet('6V_SERVO')` vs `All` | **`0.40 mm`** (`15.75 mil`) | 最小线距 `0.127 mm` | `3.15×` 工艺下限 |
| **全局电气间距** (`Clearance`) | `eRule_Clearance` | `All` vs `All` | **`0.25 mm`** (`9.84 mil`) | 最小线距 `0.127 mm` | I2C/UART/PWM 按 `≥ 3W` (`0.90 mm` 中心距) 布线 |
| **标准过孔规格** (`RoutingVias`) | `eRule_RoutingViaStyle` | `All` | **孔径 `0.40 mm`**（`0.30..0.60`）；**焊盘 `0.80 mm`**（`0.60..1.20`） | 最小钻孔 `0.30 mm` / 焊盘 `0.60 mm` | 单孔焊环 `0.20 mm ≥ 0.13 mm`；高电流换层 `≥ 3` 颗并联 |
| **孔径上下限** (`HoleSize`) | `eRule_MaxMinHoleSize` | `All` | **`Min = 0.30 mm` / `Max = 3.50 mm`** | 常规钻孔 `0.30–6.30 mm` | `Max = 3.50 mm` 覆盖四角 `Ø3.20 mm` M3 非金属化孔 |
| **孔到孔间距** (`HoleToHoleClearance`) | `eRule_HoleToHoleClearance` | `All` | **`0.50 mm`** (`19.7 mil`) | 最小钻孔间距 `0.50 mm` | 100% 满足无钻孔破壁 |
| **板边铜箔安全距** (`BoardOutlineClearance_JLCPCB`) | `eRule_BoardOutlineClearance` | `All` | **`0.50 mm`**（`POLY_INSET_MM = 0.50` + Keep-Out 外框） | 铜箔距板边 `≥ 0.30 mm` | 全部走线、过孔与铜皮距板边 `≥ 0.50 mm` |
| **铺铜连接方式** (`PolygonConnect`) | `eRule_PolygonConnectStyle` | `All` | **4 辐条热焊盘（`90°`），辐条宽 `0.60 mm`，空气间隙 `0.30 mm`** | 最小线宽/间隙 `0.127 mm` | 单焊盘满连接总铜宽 `2.40 mm` |
| **阻焊桥最小宽** (`MinimumSolderMaskSliver`) | `eRule_MinimumSolderMaskSliver` | `All` | **`0.10 mm`** (`3.94 mil`) | 绿油桥最小 `0.10 mm` | 器件间最小间隙 `≥ 0.85 mm` |
| **丝印间距** (`SilkToSilkClearance`) | `eRule_SilkToSilkClearance` | `All` | **`0.15 mm`** (`5.9 mil`) | 最小丝印线宽 `0.15 mm` | 全部 28 个位号文字均显式避让，**0 违例** |
| **丝印到阻焊开窗** (`SilkToSolderMaskClearance`) | `eRule_SilkToSolderMaskClearance` | `All` | **`Enabled := False`** | JLCPCB CAM 自动裁切 | 避免封装库固有近距丝印误报 |
| **器件间距** (`ComponentClearance`) | `eRule_ComponentClearance` | `All` | **`0.25 mm`**（实际最小实体框间距 **`0.850 mm`**） | 组装干涉约束 | 零碰撞与充裕手焊空间 |

---

## 2. 定量 SI/PI 解析推导与工程计算

### 2.1 高电流动力域（`12V_RAW`, `12V_IN`, `6V_RAW`, `6V_SERVO`, 高电流 `GND` 回流）

工作条件：双 20kg 金属齿舵机峰值堵转电流 $I_{\text{peak}} = 5.0\text{ A}$，标称巡航电流 $I_{\text{nom}} = 3.0\text{ A}$；$12\text{ V}$ 侧输入峰值电流按 90% 效率折算 $I_{12\text{V,peak}} \approx 2.78\text{ A}$（按 $3.0\text{ A}$ 校核）。

- **IPC-2221 外层载流温升**（$W = 2.50\text{ mm} = 98.43\text{ mil}$，$1\text{ oz}$ 铜厚 $t = 1.378\text{ mil}$，$A = 135.63\text{ mil}^2$）：
  $$\Delta T(3.0\text{ A}) = \mathbf{3.70^\circ\text{C}}, \qquad \Delta T(5.0\text{ A}) = \mathbf{11.81^\circ\text{C}} < 12^\circ\text{C}, \qquad I(\Delta T = 10^\circ\text{C}) = \mathbf{4.65\text{ A}}$$
  叠加双面 `GND` 实体覆铜散热（IPC-2152 修正），`5.0 A` 峰值实际稳态温升约 `7–8 °C`。
- **55 °C 直流压降汇总**（$\rho_{55^\circ\text{C}} = 1.9228 \times 10^{-8}\ \Omega\cdot\text{m}$，$W \cdot t = 8.75 \times 10^{-8}\ \text{m}^2$）：
  - `12V_RAW` (`J1-1 -> D1-A`, `L = 5.5 mm`, `3.0 A`): $R_{55^\circ\text{C}} = 1.21\text{ m}\Omega$，$\Delta V = \mathbf{3.63\text{ mV}}$
  - `12V_IN` (`D1-K -> U2-1`, `L = 17.3 mm`, `3.0 A`): $R_{55^\circ\text{C}} = 3.80\text{ m}\Omega$，$\Delta V = \mathbf{11.40\text{ mV}}$
  - `6V_RAW` (`U2-3 -> U4-6`, `L = 40.0 mm`, `5.0 A`): $R_{55^\circ\text{C}} = 8.79\text{ m}\Omega$，$\Delta V = \mathbf{43.95\text{ mV}}$
  - `6V_SERVO` (`U4-5 -> C1-1 -> J2-2/J3-2`, `L = 78.0 mm`, `5.0 A`): $R_{55^\circ\text{C}} = 17.14\text{ m}\Omega$，$\Delta V = \mathbf{85.70\text{ mV}}$（6V 满载压降仅占 `6.0 V` 的 `2.16%`）
  - **高电流 `GND` 显式回流干线** (`J1-2 <-> U2-2 <-> U2-4 <-> C1-2 <-> J2-3 <-> J3-3`, `2.50 mm` + 双面覆铜并联): 实际回流压降 `< 25 mV`。
- **过孔载流阵列**：单颗 `0.40/0.80 mm` 过孔（$25\ \mu\text{m}$ 孔壁铜厚）载流 $I_{\text{via}}(\Delta T = 10^\circ\text{C}) = \mathbf{2.31\text{ A}}$；`6V_SERVO` 换层点采用 **`3` 颗并联过孔 + `C1-1` 通孔焊盘**（总载流 $> 6.93\text{ A} > 5.0\text{ A}$）。

### 2.2 逻辑电源与数字信号完整性（`+5V`, `+3V3`, `PWM`, `UART`, `I2C`）

- **逻辑轨（`+5V`, `+3V3`, $W = 0.80\text{ mm}$）**：由 STM32 核心板 Micro-USB 供电，实际负载电流仅 `~70 mA`（按 `0.80 A` 裕量校核温升仅 **`1.20 °C`**，压降 `< 44 mV`）。
- **2 层板微带线特征阻抗与 PWM 源端匹配**：$w = 0.30\text{ mm}, h = 1.53\text{ mm}, \varepsilon_r = 4.5 \implies Z_0 = \mathbf{125.42\ \Omega}$，$t_{pd} = 5.59\text{ ps/mm}$，$L_{\text{crit}} = 44.4\text{ mm}$。`R1 = R2 = 100 Ω` 紧靠 `U1_R-14/13`（`~7–12 mm`），总源阻 $R_S \approx 25 + 100 = \mathbf{125\ \Omega} \approx Z_0$，实现最佳阻尼匹配，且 v2.3 将 `PA0/PA1` 放在板右侧直通右下角 `J2/J3`，`PWM` 走线长度由 v2.2 的 `~105 mm` 缩短至 **`~35–48 mm`**（降幅超 50%！）。
- **I2C 快速模式（400 kHz）上升时间**：`R5 = R6 = 4.7 kΩ`（与 `INA219` 板载 `10 kΩ` 并联等效 `R_p ≈ 3.2 kΩ`），$C_{\text{bus}} \approx 35\text{ pF} \implies t_r = 0.8473 \times 3200 \times 35\text{ pF} = \mathbf{94.9\text{ ns}} < 300\text{ ns}$。

### 2.3 去耦电容布局距离与谐振频率校核

全部 `0805` 高频退耦电容 `C3–C6, C8, C9, C11`（`100 nF`, $f_{\text{SRF}} \approx 6.2–7.1\text{ MHz}$）均满足 **`≤ 5.0 mm`** 紧贴目标电源引脚，并在 `6V_SERVO` 上额外并联 `C12, C13`（`2 × 22 µF/25V 0805` 嘉立创基础库 `C45783`）与预留直插 `C1`（`1000 µF/16V`）：

| 位号 | 容值 / 封装 | LCSC 基础库 | 所属网络 | 保护目标引脚 | 实测中心距 (`mm`) |
| :-: | :--- | :-: | :--- | :--- | :---: |
| `C1` | `1000uF/16V` (`CAP_ELEC_D10_P5_THT`) | *(手焊可选)* | `6V_SERVO` | `J2-2` / `J3-2` / `U4-5` | 储能主电容 |
| `C12`, `C13` | `22uF/25V` (`0805`) | `C45783` | `6V_SERVO` | `J2-2` / `J3-2` | 板载贴片储能保底 |
| `C3` | `100nF/50V` (`0805`) | `C49678` | `12V_IN` | `U2-1` `(12.60, 23.70)` | **`3.94`** ✅ |
| `C4` | `100nF/50V` (`0805`) | `C49678` | `6V_RAW` | `U2-3` `(62.10, 23.70)` | **`4.22`** ✅ |
| `C5` | `100nF/50V` (`0805`) | `C49678` | `6V_SERVO` | `J2-2` `(88.00, 8.54)` | **`4.92`** ✅ |
| `C6` | `100nF/50V` (`0805`) | `C49678` | `6V_SERVO` | `J3-2` `(95.50, 14.04)` | **`3.73`** ✅ |
| `C8` | `100nF/50V` (`0805`) | `C49678` | `+5V` | `J4-5` `(55.00, 71.84)` | **`4.58`** ✅ |
| `C9` | `100nF/50V` (`0805`) | `C49678` | `+3V3` | `U1_L-1` `(70.90, 83.20)` | **`4.61`** ✅ |
| `C11` | `100nF/50V` (`0805`) | `C49678` | `+3V3` | `U4-1` `(59.20, 48.00)` | **`4.42`** ✅ |

---

## 3. 无碰撞 28 器件精确布局与 20 网络拓扑规划表

### 3.1 全部 28 个器件精确放置表 `(X, Y, Rotation)`（局部板坐标 `mm`，脚本自动加原点偏移 `(25.4, 25.4) mm`）

| 位号 | 封装 (`AURORA.PcbLib`) | `X` (`mm`) | `Y` (`mm`) | `Rot` (`°`) | 贴片属性 | 电源域 / 功能 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `J1` | `TERM_1x2_5.08mm_THT` | `5.50` | `19.00` | `270.0` | THT 手焊 | `PWR` / 12V 输入（5.08mm 大焊盘/绿端子） |
| `D1` | `DO-214AC(SMA)` | `5.50` | `26.50` | `90.0` | SMT `C22452` | `PWR` / `SS54` 防反接二极管 |
| `C3` | `0805` | `12.00` | `27.30` | `0.0` | SMT `C49678` | `PWR` / `U2-1` `12V_IN` 100nF 退耦 |
| `R9` | `0805` | `18.00` | `27.30` | `0.0` | SMT `C17414` | `PWR` / 12V 指示灯 `10k` 限流电阻 |
| `LED1` | `0805_LED` | `24.50` | `27.30` | `0.0` | SMT `C2297` | `PWR` / 12V 绿色指示灯 |
| `U2` | `MOD_XL4015_4P_THT` | `12.60` | `23.70` | `0.0` | THT 手焊 | `PWR` / `XL4015` 6V 降压 (`49.5 × 20.4 mm`) |
| `C4` | `0805` | `66.15` | `21.50` | `270.0` | SMT `C49678` | `PWR` / `U2-3` `6V_RAW` 100nF 退耦 |
| `U4` | `MOD_INA219_6P_TERM_THT` | `59.20` | `48.00` | `180.0` | THT 手焊 | `BRG` / `INA219` 电流功率采样桥 |
| `C1` | `CAP_ELEC_D10_P5_THT` | `72.50` | `10.00` | `0.0` | THT 可选 | `PWR` / `1000uF/16V` 舵机主储能电容 |
| `C12` | `0805` | `80.50` | `13.00` | `90.0` | SMT `C45783` | `PWR` / `22uF/25V` `6V_SERVO` 贴片储能 |
| `C13` | `0805` | `83.50` | `6.00` | `270.0` | SMT `C45783` | `PWR` / `22uF/25V` `6V_SERVO` 贴片储能 |
| `J2` | `HDR-1x3_2.54mm_THT` | `88.00` | `6.00` | `90.0` | THT 手焊 | `PWR` / Yaw 舵机排针（方孔信号朝下） |
| `C5` | `0805` | `84.50` | `13.00` | `90.0` | SMT `C49678` | `PWR` / `J2` `6V_SERVO` 100nF 退耦 |
| `J3` | `HDR-1x3_2.54mm_THT` | `95.50` | `11.50` | `90.0` | THT 手焊 | `PWR` / Pitch 舵机排针（方孔信号朝下） |
| `C6` | `0805` | `91.80` | `13.50` | `270.0` | SMT `C49678` | `PWR` / `J3` `6V_SERVO` 100nF 退耦 |
| `C11` | `0805` | `59.20` | `52.30` | `0.0` | SMT `C49678` | `LOG` / `U4-1` `+3V3` 100nF 退耦 |
| `R5` | `0805` | `53.50` | `52.30` | `0.0` | SMT `C17673` | `LOG` / `I2C1_SCL` `4.7k` 上拉 |
| `R6` | `0805` | `48.00` | `52.30` | `0.0` | SMT `C17673` | `LOG` / `I2C1_SDA` `4.7k` 上拉 |
| `U1_L` | `HDR-1x19_2.54mm_THT` | `70.90` | `83.20` | `270.0` | THT 手焊 | `LOG` / STM32 左 19P 排母（Micro-USB `+Y`） |
| `U1_R` | `HDR-1x19_2.54mm_THT` | `88.68` | `83.20` | `270.0` | THT 手焊 | `LOG` / STM32 右 19P 排母（间距 **`17.78 mm`**） |
| `C9` | `0805` | `66.40` | `83.20` | `270.0` | SMT `C49678` | `LOG` / `U1_L-1` `+3V3` 100nF 退耦 |
| `J4` | `HDR-1x6_2.54mm_THT` | `55.00` | `82.00` | `270.0` | THT 手焊 | `LOG` / `DX-BT24` BLE 直立 6P 排母 |
| `C8` | `0805` | `50.50` | `72.00` | `90.0` | SMT `C49678` | `LOG` / `J4-5` `+5V` 100nF 退耦 |
| `R4` | `0805` | `48.00` | `62.00` | `180.0` | SMT `C17513` | `LOG` / `PB12` 故障灯 `1k` 限流 |
| `LED3` | `0805_LED` | `41.00` | `62.00` | `180.0` | SMT `C84256` | `LOG` / `PB12` 过流红色指示灯 |
| `J6` | `HDR-1x3_2.54mm_THT` | `95.50` | `62.00` | `270.0` | THT 手焊 | `LOG` / USB-TTL 3P 排针（无 VCC） |
| `R1` | `0805` | `95.50` | `49.50` | `270.0` | SMT `C17408` | `BRG` / Yaw PWM `100Ω` 源端阻尼 |
| `R2` | `0805` | `95.50` | `44.50` | `270.0` | SMT `C17408` | `BRG` / Pitch PWM `100Ω` 源端阻尼 |

### 3.2 全部 20 个网络 2 层布线拓扑摘要

| # | 网络名 | 规则网络类 | 主干线宽 (`mm`) | 层与关键拓扑路径 |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `12V_RAW` | `Power_HighCurrent` | **`2.50`** | `TopLayer`: `J1-1 (5.50,19.00) -> D1-A (5.50,24.50)` |
| 2 | `12V_IN` | `Power_HighCurrent` | **`2.50`** *(tap `0.80`)* | `TopLayer`: `D1-K -> U2-1` (`2.50 mm`); `0.80 mm` taps to `C3-1`, `R9-1` |
| 3 | `6V_RAW` | `Power_HighCurrent` | **`2.50`** *(stub `1.70`)* | `BottomLayer`: `U2-3 -> U4-6` (`1.70 mm` centered entry stub); `TopLayer` `0.80 mm` tap `C4-1` |
| 4 | `6V_SERVO` | `Power_HighCurrent` | **`2.50`** *(stub `1.70`)* | `TopLayer`: `U4-5 -> C1-1` + 3 颗并联 `0.40/0.80` 过孔 -> `BottomLayer` `2.50 mm` -> `J2-2` & `J3-2`; `0.80 mm` taps `C12/C13/C5/C6` |
| 5 | `+5V` | `Power_Logic` | **`0.80`** | `TopLayer`: `U1_R-1 (88.68,83.20)` 经顶走廊 `Y=87.60` -> `C8-1` & `J4-5` |
| 6 | `+3V3` | `Power_Logic` | **`0.80`** *(tap `0.60`)* | `TopLayer` `U1_L-1 -> C9-1`; `BottomLayer` `U1_L-1 -> U4-1` + 过孔上翻 `TopLayer` 接 `C11-1`, `R5-1`, `R6-1` |
| 7 | `GND` | `Width_Power_GND` | **`2.50`** + 双面铺铜 | `TopLayer` 显式 `2.50 mm` 动力回流干线 (`J1-2 <-> U2-2 <-> U2-4 <-> C1-2 <-> J2-3 <-> J3-3`) + 23 颗缝合过孔 + `GND_Top`/`GND_Bottom` 覆铜 |
| 8–11 | `PWM_YAW_MCU/PWM_YAW`, `PWM_PITCH_MCU/PWM_PITCH` | `Signal_Logic` | `0.30` | `U1_R-14/13 -> R1/R2 -> J2-1/J3-1`（右侧直通，3W 间距） |
| 12–13 | `VIS_UART1_TX/RX` | `Signal_Logic` | `0.30` | `TopLayer`: `U1_L-16/17 -> J4-2/3`（左侧直通，`1.10 mm ≥ 3W` 间距） |
| 14–15 | `TEL_UART2_RX/TX` | `Signal_Logic` | `0.30` | `TopLayer`: `U1_R-11/12 -> J6-2/3`（`2.54 mm` 平行短线） |
| 16–17 | `I2C1_SCL/SDA` | `Signal_I2C` | `0.30` | `BottomLayer` `U1_L-18/19 -> U4-3/4`（`2.54 mm` 平行），`TopLayer` `U4-3/4 -> R5-2/R6-2` |
| 18–20 | `LED_FAULT`, `NetLED1_A`, `NetLED3_A` | `Signal_Logic` | `0.30` | `U1_L-3 -> R4-1 -> LED3-A`；`R9-2 -> LED1-A` |

---

## 4. AD26 执行与嘉立创一条龙下单操作手册

详见 [`../JLCPCB_SMT/README_JLCPCB_SMT.md`](../JLCPCB_SMT/README_JLCPCB_SMT.md)：
1. 删除旧 `MOD_XL4015_4P_THT` → 运行 `Create_AURORA_Footprints.pas` 重建 `AURORA.PcbLib`（18 个封装）；
2. 从 `Principle_Graph.SchDoc` 执行 ECO 更新 `AURORA_Carrier.PcbDoc` + `Tools -> Update From PCB Libraries`；
3. 运行 `AutoLayoutRoute_AURORA.pas` → `T -> G -> A`（重铺双面 GND）→ `T -> D`（确认全项 `0` 违例，含丝印）；
4. 导出 Gerber（含 `GTP` 顶层钢网层）+ NC Drill 打包上传嘉立创，再上传 `JLCPCB_SMT/BOM.csv` 与 `JLCPCB_SMT/CPL.csv` 勾选经济型单面 SMT 下单。
