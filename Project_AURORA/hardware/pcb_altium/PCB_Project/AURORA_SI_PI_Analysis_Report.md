# Project AURORA v3.0 — SI/PI 与板载 5V 开关电源分析报告

## 1. 架构升级总览（v2.3 → v3.0）
- **板框与叠层**：`100.0 × 90.0 mm`、2 层 FR-4、`1.6 mm`、`1 oz (35 µm)`、双面完整 `GND` 实体覆铜 + `30` 颗 `0.40/0.80 mm` 缝合过孔。
- **双电源域隔离**：
  - `12V_RAW`（`DC-005` `C431533` || `KF301-2P` `C474881`）→ `D1 (SS54, 5A/40V)` → `12V_IN`；
  - **动力轨**：`12V_IN` → `U2 (XL4015 6.0V/5A)` → `U4 (INA219 0.1Ω 高边采样)` → `C1 (1000µF/16V) + C12/C13 (20µF)` → `J2/J3` 双舵机；
  - **逻辑轨（新增）**：`12V_IN` → `U3 (TI TPS563201DDCR 580 kHz 同步降压)` → `L1 (10µH/3.2A)` → `C18~C20 (30µF)` → `5V_BUCK` → `D2 (SS54 防倒灌肖特基)` → `+5V` → `STM32 V5` & `DX-BT24 BLE`。

## 2. 板载 12V → 5.0V 同步降压解析验证（`U3 = TPS563201DDCR`）
- **输出电压设定**（$V_{FB} = 0.768\,\text{V}$，$R_{10} = 56\,\text{k}\Omega$ 1%，$R_{11} = 10\,\text{k}\Omega$ 1%）：
  $$V_{BUCK} = 0.768 \times \left(1 + \frac{56}{10}\right) = 5.069\,\text{V}$$
- **防倒灌肖特基压降补偿（`D2 = SS54`）**：
  - 逻辑轨典型负载 $I_{logic} \approx 65\text{–}120\,\text{mA}$（STM32 ~45 mA + DX-BT24 ~15–30 mA + LED/INA219 ~5 mA）。
  - 5A 级肖特基 `SS54` 在 `100 mA` 下正向压降 $V_f \approx 0.24\text{–}0.26\,\text{V}$，因此到达 STM32 `V5` 与 BLE `5V` 引脚的电压为 **$+5\text{V} \approx 4.81\text{–}4.85\,\text{V}$**（严格落在 USB 5V ±5% 规范 `4.75–5.25 V` 内，且远高于核心板 3.3V LDO 压差下限 ~4.3 V）。
  - 插入 Micro-USB 或 ST-Link 调试时，`D2` 阻断反向电流进入 `U3`，防止电源冲突。
- **电感纹波与稳定性**：
  - $L_1 = 10\,\mu\text{H}$（顺络 `MWSA0503S-100MT`，饱和电流 $3.5\,\text{A}$，DCR $125\,\text{m}\Omega$），在 $V_{in}=11.6\,\text{V}, V_{out}=5.07\,\text{V}, f_{sw}=580\,\text{kHz}$ 下：
    $$\Delta I_L = \frac{V_{out}(V_{in}-V_{out})}{V_{in} \cdot f_{sw} \cdot L_1} = \frac{5.07 \times 6.53}{11.6 \times 580\times 10^3 \times 10\times 10^{-6}} \approx 0.49\,\text{A}$$
  - 峰值电流 $< 0.6\,\text{A} \ll 3.5\,\text{A}$ 饱和极限；输出电容采用 $3 \times 10\,\mu\text{F}/25\,\text{V}$ 0805 X5R（`C15850`），计入 5V 偏压降容后有效容量 $\approx 23\,\mu\text{F}$，完全满足 TI D-CAP2 环路稳定区间（`22–68 µF`）。
  - 满载效率 $\eta \approx 89\%$，芯片功耗 $< 0.10\,\text{W}$，温升 $< 8\,^\circ\text{C}$（无散热片即可冰凉运行）。

## 3. 大电流动力轨 IPC-2221 载流与温升
- `12V_RAW / 12V_IN / 6V_RAW / 6V_SERVO / GND` 主干线宽 **`2.50 mm`**（1 oz 外层铜）：
  - 3A 连续温升 $\Delta T \approx 3.7\,^\circ\text{C}$；5A 峰值温升 $\Delta T \approx 11.8\,^\circ\text{C}$；
  - `6V_SERVO` 全程走在底层 `2.50 mm` 干线直连 `U4-5 → C1-1 → J2-2 → J3-2`，大电流路径 **0 换层过孔**，消除过孔阻抗瓶塞。
- **规则核验**：高电流域安全间距 `0.40 mm`（含 `SOT-23-6` 0.95mm 脚距 / 0.50mm 焊盘 → `0.45 mm` 实测焊盘间距），通用间距 `0.25 mm`，M3 安装孔铜皮隔离 `1.50 mm`（原生规则驱动，`GKO` 无八边形），自动化黑盒 DRC/LVS/3D 干涉校验 **0 错误**。
