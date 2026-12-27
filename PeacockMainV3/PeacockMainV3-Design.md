# 孔雀主板 V3 · 双层打样版

[KiCad 10 工程](PeacockMainV3.kicad_pro) · [PCB](PeacockMainV3.kicad_pcb) · [八页原理图](PeacockMainV3-Schematic.pdf) · [检查记录](PeacockMainV3-Checks.rpt)

V3 基于[主板 V2.1](../PeacockMainV2_1/PeacockMainV2_1-Design.md)，配套[电池板 A2](../PeacockBattery/A2/PeacockBattery-Design.md)。仍为双层 FR4，板厚 1.60 mm，顶底层标称铜厚各 35 µm。沿用原板框、安装孔、线束接口和固件引脚映射。本次未改动电池板、外壳和固件。

**装配前先核对两项变更**　V3 取消了 J14，主板接入有效电池电压时高侧开关即具备导通条件。请使用 A2 的受控输出。U7 改用 TI INA226AIDGSR，需另行采购和手装。首件电气、温升和整机验证尚未完成。

![顶面布局，CH1 在右下，CH12 在左下](PeacockMainV3-Top.png)

![背面接线标记和弧形接地加固窗](PeacockMainV3-Bottom.png)

图为 KiCad 正背面预览。J16、U10 等器件缺少完整实体模型，线束、加固件及外壳未显示。装配以焊盘、BOM 和实物尺寸为准。

## 改版结果

数据来自 [KiCad PCB 对照检查](PeacockMainV3-Checks.rpt)。线长按网络累加各层走线中心线，含支路及重合段，不计焊盘、过孔孔壁和铺铜。过孔为网络内的过孔数。几何统计不能直接换算为压降、温升或载流额定值。

| 网络或区域 | V2.1 线长 mm | V3 线长 mm | V2.1 过孔 | V3 过孔 |
| --- | ---: | ---: | ---: | ---: |
| 全板 | 6,414.81 | 5,737.85 | 760 | 709 |
| 12 路保险丝至输出正端 | 148.55 | 93.81 | 4 | 0 |
| 12 路输出负端至 MOS 漏极 | 40.42 | 40.12 | 0 | 0 |
| 其中 CH5 正端 | 40.65 | 8.00 | 4 | 0 |
| 12 路 ISENSE | 1,050.28 | 828.06 | 50 | 44 |
| 其中 ISENSE_9 | 267.54 | 72.25 | 6 | 4 |
| 12 路 PWM | 1,250.08 | 1,175.56 | 98 | 85 |
| I2C_SDA 与 I2C_SCL | 585.42 | 517.57 | 68 | 56 |
| 3.3V_SYS | 542.95 | 506.05 | 52 | 43 |
| BUCK_BOOT | 9.70 | 2.00 | 2 | 0 |
| BUCK_FB | 13.47 | 5.55 | 2 | 0 |
| 5V_BUCK | 88.93 | 20.09 | 8 | 2 |

### 输出、采样和供电

