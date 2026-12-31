"""Proteus 9 Professional (x64 Qt5) session control without native menus.

Verified on Proteus 9 Professional 9.0.40482.2. This build exposes no native
Win32 HMENU (Qt-drawn menubar) and UIA InvokePattern hangs in restricted
sessions, so control is done with:
  - UIA (read-only): toolbar button rects/enabled state, status bar text
  - PostMessage WM_LBUTTONDOWN/UP at button client coordinates
  - SendInput real-mouse clicks while the frame is Win32-disabled (simulating)
  - Python ctypes GDI (PrintWindow/BitBlt) for screenshots

Environment note: PDS.exe writes its internal netlist (ISA*.SDF) to %TEMP%
and PROSPICE reads it back. Under agent harnesses that interfere with the
user TEMP directory this fails with "Cannot open ... ISA*.SDF" fatal
simulation errors. `ensure_sim_temp()` redirects TEMP/TMP to a dedicated
directory; call it before launching PDS.exe.

Simulation state comes from toolbar buttons plus the status bar clock:
  status_text "ANIMATING: 00:00:04.250000 (CPU load 2%)" while running.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import subprocess
import time
from pathlib import Path

def ensure_sim_temp(base_dir=None):
    """Redirect TEMP/TMP to a dedicated directory for the PDS.exe child.

    Returns the directory. Call before launching PDS.exe (Session).
    """
    base = Path(base_dir or Path(__file__).resolve().parent / "temp")
    base.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(base)
    os.environ["TMP"] = str(base)
    return base


def _parse_sim_clock(text):
    """'ANIMATING: 00:00:04.250000 (CPU load 2%)' / 'PAUSED: 00:00:04.3' -> 4.25s."""
    match = re.match(r"(?:ANIMATING|PAUSED):\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text or "")
    if not match:
        return None
    h, m, s = (float(v) for v in match.groups())
    return h * 3600 + m * 60 + s


user32 = ctypes.windll.user32
try:
    user32.SetProcessDPIAware()  # UIA rects are physical pixels; match them
except Exception:
    pass
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_CLOSE = 0x0201, 0x0202, 0x0010

_PS_BUTTON = r'''
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::RootElement
$cond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ProcessIdProperty, __PID__)
$wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
$main = $null
foreach ($w in $wins) {
    if ($w.Current.ClassName -eq "Appln::FrameWindow" -and $w.Current.Name -match "Proteus") { $main = $w }
}
if (-not $main) { $main = $wins | Where-Object { $_.Current.Name -match "Proteus" } | Select-Object -First 1 }
if (-not $main) { Write-Output "NO_MAIN"; exit 0 }
$btnCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button)
$btns = $main.FindAll([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
foreach ($b in $btns) {
    $r = $b.Current.BoundingRectangle
    Write-Output ("BTN`t{0}`t{1}`t{2},{3},{4},{5}" -f `
        $b.Current.Name, $b.Current.IsEnabled, [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height)
}
$sbCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::StatusBar)
$sb = $main.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $sbCond)
Write-Output ("STATUSBAR`t{0}" -f $(if ($sb) { $sb.Current.Name } else { "" }))
$vsm = $wins | Where-Object { $_.Current.Name -eq "VSM Debugger" } | Select-Object -First 1
if ($vsm) {
    Write-Output ("VSM`t{0}" -f $vsm.Current.NativeWindowHandle)
    function Dump-Vsm($el, $depth) {
        $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
        $child = $walker.GetFirstChild($el)
        while ($child) {
            $r = $child.Current.BoundingRectangle
            Write-Output ("VSME`t{0}`t{1}`t{2},{3},{4},{5}" -f `
                $child.Current.ControlType.ProgrammaticName, $child.Current.Name, `
                [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height)
            Dump-Vsm $child ($depth + 1)
            $child = $walker.GetNextSibling($child)
        }
    }
    Dump-Vsm $vsm 0
}
'''

_PS_SCREENSHOT = r'''
param([long]$TargetHwnd, [string]$OutPath)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class WinCap {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint f);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int n);
}
"@
if ([WinCap]::IsIconic($TargetHwnd)) { [WinCap]::ShowWindow($TargetHwnd, 9) | Out-Null; Start-Sleep -Milliseconds 300 }
$rect = New-Object WinCap+RECT
[WinCap]::GetWindowRect($TargetHwnd, [ref]$rect) | Out-Null
$w = [Math]::Max(1, $rect.Right - $rect.Left); $h = [Math]::Max(1, $rect.Bottom - $rect.Top)
$bmp = New-Object System.Drawing.Bitmap($w, $h)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [WinCap]::PrintWindow($TargetHwnd, $hdc, 2)
$g.ReleaseHdc($hdc)
$nonBlack = $false
for ($sx = [int]($w*0.25); $sx -lt [int]($w*0.75); $sx += [Math]::Max(1,[int]($w/8))) {
    for ($sy = [int]($h*0.25); $sy -lt [int]($h*0.75); $sy += [Math]::Max(1,[int]($h/8))) {
        $px = $bmp.GetPixel($sx, $sy)
        if (($px.R + $px.G + $px.B) -gt 15) { $nonBlack = $true; break }
    }
    if ($nonBlack) { break }
}
if (-not $ok -or -not $nonBlack) {
    $bmp.Dispose(); $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($rect.Left, $rect.Top, 0, 0, (New-Object System.Drawing.Size($w, $h)))
}
$g.Dispose()
$parent = Split-Path -Parent $OutPath
if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
$bmp.Save($OutPath, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Write-Output ("SHOT`t{0}x{1}`t{2}" -f $w, $h, $(if (-not $ok -or -not $nonBlack) { "CopyFromScreen" } else { "PrintWindow" }))
'''


def _ps(script):
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-Command", script],
        capture_output=True, text=True, timeout=90)
    return (proc.stdout or "").strip()


class Proteus9Control:
    """Drives one Session's Proteus 9 process (no menus, no InvokePattern)."""

    def __init__(self, session):
        self.session = session
        self.pid = session.pid

    # ------------------------------------------------------------ helpers

    def _main_hwnd(self):
        window = self.session._ready()
        if window:
            return window["hwnd"]
        # during simulation the frame may be reported disabled; fall back to
        # the largest visible Qt window carrying the project title
        stem = self.session.project.stem.lower()
        best, best_area = None, 0
        for row in native_windows(self.pid):
            title = row["title"].lower()
            if ("proteus" in title and stem in title and
                    row["cls"].startswith("Qt") or row["cls"] == "Appln::FrameWindow"):
                rect = window_rect(row["hwnd"])
                area = (rect[2] - rect[0]) * (rect[3] - rect[1])
                if area > best_area:
                    best, best_area = row["hwnd"], area
        return best

    def _capture_hwnd(self):
        """The real visible top-level window (UIA's frame handle can be a
        hidden wrapper whose GetWindowRect is 1x1)."""
        stem = self.session.project.stem.lower()
        best, best_area = None, 0
        for row in native_windows(self.pid):
            title = row["title"].lower()
            if "proteus" in title and stem in title:
                left, top, right, bottom = window_rect(row["hwnd"])
                area = (right - left) * (bottom - top)
                if area > best_area:
                    best, best_area = row["hwnd"], area
        return best

    def buttons(self):
        """({name: {'enabled': bool, 'rect': (x, y, w, h)}}, status_text, vsm).

        vsm is None, or {'hwnd': int, 'text': str,
        'buttons': {name: (x, y, w, h)}} when the fatal-error dialog is up.
        """
        out = _ps(_PS_BUTTON.replace("__PID__", str(self.pid)))
        buttons, status_text, vsm = {}, "", None
        vsm_hwnd = None
        for line in out.splitlines():
            parts = line.split("\t")
            if parts[0] == "BTN" and len(parts) >= 4:
                x, y, w, h = (int(v) for v in parts[3].split(","))
                buttons[parts[1]] = {"enabled": parts[2] == "True", "rect": (x, y, w, h)}
            elif parts[0] == "STATUSBAR":
                status_text = parts[1] if len(parts) > 1 else ""
            elif parts[0] == "VSM" and len(parts) > 1:
                vsm_hwnd = int(parts[1])
            elif parts[0] == "VSME" and len(parts) >= 4 and vsm_hwnd is not None:
                ctype, name = parts[1], parts[2]
                x, y, w, h = (int(v) for v in parts[3].split(","))
                if ctype == "ControlType.Text":
                    vsm = vsm or {"hwnd": vsm_hwnd, "text": "", "buttons": {}}
                    vsm["text"] = (vsm["text"] + " " + name).strip()
                elif ctype == "ControlType.Button" and name in ("Yes", "No"):
                    vsm = vsm or {"hwnd": vsm_hwnd, "text": "", "buttons": {}}
                    vsm["buttons"][name] = (x, y, w, h)
        return buttons, status_text, vsm

    def click_button(self, name, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            buttons, _, vsm = self.buttons()
            info = buttons.get(name)
            if vsm:
                raise RuntimeError(f"simulation error dialog blocks input: {vsm['text']}")
            if info and info["enabled"]:
                # the frame is Win32-disabled while a simulation runs, and Qt
                # then discards posted messages; real SendInput clicks still work
                if self._frame_enabled():
                    if self._post_click(info["rect"]):
                        return True
                else:
                    if self._send_click(info["rect"]):
                        return True
            time.sleep(0.3)
        raise RuntimeError(f"button not clickable: {name}")

    def _frame_enabled(self):
        window = self.session._ready()
        return bool(window and window["enabled"])

    def _post_click(self, rect):
        hwnd = self._main_hwnd()
        if not hwnd:
            return False
        x, y, w, h = rect
        pt = wt.POINT(x + w // 2, y + h // 2)
        user32.ScreenToClient(hwnd, ctypes.byref(pt))
        lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
        user32.PostMessageW(hwnd, WM_LBUTTONDOWN, 1, lp)
        time.sleep(0.05)
        user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)
        return True

    _MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP, _MOUSEEVENTF_ABSOLUTE = 2, 4, 0x8000

    def _send_click(self, rect):
        """Real mouse click at screen coordinates (works without focus)."""
        import ctypes as c
        x, y, w, h = rect
        cx, cy = x + w // 2, y + h // 2
        vx = int(cx * 65536 / user32.GetSystemMetrics(0))
        vy = int(cy * 65536 / user32.GetSystemMetrics(1))

        class MOUSEINPUT(c.Structure):
            _fields_ = [("dx", c.c_long), ("dy", c.c_long), ("mouseData", c.c_ulong),
                        ("dwFlags", c.c_ulong), ("time", c.c_ulong),
                        ("dwExtraInfo", c.POINTER(c.c_ulong))]

        class INPUTUNION(c.Union):
            _fields_ = [("mi", MOUSEINPUT)]

        class INPUT(c.Structure):
            _fields_ = [("type", c.c_ulong), ("union", INPUTUNION)]

        def event(flags):
            item = INPUT(type=0)  # INPUT_MOUSE
            item.union.mi = MOUSEINPUT(vx, vy, 0, flags | self._MOUSEEVENTF_ABSOLUTE, 0, None)
            user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT))

        event(1)  # MOUSEEVENTF_MOVE
        time.sleep(0.05)
        event(self._MOUSEEVENTF_LEFTDOWN)
        time.sleep(0.05)
        event(self._MOUSEEVENTF_LEFTUP)
        return True

    def dismiss_error(self, click_yes=False):
        """Close the VSM Debugger fatal-error dialog (default: No = no log view).

        Closing it terminates the failed simulation.
        Returns the error text if the dialog was present, else None.
        """
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            _, _, vsm = self.buttons()
            if not vsm:
                time.sleep(0.3)
                continue
            # the dialog body renders shortly after the window appears
            for _ in range(6):
                if vsm["text"]:
                    break
                time.sleep(0.4)
                _, _, vsm = self.buttons()
                if not vsm:
                    return ""
            text = vsm["text"]
            name = "Yes" if click_yes else "No"
            rect = vsm["buttons"].get(name)
            if rect and vsm["hwnd"]:
                x, y, w, h = rect
                pt = wt.POINT(x + w // 2, y + h // 2)
                user32.ScreenToClient(vsm["hwnd"], ctypes.byref(pt))
                lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
                user32.PostMessageW(vsm["hwnd"], WM_LBUTTONDOWN, 1, lp)
                time.sleep(0.05)
                user32.PostMessageW(vsm["hwnd"], WM_LBUTTONUP, 0, lp)
                time.sleep(1.0)
            else:
                user32.PostMessageW(vsm["hwnd"], WM_CLOSE, 0, 0)
                time.sleep(1.0)
            return text
        return None

    def dismiss_vsm_debugger(self):
        """Close the VSM Debugger window if present (stops the simulation)."""
        for row in native_windows(self.pid):
            if row["title"] == "VSM Debugger":
                user32.PostMessageW(row["hwnd"], WM_CLOSE, 0, 0)
                time.sleep(1.0)
                return True
        return False

    # ------------------------------------------------------------ status

    def status(self):
        code = self.session.process.poll()
        if code is not None:
            return {"state": "exited", "returncode": code}
        # UIA queries on this build are intermittently empty/stale; poll and merge
        merged_buttons, merged_text = {}, ""
        for _ in range(3):
            buttons, status_text, vsm = self.buttons()
            if vsm:
                return {"state": "error", "error": vsm["text"],
                        "hint": "call sim-stop to dismiss the dialog, then fix the "
                                "circuit (source/model) before simulating again"}
            for name, info in buttons.items():
                merged_buttons.setdefault(name, info)
            if status_text and not merged_text:
                merged_text = status_text
            if merged_text and merged_buttons:
                break
            time.sleep(0.3)
        buttons = merged_buttons
        status_text = merged_text
        run = buttons.get("Run", {}).get("enabled")
        stop = buttons.get("Stop", {}).get("enabled")
        sim_s = _parse_sim_clock(status_text)
        if stop and run is False:
            state = "running"
        elif not stop:
            state = "stopped"
        elif run and stop:
            state = "paused"
        else:
            state = "unknown"
        # the status bar is authoritative when it speaks (UIA button state
        # can be stale on this build); "SIMULATE: Running PROSPICE.DLL..."
        # appears during MCU animation instead of the ANIMATING clock
        if status_text.startswith("SIMULATE:") and "Running" in status_text:
            state = "running"
        result = {"state": state, "buttons": {k: v["enabled"] for k, v in buttons.items()
                                              if k in ("Run", "Pause", "Stop", "Advance")},
                  "status_text": status_text}
        if sim_s is not None:
            result["simulation_seconds"] = sim_s
        return result

    def _wait_state(self, expected, timeout=30):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self.status()
            if last["state"] in expected:
                return last
            time.sleep(0.4)
        raise TimeoutError(f"simulation state never reached {expected}: {last}")

    # ------------------------------------------------------------ commands

    def start(self):
        current = self.status()
        if current["state"] == "running":
            return current
        if current["state"] == "error":
            self.dismiss_error()
            current = self.status()
        result = None
        for attempt in range(3):
            if attempt == 0:
                self.click_button("Run")
            else:
                # PostMessage clicks are intermittently ignored by Qt; fall
                # back to a real SendInput mouse click on the button
                buttons = self.buttons()[0]
                info = buttons.get("Run")
                if info and info["enabled"]:
                    self._send_click(info["rect"])
                else:
                    self.click_button("Run")
            # give the engine time to start (or the fatal dialog to appear)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                result = self.status()
                if result["state"] in ("error", "running", "paused"):
                    break
                time.sleep(0.4)
            result = result or self.status()
            if result["state"] in ("error", "running", "paused"):
                break
        if result and result["state"] == "error":
            result["error_detail"] = self.dismiss_error()
            result["hint"] = "fix the circuit before simulating again"
        return result

    def pause(self):
        if self.status()["state"] != "running":
            return self.status()
        for attempt in range(2):
            try:
                if attempt == 0:
                    self.click_button("Pause")
                else:
                    info = self.buttons()[0].get("Pause")
                    if info and info["enabled"]:
                        self._send_click(info["rect"])
            except RuntimeError:
                pass
            try:
                return self._wait_state({"paused", "stopped"}, timeout=8)
            except TimeoutError:
                continue
        return self.status()

    def stop(self):
        current = self.status()
        if current["state"] == "stopped":
            return current
        if current["state"] == "error":
            error = self.dismiss_error()
            return {**self.status(), "dismissed_error": error}
        for attempt in range(3):
            try:
                if attempt < 2:
                    self.click_button("Stop", timeout=5)
                else:
                    self.dismiss_vsm_debugger()
            except RuntimeError:
                self.dismiss_vsm_debugger()
            try:
                return self._wait_state({"stopped"}, timeout=6)
            except TimeoutError:
                continue
        return self.status()

    def run_for(self, seconds):
        """Run until the native ANIMATING clock reaches start+seconds, then pause.

        The Proteus 9 status bar exposes the real simulator clock, so the
        duration is honoured in simulation time (not wall time). Falls back
        to a wall-clock approximation if the clock cannot be read.
        """
        seconds = float(seconds)
        before = self.status()
        if before["state"] == "error":
            error = self.dismiss_error()
            return {"state": "error", "error_detail": error,
                    "note": "simulation failed to start; fix the circuit"}
        if before["state"] in ("stopped", "paused"):
            self.start()
        start_s = self.status().get("simulation_seconds") or 0.0
        target = start_s + seconds
        deadline = time.monotonic() + max(30, seconds * 10 + 30)
        while time.monotonic() < deadline:
            state = self.status()
            current = state.get("simulation_seconds")
            if current is None:
                time.sleep(0.3)
                continue
            if current >= target - 1e-4:
                try:
                    after = self.pause()
                except (TimeoutError, RuntimeError):
                    after = self.stop()
                return {"requested_seconds": seconds, "start_seconds": start_s,
                        "end_seconds": current, "state": after["state"],
                        "completion": "sim_clock"}
            time.sleep(0.2)
        after = self.stop()
        return {"requested_seconds": seconds, "start_seconds": start_s,
                "state": after["state"], "completion": "timeout_stopped",
                "note": "sim clock never reached the target"}

    def screenshot(self, destination, zoom_to_sheet=True):
        """Capture the Proteus window via Python ctypes GDI (no PowerShell)."""
        import ctypes as c
        target = Path(destination).resolve()
        if target.suffix.lower() != ".png":
            raise ValueError("screenshot destination must end with .png")
        hwnd = self._capture_hwnd()
        if not hwnd:
            raise RuntimeError("no visible Proteus window to capture")
        if zoom_to_sheet:
            try:
                self.click_button("Zoom To View Entire Sheet", timeout=5)
                time.sleep(0.6)
            except RuntimeError:
                pass
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            time.sleep(0.4)
        rect = wt.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise RuntimeError("GetWindowRect failed")
        left, top, right, bottom = rect.left, rect.top, rect.right, rect.bottom
        width, height = max(1, right - left), max(1, bottom - top)

        gdi32 = c.windll.gdi32
        SRCCOPY, PW_CLIENTONLY = 0x00CC0020, 0x1
        hdc_window = user32.GetWindowDC(hwnd)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_window)
        bmp = gdi32.CreateCompatibleBitmap(hdc_window, width, height)
        gdi32.SelectObject(hdc_mem, bmp)
        pw_ok = bool(user32.PrintWindow(hwnd, hdc_mem, PW_CLIENTONLY | 2))
        # detect the all-black output PrintWindow can produce on layered windows
        black = True
        bmp_header = c.create_string_buffer(40)
        import struct as _s
        _s.pack_into("<IiiHHIIiiII", bmp_header, 0, 40, width, height, 1, 32, 0, 0, 0, 0, 0, 0)
        pixels = (c.c_char * (width * height * 4))()
        gdi32.GetDIBits(hdc_mem, bmp, 0, height, pixels, bmp_header, 0)
        raw = bytes(pixels)
        step = max(1, (width // 8) * (height // 8))
        for i in range(0, width * height, step):
            off = i * 4
            if raw[off] or raw[off + 1] or raw[off + 2]:
                black = False
                break
        if not pw_ok or black:
            # fall back to BitBlt from the window DC (works when unobstructed)
            gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_window, 0, 0, SRCCOPY)
            gdi32.GetDIBits(hdc_mem, bmp, 0, height, pixels, bmp_header, 0)
            raw = bytes(pixels)
            method = "BitBlt"
        else:
            method = "PrintWindow"
        # DIB rows are bottom-up BGRA; PNG wants top-down RGB filter rows.
        row_bytes = width * 4
        image_data = bytearray()
        for row in range(height - 1, -1, -1):
            image_data += b"\x00"  # filter type 0
            base = row * row_bytes
            for col in range(width):
                off = base + col * 4
                image_data += bytes((raw[off + 2], raw[off + 1], raw[off], 255))
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_png(target, width, height, bytes(image_data))
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(hwnd, hdc_window)
        return {"path": str(target), "size": f"{width}x{height}", "method": method}

    def save(self):
        before = self.session.project.stat().st_mtime_ns
        self.click_button("Save Project")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.session.project.stat().st_mtime_ns != before:
                return {"saved": str(self.session.project)}
            time.sleep(0.3)
        # no file change: Proteus skips writing when nothing was modified
        return {"saved": "no-modifications", "project": str(self.session.project)}

    def close(self):
        self.dismiss_vsm_debugger()
        return self.session.close()


def _write_png(path, width, height, rgb_rows):
    """Minimal RGBA PNG writer (deflate, stdlib only)."""
    import struct as _s
    import zlib as _z

    def chunk(tag, data):
        body = tag + data
        return _s.pack(">I", len(data)) + body + _s.pack(">I", _z.crc32(body) & 0xFFFFFFFF)

    ihdr = _s.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = _z.compress(rgb_rows, 6)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", idat)
           + chunk(b"IEND", b""))
    Path(path).write_bytes(png)


def _ps_run_screenshot(hwnd, target):
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(Path(__file__).resolve().parent / "ps" / "screenshot.ps1"),
         "-TargetHwnd", str(int(hwnd)), "-OutPath", str(target)],
        capture_output=True, text=True, timeout=90)
    return (proc.stdout or "").strip()


def native_windows(pid):
    """Enumerate top-level windows of a pid: [{'hwnd','title','cls','enabled'}]."""
    from proteus_session import native
    return native.windows(pid)


def window_rect(hwnd):
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom
