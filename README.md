# Proteus CLI

在 Windows 上用命令行创建和修改 Proteus 工程，控制仿真并截图。命令返回 JSON，可由 Python、PowerShell 或 AI 助手调用。

A Windows CLI for offline Proteus project editing and live simulation control. Built and tested with Proteus 9 Professional 9.0.40482.2 (x64, Qt5). This independent project is unaffiliated with Labcenter Electronics.

## 快速开始 · Quick start

需要 Windows、Python 3.10+ 和已安装的 Proteus 9 Professional（含器件库及 Rescap 示例工程）。本仓库包含 Python API 源码，无需 pip 安装。Proteus 软件、许可证和器件库需自行准备。

Install Python 3.10+ and Proteus 9 Professional with libraries and samples. No third-party Python packages required. Run in PowerShell from a writable location. Set PROTEUS_PYTHON to the full path of python.exe if Python is outside PATH.

```powershell
git clone https://github.com/scp007007/proteus-cli.git
cd proteus-cli
.\proteus.cmd info
.\proteus.cmd lib-search AT89C52 --limit 3
python smoke_test.py
```

Check that library_exists, template_exists and pds_exists are true. The smoke test creates a temporary project and connects one data pin. It does not launch the GUI.

## 51 数字时钟 · Digital clock

[打开示例与使用说明](examples/digital-clock/README.md) · [View project files](examples/digital-clock/)

用 AT89C52 驱动 1602 LCD，按 SW1 调小时、SW2 调分钟。下载整个仓库后，在 Proteus 9 中打开 `examples/digital-clock/clock.pdsprj`，点击 **Run**。同目录已附编译好的固件。

[![Proteus 9 数字时钟仿真，LCD 显示 01:01:12](examples/digital-clock/screenshots/full_minute.png)](examples/digital-clock/README.md)

## 创建电路 · Offline example

Use a fresh filename. Editing commands write to the project, so work on a copy. This short example connects one data pin. The digital clock above includes the complete circuit and firmware.

```powershell
.\proteus.cmd create demo.pdsprj
.\proteus.cmd add demo.pdsprj --dev AT89C52 --ref U1 --value 12MHz --x 0 --y 0
.\proteus.cmd add demo.pdsprj --dev LM016L --ref LCD1 --value LM016L --x 12700000 --y 0
.\proteus.cmd connect demo.pdsprj --pin1 "U1.P1.0/T2" --pin2 LCD1.D0
.\proteus.cmd list demo.pdsprj
```

## 仿真 · Live sessions

对已有完整工程使用 serve。先读取 session 为 open 的首行，再逐行发送 JSON。仿真控制可能移动鼠标。请核对截图和 Simulation Log，状态栏或按钮状态可能失准。

Use an interactive desktop. The controller reads Windows UI Automation and sends clicks via PostMessage or SendInput, which may move the mouse. Read the initial session-open response before sending commands. Check screenshots and the Simulation Log when UI state is ambiguous.

## Command reference

Coordinates: `100000` units = 1 mm, Y axis points up. Devices not already
embedded in the template are imported from the installed libraries
automatically; pass `--library NAME` when the device name is ambiguous.

## Commands

Offline (no Proteus process, instant):

| Command | Purpose |
|---|---|
| `info` | detected paths, Proteus 9 flag |
| `lib-search Q [--library L] [--limit N]` | device catalogue search |
| `lib-get DEV [--library L]` | device pins/models/default properties |
| `create P [--overwrite]` | new empty project (from the Rescap sample definitions) |
| `list P` / `pins P --ref R` | read components / pin coordinates |
| `add P --dev D --ref R --value V --x X --y Y [--prop K=VAL ...] [--library L]` | place a device |
| `import-device P --dev D [--library L]` | embed a device definition |
| `connect P --pin1 REF.PIN --pin2 REF.PIN` | wire two pins |
| `terminal P --kind ground --pin REF.PIN` | ground/power/IO terminals |
| `update P --ref R [--value V] [--prop K=V ...]` | change value/properties |
| `move P --ref R --x X --y Y [--rotate 90]` | move/rotate |
| `delete P --ref R` | remove a component |
| `bind-controls P --ref SW1 ...` | prepare interactive buttons/switches |
| `set-firmware P --ref U1 --file F.elf/.hex` | attach MCU firmware |

Live session (launches PDS.exe; needs the interactive desktop; one-shot
commands each start and close their own Proteus process):

| Command | Purpose |
|---|---|
| `sim-status P` | state + `simulation_seconds` when clocked |
| `sim-start P` | press Run; attempts to report fatal dialogs |
| `sim-pause P` / `sim-stop P` / `sim-reset P` | pause/stop |
| `sim-run P --seconds N` | run until the native clock reaches start+N (sim time, not wall time), then pause |
| `screenshot P --out F.png` | capture the Proteus window |
| `save P` | Save Project button (reports `no-modifications` when unchanged) |

Persistent session (one Proteus process for a whole sequence — much faster):

```
.\proteus.cmd serve --project work.pdsprj
stdin:  {"cmd": "sim-start"}
        {"cmd": "sim-run", "seconds": 2}
        {"cmd": "screenshot", "out": "shot.png"}
        {"cmd": "save"}
        {"cmd": "close"}
stdout: session greeting, then one JSON line per command
```

Serve commands: `sim-status, sim-start, sim-pause, sim-stop, sim-reset,
sim-run, screenshot, save, close`.

## Limitations

- Simulation commands each launch a separate process unless used through serve. The CLI redirects the child process TEMP and TMP to a local temp folder for PROSPICE netlists.
- The editor supports a subset of native project records. GUI-saved projects with unknown objects can raise UnsupportedFormat. Keep backups.
- Device discovery and UI automation depend on the installed paths, language and Proteus build. The supported workflow uses Windows PowerShell and an English Proteus interface.

## 来源与许可 · Attribution

[MIT license](LICENSE). The first commit imports the Python API and its [original license](vendor/proteus-automatic-api/LICENSE) from [KILLER3UG/agent-skills, revision f6594852](https://github.com/KILLER3UG/agent-skills/tree/f6594852e676a5125f8f26855322456f8a20b683/skills/proteus-skills/vendor/proteus-automatic-api), including its Proteus 9 support. That project credits [kudoumakoto6523-design/Proteus_automatic_package](https://github.com/kudoumakoto6523-design/Proteus_automatic_package) and [proteus-skills](https://github.com/kudoumakoto6523-design/proteus-skills).

Local changes add the JSON CLI, persistent session protocol, Proteus 9 toolbar and screenshot control, installation path detection, dotted pin names and additional device package mappings.