- F1–F12 的 2 脚至对应 Jn.1 使用 1.00 mm 顶层走线。Jn.2 至 Qn.3 为 0.75 mm 顶层走线。两段均无过孔。Qn.2 至 Rn.1 保留 0.74 mm 载流支路，采样线从分流器侧引出。每路保留 50 mΩ 分流器、33 Ω 和 100 nF 滤波网络。
- 重排 U1、C5、C6、L1、自举和反馈器件。U1 地脚至 C6 地端的焊盘中心距由 4.32 mm 缩至 1.65 mm。开关节点、自举和反馈均留在顶层。布局依据见 [SCT2331 数据手册第 17 页](https://www.silicontent.com/uploads/20241212/058bf96053e3cb5bc517a2b41b79897a.pdf#page=17)。
- 从 U2 向 U8 增加一条 0.35–0.80 mm 的 3.3 V 供电路径。J17.1 至 D4.2 的充电唤醒主干加宽至 0.35 mm。在电源、USB 和采样回流附近增加接地过孔，保留 ESP32 和麦克风底层地参考区域。
- [自定义规则](PeacockMainV3.kicad_dru)约束输出线宽、换层和 USB 数据线宽。USB 仍有多次换层，0.20 mm 线宽不能证明差分阻抗合格。需结合板厂实际叠构复核阻抗和回流，并实测通信及无线性能。参见[乐鑫布局指南](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html)。

### 电源控制与固件接口

V2.1 配套 A2 时需要短接 J14。V3 将 R51.2 在本地接地，去掉 J14 和 MASTER_SW 长线。握把电源与模式开关仍接 A2 的 J_BTN。A2 关闭电池输出时，主板仍可能经 USB 或 CHG_5V 得电。**操作焊盘前先断开全部供电来源。**

| 接口 | 连接与核对点 |
| --- | --- |
| J1–J12 | 方形 1 脚为保险丝后正端，圆形 2 脚为受控负端。不要将 2 脚直接并到 GND |
| J13 | 来自 A2 的 XT30 电源线。1 脚 VBAT_IN，2 脚 GND，线束需做应力释放 |
| J15 | 可选外接 FLASH 按钮，1 脚 BTN_FLASH，2 脚 GND |
| J16 | 直立 USB-C，调试、下载和逻辑供电。保留 BOOT 和 RST |
| J17 | 对接 A2 J5，按 1 至 4 依次为 CHG_5V、SDA、SCL、GND。按针号逐线核通 |
| J18 / J19 | 分别接 U3 / U4 的 SWD 探针焊盘，1 至 4 为 3.3 V 参考、SWDIO、SWCLK、GND |

U7 由 GXI340U 改为 INA226AIDGSR，A1 接 3.3 V、A0 接地，7 位地址为 0x44。R49 保留 2 mΩ。[电源监测驱动](../firmware/peacock-esp32c3/src/drivers/power_mon.rs)检查寄存器 0xFE 为 0x5449、0xFF 屏蔽低四位后为 0x2260，并写入校准值 2560。器件选择依据见 [TI INA226 数据手册](https://www.ti.com/lit/ds/symlink/ina226.pdf)。

[现有固件配置](../firmware/peacock-esp32c3/src/board.rs)使用 GPIO4/SDA、GPIO5/SCL 和 250 kHz 总线。GPIO1 控制 PWM 使能。CH1–CH12 对应 PCA9685 的 LED11、10、9、8、0、1、2、3、4、5、6、7。U3 负责 CH1–6，地址 0x40。U4 负责 CH7–12，地址 0x41。**仓库尚未提供两颗 PY32 的从机固件**，分路遥测需完成从机开发、烧录和联调。

## 制造与装配

| 文件 | 用途 |
| --- | --- |
| [Gerber 与钻孔 ZIP](PeacockMainV3-Gerber.zip) | 双面铜、双面阻焊、双面丝印、顶面钢网、板框、分开的 PTH 与 NPTH、Gerber Job |
| [IPC-D-356A](PeacockMainV3.d356) | 裸板电测参考网表，单独提供 |
| [全量 BOM](PeacockMainV3-BOM.csv) | 198 个位号，含机械孔、手装项、线尾和探针焊盘 |
| [SMT BOM](PeacockMainV3-SMT-BOM.csv) · [顶面 CPL](PeacockMainV3-CPL.csv) | 顶面贴装 174 处，共 36 个 SMT 料号。库别沿用历史资料，库存和工艺需复核 |

Gerber、Excellon 和 CPL 共用 KiCad 辅助原点 (110.00, 115.00) mm。从元件面看，X 向右、Y 向上。设计规则下限为线宽 0.16 mm、常规铜间距 0.20 mm、铜到板边 0.28 mm、过孔钻径 0.30 mm、过孔环宽 0.10 mm。向板厂确认局部封装间距、阻焊桥、孔槽及铜厚能力。

1. **贴装方向**　CPL 已逐项核对位号、板面和 XY。按原供应商角度惯例，Q1–Q12、Q15、Q16、D6、U1、U2 相对 KiCad 加 180°，U9 减 90°。Q15/Q16 与其余同料 AO3400A 统一，导出为 0°。U1 导出为 270°。这些偏移仍需用工厂预览确认。检查所有一脚标记、极性、J17 插口方向、U8 天线及 U10 声孔。
2. **手装器件**　C1/C2、U7、J16 不在贴装清单内，均无钢网开口。注意电容极性。U7 使用 0.50 mm 间距手焊封装，焊盘行距 4.30 mm，比 TI 示例小 0.10 mm，核对引脚覆盖和桥连。J16 需为 16 个底部触点另行点膏并验证局部回流工艺，检查触点通断及四个外壳固定槽。U10 底部 Ø0.80 mm 声孔保持通畅。
3. **线束与母线**　J1–J12 焊接输出线，J13 接 16 AWG 电源线。按[既有母线加固方案](../PeacockMainV2/PeacockMainV2-Design.md)，沿正面 11 段 VBAT_SW 与背面 GND 的 3.20 mm 开窗贴焊 16 AWG 镀锡铜线或等效截面积至少 1.3 mm² 的铜带。保留加固件、焊锡和绝缘所需净空，复核背面 2.00 mm 限高。
4. **透锡检查**　正面加固窗与 3 个同网孔口相交，背面有 7 个，J13 手焊焊盘另有 6 个。保留这些载流孔，焊后检查对面锡珠、连锡、绝缘和壳体净空。它们与下述表贴焊盘检查分开统计。

## 验证与复现

KiCad 10.0.8 检查了八页原理图、重铺铜后的 PCB 和两者一致性。ERC 零错误、零警告。DRC 零违规、零未连接、零一致性问题。两份 JSON 的忽略检查列表均为空。参见 [ERC 报告](PeacockMainV3-ERC.rpt) · [ERC JSON](PeacockMainV3-ERC.json) · [DRC 报告](PeacockMainV3-DRC.rpt) · [DRC JSON](PeacockMainV3-DRC.json)。

回归检查逐项比对 18 个板框图元、12 段母线开窗、10 个规则区、26 个关键器件及接口的位置和焊盘几何，核对 198 个位号的 593 个焊盘网络。允许的迁移包括移除 J14、R51.2 接地、A2 信号更名和 U7 型号变更。用钻孔实际形状与 546 个表贴开窗焊盘逐对检查，交叠从 25 处减至 0 处。

从仓库根目录执行以下 PowerShell 命令。前两条只读，最后一条在临时目录完成检查后更新本目录的派生文件。需要 KiCad 10 随附的 Python、标准符号与封装库、3D 模型和仓库中的 V2.1 对照文件。

```powershell
$python = 'C:\Program Files\KiCad\10.0\bin\python.exe'
& $python tools/peacock_v3/verify.py
& $python tools/peacock_v3/assembly.py --check
& $python tools/peacock_v3/release.py
```

### 首件验收顺序

- [ ] 断电检查极性、焊点、对地电阻、J17 线序和声孔。试装并核对顶底部净空、线束弯折与 USB 插拔空间。
- [ ] 先用限流电源空载检查 5 V、3.3 V、上电复位及各输出默认状态。分别验证电池、USB、充电唤醒、并存、掉电及反向馈电情况。
- [ ] 测降压启动、纹波、负载阶跃和 ESP32 无线发射时的电源跌落。验证 USB 正反插枚举、烧录、BOOT、RST、麦克风及装壳后的 BLE 通信。
- [ ] 核对 U7 两个 ID、校准寄存器与已知负载读数。烧录 PY32 后验证两个地址、I²C 上升时间和十二路对应关系，分路做零点与增益校准。
- [ ] 从单通道逐步增加到多通道 PWM 负载，记录分流器、PPTC、MOS、母线、换层孔和连接器的压降及稳态温升。依据装壳实测确定连续电流上限，勿将固件保护阈值当成板卡额定值。

项目库中的线尾、保险丝和极性电容符号基于 KiCad 库图形，按 V3 修改了名称、说明和封装匹配。参见 [KiCad 库许可](https://www.kicad.org/libraries/license/)及 [Espressif 模型许可](Espressif-LICENSE.md)。
