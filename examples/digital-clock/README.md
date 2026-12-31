# 51 数字时钟 · 8051 digital clock

这台 24 小时时钟用 AT89C52 驱动 LM016L（1602）液晶屏。第一行显示 `Digital Clock`，第二行显示 `TIME: HH:MM:SS`。可用两个按键分别调整小时和分钟。

![Proteus 9 中运行的完整电路](screenshots/full_minute.png)

## 运行示例

1. [下载仓库 ZIP](https://github.com/scp007007/proteus-cli/archive/refs/heads/main.zip) 并解压，进入 `examples/digital-clock`。
2. 用 Proteus 9 Professional 打开 [clock.pdsprj](clock.pdsprj)。请将 [clock.hex](clock.hex) 保留在工程同一目录。直接运行示例无需 Python 或汇编器。
3. 点击左下角 **Run**。时钟从 `00:00:00` 开始，稍等片刻即可看到秒数递增。
4. 点击 **SW1 / HOUR** 旁的红色交互标记，小时加一。再次点击标记释放按键。**SW2 / MIN** 同样操作，分钟加一。每次按下只加一次。

**Quick start.** Extract the repository, keep `clock.hex` beside `clock.pdsprj`, open the project in Proteus 9 Professional and press **Run**. Toggle the red marker beside SW1 to advance the hour or SW2 to advance the minute. Toggle again to release. The firmware is prebuilt.

## 用 CLI 检查和运行

在仓库根目录打开 PowerShell，按[安装说明](../../README.md)配置 Python 和 Proteus 后运行以下命令。请先关闭 GUI 中已打开的同一工程。

```powershell
$project = "examples\digital-clock\clock.pdsprj"
.\proteus.cmd list $project
.\proteus.cmd pins $project --ref U1
.\proteus.cmd serve --project $project
```

收到 `session` 为 `open` 的响应后，逐行输入以下 JSON。等 LCD 开始走秒后再发送截图命令。截图路径相对于启动 CLI 的工作目录。

```jsonl
{"cmd":"sim-start"}
{"cmd":"sim-status"}
{"cmd":"screenshot","out":"clock-running.png"}
{"cmd":"sim-stop"}
{"cmd":"close"}
```

若屏幕空白，检查 U1 的 **Program File** 是否为 `clock.hex`，然后查看 Simulation Log。部分 Proteus 9 界面会误报运行状态，请以 LCD 读数和仿真时钟为准。

## 实测截图

以下截图来自 Proteus 9 Professional 9.0.40482.2。点击读数可查看包含仿真状态栏的原图。

| 操作 | LCD 读数 |
| --- | --- |
| 启动后 | [00:00:02](screenshots/full_t1.png) |
| 继续运行 | [00:00:04](screenshots/full_t2.png) |
| 按下并释放 SW1 | [01:00:08](screenshots/full_hour.png) |
| 按下并释放 SW2 | [01:01:12](screenshots/full_minute.png) |

![四张 LCD 局部截图，从上到下依次为启动、走秒、调时、调分](screenshots/sequence.png)

跨午夜测试在独立副本中只把启动时的 HOUR、MIN、SEC 初值改为 23、59、55。实测读数依次为 [23:59:58](screenshots/midnight-2.png) → [00:00:00](screenshots/midnight-3.png) → [00:00:01](screenshots/midnight-4.png)。本目录固件从零点启动。

## 接线与固件

| 信号 | 接线 |
| --- | --- |
| LCD D0–D7 | U1 P1.0–P1.7，按位对应 |
| LCD RS、E | P2.0、P2.2 |
| LCD RW、VSS、VEE | GND |
| LCD VDD、U1 EA | VCC |
| SW1、SW2 | P3.2、P3.3，另一端接地，低电平有效 |

U1 的隐藏电源脚使用 Proteus 电源网络。仿真使用 AT89C52，12 MHz、12T，未在 STC89C52 实物上验证。Timer0 每约 50 ms 中断一次，累计 20 次计一秒。软件重装会引入误差，长期精度未校准。

修改 [clock.asm](clock.asm) 后，在本目录运行 `ASEM.EXE clock.asm` 重新生成固件。若汇编器未加入 PATH，请使用其完整路径。示例使用 ASEM-51 V1.3。

工程需要自行安装 Proteus。Proteus 软件、模型及器件库的权利归各自权利人所有。
