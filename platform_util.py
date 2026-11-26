#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-platform helpers for Windows / macOS / Linux."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Sequence, Tuple


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def ui_font_family() -> str:
    """Prefer Chinese-capable UI fonts per OS."""
    if is_windows():
        return "Microsoft YaHei UI"
    if is_macos():
        return "PingFang SC"
    for name in ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "Source Han Sans SC", "DejaVu Sans"):
        return name
    return "Sans"


def title_symbol_font(size: int = 13) -> Tuple:
    if is_macos():
        return ("Helvetica Neue", size)
    if is_windows():
        return ("Segoe UI", size)
    return ("Sans", size)


def desktop_dir() -> str:
    """Cross-platform Desktop directory (handles Windows OneDrive redirect and non-English systems)."""
    if is_windows():
        for env in ("OneDriveConsumer", "OneDrive", "OneDriveCommercial"):
            od = os.environ.get(env)
            if od and os.path.isdir(os.path.join(od, "Desktop")):
                return os.path.join(od, "Desktop")
        home = os.path.expanduser("~")
        d = os.path.join(home, "Desktop")
        if os.path.isdir(d):
            return d
        for cand in (os.path.join(home, "文档"), os.path.join(home, "Documents")):
            if os.path.isdir(cand):
                return cand
        return home
    return os.path.join(os.path.expanduser("~"), "Desktop")


def open_path(path: str) -> None:
    """Open a file or folder in the system file manager."""
    if not path:
        raise ValueError("path empty")
    path = os.path.abspath(os.path.expanduser(path))
    if is_windows():
        if os.path.isfile(path):
            # explorer wants "/select,<path>" as ONE token, otherwise it opens
            # the default folder instead of selecting the file.
            quoted = '"' + os.path.normpath(path).replace('"', '') + '"'
            try:
                subprocess.Popen("explorer /select," + quoted, shell=False)
            except OSError:
                subprocess.Popen(["explorer", os.path.dirname(path) or path])
        elif os.path.isdir(path):
            try:
                os.startfile(path)  # type: ignore[attr-defined]
            except OSError:
                subprocess.Popen(["explorer", os.path.normpath(path)])
        else:
            raise FileNotFoundError(f"路径不存在: {path}")
        return
    if is_macos():
        if os.path.isfile(path):
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["open", path])
        return
    target = path if os.path.isdir(path) else os.path.dirname(path) or path
    subprocess.Popen(["xdg-open", target])


def open_folder(path: Optional[str] = None) -> None:
    path = path or os.path.expanduser("~")
    if os.path.isfile(path):
        path = os.path.dirname(path)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        # already exists / permission quirks: let open_path report the real error
        pass
    open_path(path)


def pyinstaller_sep() -> str:
    """--add-data separator: Windows uses ; others use :"""
    return ";" if is_windows() else ":"


def shell_quote(value: str) -> str:
    """Quote a path/arg for the current platform shell."""
    value = str(value)
    if is_windows():
        # cmd.exe style double quotes. Embedded quotes must be backslash-escaped
        # (not doubled) and a trailing backslash must be doubled, otherwise
        # CreateProcess reads the closing quote as escaped and eats the argument.
        escaped = value.replace('"', '\\"')
        if escaped.endswith("\\"):
            escaped = escaped + "\\" * (len(escaped) - len(escaped.rstrip("\\")))
        return '"' + escaped + '"'
    import shlex

    return shlex.quote(value)


def _which(name: str) -> Optional[str]:
    return shutil.which(name)


def _run_capture(
    args,
    *,
    timeout: Optional[float] = None,
    env: Optional[dict] = None,
    creationflags: int = 0,
    cwd: Optional[str] = None,
    shell: bool = False,
    encoding: str = "utf-8",
) -> subprocess.CompletedProcess:
    """subprocess.run with an explicit codec + replace — no Windows GBK UnicodeDecodeError.

    winget / PowerShell often emit UTF-8 or mixed bytes; the default locale (gbk)
    raises in the reader thread and can strand install/launch callbacks. Console
    tools that still emit ANSI (where.exe) must pass ``encoding="mbcs"``.
    """
    kwargs: dict = {
        "args": args,
        "capture_output": True,
        "text": True,
        "encoding": encoding,
        "errors": "replace",
        "check": False,
        "timeout": timeout,
        "env": env if env is not None else os.environ.copy(),
        "shell": shell,
        # A child that waits on stdin (winget / PS prompts) would hang forever
        # in a GUI process without a console.
        "stdin": subprocess.DEVNULL,
    }
    if cwd is not None:
        kwargs["cwd"] = cwd
    if not creationflags and is_windows():
        # avoid flashing a console window for every probe
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0
    if creationflags:
        kwargs["creationflags"] = creationflags
    return subprocess.run(**kwargs)

def _path_present(path: str) -> bool:
    """True if path exists. Store app execution aliases often fail os.path.isfile."""
    if not path:
        return False
    try:
        if os.path.lexists(path) or os.path.exists(path):
            return True
    except OSError:
        pass
    # Some WindowsApps reparse points deny stat but are still launchable.
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _windowsapps_dir() -> str:
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    return os.path.join(local, "Microsoft", "WindowsApps")


def _ensure_windowsapps_on_path() -> str:
    """Prepend %LOCALAPPDATA%\\Microsoft\\WindowsApps so Store aliases resolve."""
    apps = _windowsapps_dir()
    if not apps:
        return os.environ.get("PATH", "")
    path = os.environ.get("PATH", "")
    parts = [p for p in path.split(os.pathsep) if p]
    # Case-insensitive de-dupe / move to front
    apps_norm = os.path.normcase(os.path.normpath(apps))
    parts = [p for p in parts if os.path.normcase(os.path.normpath(p)) != apps_norm]
    new_path = apps + os.pathsep + os.pathsep.join(parts)
    os.environ["PATH"] = new_path
    return new_path


def _windows_terminal_candidates() -> List[str]:
    """Ordered candidate paths for wt.exe / WindowsTerminal.exe."""
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    user_profile = os.environ.get("USERPROFILE", "") or os.path.expanduser("~")
    candidates = [
        os.path.join(local, "Microsoft", "WindowsApps", "wt.exe"),
        os.path.join(local, "Microsoft", "WindowsApps", "WindowsTerminal.exe"),
        os.path.join(program_files, "Windows Terminal", "wt.exe"),
        os.path.join(program_files, "Windows Terminal", "WindowsTerminal.exe"),
        os.path.join(program_files_x86, "Windows Terminal", "wt.exe"),
        os.path.join(program_files_x86, "Windows Terminal", "WindowsTerminal.exe"),
        os.path.join(user_profile, "scoop", "apps", "windows-terminal", "current", "wt.exe"),
        os.path.join(user_profile, "scoop", "shims", "wt.exe"),
    ]
    # Store package install roots (versioned).
    for base in (
        os.path.join(program_files, "WindowsApps"),
        os.path.join(program_files_x86, "WindowsApps"),
    ):
        try:
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                lower = name.lower()
                if not (
                    lower.startswith("microsoft.windowsterminal_")
                    or lower.startswith("microsoft.windowsterminalpreview_")
                ):
                    continue
                root = os.path.join(base, name)
                for leaf in ("WindowsTerminal.exe", "wt.exe"):
                    candidates.append(os.path.join(root, leaf))
        except OSError:
            pass
    return candidates


def _windows_terminal_settings_present() -> bool:
    """User config under LocalAppData means Terminal has been installed/used."""
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    base = os.path.join(local, "Microsoft", "Windows Terminal")
    for name in ("settings.json", "state.json", "settings.json.backup"):
        if _path_present(os.path.join(base, name)):
            return True
    base_preview = os.path.join(local, "Microsoft", "Windows Terminal Preview")
    for name in ("settings.json", "state.json"):
        if _path_present(os.path.join(base_preview, name)):
            return True
    return False


def _registry_wt_path() -> Optional[str]:
    """Read App Paths / package install location when available."""
    if not is_windows():
        return None
    try:
        import winreg  # type: ignore
    except ImportError:
        return None

    keys = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\App Paths\wt.exe"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\App Paths\wt.exe"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\App Paths\WindowsTerminal.exe"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\App Paths\WindowsTerminal.exe"),
    ]
    for root, sub in keys:
        try:
            with winreg.OpenKey(root, sub) as key:
                val, _ = winreg.QueryValueEx(key, None)
                if val and _path_present(str(val)):
                    return str(val)
        except OSError:
            continue
    return None


def _where_cmd(name: str) -> Optional[str]:
    """Use where.exe; more reliable than shutil.which for some AppExec aliases."""
    if not is_windows():
        return None
    _ensure_windowsapps_on_path()
    where_bin = shutil.which("where") or shutil.which("where.exe")
    if not where_bin:
        where_bin = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "where.exe")
        if not os.path.isfile(where_bin):
            return None
    try:
        completed = _run_capture(
            [where_bin, name],
            timeout=3,
            env=os.environ.copy(),
            # where.exe writes in the ANSI/OEM code page on Chinese Windows
            encoding="mbcs",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    for line in (completed.stdout or "").splitlines():
        path = line.strip().strip('"')
        if path and _path_present(path):
            return path
        if path and path.lower().endswith((".exe", ".cmd", ".bat")):
            return path
    return None


def _powershell_exe() -> Optional[str]:
    ps = _which("powershell") or _which("powershell.exe")
    if ps:
        return ps
    root = os.environ.get("SystemRoot", r"C:\Windows")
    cand = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return cand if os.path.isfile(cand) else None


_WT_PATH_CACHE: Optional[str] = None
_WT_PATH_TRIED: bool = False


def _appx_windows_terminal_path() -> Optional[str]:
    """Resolve Windows Terminal via PowerShell Get-Command / Get-AppxPackage.

    Cached: list_terminals / launch may call this often; Appx queries are slow.
    Store installs under WindowsApps are ACL-protected — trust Get-Command/Appx,
    do not require Test-Path/isfile.
    """
    global _WT_PATH_CACHE, _WT_PATH_TRIED
    if _WT_PATH_TRIED:
        return _WT_PATH_CACHE
    _WT_PATH_TRIED = True
    if not is_windows():
        return None
    ps = _powershell_exe()
    if not ps:
        return None
    _ensure_windowsapps_on_path()
    script = r"""
\$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
\$env:Path = "\$env:LOCALAPPDATA\Microsoft\WindowsApps;" + \$env:Path
foreach ($c in @('wt.exe','wt')) {
  $g = Get-Command $c -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($g -and $g.Source) { Write-Output $g.Source; exit 0 }
}
$pkgs = @()
$pkgs += Get-AppxPackage -Name Microsoft.WindowsTerminal -ErrorAction SilentlyContinue
$pkgs += Get-AppxPackage -Name Microsoft.WindowsTerminalPreview -ErrorAction SilentlyContinue
foreach ($p in ($pkgs | Sort-Object Version -Descending)) {
  if ($p.InstallLocation) {
    Write-Output (Join-Path $p.InstallLocation 'WindowsTerminal.exe')
    exit 0
  }
}
""".strip()
    try:
        completed = _run_capture(
            [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            timeout=8,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.SubprocessError):
        _WT_PATH_CACHE = None
        return None
    for line in (completed.stdout or "").splitlines():
        path = line.strip().strip('"')
        if path:
            _WT_PATH_CACHE = path
            return path
    _WT_PATH_CACHE = None
    return None


def _windows_terminal_package_present() -> bool:
    """Detect Store package via Packages folder (fast) or cached Appx path."""
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    packages = os.path.join(local, "Packages")
    try:
        if os.path.isdir(packages):
            for name in os.listdir(packages):
                lower = name.lower()
                if lower.startswith("microsoft.windowsterminal"):
                    return True
    except OSError:
        pass
    # Avoid uncached 8s PowerShell on every UI paint; only use cache if already filled.
    global _WT_PATH_TRIED, _WT_PATH_CACHE
    if _WT_PATH_TRIED and _WT_PATH_CACHE:
        return True
    return False


def clear_windows_terminal_cache() -> None:
    """Reset cached Appx/Get-Command result after install."""
    global _WT_PATH_CACHE, _WT_PATH_TRIED
    _WT_PATH_CACHE = None
    _WT_PATH_TRIED = False


def windows_terminal_installed() -> bool:
    """Whether Windows Terminal should appear in the UI list."""
    if not is_windows():
        return False
    return bool(find_windows_terminal(allow_soft=True))


def find_windows_terminal(allow_soft: bool = True) -> Optional[str]:
    """Resolve Windows Terminal launcher path (fast paths first).

    Portable (unpackaged) version is preferred over Store version,
    since the Store version requires a working license."""
    if not is_windows():
        return None

    # 1) Portable version (no Store license needed) — highest priority
    portable = _find_portable_wt()
    if portable:
        return portable

    _ensure_windowsapps_on_path()

    for name in ("wt.exe", "wt", "WindowsTerminal.exe", "WindowsTerminal"):
        found = _which(name)
        if found:
            return found

    reg = _registry_wt_path()
    if reg:
        return reg

    for cand in _windows_terminal_candidates():
        if _path_present(cand):
            return cand

    for name in ("wt.exe", "wt"):
        found = _where_cmd(name)
        if found:
            return found

    # Slow Appx path (cached after first call)
    appx = _appx_windows_terminal_path()
    if appx:
        return appx

    alias = os.path.join(_windowsapps_dir(), "wt.exe")
    if _path_present(alias):
        return alias
    if allow_soft and (_windows_terminal_settings_present() or _windows_terminal_package_present()):
        return "wt.exe"
    return None
def _find_portable_wt() -> Optional[str]:
    """Find portable Windows Terminal (unpackaged, no Store license needed)."""
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    candidates = [
        os.path.join(local, "Microsoft", "WindowsApps_portable", "terminal-1.24.11911.0", "WindowsTerminal.exe"),
        os.path.join(local, "Microsoft", "WindowsApps_portable", "WindowsTerminal.exe"),
    ]
    # Also search for any versioned directory
    base = os.path.join(local, "Microsoft", "WindowsApps_portable")
    try:
        if os.path.isdir(base):
            for entry in os.listdir(base):
                full = os.path.join(base, entry)
                if os.path.isdir(full) and entry.startswith("terminal-"):
                    wt = os.path.join(full, "WindowsTerminal.exe")
                    if os.path.isfile(wt):
                        return wt
    except OSError:
        pass
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return None


def _download_portable_wt(progress_cb=None) -> Dict[str, object]:
    """Download portable Windows Terminal from GitHub releases."""
    def _p(msg: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(str(msg))
        except Exception:
            pass

    _p("正在从 GitHub 下载便携版 Windows Terminal…")

    # Check if already downloaded
    existing = _find_portable_wt()
    if existing:
        _p(f"便携版已存在: {existing}")
        return {
            "ok": True,
            "message": "Windows Terminal 便携版已就绪，可直接使用。",
            "installed": True,
            "detail": existing,
            "opened_store": False,
        }

    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    dest_dir = os.path.join(local, "Microsoft", "WindowsApps_portable")
    os.makedirs(dest_dir, exist_ok=True)

    # Get latest release info
    ps = _powershell_exe()
    if not ps:
        _p("找不到 PowerShell")
        return {
            "ok": False,
            "message": "找不到 PowerShell，无法下载。",
            "installed": False,
            "detail": "",
            "opened_store": False,
        }

    # Fetch latest release tag
    script = """
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
    $r = Invoke-RestMethod -Uri 'https://api.github.com/repos/microsoft/terminal/releases/latest' -TimeoutSec 15
    Write-Output ('TAG=' + $r.tag_name)
    foreach ($a in $r.assets) {
        if ($a.name -like '*x64.zip') {
            Write-Output ('URL=' + $a.browser_download_url)
        }
    }
} catch {
    Write-Output ('ERR=' + $_.Exception.Message)
}
"""
    try:
        r = _run_capture([ps, "-NoProfile", "-EP", "Bypass", "-Command", script], timeout=20)
        out = (r.stdout or "").strip()
    except Exception as e:
        _p(f"获取版本信息失败: {e}")
        return {
            "ok": False,
            "message": f"无法获取 GitHub 版本信息: {e}",
            "installed": False,
            "detail": str(e),
            "opened_store": False,
        }

    tag = ""
    url = ""
    for line in out.splitlines():
        if line.startswith("TAG="):
            tag = line.split("=", 1)[1]
        if line.startswith("URL="):
            url = line.split("=", 1)[1]

    if not url:
        _p("未找到 x64.zip 下载链接")
        return {
            "ok": False,
            "message": "GitHub 上未找到 x64 便携版。",
            "installed": False,
            "detail": out[:500],
            "opened_store": False,
        }

    _p(f"下载版本: {tag}")
    zip_path = os.path.join(dest_dir, "wt_x64.zip")

    # Download
    dl_script = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {{
    Invoke-WebRequest -Uri '{url}' -OutFile '{zip_path.replace(chr(92), chr(92)*2)}' -TimeoutSec 180 -UseBasicParsing
    Write-Output 'DOWNLOAD_OK'
}} catch {{
    Write-Output ('DOWNLOAD_ERR=' + $_.Exception.Message)
}}
"""
    _p("下载中（约 11MB）…")
    try:
        r2 = _run_capture([ps, "-NoProfile", "-EP", "Bypass", "-Command", dl_script], timeout=200)
        dl_out = (r2.stdout or "").strip()
        _p(dl_out[:200])
    except Exception as e:
        _p(f"下载失败: {e}")
        return {
            "ok": False,
            "message": f"下载失败: {e}",
            "installed": False,
            "detail": str(e),
            "opened_store": False,
        }

    if not os.path.isfile(zip_path) or os.path.getsize(zip_path) < 1000000:
        _p("下载文件无效")
        return {
            "ok": False,
            "message": "下载的便携版文件无效。",
            "installed": False,
            "detail": dl_out[:500],
            "opened_store": False,
        }

    # Extract
    _p("解压中…")
    import zipfile
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(dest_dir)
        os.remove(zip_path)
    except Exception as e:
        _p(f"解压失败: {e}")
        return {
            "ok": False,
            "message": f"解压失败: {e}",
            "installed": False,
            "detail": str(e),
            "opened_store": False,
        }

    # Verify
    wt = _find_portable_wt()
    if wt:
        _p(f"便携版就绪: {wt}")
        return {
            "ok": True,
            "message": "Windows Terminal 便携版已下载并配置完成，可直接使用。",
            "installed": True,
            "detail": wt,
            "opened_store": False,
        }

    _p("解压后未找到 WindowsTerminal.exe")
    return {
        "ok": False,
        "message": "解压完成但未找到 WindowsTerminal.exe。",
        "installed": False,
        "detail": "",
        "opened_store": False,
    }


def _find_winget() -> Optional[str]:
    """Locate winget.exe (PATH or common WindowsApps locations)."""
    if not is_windows():
        return None
    _ensure_windowsapps_on_path()
    for name in ("winget", "winget.exe"):
        found = _which(name)
        if found:
            return found
    local = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local")
    candidates = [
        os.path.join(local, "Microsoft", "WindowsApps", "winget.exe"),
        os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "WindowsApps",
            "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe",
            "winget.exe",
        ),
        os.path.join(
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            "WindowsApps",
            "Microsoft.DesktopAppInstaller_8wekyb3d8bbwe",
            "winget.exe",
        ),
    ]
    for c in candidates:
        if _path_present(c):
            return c
    # Last resort: where.exe (catches App Execution Alias reparse points)
    found = _where_cmd("winget.exe") or _where_cmd("winget")
    if found:
        return found
    return None


def diagnose_windows_terminal() -> Dict[str, object]:
    """Probe whether wt.exe can actually start (not just be listed)."""
    info: Dict[str, object] = {
        "ok": False,
        "license_error": False,
        "message": "",
        "detail": "",
        "source": "",
    }
    if not is_windows():
        info["message"] = "非 Windows"
        return info

    # Check portable version first (no Store license needed)
    portable = _find_portable_wt()
    if portable:
        info["ok"] = True
        info["message"] = "Windows Terminal 便携版可正常使用"
        info["detail"] = portable
        info["source"] = portable
        return info

    _ensure_windowsapps_on_path()
    ps = _powershell_exe()
    if not ps:
        info["message"] = "找不到 PowerShell"
        return info
    script = r"""
\$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
\$env:Path = "\$env:LOCALAPPDATA\Microsoft\WindowsApps;" + \$env:Path
try {
  $g = Get-Command wt.exe -ErrorAction Stop
  Write-Output ("SOURCE=" + $g.Source)
} catch {
  Write-Output ("SOURCE_ERR=" + $_.Exception.Message)
}
try {
  $p = Start-Process -FilePath 'wt.exe' -ArgumentList @('-h') -PassThru -WindowStyle Hidden -ErrorAction Stop
  Start-Sleep -Milliseconds 400
  if ($p -and -not $p.HasExited) { try { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } catch {} }
  Write-Output 'LAUNCH_OK'
  exit 0
} catch {
  Write-Output ('LAUNCH_ERR=' + $_.Exception.Message)
  exit 1
}
""".strip()
    try:
        cf = getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0
        completed = _run_capture(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            timeout=12,
            creationflags=cf,
        )
        out = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
        info["detail"] = out[-1500:]
        for line in out.splitlines():
            if line.startswith("SOURCE="):
                info["source"] = line.split("=", 1)[1].strip()
        low = out.lower()
        # Check for license error (multiple detection methods)
        license_broken = (
            "license" in low
            or "app license" in low
            or "-1058406399" in out  # Win32 error code for Store license
            or "0xc0ea0001" in low
            or "找不到" in out and "许可证" in out
            or "找不到" in out and "应用" in out
        )
        if license_broken:
            info["license_error"] = True
            info["message"] = (
                "Windows Terminal 应用许可证损坏/缺失（找不到适用的应用许可证）。\n"
                "这不是本程序的问题。请尝试以下修复：\n"
                "1. 点「安装/配置」按钮强制重装\n"
                "2. 管理员 PowerShell 运行：\n"
                "   winget install --id Microsoft.WindowsTerminal -e --source winget --force\n"
                "3. 若以上无效，管理员 PowerShell 运行：\n"
                "   DISM /Online /Cleanup-Image /RestoreHealth\n"
                "   然后 sfc /scannow"
            )
            return info
        if completed.returncode == 0 and "LAUNCH_OK" in out:
            info["ok"] = True
            info["message"] = "Windows Terminal 可正常启动"
            return info
        info["message"] = "Windows Terminal 无法启动（未知错误）"
        return info
    except (OSError, subprocess.SubprocessError) as e:
        info["message"] = f"诊断失败：{e}"
        info["detail"] = str(e)
        return info


def install_or_configure_windows_terminal(
    open_store: bool = False,
    progress_cb=None,
) -> Dict[str, object]:
    """Install / repair Windows Terminal via winget.

    Does NOT open Microsoft Store by default (user asked for in-app logs).
    progress_cb(str) receives live status lines when provided.
    """
    def _p(msg: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(str(msg))
        except Exception:
            pass

    if not is_windows():
        return {
            "ok": False,
            "message": "仅 Windows 支持一键安装 Windows Terminal",
            "installed": False,
            "detail": "",
            "opened_store": False,
        }

    _ensure_windowsapps_on_path()
    clear_windows_terminal_cache()
    _p("开始检测 Windows Terminal…")

    diag = diagnose_windows_terminal()
    _p(f"诊断: {diag.get('message') or '完成'}")
    if diag.get("detail"):
        for line in str(diag.get("detail")).splitlines()[:12]:
            if line.strip():
                _p("  " + line.strip()[:200])

    if diag.get("ok"):
        return {
            "ok": True,
            "message": "Windows Terminal 已可正常使用。请点「启动 pi」。",
            "installed": True,
            "detail": str(diag.get("detail") or "launch_ok"),
            "opened_store": False,
        }

    winget = _find_winget()
    detail_parts: List[str] = [str(diag.get("detail") or "")]
    license_broken = bool(diag.get("license_error"))
    opened_store = False

    if not winget:
        _p("未找到 winget（App Installer）。")
        msg = (
            "未找到 winget。\n"
            "请手动在管理员 PowerShell 安装 App Installer 后执行：\n"
            "winget install --id Microsoft.WindowsTerminal -e --source winget --force\n"
            "当前请先用「命令提示符」启动 pi。"
        )
        if open_store:
            try:
                subprocess.Popen(
                    ["cmd.exe", "/c", "start", "", "ms-windows-store://pdp/?ProductId=9N0DX20HK701"],
                    shell=False,
                )
                opened_store = True
                _p("已按请求打开 Microsoft Store。")
            except OSError:
                pass
        return {
            "ok": False,
            "message": msg,
            "installed": False,
            "detail": "\n".join(detail_parts)[-2000:],
            "opened_store": opened_store,
        }

    _p(f"找到 winget: {winget}")
    if license_broken:
        _p("检测到应用许可证损坏，将尝试 winget --force 修复…")
    else:
        _p("将尝试 winget 安装/修复（--source winget --force）…")

    attempts = [
        [
            winget,
            "install",
            "--id",
            "Microsoft.WindowsTerminal",
            "-e",
            "--source",
            "winget",
            "--force",
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--disable-interactivity",
        ],
        [
            winget,
            "upgrade",
            "--id",
            "Microsoft.WindowsTerminal",
            "-e",
            "--source",
            "winget",
            "--force",
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--disable-interactivity",
        ],
    ]
    last_code = -1
    for args in attempts:
        _p("$ " + " ".join(args))
        try:
            completed = _run_capture(
                args,
                timeout=360,
                env=os.environ.copy(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0,
            )
            last_code = completed.returncode
            chunk = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
            detail_parts.append(f"$ {' '.join(args)}\n{chunk}")
            _p(f"退出码: {completed.returncode}")
            for line in chunk.splitlines()[-20:]:
                if line.strip():
                    _p("  " + line.strip()[:220])
            if completed.returncode == 0:
                _p("winget 命令成功。")
                break
        except subprocess.TimeoutExpired:
            _p("winget 超时（>360s）。")
            detail_parts.append("timeout")
            return {
                "ok": False,
                "message": (
                    "winget 修复超时。请在管理员 PowerShell 手动执行：\n"
                    "winget install --id Microsoft.WindowsTerminal -e --source winget --force"
                ),
                "installed": False,
                "detail": "\n".join(detail_parts)[-2000:],
                "opened_store": False,
            }
        except OSError as e:
            _p(f"无法运行 winget: {e}")
            return {
                "ok": False,
                "message": f"无法运行 winget：{e}",
                "installed": False,
                "detail": str(e),
                "opened_store": False,
            }

    _p("再次检测 Windows Terminal…")
    _ensure_windowsapps_on_path()
    clear_windows_terminal_cache()
    diag2 = diagnose_windows_terminal()
    detail_parts.append(str(diag2.get("detail") or ""))
    _p(f"复检: {diag2.get('message') or '完成'}")

    if diag2.get("ok"):
        return {
            "ok": True,
            "message": "Windows Terminal 已修复并可用。请点「启动 pi」。",
            "installed": True,
            "detail": "\n".join(detail_parts)[-2000:],
            "opened_store": False,
        }

    # Do NOT auto-open Store — show steps in-app log instead.
    if open_store:
        try:
            subprocess.Popen(
                ["cmd.exe", "/c", "start", "", "ms-windows-store://pdp/?ProductId=9N0DX20HK701"],
                shell=False,
            )
            opened_store = True
            _p("已按请求打开 Microsoft Store。")
        except OSError:
            pass

    if diag2.get("license_error") or license_broken:
        _p("Store 许可证损坏，尝试下载便携版 Windows Terminal…")
        portable_result = _download_portable_wt(progress_cb=_p)
        if portable_result.get("ok"):
            return portable_result
        msg = (
            "Windows Terminal 许可证仍损坏（系统级问题），便携版下载也失败了。\n"
            "请手动：\n"
            "1) 设置 → 应用 → Windows Terminal → 卸载\n"
            "2) 管理员 PowerShell：\n"
            "   winget install --id Microsoft.WindowsTerminal -e --source winget --force\n"
            "3) 重启后再测 wt.exe\n"
            "修复前请用「命令提示符」启动 pi"
        )
        _p("结论: 许可证损坏，需手动卸载重装。")
        return {
            "ok": False,
            "message": msg,
            "installed": False,
            "detail": "\n".join(detail_parts)[-2000:],
            "opened_store": opened_store,
        }

    _p("尝试下载便携版 Windows Terminal（绕过 Store 许可证）…")
    portable_result = _download_portable_wt(progress_cb=_p)
    if portable_result.get("ok"):
        return portable_result

    msg = (
        f"Windows Terminal 仍无法启动（winget code={last_code}），便携版下载也失败。\n"
        "请先用「命令提示符」启动 pi；或手动执行上面的 winget 命令。"
    )
    _p(f"结论: 仍不可用 (code={last_code})。")
    return {
        "ok": False,
        "message": msg,
        "installed": False,
        "detail": "\n".join(detail_parts)[-2000:],
        "opened_store": opened_store,
    }


def _launch_portable_wt(wt_path: str, work_norm: str, cmd: str, cmd_exe: str) -> bool:
    """Launch the portable (unpackaged) Windows Terminal directly."""
    import tempfile
    import time

    log_path = os.path.join(tempfile.gettempdir(), "pi_wt_launch.log")

    def _log(msg: str) -> None:
        try:
            with open(log_path, "a", encoding="utf-8") as lf:
                lf.write(time.strftime("%H:%M:%S ") + msg + "\n")
        except OSError:
            pass

    _log(f"portable_wt={wt_path} work={work_norm!r}")

    # Create payload bat
    try:
        fd, marker_path = tempfile.mkstemp(prefix="pi_wtmark_", suffix=".ok")
        os.close(fd)
        os.remove(marker_path)
    except OSError:
        marker_path = os.path.join(tempfile.gettempdir(), f"pi_wtmark_{os.getpid()}.ok")

    try:
        payload = (
            f"echo ok> {shell_quote(marker_path)}\r\n"
            f"cd /d {shell_quote(work_norm)}\r\n"
            f"{cmd}\r\n"
            "if errorlevel 1 pause"
        )
        # mbcs: cmd.exe reads .bat in the OEM/ANSI code page, so a UTF-8 file
        # breaks non-ASCII working directories.
        bat_path = _write_payload_bat(payload, prefix="pi_payload_")
    except (OSError, UnicodeError) as e:
        _log(f"payload bat failed: {e}")
        return False
    _log(f"payload={bat_path} marker={marker_path}")

    bat_q = shell_quote(bat_path)
    work_q = shell_quote(work_norm)
    cmd_q = shell_quote(cmd_exe)
    wt_q = shell_quote(wt_path)

    # Portable WT uses the same CLI as the Store version
    wt_cmd = f"{wt_q} -d {work_q} -- {cmd_q} /d /c {bat_q}"
    _log(f"launch: {wt_cmd}")

    try:
        subprocess.Popen(
            wt_cmd,
            shell=False,
            cwd=work_norm,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as e:
        _log(f"launch failed: {e}")
        return False

    # Wait for marker
    deadline = time.time() + 4.0
    while time.time() < deadline:
        try:
            if os.path.isfile(marker_path):
                _log("marker OK")
                return True
        except OSError:
            pass
        time.sleep(0.2)
    _log("marker MISSING")
    return False



def _try_start_windows_terminal(work_norm: str, cmd: str, cmd_exe: str) -> bool:
    """Launch Windows Terminal and run cmd in a new tab/window.

    Background-thread safe. Success is confirmed only when the payload bat
    writes a marker file (proves our tab actually started).
    """
    import tempfile
    import time

    # Check for portable WT first (no Store license needed)
    portable_wt = _find_portable_wt()
    if portable_wt:
        return _launch_portable_wt(portable_wt, work_norm, cmd, cmd_exe)

    _ensure_windowsapps_on_path()
    env = os.environ.copy()
    apps = _windowsapps_dir()
    env["PATH"] = apps + os.pathsep + env.get("PATH", "")

    log_path = os.path.join(tempfile.gettempdir(), "pi_wt_launch.log")

    def _log(msg: str) -> None:
        try:
            with open(log_path, "a", encoding="utf-8") as lf:
                lf.write(time.strftime("%H:%M:%S ") + msg + "\n")
        except OSError:
            pass

    _log(f"try_start work={work_norm!r} cmd={cmd[:120]!r}")

    try:
        fd, marker_path = tempfile.mkstemp(prefix="pi_wtmark_", suffix=".ok")
        os.close(fd)
        os.remove(marker_path)
    except OSError:
        marker_path = os.path.join(tempfile.gettempdir(), f"pi_wtmark_{os.getpid()}.ok")

    try:
        payload = (
            f"echo ok> {shell_quote(marker_path)}\r\n"
            f"cd /d {shell_quote(work_norm)}\r\n"
            f"{cmd}\r\n"
            "if errorlevel 1 pause"
        )
        # mbcs keeps non-ASCII working directories working in cmd.exe
        bat_path = _write_payload_bat(payload, prefix="pi_payload_")
    except (OSError, UnicodeError) as e:
        _log(f"payload bat failed: {e}")
        return False

    bat_q = shell_quote(bat_path)
    work_q = shell_quote(work_norm)
    cmd_q = shell_quote(cmd_exe)
    _log(f"payload={bat_path} marker={marker_path}")

    # Several wt CLI forms used by different WT versions
    wt_cmds = [
        f"wt.exe -d {work_q} -- {cmd_q} /d /c {bat_q}",
        f"wt.exe -d {work_q} {cmd_q} /d /c {bat_q}",
        f"wt.exe nt -d {work_q} -- {cmd_q} /d /c {bat_q}",
        f"wt.exe new-tab -d {work_q} -- {cmd_q} /d /c {bat_q}",
        f"wt.exe -w 0 nt -d {work_q} -- {cmd_q} /d /c {bat_q}",
        f"wt -d {work_q} -- {cmd_q} /d /c {bat_q}",
    ]

    bootstrap_lines = ["@echo off", f'set "PATH={apps};%PATH%"']
    for c in wt_cmds:
        bootstrap_lines.append(c)
        bootstrap_lines.append("if not errorlevel 1 exit /b 0")
    bootstrap_lines.append("exit /b 1")
    try:
        # mbcs: cmd.exe reads .cmd in the ANSI/OEM code page
        boot_path = _write_payload_bat(
            "\r\n".join(bootstrap_lines), prefix="pi_wtboot_", suffix=".cmd"
        )
        _log(f"boot={boot_path}")
    except (OSError, UnicodeError) as e:
        _log(f"boot bat failed: {e}")
        return False

    def _marker_ok(wait_s: float = 3.5) -> bool:
        deadline = time.time() + wait_s
        while time.time() < deadline:
            try:
                if os.path.isfile(marker_path):
                    _log("marker OK")
                    return True
            except OSError:
                pass
            time.sleep(0.2)
        _log("marker MISSING")
        return False

    def _clear_marker() -> None:
        try:
            if os.path.isfile(marker_path):
                os.remove(marker_path)
        except OSError:
            pass

    # 1) Minimized cmd runs bootstrap (best for Store alias)
    try:
        _clear_marker()
        line = f'start "pi-wt" /min {cmd_q} /c {shell_quote(boot_path)}'
        _log(f"method1: {line}")
        subprocess.Popen(
            line,
            shell=True,
            cwd=work_norm,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if _marker_ok(4.0):
            return True
    except OSError as e:
        _log(f"method1 err: {e}")

    # 2) Direct start each wt form
    for wt_line in wt_cmds:
        try:
            _clear_marker()
            line = f'start "" {wt_line}'
            _log(f"method2: {line}")
            subprocess.Popen(
                line,
                shell=True,
                cwd=work_norm,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if _marker_ok(3.5):
                return True
        except OSError as e:
            _log(f"method2 err: {e}")
            continue

    # 3) ShellExecute bootstrap + wt.exe
    try:
        import ctypes

        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        _clear_marker()
        rc = int(shell32.ShellExecuteW(None, "open", boot_path, None, work_norm, 1))
        _log(f"method3 boot ShellExecute rc={rc}")
        if rc > 32 and _marker_ok(4.0):
            return True
        _clear_marker()
        params = (
            f"-d {shell_quote(work_norm)} -- {shell_quote(cmd_exe)} "
            f"/d /c {shell_quote(bat_path)}"
        )
        rc = int(shell32.ShellExecuteW(None, "open", "wt.exe", params, work_norm, 1))
        _log(f"method3 wt ShellExecute rc={rc} params={params}")
        if rc > 32 and _marker_ok(4.0):
            return True
    except Exception as e:
        _log(f"method3 err: {e}")

    # 4) PowerShell Start-Process
    ps = _powershell_exe()
    if ps:
        try:
            _clear_marker()
            w = work_norm.replace("'", "''")
            c = cmd_exe.replace("'", "''")
            b = bat_path.replace("'", "''")
            a = apps.replace("'", "''")
            script = (
                "$ErrorActionPreference='Stop'; "
                f"$env:Path = '{a};' + $env:Path; "
                f"Start-Process -FilePath 'wt.exe' -ArgumentList "
                f"@('-d','{w}','--','{c}','/d','/c','{b}')"
            )
            _log(f"method4 ps: {script}")
            cf = getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0
            completed = _run_capture(
                [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                timeout=10,
                env=env,
                creationflags=cf,
            )
            _log(f"method4 rc={completed.returncode} err={(completed.stderr or '')[:200]}")
            if completed.returncode == 0 and _marker_ok(4.0):
                return True
        except (OSError, subprocess.SubprocessError) as e:
            _log(f"method4 err: {e}")

    _log("all methods failed")
    return False


def _macos_app_exists(app_name: str) -> bool:
    """app_name like 'iTerm' or 'Warp' (without .app)."""
    candidates = [
        f"/Applications/{app_name}.app",
        os.path.expanduser(f"~/Applications/{app_name}.app"),
    ]
    return any(os.path.isdir(p) for p in candidates)


def list_terminals() -> List[Dict[str, str]]:
    """Return available terminals for current OS: [{id, label}, ...]."""
    items: List[Dict[str, str]] = []

    if is_macos():
        # Terminal.app is always present on macOS
        items.append({"id": "terminal", "label": "Terminal.app"})
        if (
            _macos_app_exists("Ghostty")
            or _which("ghostty")
            or os.path.isfile("/Applications/Ghostty.app/Contents/MacOS/ghostty")
        ):
            items.append({"id": "ghostty", "label": "Ghostty"})
        if _macos_app_exists("iTerm") or _macos_app_exists("iTerm2"):
            items.append({"id": "iterm2", "label": "iTerm2"})
        if _macos_app_exists("Warp"):
            items.append({"id": "warp", "label": "Warp"})
        if _macos_app_exists("Kitty") or _which("kitty"):
            items.append({"id": "kitty", "label": "Kitty"})
        if _macos_app_exists("Alacritty") or _which("alacritty"):
            items.append({"id": "alacritty", "label": "Alacritty"})
        if _macos_app_exists("WezTerm") or _which("wezterm"):
            items.append({"id": "wezterm", "label": "WezTerm"})
        return items

    if is_windows():
        items.append({"id": "cmd", "label": "命令提示符 (cmd)"})
        items.append({"id": "powershell", "label": "Windows PowerShell"})
        if _which("pwsh") or _which("pwsh.exe") or _path_present(
            os.path.join(
                os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local"),
                "Microsoft",
                "WindowsApps",
                "pwsh.exe",
            )
        ):
            items.append({"id": "pwsh", "label": "PowerShell 7"})
        # Windows Terminal: show when path, Store package, or user settings exist
        if windows_terminal_installed():
            items.append({"id": "windows_terminal", "label": "Windows Terminal"})
        return items

    # Linux
    mapping = [
        ("gnome-terminal", "GNOME Terminal", "gnome-terminal"),
        ("konsole", "Konsole", "konsole"),
        ("xfce4-terminal", "Xfce Terminal", "xfce4-terminal"),
        ("ghostty", "Ghostty", "ghostty"),
        ("kitty", "Kitty", "kitty"),
        ("alacritty", "Alacritty", "alacritty"),
        ("wezterm", "WezTerm", "wezterm"),
        ("x-terminal-emulator", "系统默认终端", "x-terminal-emulator"),
        ("xterm", "xterm", "xterm"),
    ]
    for tid, label, bin_name in mapping:
        if _which(bin_name):
            items.append({"id": tid, "label": label})
    if not items:
        items.append({"id": "xterm", "label": "xterm / fallback"})
    return items


def default_terminal_id(available: Optional[Sequence[Dict[str, str]]] = None) -> str:
    items = list(available) if available is not None else list_terminals()
    if not items:
        return "terminal" if is_macos() else ("cmd" if is_windows() else "xterm")
    # Prefer modern terminals when present
    prefer = []
    if is_macos():
        prefer = ["ghostty", "iterm2", "warp", "terminal"]
    elif is_windows():
        # Prefer Windows Terminal when available (best UX); cmd remains reliable fallback
        prefer = ["windows_terminal", "pwsh", "powershell", "cmd"]
    else:
        prefer = ["ghostty", "gnome-terminal", "kitty", "konsole", "x-terminal-emulator"]
    ids = {x["id"] for x in items}
    for p in prefer:
        if p in ids:
            return p
    return items[0]["id"]


def _build_shell_script(command: str, cwd: Optional[str]) -> str:
    import shlex

    parts = []
    if cwd:
        parts.append(f"cd {shlex.quote(cwd)}")
    parts.append(command)
    return " && ".join(parts)


def launch_in_terminal(
    command: str,
    cwd: Optional[str] = None,
    terminal: Optional[str] = None,
) -> str:
    """Open a new terminal window and run command.

    Returns the terminal id actually used.
    """
    command = (command or "").strip()
    if not command:
        raise ValueError("command empty")

    work = os.path.abspath(os.path.expanduser(cwd)) if cwd else None
    if work and not os.path.isdir(work):
        work = None

    available = list_terminals()
    avail_ids = {x["id"] for x in available}
    term = (terminal or "").strip() or default_terminal_id(available)
    if term not in avail_ids and available:
        term = available[0]["id"]

    if is_macos():
        return _launch_macos(command, work, term)
    if is_windows():
        return _launch_windows(command, work, term)
    return _launch_linux(command, work, term)


def _launch_macos(command: str, work: Optional[str], term: str) -> str:
    import shlex
    import tempfile

    script = _build_shell_script(command, work)

    if term == "ghostty":
        # macOS CLI cannot launch the emulator directly; use open -na with -e.
        # Keep an interactive shell after the command so the window stays useful.
        ghostty_bin = (
            _which("ghostty")
            or "/Applications/Ghostty.app/Contents/MacOS/ghostty"
        )
        # Prefer open -jna so a new Ghostty instance/window is created reliably.
        args = [
            "open",
            "-j",
            "-n",
            "-a",
            "Ghostty",
            "--args",
            "-e",
            "zsh",
            "-lc",
            script + "; exec zsh -i",
        ]
        try:
            subprocess.Popen(args)
            return "ghostty"
        except Exception:
            # Fallback: invoke binary if open fails (some installs allow it)
            try:
                subprocess.Popen([ghostty_bin, "-e", "zsh", "-lc", script + "; exec zsh -i"])
                return "ghostty"
            except Exception:
                pass
        # Fall through to Terminal.app
        term = "terminal"

    if term == "iterm2":
        # iTerm2 via AppleScript
        escaped = script.replace("\\", "\\\\").replace('"', '\\"')
        apple = f'''
        tell application "iTerm"
            try
                set newWindow to (create window with default profile)
            on error
                set newWindow to current window
            end try
            tell current session of newWindow
                write text "{escaped}"
            end tell
        end tell
        '''
        subprocess.Popen(["osascript", "-e", apple])
        return "iterm2"

    if term == "warp":
        # Warp: open app then run via a temp shell script in Terminal-compatible way.
        # Warp CLI is limited; use open -a Warp with a bootstrap script when possible.
        with tempfile.NamedTemporaryFile("w", suffix=".command", delete=False) as f:
            f.write("#!/bin/zsh\n")
            f.write(script + "\n")
            f.write('exec zsh -i\n')
            path = f.name
        os.chmod(path, 0o755)
        # Prefer Warp if it can open .command; fallback open -a Warp then Terminal script
        try:
            subprocess.Popen(["open", "-j", "-a", "Warp", path])
            return "warp"
        except Exception:
            pass
        term = "terminal"

    if term == "kitty":
        kitty = _which("kitty") or "/Applications/kitty.app/Contents/MacOS/kitty"
        args = [kitty]
        if work:
            args.extend(["--directory", work])
        args.extend(["sh", "-lc", script + "; exec zsh -i"])
        subprocess.Popen(args)
        return "kitty"

    if term == "alacritty":
        alac = _which("alacritty") or "/Applications/Alacritty.app/Contents/MacOS/alacritty"
        args = [alac]
        if work:
            args.extend(["--working-directory", work])
        args.extend(["-e", "zsh", "-lc", script + "; exec zsh -i"])
        subprocess.Popen(args)
        return "alacritty"

    if term == "wezterm":
        wez = _which("wezterm") or "/Applications/WezTerm.app/Contents/MacOS/wezterm"
        args = [wez, "start"]
        if work:
            args.extend(["--cwd", work])
        args.extend(["--", "zsh", "-lc", script + "; exec zsh -i"])
        subprocess.Popen(args)
        return "wezterm"

    # Default: Terminal.app
    escaped = script.replace("\\", "\\\\").replace('"', '\\"')
    apple = f'tell application "Terminal" to do script "{escaped}"'
    subprocess.Popen(
        ["osascript", "-e", apple]
    )
    return "terminal"


def _ps_single_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"



def _windows_cmd_exe() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    cand = os.path.join(root, "System32", "cmd.exe")
    return cand if os.path.isfile(cand) else "cmd.exe"


def _windows_powershell_exe() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    cand = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(cand):
        return cand
    return _which("powershell") or _which("powershell.exe") or "powershell.exe"


def _write_payload_bat(payload: str, prefix: str = "pi_cmd_", suffix: str = ".bat") -> str:
    """Write a finished cmd.exe command line to a temp .bat and return its path.

    The payload comes from the UI and already contains cmd metacharacters
    (``&&``, quoted paths). Writing it to a file keeps those characters out of
    the wrapper command line, so an outer ``cmd /c`` cannot split the payload
    at ``&&``. Encoded as mbcs so Chinese paths survive on Chinese Windows.
    """
    import tempfile

    body = payload.replace("\r\n", "\n").replace("\r", "\n")
    data = "@echo off\r\n" + body.replace("\n", "\r\n").rstrip("\r\n") + "\r\n"
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
    os.close(fd)
    for enc in ("mbcs", "utf-8"):
        try:
            with open(path, "w", encoding=enc, errors="replace", newline="") as f:
                f.write(data)
            break
        except (LookupError, UnicodeError, OSError):
            continue
    return path


def _launch_windows(command: str, work: Optional[str], term: str) -> str:
    """Launch command in a new Windows console.

    Returns the terminal id that was actually used (may fall back to cmd).

    Critical: `command` is already a finished cmd.exe command line and may contain
    quotes. On Windows, pass a *string* to subprocess.Popen (shell=False) so
    CreateProcess uses it as lpCommandLine. Never pass the payload as a list
    element — list2cmdline would turn "C:\\a\\pi.cmd" into \\"C:\\a\\pi.cmd\\".
    """
    work = work or os.path.expanduser("~")
    work_norm = os.path.normpath(work)
    create_new = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    cmd = (command or "").strip()
    if not cmd:
        raise ValueError("command empty")
    cmd_exe = _windows_cmd_exe()
    cmd_q = shell_quote(cmd_exe)

    def _start_cmd_window() -> None:
        """Open a new (minimized) cmd window running the payload .bat."""
        bat_q = shell_quote(_write_payload_bat(cmd))
        si = None
        try:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0x00000001)
            si.wShowWindow = 7  # SW_SHOWMINNOACTIVE
        except Exception:
            si = None
        kwargs: dict = {"cwd": work_norm, "shell": False}
        if create_new:
            kwargs["creationflags"] = create_new
        if si is not None:
            kwargs["startupinfo"] = si
        try:
            subprocess.Popen(f"{cmd_q} /d /k {bat_q}", **kwargs)
            return
        except OSError:
            pass
        subprocess.Popen(
            f'{cmd_q} /d /c start "pi" /min {cmd_q} /d /k {bat_q}',
            cwd=work_norm,
            shell=False,
        )

    if term == "windows_terminal":
        if _try_start_windows_terminal(work_norm, cmd, cmd_exe):
            return "windows_terminal"
        term = "cmd"

    if term in ("pwsh", "powershell"):
        shell_bin = None
        used_id = term
        if term == "pwsh":
            shell_bin = _which("pwsh") or _which("pwsh.exe") or _where_cmd("pwsh")
            if not shell_bin:
                alias = os.path.join(
                    os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~/AppData/Local"),
                    "Microsoft",
                    "WindowsApps",
                    "pwsh.exe",
                )
                if _path_present(alias):
                    shell_bin = alias
        if not shell_bin:
            shell_bin = _windows_powershell_exe()
            used_id = "powershell"
        try:
            bat_q = _ps_single_quote(_write_payload_bat(cmd, prefix="pi_ps_"))
            ps = (
                f"Set-Location -LiteralPath {_ps_single_quote(work_norm)}; "
                f"& {_ps_single_quote(cmd_exe)} /d /k {bat_q}"
            )
            kwargs: dict = {"cwd": work_norm}
            if create_new:
                kwargs["creationflags"] = create_new
            subprocess.Popen(
                [shell_bin, "-NoExit", "-NoLogo", "-WindowStyle", "Minimized", "-Command", ps],
                **kwargs,
            )
            return used_id
        except OSError:
            pass
        term = "cmd"

    try:
        _start_cmd_window()
        return "cmd"
    except OSError as e:
        raise RuntimeError(f"无法启动终端: {e}") from e


def _launch_linux(command: str, work: Optional[str], term: str) -> str:
    import shlex

    script = _build_shell_script(command, work)
    # keep shell open after command ends
    hold = script + "; echo; echo '[pi-api-manager] 会话已结束，按 Enter 关闭'; read _"

    if term == "gnome-terminal" and _which("gnome-terminal"):
        args = ["gnome-terminal", "--"]
        if work:
            args = ["gnome-terminal", f"--working-directory={work}", "--"]
        args.extend(["bash", "-lc", hold])
        subprocess.Popen(args)
        return "gnome-terminal"

    if term == "konsole" and _which("konsole"):
        args = ["konsole"]
        if work:
            args.extend(["--workdir", work])
        args.extend(["-e", "bash", "-lc", hold])
        subprocess.Popen(args)
        return "konsole"

    if term == "xfce4-terminal" and _which("xfce4-terminal"):
        args = ["xfce4-terminal"]
        if work:
            args.extend(["--working-directory", work])
        args.extend(["-e", f"bash -lc {shlex.quote(hold)}"])
        subprocess.Popen(args)
        return "xfce4-terminal"

    if term == "ghostty" and _which("ghostty"):
        args = ["ghostty"]
        # Ghostty supports -e command
        args.extend(["-e", "bash", "-lc", hold])
        # working directory via shell script already includes cd
        subprocess.Popen(args, cwd=work or None)
        return "ghostty"

    if term == "kitty" and _which("kitty"):
        args = ["kitty"]
        if work:
            args.extend(["--directory", work])
        args.extend(["bash", "-lc", hold])
        subprocess.Popen(args)
        return "kitty"

    if term == "alacritty" and _which("alacritty"):
        args = ["alacritty"]
        if work:
            args.extend(["--working-directory", work])
        args.extend(["-e", "bash", "-lc", hold])
        subprocess.Popen(args)
        return "alacritty"

    if term == "wezterm" and _which("wezterm"):
        args = ["wezterm", "start"]
        if work:
            args.extend(["--cwd", work])
        args.extend(["--", "bash", "-lc", hold])
        subprocess.Popen(args)
        return "wezterm"

    for bin_name in ("x-terminal-emulator", "xterm"):
        if _which(bin_name):
            subprocess.Popen([bin_name, "-e", "bash", "-lc", hold])
            return bin_name

    subprocess.Popen(script, shell=True, cwd=work or None)
    return "shell"
