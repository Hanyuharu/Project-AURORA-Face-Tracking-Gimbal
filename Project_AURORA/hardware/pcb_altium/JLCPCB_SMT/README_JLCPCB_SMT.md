# Project AURORA v3.0 — 独立 5V 电源 + ST-Link 朝外载板 | 工程参考与仿真归档

> [!NOTE]
> **归档状态与打板非必要性说明**：
> - 本 v3.0 PCB 工程已通过 **Altium Designer 26 原生 DRC（0 电气/布线/间距违例）** 及 **嘉立创自动工艺审核**；
> - 鉴于实体云台、STM32F401 `100 Hz` FreeRTOS 控制固件与手机 v2.6 离线 PWA 已在现有面包板/台架上完整跑通闭环，单次小批量打板与购料性价比偏低，**本项目决定不进行 PCB 实物打样**；
> - 本目录中的 Gerber、2D/3D 预览（`.kicad_pcb` / `.glb`）、BOM/CPL 及下方流程仅作为**设计参考、后续修正基线及仿真归档**保留。

> **版本**：Project AURORA v3.0（`100.0 × 90.0 mm` 2 层 FR-4、`1.6 mm`、`1 oz`，`45` 个电气器件 + `4` 颗四角 M3 非金属化安装孔，`26` 条网络）。
> **v3.0 核心升级**：
> 1. **板载 12V → 5.0V 同步降压 + 防倒灌保护**：采用 TI `TPS563201DDCR`（`C116592`）+ 顺络 `10µH/3.2A` 屏蔽电感（`C408412`）+ `D2 (SS54)` 肖特基防倒灌，单靠 12V 适配器全板供电，**彻底摆脱 USB 线**，且插 USB/ST-Link 调试绝不倒灌烧电脑；
> 2. **STM32 旋转 180°，ST-Link (SWD) 朝板顶边外伸**：尾部 4 针水平 SWD 弯针紧贴顶边向外伸出，烧录调试随插随拔，Micro-USB 朝板内侧并预留净空；
> 3. **双 12V 输入接口**：左侧板边新增标准 **`DC-005`（5.5×2.1 mm，`C431533`）** 圆口直插电源适配器，并与 `J1`（`KF301-2P`，`C474881`）并联备用；
> 4. **全 3D 实体库 & 干净 GKO 外框**：`Create_AURORA_Footprints.pas` 为全部 14 个封装生成 Altium 3D 实体（AD26 按 `3` 直接看整板装配并可导出 `.STEP`）；M3 孔改用原生间距规则避让铜皮，**彻底杜绝 `GKO` 八边形误识别风险**。

---

## 一、Altium Designer 26（`26.12.2`）一键生成与导出步骤

### 1. 重建含 3D 实体的封装库
1. 在 AD26 中打开 `PCB_Project/PCB_Project.PrjPcb` → 双击打开 `AURORA.PcbLib`。
2. **重要**：为导入 v3.0 新增封装（`SOT-23-6`、`IND_SMD_5x5`）及所有封装的 **3D 实体模型**，请先在 `PCB Library` 面板中清空旧封装（全选右键 Delete），保持 `AURORA.PcbLib` 为当前窗口。
3. 执行 **`File -> Run Script...`** → 选择 `Create_AURORA_Footprints.PrjScr` → **`CreateAURORAFootprints`**，按 `Ctrl+S` 保存。

### 2. 原理图 ECO 同步到 PCB
1. 打开 `Principle_Graph.SchDoc`（v3.0 共 45 个器件、26 条网络）。
2. 执行 **`Design -> Update PCB Document AURORA_Carrier.PcbDoc`** → `Validate Changes`（确认全部绿勾）→ `Execute Changes`。
3. 切到 `AURORA_Carrier.PcbDoc`，执行 **`Tools -> Update From PCB Libraries...`** 刷新全部 3D 实体封装。

### 3. 一键自动布局、布线、铺铜与 3D / DRC 验收
1. 保持 `AURORA_Carrier.PcbDoc` 为活动窗口，执行 **`File -> Run Script...`** → `AutoLayoutRoute_AURORA.PrjScr` → **`RunAURORAAutoLayoutAndRoute`**。
2. 依次按下：
   - **`T -> G -> A`**（重铺双面 GND 铜皮，确认四角 M3 孔四周自动留出 `1.5 mm` 无铜隔离区）
   - **`3`**（切换到 3D 视图，检查完整带器件 3D 装配；如需发给机械结构，可执行 **`File -> Export -> STEP 3D`** 导出整板 `.STEP`）
   - **`T -> D`**（运行原生 DRC，确认**全项 0 违例**）
   - **`Ctrl+S`** 保存工程。

### 4. 导出 Gerber + NC Drill（打包为 `AURORA_v3.0_Gerber.zip`）
1. **`File -> Fabrication Outputs -> Gerber Files`**：单位 **`Millimeters`**、格式 **`4:4`**（或 `2:5`），勾选 **`GTL / GBL / GTS / GBS / GTO / GBO / GTP / GKO`**（v3.0 的 `GKO` 仅含 4 条外框线，100% 干净）。
2. **`File -> Fabrication Outputs -> NC Drill Files`**：单位 **`Millimeters`**、格式与 Gerber 一致，生成 `-Plated.TXT` 与 `-NonPlated.TXT`。
3. 将以上文件打包成 **`AURORA_v3.0_Gerber.zip`**。

---

## 二、嘉立创下单「免费打板 + 经济型顶层 SMT」核对步骤

1. **领免费打样券并上传 `AURORA_v3.0_Gerber.zip`**：确认尺寸 **`100 × 90 mm`**、2 层板、1.6 mm、1 oz、外框只有最外一圈矩形 + 四角 `Ø3.2 mm` 圆孔。
2. **勾选「PCB 贴片（SMT）」→ 经济型 / 仅顶层 / 数量 2 片**，依次上传本目录下的 **`BOM.csv`** 和 **`CPL.csv`**：
   - 共 **34 颗顶层贴片件 / 13 种料**：
     - **11 种基础库（0 换料费）**：`D1/D2` (`C22452`)、`R1/R2` (`C17408`)、`R3/R4` (`C17513`)、`R5/R6` (`C17673`)、`R9/R11` (`C17414`)、`R10` (`C17756`)、`R12` (`C17407`)、`C3..C15` (`C49678`)、`C12..C21` (`C15850`)、`LED1/LED2` (`C2297`)、`LED3` (`C84256`)；
     - **仅 2 种扩展库**：`U3` TI `TPS563201DDCR` (**`C116592`**)、`L1` 顺络 `10µH/3.2A` 功率电感 (**`C408412`**)。
3. **下单前必做 30 秒 3D 贴片预览极性核对**（有偏差直接点网页旋转按钮调正）：
   - **`U3` (`TPS563201`, SOT-23-6)**：1 脚圆点朝 **左上（`-X, +Y`）**；
   - **`D1`、`D2` (`SS54`, SMA)**：负极白杠（`K`）均朝 **右（`+X`）**；
   - **`LED1`、`LED2` (绿灯)、`LED3` (红灯)**：负极标识（`K`）均朝 **右（`+X`）**。
4. **直插件随单在立创商城配齐**（清单见本目录 **`BOM_THT_LCSC.csv`**）：
   - **已按要求取消全部塑料排母与 `J1` 绿端子**：`STM32 (U1_L/U1_R)`、`INA219 (U4)`、`DX-BT24 (J4)`、`12V 备用线 (J1)` 均只留裸焊盘和金属化穿孔（`Ø1.05 mm` / `Ø1.60 mm`），直接将你现有模块的排针/导线插进穿孔从背面焊死即可；
   - 如手头缺辅件，只需顺手买：`DC-005` (`C431533`)、`1000µF/16V 10×16` (`16ZLJ1000M10X16`)、`2.54mm` 单排排针 (`C2337`，给舵机 `J2/J3` 与 `J6` 用)。

---

## 三、收到板子后装机验电顺序（切勿跳过）

1. 先只焊 `DC-005`、`C1 (1000µF)` 和舵机排针 `J2/J3`（**先别急着把 STM32/INA219/BLE 焊死！**）；
2. 插上 12V 适配器，确认 **`LED1`（12V 绿灯）与 `LED2`（5V 绿灯）同时亮起**；
3. 用万用表实测：
   - `U1_R` 第 1 脚（最下方方孔）对地电压应为 **`4.80 ~ 5.00 V`**（确认板载 5V Buck 正常）；
   - `U2 (XL4015)` 输出端空载调准至 **`6.00 V`**；
4. **断电后**再将现有 `STM32`（**SWD 弯针朝顶边外伸，Micro-USB 朝下**，自带黑色/黄色排针直接插穿 `Ø1.05 mm` 孔背面焊死）、`INA219`（6 针朝上，最右方孔 `VCC`，背面加一小块电工胶带防绿端子脚刮擦阻焊）、`DX-BT24`（右板边直焊，天线悬空朝外）及 `XL4015` 4 根粗线焊牢，插上双舵机即可完全无线运行！
