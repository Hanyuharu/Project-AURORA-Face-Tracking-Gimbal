# Project AURORA v2.3 — Altium Designer 26 生成与嘉立创（JLCPCB）经济型 SMT 一条龙下单指南

> **适用版本**：Project AURORA v2.3（`100.0 × 90.0 mm` 2 层 FR-4、`1.6 mm`、`1 oz`，`28` 个电气器件 + `4` 颗四角 M3 非金属化安装孔）。  
> **省钱策略**：全部 **`18` 颗顶层贴片件（SMD）** 均精选自 **嘉立创基础库（Basic Parts，0 换料费）**，由嘉立创单面经济型 SMT 一次贴好；**`10` 个直插排母/排针/大焊盘（THT）** 不勾嘉立创插件，收到板子后自己手焊 10 分钟即可装机。

---

## 一、Altium Designer 26（`26.12.2`）一键更新与验收步骤

### 1. 重建封装库（更新 `XL4015` 实测孔距并新增 `19P` / `5.08mm` 封装）
1. 在 AD26 中打开 `Project_AURORA/hardware/pcb_altium/PCB_Project/PCB_Project.PrjPcb`。
2. 双击打开 `AURORA.PcbLib`：
   - **重要**：由于 `Create_AURORA_Footprints.pas` 默认跳过已存在的同名封装，请先在 `PCB Library` 面板中右键删除旧的 **`MOD_XL4015_4P_THT`**（或清空重来），再聚焦 `AURORA.PcbLib`。
3. 菜单执行 **`File -> Run Script...`** → 选择 `Create_AURORA_Footprints.PrjScr` → **`CreateAURORAFootprints`**，按 `Ctrl+S` 保存 `AURORA.PcbLib`。

### 2. 原理图 ECO 同步到 PCB
1. 双击打开 `Principle_Graph.SchDoc`（确认为 v2.3，共 28 个器件、20 条网络）。
2. 执行 **`Design -> Update PCB Document AURORA_Carrier.PcbDoc`** → `Validate Changes`（确认全部绿勾）→ `Execute Changes`（自动移除旧版 14 个冗余器件，更新 `U1_L/U1_R` 为 19P、`J1` 为 `5.08mm` 2P、新增 `C12/C13`）。
3. 切换到 `AURORA_Carrier.PcbDoc`，再执行一次 **`Tools -> Update From PCB Libraries...`**（确认 `MOD_XL4015_4P_THT` 更新为 `49.5 × 20.4 mm` 实测孔距）。

### 3. 一键运行全自动布局、布线、M3 孔与双面 GND 铺铜
1. 保持 `AURORA_Carrier.PcbDoc` 为活动窗口。
2. 执行 **`File -> Run Script...`** → 选择 `AutoLayoutRoute_AURORA.PrjScr` → **`RunAURORAAutoLayoutAndRoute`**。
3. 完成后依次按下：
   - **`T -> G -> A`**（`Tools -> Polygon Pours -> Repour All` 重铺双面 GND 铜皮）
   - **`T -> D`**（`Tools -> Design Rule Check...` → `Run Design Rule Check`，确认**全部电气、布线、钻孔与丝印规则均为 `0` 违例**）
   - **`Ctrl+S`** 保存工程。

---

## 二、导出 Gerber + 钻孔压缩包（给嘉立创制板）

1. **Gerber Files**：`File -> Fabrication Outputs -> Gerber Files`
   - `General` 选项卡：单位选 **`Millimeters`**，格式选 **`2:5`**（或 `4:5`）。
   - `Layers` 选项卡：勾选 **`GTL` (Top Layer)、`GBL` (Bottom Layer)、`GTS` (Top Solder)、`GBS` (Bottom Solder)、`GTO` (Top Overlay)、`GBO` (Bottom Overlay)、`GTP` (Top Paste，贴片钢网必需！)、`GKO` (Keep-Out Layer)**。
   - 点击 `OK` 生成。
2. **NC Drill Files**：`File -> Fabrication Outputs -> NC Drill Files`
   - 单位选 **`Millimeters`**，格式 **`2:5`**，点击 `OK` 生成 `.TXT` 钻孔文件。
3. 将 `Project Outputs for PCB_Project/` 中新生成的上述 Gerber 文件与 `.TXT` 钻孔文件打包成一个 **`AURORA_v2.3_Gerber.zip`**。

---

## 三、嘉立创下单「打板 + 经济型单面 SMT」核对步骤

1. 打开嘉立创下单页，上传 **`AURORA_v2.3_Gerber.zip`**：
   - 板层：**2 层**，尺寸自动识别为 **`100 × 90 mm`**，板厚 **`1.6 mm`**，铜厚 **`1 oz`**（符合免费打样券尺寸）。
2. 勾选 **「PCB 贴片（SMT）」**：
   - 贴片类型选 **「经济型（单面：仅顶层 Top）」**，贴片数量按需选 **2 片**（最省成本）。
3. 依次上传本目录下的 **`BOM.csv`** 和 **`CPL.csv`**：
   - **全部 9 种 / 18 颗贴片料均为基础库（`0` 换料费）**：
     - `D1`: `C22452` (`SS54`, SMA)
     - `R1, R2`: `C17408` (`100Ω`, 0805)
     - `R4`: `C17513` (`1kΩ`, 0805)
     - `R5, R6`: `C17673` (`4.7kΩ`, 0805)
     - `R9`: `C17414` (`10kΩ`, 0805)
     - `C3, C4, C5, C6, C8, C9, C11`: `C49678` (`100nF/50V`, 0805)
     - `C12, C13`: `C45783` (`22µF/25V`, 0805)
     - `LED1`: `C2297` (绿灯, 0805)
     - `LED3`: `C84256` (红灯, 0805)
4. **下单前必做 30 秒 3D 极性目检（非常重要！）**：
   - 在嘉立创 **「贴片预览 / 3D 预览」** 界面中放大检查以下 3 颗**有极性贴片件**的丝印白杠（负极 `K`）是否与载板白杠方向重合（若偏差 `180°`，在嘉立创网页中直接点旋转按钮调正即可）：
     - **`D1` (`SS54`)**：负极白杠（`K`）必须朝 **上（`+Y`，`12V_IN` 侧）**；
     - **`LED1` (绿灯)**：负极（`K`）朝 **右（`+X`，`GND` 侧）**；
     - **`LED3` (红灯)**：负极（`K`）朝 **左（`-X`，`GND` 侧）**。

---

## 四、收到板子后自己手焊清单（仅 10 处直插，约 10 分钟）

| 位号 | 手焊件 | 注意事项 |
| :--- | :--- | :--- |
| `U1_L`, `U1_R` | `2 × 1×19P` 排母（间距 `17.78 mm`） | 插 STM32 时 **Micro-USB 朝板顶边**，尾部 4 针水平 SWD 朝下伸入预留净空区 |
| `U2` | `XL4015` 4 根粗线（`49.5 × 20.4 mm`） | 左进右出、上正下负，**先调准空载 `6.0V` 再插舵机** |
| `U4` | `1×6P` 排母（`INA219`） | 6 针朝上、绿端子朝下，最右方孔为 `VCC` |
| `J4` | `1×6P` 直立排母（`DX-BT24` BLE） | 最上方孔 `STATE`，竖直插装天线朝上 |
| `J2`, `J3` | `2 × 1×3P` 排针（Yaw / Pitch 舵机） | **最下方方孔 = 浅色信号线**，红线居中，黑/棕线朝上 |
| `J6` | `1×3P` 排针（USB-TTL） | 上方孔 `GND`，往下 `TXD` / `RXD`（无 VCC 防倒灌） |
| `J1` | 12V 输入 `2P 5.08mm` 大孔 | 直接焊现有 12V 粗线，或焊一颗 2P 绿端子（上方孔标 `+` 接 `12V+`） |
| `C1` | `1000µF/16V` 电解电容（**可选**） | 暂未备货可先不焊（已有 `C12/C13` 贴片 `44µF` 保底）；补焊时左方孔 `+` 接正极 |
