# -*- coding: utf-8 -*-
"""
Antigravity-Checker: Pre-Flight Network & Safety Diagnostic Engine (Universal Windows Edition).

Strictly READ-ONLY:
- Never modifies Antigravity installation, settings, or data files.
- Never modifies proxy client configs, Windows Registry, or environment variables.
- Never reads or exposes subscription URLs, credentials, emails, or proxy server domains.
- Never transmits Google cookies, tokens, or account identifiers.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import json
import os
import pathlib
import re
import socket
import sqlite3
import ssl
import subprocess
import time
import urllib.error
import urllib.request
import winreg
from typing import Any, Callable

APP_DIR = pathlib.Path(__file__).resolve().parent
USER_CONFIG_FILE = APP_DIR / "config.json"

HOME = pathlib.Path.home()
APPDATA = pathlib.Path(os.environ.get("APPDATA", str(HOME / "AppData" / "Roaming")))
LOCALAPPDATA = pathlib.Path(os.environ.get("LOCALAPPDATA", str(HOME / "AppData" / "Local")))
PROGRAMFILES = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
PROGRAMFILES_X86 = pathlib.Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))

CREATE_NO_WINDOW = 0x08000000

# Regions generally unsupported by Google AI / Antigravity endpoints
BLOCKED_REGIONS = {"CN", "HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"}

COMMON_PROXY_PORTS = (7890, 7897, 10808, 10809, 2080, 7891, 1080)

# Known Windows proxy clients (ordered from specific to generic)
PROXY_CLIENT_PROFILES = [
    {
        "name": "CuteCloud",
        "gui_procs": ("cutecloud.exe",),
        "core_procs": ("flclashcore.exe", "mihomo.exe"),
        "services": ("CuteCloudHelperService",),
        "configs": (APPDATA / "CuteCloud" / "CuteCloud" / "config.yaml",),
        "sqlite_dbs": (APPDATA / "CuteCloud" / "CuteCloud" / "database.sqlite",),
        "exes": (
            PROGRAMFILES / "CuteCloud" / "CuteCloud.exe",
            LOCALAPPDATA / "Programs" / "CuteCloud" / "CuteCloud.exe",
        ),
    },
    {
        "name": "FlClash",
        "gui_procs": ("flclash.exe",),
        "core_procs": ("flclashcore.exe", "mihomo.exe"),
        "services": ("FlClashHelperService",),
        "configs": (
            APPDATA / "com.follow.clash" / "config.yaml",
            APPDATA / "FlClash" / "config.yaml",
        ),
        "sqlite_dbs": (
            APPDATA / "com.follow.clash" / "database.sqlite",
            APPDATA / "FlClash" / "database.sqlite",
        ),
        "exes": (
            PROGRAMFILES / "FlClash" / "FlClash.exe",
            LOCALAPPDATA / "Programs" / "FlClash" / "FlClash.exe",
        ),
    },
    {
        "name": "Clash Verge",
        "gui_procs": ("clash-verge.exe",),
        "core_procs": ("verge-mihomo.exe", "verge-mihomo-alpha.exe", "mihomo.exe", "clash-meta.exe"),
        "services": ("clash_verge_service",),
        "configs": (
            APPDATA / "io.github.clash-verge-rev.clash-verge-rev" / "clash-verge.yaml",
            APPDATA / "io.github.clash-verge-rev.clash-verge-rev" / "config.yaml",
            HOME / ".config" / "clash-verge" / "clash-verge.yaml",
        ),
        "sqlite_dbs": (),
        "exes": (
            PROGRAMFILES / "Clash Verge" / "clash-verge.exe",
            LOCALAPPDATA / "Programs" / "Clash Verge" / "clash-verge.exe",
        ),
    },
    {
        "name": "Mihomo Party",
        "gui_procs": ("mihomo party.exe", "sparkle.exe"),
        "core_procs": ("mihomo.exe", "mihomo-alpha.exe"),
        "services": ("mihomo-party-service",),
        "configs": (
            APPDATA / "mihomo-party" / "work" / "config.yaml",
            APPDATA / "sparkle" / "work" / "config.yaml",
        ),
        "sqlite_dbs": (),
        "exes": (
            PROGRAMFILES / "Mihomo Party" / "Mihomo Party.exe",
            LOCALAPPDATA / "Programs" / "Mihomo Party" / "Mihomo Party.exe",
        ),
    },
    {
        "name": "Clash Nyanpasu",
        "gui_procs": ("clash-nyanpasu.exe",),
        "core_procs": ("mihomo.exe", "mihomo-alpha.exe", "clash.exe"),
        "services": ("nyanpasu-service",),
        "configs": (APPDATA / "clash-nyanpasu" / "clash-config.yaml",),
        "sqlite_dbs": (),
        "exes": (
            PROGRAMFILES / "Clash Nyanpasu" / "clash-nyanpasu.exe",
            LOCALAPPDATA / "Programs" / "Clash Nyanpasu" / "clash-nyanpasu.exe",
        ),
    },
    {
        "name": "v2rayN",
        "gui_procs": ("v2rayn.exe",),
        "core_procs": ("xray.exe", "sing-box.exe", "v2ray.exe", "mihomo.exe"),
        "services": (),
        "configs": (),
        "sqlite_dbs": (),
        "exes": (),
    },
]

GENERIC_CORE_PROCS = (
    "flclashcore.exe",
    "verge-mihomo.exe",
    "mihomo.exe",
    "mihomo-alpha.exe",
    "clash-meta.exe",
    "clash-win64.exe",
    "clash.exe",
    "sing-box.exe",
    "xray.exe",
    "v2ray.exe",
    "hysteria.exe",
)


def load_user_config() -> dict[str, Any]:
    """Load optional local config.json (gitignored) for custom paths or ports."""
    if USER_CONFIG_FILE.exists():
        try:
            data = json.loads(USER_CONFIG_FILE.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def find_antigravity_exe() -> pathlib.Path:
    cfg = load_user_config()
    custom = cfg.get("antigravity_exe")
    if custom:
        return pathlib.Path(str(custom))
    candidates = [
        LOCALAPPDATA / "Programs" / "Antigravity" / "Antigravity.exe",
        LOCALAPPDATA / "Antigravity" / "Antigravity.exe",
        PROGRAMFILES / "Antigravity" / "Antigravity.exe",
        PROGRAMFILES_X86 / "Antigravity" / "Antigravity.exe",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def get_antigravity_ls_log() -> pathlib.Path:
    return APPDATA / "Antigravity" / "logs" / "language_server.log"


def _run_cmd(args: list[str], timeout: float = 6.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:
        return -1, "", str(exc)


def _run_ps(script: str, timeout: float = 8.0) -> tuple[int, str, str]:
    return _run_cmd(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + script,
        ],
        timeout=timeout,
    )


def _get_running_process_set() -> set[str]:
    rc, out, _ = _run_cmd(["tasklist", "/NH", "/FO", "CSV"], timeout=5.0)
    procs: set[str] = set()
    if rc == 0:
        for line in out.splitlines():
            line = line.strip()
            if line.startswith('"'):
                name = line.split('"', 2)[1].strip().lower()
                if name:
                    procs.add(name)
    return procs


def _check_tcp_listen(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _get_system_proxy() -> tuple[bool, str, str | None, int | None]:
    """Read Windows System Proxy from HKCU (read-only)."""
    proxy_enable = False
    proxy_server = ""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        ) as key:
            try:
                val, _ = winreg.QueryValueEx(key, "ProxyEnable")
                proxy_enable = bool(val)
            except FileNotFoundError:
                pass
            try:
                val, _ = winreg.QueryValueEx(key, "ProxyServer")
                proxy_server = str(val or "").strip()
            except FileNotFoundError:
                pass
    except Exception:
        pass

    host: str | None = None
    port: int | None = None
    if proxy_server:
        candidate = proxy_server
        if "=" in candidate:
            for part in candidate.split(";"):
                if part.lower().startswith("https=") or part.lower().startswith("http="):
                    candidate = part.split("=", 1)[1]
                    break
        candidate = re.sub(r"^https?://", "", candidate, flags=re.I).strip("/")
        if ":" in candidate:
            h, p = candidate.rsplit(":", 1)
            if p.isdigit():
                host, port = h.strip(), int(p)
    return proxy_enable, proxy_server, host, port


def detect_proxy_environment(running_procs: set[str] | None = None) -> dict[str, Any]:
    """Auto-detect active/installed Windows proxy client, helper service, config path, and port."""
    cfg = load_user_config()
    procs = running_procs if running_procs is not None else _get_running_process_set()

    detected_profile = None
    gui_running = False
    core_name = ""

    # 1. Prefer a currently running known client
    for prof in PROXY_CLIENT_PROFILES:
        g_hit = any(p in procs for p in prof["gui_procs"])
        c_hit = next((p for p in prof["core_procs"] if p in procs), "")
        if g_hit or c_hit:
            detected_profile = prof
            gui_running = g_hit
            core_name = c_hit
            break

    # 2. Otherwise check installed known clients (by exe or config existence)
    if detected_profile is None:
        for prof in PROXY_CLIENT_PROFILES:
            if any(p.exists() for p in prof["exes"]) or any(p.exists() for p in prof["configs"]):
                detected_profile = prof
                break

    if not core_name:
        core_name = next((p for p in GENERIC_CORE_PROCS if p in procs), "")

    # Helper service check (when applicable)
    svc_name = ""
    svc_running: bool | None = None
    if detected_profile and detected_profile["services"]:
        for sname in detected_profile["services"]:
            rc_s, out_s, _ = _run_cmd(["sc", "query", sname], timeout=3.5)
            if rc_s == 0:
                svc_name = sname
                svc_running = "RUNNING" in out_s.upper()
                break

    # Locate config.yaml & sqlite db (read-only)
    config_path: pathlib.Path | None = None
    sqlite_path: pathlib.Path | None = None
    if detected_profile:
        for cp in detected_profile["configs"]:
            if cp.exists():
                config_path = cp
                break
        for dp in detected_profile["sqlite_dbs"]:
            if dp.exists():
                sqlite_path = dp
                break

    # Locate client executable for "Open Proxy Client" convenience button
    client_exe: pathlib.Path | None = None
    if cfg.get("proxy_client_exe"):
        cand = pathlib.Path(str(cfg["proxy_client_exe"]))
        if cand.exists():
            client_exe = cand
    if client_exe is None and detected_profile:
        for ep in detected_profile["exes"]:
            if ep.exists():
                client_exe = ep
                break

    # Determine proxy host & port
    proxy_enable, proxy_server, sys_host, sys_port = _get_system_proxy()
    host = str(cfg.get("proxy_host") or sys_host or "127.0.0.1")
    port = int(cfg["proxy_port"]) if cfg.get("proxy_port") else (sys_port or 7890)
    port_ok = _check_tcp_listen(host, port)

    if not port_ok and not cfg.get("proxy_port"):
        for cand_port in COMMON_PROXY_PORTS:
            if cand_port != port and _check_tcp_listen("127.0.0.1", cand_port, timeout=0.45):
                host, port, port_ok = "127.0.0.1", cand_port, True
                break

    return {
        "client_name": detected_profile["name"] if detected_profile else "代理客户端",
        "gui_running": gui_running,
        "core_name": core_name,
        "core_running": bool(core_name),
        "svc_name": svc_name,
        "svc_running": svc_running,
        "config_path": config_path,
        "sqlite_path": sqlite_path,
        "client_exe": client_exe,
        "proxy_enable": proxy_enable,
        "proxy_server": proxy_server,
        "proxy_host": host,
        "proxy_port": port,
        "port_ok": port_ok,
    }


def _read_reg_env(root: int, subkey: str, names: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    try:
        with winreg.OpenKey(root, subkey) as key:
            for name in names:
                try:
                    val, _ = winreg.QueryValueEx(key, name)
                    if str(val).strip():
                        found[name] = str(val).strip()
                except FileNotFoundError:
                    pass
    except Exception:
        pass
    return found


def check_proxy_core(env: dict[str, Any]) -> dict[str, Any]:
    """Check 1: Proxy client/core, helper service, local proxy port, System Proxy, env hygiene."""
    t0 = time.time()
    client = env["client_name"]
    host, port = env["proxy_host"], env["proxy_port"]
    port_ok = env["port_ok"]
    proxy_enable = env["proxy_enable"]
    proxy_server = env["proxy_server"]
    svc_name = env["svc_name"]
    svc_running = env["svc_running"]

    env_names = ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]
    user_env = _read_reg_env(winreg.HKEY_CURRENT_USER, "Environment", env_names)
    sys_env = _read_reg_env(
        winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        env_names,
    )
    stale_env = {**user_env, **sys_env}

    details = [
        f"识别到的代理客户端: {client} ({'运行中' if env['gui_running'] else '未在前台/未运行'})",
        f"代理内核进程: {env['core_name'] if env['core_running'] else '未检测到已知内核进程'}",
        f"本地代理端口 {host}:{port}: {'监听正常' if port_ok else '未监听'}",
        f"Windows 系统代理: {'已开启 (' + proxy_server + ')' if proxy_enable else '未开启'}",
    ]
    if svc_name:
        details.append(f"TUN 后台服务 ({svc_name}): {'Running' if svc_running else 'Stopped / 未运行'}")
    details.append(
        f"系统全局代理环境变量: {'干净无残留' if not stale_env else ', '.join(f'{k}={v}' for k, v in stale_env.items())}"
    )

    if not port_ok and not env["core_running"]:
        status = "fail"
        summary = f"未检测到运行中的代理核心，且本地端口 {host}:{port} 不通"
        advice = f"请先打开 {client} 并开启代理，等待 5~10 秒后再点击「重新体检」。"
    elif not port_ok:
        status = "warn"
        summary = f"代理进程已运行，但本地 HTTP/Mixed 端口 ({host}:{port}) 未监听"
        advice = "如果你仅使用纯 TUN 模式可继续观察下方 TUN 检测项；建议同时开启本地系统代理更稳妥。"
    elif svc_running is False:
        status = "warn"
        summary = f"代理端口 ({host}:{port}) 已通，但 TUN 服务 {svc_name} 未运行"
        advice = f"建议重启 {client} 或重新安装服务模式，确保底层 TUN 虚拟网卡完整生效。"
    elif not proxy_enable:
        status = "warn"
        summary = f"代理端口 ({host}:{port}) 已通，但 Windows 系统代理未开启"
        advice = "如果底层 TUN 正常仍可出网，但推荐同时开启「系统代理」与「TUN」形成双保险。"
    else:
        status = "pass"
        summary = f"{client} 内核与系统代理 ({host}:{port}) 全部在线"
        advice = "代理核心与系统代理状态健康，可以放心使用。"

    return {
        "id": "proxy_core",
        "title": "代理核心与系统代理",
        "icon": "shield",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "client_name": client,
            "proxy_host": host,
            "proxy_port": port,
            "port_ok": port_ok,
            "proxy_enable": proxy_enable,
            "svc_running": svc_running,
            "client_exe_exists": bool(env["client_exe"]),
        },
    }


def _fast_probe_tun_and_routes(tun_keywords: tuple[str, ...]) -> tuple[str, str, str, list[dict[str, Any]], bool]:
    """Ultra-fast language-independent native probe using netsh + route print (<300ms)."""
    nic_name = ""
    nic_status = "Missing"
    nic_desc = ""
    routes: list[dict[str, Any]] = []

    rc_r, out_r, _ = _run_cmd(["route", "print", "0.0.0.0"], timeout=5.0)
    if rc_r != 0 or not out_r:
        return nic_name, nic_status, nic_desc, routes, False

    # Language-independent parsing: match interface list lines & 5-column active default routes
    # (Persistent routes only have 4 columns, so checking len(parts) >= 5 skips them cleanly)
    for line in out_r.splitlines():
        s = line.strip()
        if not s:
            continue
        m_if = re.match(r"^\d+\.\.\.[^.]*\.+\s*(.+)$", s)
        if m_if and not nic_desc:
            desc = m_if.group(1).strip()
            if any(k in desc.lower() for k in tun_keywords):
                nic_desc = desc
            continue
        parts = s.split()
        if (
            len(parts) >= 5
            and parts[0] == "0.0.0.0"
            and parts[1] == "0.0.0.0"
            and parts[4].isdigit()
            and re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", parts[2])
            and re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", parts[3])
        ):
            gw, iface_ip, metric_s = parts[2], parts[3], parts[4]
            is_tun = gw.startswith(("198.18.", "172.19.")) or iface_ip.startswith(("198.18.", "172.19."))
            routes.append(
                {
                    "NextHop": gw,
                    "Alias": "TUN" if is_tun else iface_ip,
                    "RouteMetric": int(metric_s),
                    "IfMetric": 0,
                    "EffMetric": int(metric_s),
                }
            )
    routes.sort(key=lambda r: int(r.get("EffMetric", 99999)))

    # Inspect netsh for friendly interface name & Connected status
    rc_n, out_n, _ = _run_cmd(["netsh", "interface", "show", "interface"], timeout=5.0)
    if rc_n == 0 and out_n:
        for line in out_n.splitlines():
            s = line.strip()
            parts = re.split(r"\s{2,}", s)
            if len(parts) >= 4:
                state_l = parts[1].lower()
                if_name = parts[3].strip()
                if any(k in if_name.lower() for k in tun_keywords):
                    nic_name = if_name
                    is_up = (
                        ("connected" in state_l and "dis" not in state_l)
                        or ("已连接" in parts[1])
                        or ("已連線" in parts[1])
                    )
                    nic_status = "Up" if is_up else parts[1]
                    if nic_status == "Up":
                        break

    # Deduplicate & annotate TUN route alias cleanly
    has_tun_route = any(
        str(r.get("NextHop", "")).startswith(("198.18.", "172.19.")) for r in routes
    )
    if has_tun_route and (nic_desc or nic_name):
        if nic_status == "Missing":
            nic_status = "Up"
        if not nic_name:
            nic_name = nic_desc or "TUN"
        for r in routes:
            if str(r.get("NextHop", "")).startswith(("198.18.", "172.19.")):
                r["Alias"] = nic_name

    return nic_name, nic_status, nic_desc, routes, True


def check_tun_and_config(env: dict[str, Any]) -> dict[str, Any]:
    """Check 2: Real TUN adapter, default route priority, and Clash/Mihomo config flags (read-only)."""
    t0 = time.time()

    mode = "unknown"
    enhanced_mode = "unknown"
    ipv6_on: bool | None = None
    cfg_path: pathlib.Path | None = env.get("config_path")

    if cfg_path and cfg_path.exists():
        try:
            text = cfg_path.read_text(encoding="utf-8", errors="ignore")
            m_mode = re.search(r'^mode:\s*["\']?([a-zA-Z]+)["\']?', text, re.M)
            if m_mode:
                mode = m_mode.group(1).lower()
            m_ipv6 = re.search(r"^ipv6:\s*(true|false)", text, re.M | re.I)
            if m_ipv6:
                ipv6_on = m_ipv6.group(1).lower() == "true"
            m_enh = re.search(r'^\s+enhanced-mode:\s*["\']?([a-zA-Z0-9_-]+)["\']?', text, re.M)
            if m_enh:
                enhanced_mode = m_enh.group(1).lower()
        except Exception:
            pass

    tun_keywords = ("meta", "mihomo", "clash", "cutecloud", "flclash", "verge", "sing", "wintun", "utun", "nyanpasu", "tun")

    # Fast native path (<150ms) to avoid PowerShell CIM cold-start timeouts
    nic_name, nic_status, nic_desc, routes, fast_ok = _fast_probe_tun_and_routes(tun_keywords)
    probe_error = False

    # Fallback to PowerShell only when fast native probe didn't find an active TUN adapter + route
    has_fast_tun = (
        nic_status.lower() == "up"
        and any(str(r.get("NextHop", "")).startswith(("198.18.", "172.19.")) for r in routes)
    )
    if not has_fast_tun:
        ps_code = r"""
$patterns = @('*Meta*','*Mihomo*','*Clash*','*CuteCloud*','*FlClash*','*Verge*','*Sing-Box*','*singbox*','*Wintun*','*utun*','*Nyanpasu*','*v2rayN*')
$nic = Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object {
  $hit = $false
  foreach ($pat in $patterns) {
    if ($_.InterfaceDescription -like $pat -or $_.Name -like $pat) { $hit = $true; break }
  }
  $hit
} | Sort-Object @{Expression={if ($_.Status -eq 'Up') {0} else {1}}} | Select-Object -First 1

$routeObjs = @(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | ForEach-Object {
  $ipif = Get-NetIPInterface -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
  $ifm = 0
  if ($ipif) { $ifm = [int]$ipif.InterfaceMetric }
  $rm = [int]$_.RouteMetric
  [PSCustomObject]@{
    NextHop = [string]$_.NextHop
    Alias = [string]$_.InterfaceAlias
    RouteMetric = $rm
    IfMetric = $ifm
    EffMetric = ($rm + $ifm)
  }
} | Sort-Object EffMetric)

$nicName = ''
$nicStatus = 'Missing'
$nicDesc = ''
if ($nic) {
  $nicName = [string]$nic.Name
  $nicStatus = [string]$nic.Status
  $nicDesc = [string]$nic.InterfaceDescription
}
[PSCustomObject]@{
  NicName = $nicName
  NicStatus = $nicStatus
  NicDesc = $nicDesc
  Routes = $routeObjs
} | ConvertTo-Json -Depth 4 -Compress
"""
        rc, out, _ = _run_ps(ps_code, timeout=18.0)
        if rc == 0 and out.strip():
            try:
                data = json.loads(out.strip())
                nic_name = data.get("NicName", "")
                nic_status = data.get("NicStatus", "Missing")
                nic_desc = data.get("NicDesc", "")
                r_raw = data.get("Routes", [])
                if isinstance(r_raw, dict):
                    routes = [r_raw]
                elif isinstance(r_raw, list):
                    routes = [r for r in r_raw if isinstance(r, dict)]
            except Exception:
                probe_error = not fast_ok
        else:
            probe_error = not fast_ok

    tun_up = nic_status.lower() == "up"
    tun_route = None
    lan_gw = None
    for r in routes:
        nh = str(r.get("NextHop", ""))
        alias_l = str(r.get("Alias", "")).lower()
        is_tun_r = (
            nh.startswith("198.18.")
            or nh.startswith("172.19.")
            or (nic_name and alias_l == nic_name.lower())
            or any(k in alias_l for k in tun_keywords)
        )
        if is_tun_r:
            if tun_route is None:
                tun_route = r
        elif not nh.startswith("26.") and nh not in ("0.0.0.0", ""):
            if lan_gw is None:
                lan_gw = r

    top_is_tun = bool(routes and tun_route and routes[0].get("NextHop") == tun_route.get("NextHop"))

    details = [
        f"TUN 虚拟网卡: {nic_name or '未检测到'} ({nic_status})" + (f" · {nic_desc}" if nic_desc else ""),
        f"出站模式 (mode): {mode.upper() if mode != 'unknown' else '未读取到 Clash 配置（使用系统级检测）'}",
        f"DNS 模式 (enhanced-mode): {enhanced_mode if enhanced_mode != 'unknown' else '未读取到'}",
        f"IPv6 开关: {'关闭 (推荐)' if ipv6_on is False else ('开启' if ipv6_on is True else '未读取到')}",
    ]
    for r in routes[:3]:
        details.append(
            f"默认路由 0.0.0.0/0 → {r.get('NextHop')} ({r.get('Alias')}, 总跃点数={r.get('EffMetric')})"
        )

    if mode == "direct":
        status = "fail"
        summary = "警告：代理客户端当前处于直连 (DIRECT) 模式！"
        advice = "千万不要现在登录！请先在代理客户端把出站模式切回「全局 (Global)」，再重新体检。"
    elif probe_error:
        status = "warn"
        summary = "系统网卡信息查询超时，未能完成 TUN 检测"
        advice = "这可能是系统临时繁忙导致的查询超时，请点击「重新体检」再测一次。"
    elif not tun_up or not tun_route:
        status = "fail"
        summary = "真 TUN 虚拟网卡未生效，存在子进程绕过代理风险"
        advice = f"建议在 {env['client_name']} 中开启 TUN 模式（虚拟网卡），并确认管理员/服务模式正常运行。"
    elif not top_is_tun:
        status = "warn"
        summary = "TUN 已启动，但默认路由优先级未压过物理网卡"
        advice = f"建议重启一下 {env['client_name']} 让 TUN 默认路由重新置顶。"
    elif mode != "unknown" and mode != "global":
        status = "warn"
        summary = f"TUN 正常，但当前为 {mode.upper()} 规则模式而非全局 (GLOBAL)"
        advice = "使用 Antigravity 时推荐切到「全局 (Global)」模式，彻底跳过本地分流 DNS 解析。"
    elif (enhanced_mode != "unknown" and enhanced_mode != "fake-ip") or ipv6_on is True:
        status = "warn"
        summary = "TUN 已就位，但 Fake-IP 或 IPv6 配置略有偏差"
        advice = "推荐保持 Fake-IP 开启且关闭 IPv6，进一步降低 DNS 与地址泄漏风险。"
    else:
        status = "pass"
        mode_tag = " + 全局 (Global) + Fake-IP" if (mode == "global" and enhanced_mode == "fake-ip") else ""
        summary = f"真 TUN ({nic_name}) 路由置顶{mode_tag}"
        advice = "系统级防泄漏护盾已就位，所有底层流量均受 TUN 虚拟网卡接管。"

    return {
        "id": "tun_route",
        "title": "真 TUN 虚拟网卡与全局防漏",
        "icon": "network",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "tun_up": tun_up,
            "tun_name": nic_name,
            "mode": mode,
            "lan_gateway": lan_gw.get("NextHop") if lan_gw else None,
        },
    }


def check_node_and_lan(env: dict[str, Any], lan_gateway: str | None = None) -> dict[str, Any]:
    """Check 3: Active node alignment (if FlClash/CuteCloud DB present) + local LAN/Wi-Fi gateway ping."""
    t0 = time.time()

    global_node = ""
    manual_node = ""
    db_path: pathlib.Path | None = env.get("sqlite_path")
    if db_path and db_path.exists():
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0)
            for row in con.execute("SELECT selected_map FROM profiles"):
                if row and row[0]:
                    sm = json.loads(row[0])
                    if isinstance(sm, dict):
                        global_node = str(sm.get("GLOBAL", ""))
                        manual_node = str(sm.get("手动选择", "") or sm.get("Proxy", "") or sm.get("节点选择", ""))
                        if global_node or manual_node:
                            break
            con.close()
        except Exception:
            pass

    gw_ip = lan_gateway
    if not gw_ip:
        rc_r, out_r, _ = _run_cmd(["route", "print", "0.0.0.0"], timeout=4.0)
        for line in out_r.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                cand = parts[2]
                if not cand.startswith("198.18.") and not cand.startswith("172.19.") and not cand.startswith("26.") and cand != "On-link":
                    gw_ip = cand
                    break

    loss_pct = None
    avg_ms = None
    if gw_ip:
        rc_p, out_p, _ = _run_cmd(["ping", "-n", "4", "-w", "1000", gw_ip], timeout=6.0)
        m_loss = re.search(r"\((\d+)%", out_p)
        if m_loss:
            loss_pct = int(m_loss.group(1))
        m_avg = re.search(r"(?:Average|平均)\s*=\s*(\d+)\s*ms", out_p, re.I)
        if m_avg:
            avg_ms = int(m_avg.group(1))

    nodes_aligned = bool(global_node and manual_node and global_node == manual_node)
    details = []
    if global_node or manual_node:
        details.append(f"GLOBAL 当前节点: {global_node or '未读取到'}")
        details.append(f"手动/策略组节点: {manual_node or '未读取到'}")
        details.append(f"节点组对齐状态: {'已对齐' if nodes_aligned else '未对齐（DNS fallback 与主节点可能不一致）'}")
    else:
        details.append(f"节点名称读取: 当前客户端 ({env['client_name']}) 无公开节点库，以下方出口 IP 实测为准")

    details.append(f"本地物理网关: {gw_ip or '未检测到'}")
    details.append(
        "本地 Wi-Fi / 局域网体检: "
        + (
            f"丢包率 {loss_pct}%，平均延迟 {avg_ms if avg_ms is not None else '-'}ms"
            if loss_pct is not None
            else "未获取到 Ping 数据（网关可能禁 Ping）"
        )
    )

    if loss_pct is not None and loss_pct >= 50:
        status = "fail"
        summary = f"本地网络/Wi-Fi 严重丢包 ({loss_pct}%)！"
        advice = "此时断连不是代理节点的锅，是本地 Wi-Fi 或路由器不稳定，请先重连网络或切换热点。"
    elif loss_pct is not None and loss_pct > 0:
        status = "warn"
        summary = f"本地 Wi-Fi 存在轻微丢包 ({loss_pct}%)，对话可能偶发重试"
        advice = "不影响账号安全，但可能导致偶发 TLS 握手超时或流式中断。"
    elif global_node and manual_node and not nodes_aligned:
        status = "warn"
        summary = f"主节点为「{global_node}」，但策略组仍停留在「{manual_node}」"
        advice = f"建议在 {env['client_name']} 里将「手动选择」也同步切到「{global_node}」，确保 DNS 与主通道一致。"
    else:
        node_label = f"节点「{global_node}」已对齐，" if global_node else ""
        lan_label = f"本地 Wi-Fi 0% 丢包 ({avg_ms if avg_ms is not None else 1}ms)" if loss_pct == 0 else "本地网络正常"
        status = "pass"
        summary = f"{node_label}{lan_label}"
        advice = "本地局域网链路畅通，排查出任何问题都能精准定位到远端节点。"

    return {
        "id": "node_and_lan",
        "title": "节点状态与本地 Wi-Fi 健康",
        "icon": "wifi",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "global_node": global_node,
            "manual_node": manual_node,
            "lan_loss_pct": loss_pct,
            "lan_avg_ms": avg_ms,
        },
    }


def _fetch_cf_trace(opener: urllib.request.OpenerDirector, timeout: float = 7.0) -> dict[str, str]:
    req = urllib.request.Request(
        "https://1.1.1.1/cdn-cgi/trace",
        headers={"User-Agent": "Antigravity-Checker/1.0"},
    )
    with opener.open(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", errors="ignore")
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def _make_opener(proxy_host: str, proxy_port: int, use_proxy: bool) -> urllib.request.OpenerDirector:
    if use_proxy:
        proxy_url = f"http://{proxy_host}:{proxy_port}"
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
        )
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check_ip_and_google_geo(
    proxy_host: str = "127.0.0.1", proxy_port: int = 7890, use_proxy: bool = True
) -> dict[str, Any]:
    """Check 4: Dual-path exit IP consistency (Proxy vs TUN), residential ISP purity, and Google GeoIP (GL)."""
    t0 = time.time()
    opener_main = _make_opener(proxy_host, proxy_port, use_proxy)
    opener_tun = _make_opener(proxy_host, proxy_port, False)

    cf_proxy: dict[str, str] = {}
    cf_tun: dict[str, str] = {}
    cf_proxy_err = ""
    cf_tun_err = ""
    yt_gl: str | None = None
    yt_err = ""
    ip_info: dict[str, Any] = {}

    def task_cf_proxy() -> None:
        nonlocal cf_proxy, cf_proxy_err
        if not use_proxy:
            return
        try:
            cf_proxy = _fetch_cf_trace(opener_main, timeout=7.0)
        except Exception as exc:
            cf_proxy_err = f"{type(exc).__name__}: {exc}"

    def task_cf_tun() -> None:
        nonlocal cf_tun, cf_tun_err
        try:
            cf_tun = _fetch_cf_trace(opener_tun, timeout=7.0)
        except Exception as exc:
            cf_tun_err = f"{type(exc).__name__}: {exc}"

    def task_google_gl() -> None:
        nonlocal yt_gl, yt_err
        try:
            req = urllib.request.Request(
                "https://www.youtube.com/",
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept-Language": "en-US,en;q=0.9",
                },
            )
            with opener_main.open(req, timeout=8.0) as resp:
                html = resp.read(140000).decode("utf-8", errors="ignore")
                m = re.search(r'"GL":"([A-Z]{2})"', html)
                if m:
                    yt_gl = m.group(1)
        except Exception as exc:
            yt_err = f"{type(exc).__name__}: {exc}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(task_cf_proxy), pool.submit(task_cf_tun), pool.submit(task_google_gl)]
        for f in futs:
            f.result()

    exit_ip = cf_proxy.get("ip") or cf_tun.get("ip") or ""
    cf_loc = cf_proxy.get("loc") or cf_tun.get("loc") or ""
    cf_colo = cf_proxy.get("colo") or cf_tun.get("colo") or ""
    tun_ip = cf_tun.get("ip", "")
    tun_loc = cf_tun.get("loc", "")

    if exit_ip:
        try:
            url = (
                f"http://ip-api.com/json/{exit_ip}"
                "?fields=status,country,countryCode,regionName,city,isp,as,proxy,hosting,mobile"
            )
            with opener_main.open(url, timeout=6.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if data.get("status") == "success":
                    ip_info = data
        except Exception:
            pass

    is_proxy_flag = ip_info.get("proxy")
    is_hosting = ip_info.get("hosting")
    isp = ip_info.get("isp", "未知")
    city = ip_info.get("city", "")
    country = ip_info.get("country", "")
    asn = ip_info.get("as", "")

    details = []
    if use_proxy:
        details.append(
            f"代理端口出口 IP: {cf_proxy.get('ip', '失败: ' + cf_proxy_err)} (地区={cf_proxy.get('loc', '-')}, 机房={cf_proxy.get('colo', '-')})"
        )
    details.extend(
        [
            f"纯 TUN 通道出口 IP: {tun_ip or ('失败: ' + cf_tun_err)} (地区={tun_loc or '-'})",
            f"Google 自身识别地区 (GL): {yt_gl or ('未检出: ' + yt_err if yt_err else '未检出')}",
            f"归属与运营商: {country} {city} · {isp} ({asn})" if ip_info else "归属与运营商: 暂未获取到详细信息",
            "IP 属性判定: "
            + (
                "原生家庭住宅 IP (proxy=false, hosting=false)"
                if (is_proxy_flag is False and is_hosting is False)
                else (
                    f"数据中心/代理标记 (proxy={is_proxy_flag}, hosting={is_hosting})"
                    if ip_info
                    else "未知"
                )
            ),
        ]
    )

    if not exit_ip:
        status = "fail"
        summary = "无法获取出口 IP，当前节点已断网或超时"
        advice = "当前节点无法连通外网，请先在代理客户端更换可用节点后再重新体检。"
    elif cf_loc in BLOCKED_REGIONS or tun_loc in BLOCKED_REGIONS or (yt_gl and yt_gl in BLOCKED_REGIONS):
        status = "fail"
        summary = f"高危！出口或 Google 定位落入不支持地区 (CF={cf_loc}, TUN={tun_loc}, Google={yt_gl})"
        advice = "绝对不要现在登录！请排查是否发生直连泄漏或切到了不支持地区（如 CN/HK），更换干净节点后重测。"
    elif not tun_ip:
        status = "fail"
        summary = "代理端口能出网，但纯 TUN 通道无法连通出口"
        advice = "说明 TUN 虚拟网卡未正常接管底层流量，建议重启代理客户端后重新体检。"
    elif yt_gl and cf_loc and yt_gl != cf_loc:
        status = "fail"
        summary = f"地区漂移警报！出口归属 {cf_loc}，但 Google 将其识别为 {yt_gl}"
        advice = "广播 IP 或 Google 地理库漂移极易触发登录 403 或异地定位警告！请立即更换节点后重测。"
    elif use_proxy and tun_ip != cf_proxy.get("ip", tun_ip):
        status = "warn"
        summary = f"代理与 TUN 出口 IP 略有差异 ({cf_proxy.get('ip')} vs {tun_ip})，但地区一致 ({cf_loc})"
        advice = "可能是出口负载均衡池动态切换，建议保持固定单一地区节点。"
    elif is_hosting is True or is_proxy_flag is True:
        status = "warn"
        summary = f"出口 {exit_ip} ({cf_loc}) 连通正常，但被标记为机房/代理 IP"
        advice = "虽可正常连通，但抗风控表现不如原生住宅 ISP 宽带 IP，如有住宅落地节点建议优先使用。"
    else:
        status = "pass"
        summary = f"{exit_ip} · {country or cf_loc} {city} 原生家宽，Google 定位={yt_gl or cf_loc}"
        advice = "出口纯净、代理与 TUN 双通道一致、Google 地区识别零漂移！"

    return {
        "id": "ip_geo",
        "title": "出口纯净度与 Google 地区定位",
        "icon": "globe",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "ip": exit_ip,
            "cf_loc": cf_loc,
            "cf_colo": cf_colo,
            "google_gl": yt_gl,
            "isp": isp,
            "city": city,
            "residential": (is_proxy_flag is False and is_hosting is False) if ip_info else None,
        },
    }


def _probe_http(opener: urllib.request.OpenerDirector, url: str, timeout: float = 8.0) -> dict[str, Any]:
    t0 = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "Antigravity-Checker/1.0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read(400).decode("utf-8", errors="ignore")
            return {"ok": True, "code": resp.status, "ms": int((time.time() - t0) * 1000), "body": body, "error": ""}
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read(400).decode("utf-8", errors="ignore")
        except Exception:
            pass
        return {"ok": True, "code": e.code, "ms": int((time.time() - t0) * 1000), "body": body, "error": ""}
    except Exception as exc:
        return {"ok": False, "code": 0, "ms": int((time.time() - t0) * 1000), "body": "", "error": f"{type(exc).__name__}: {exc}"}


def check_google_endpoints(
    proxy_host: str = "127.0.0.1", proxy_port: int = 7890, use_proxy: bool = True
) -> dict[str, Any]:
    """Check 5: Google Login, OAuth userinfo (expect 401), and Antigravity API (expect 404, NEVER 403)."""
    t0 = time.time()
    opener = _make_opener(proxy_host, proxy_port, use_proxy)

    targets = [
        ("accounts", "Google 登录入口 (accounts.google.com)", "https://accounts.google.com/generate_204", {200, 204, 301, 302}),
        ("userinfo", "OAuth 鉴权接口 (oauth2/v2/userinfo)", "https://www.googleapis.com/oauth2/v2/userinfo", {401}),
        ("cloudcode", "Antigravity 核心接口 (daily-cloudcode-pa)", "https://daily-cloudcode-pa.googleapis.com/", {200, 401, 404}),
    ]

    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        fut_map = {
            pool.submit(_probe_http, opener, url, 8.0): (key, label, expected)
            for key, label, url, expected in targets
        }
        for fut in concurrent.futures.as_completed(fut_map):
            key, label, expected = fut_map[fut]
            res = fut.result()
            res["label"] = label
            res["expected"] = expected
            results[key] = res

    details: list[str] = []
    has_403 = False
    has_timeout_or_err = False
    max_ms = 0

    for key, label, _, expected in targets:
        r = results[key]
        max_ms = max(max_ms, r["ms"])
        code = r["code"]
        body_l = r["body"].lower()
        if code == 403 or "error 403 (forbidden)" in body_l:
            has_403 = True
            details.append(f"❌ {label}: 触发 HTTP 403 Forbidden！({r['ms']}ms)")
        elif not r["ok"]:
            has_timeout_or_err = True
            details.append(f"❌ {label}: 连接失败 ({r['ms']}ms) — {r['error']}")
        elif code in expected:
            note = "（未携带 Token 的正常响应，证明直达接口）" if code == 401 else ("（正常根路径响应，无 403）" if code == 404 else "（畅通）")
            details.append(f"✅ {label}: HTTP {code} ({r['ms']}ms) {note}")
        else:
            has_timeout_or_err = True
            details.append(f"⚠️ {label}: 异常状态码 HTTP {code} ({r['ms']}ms)")

    if has_403:
        status = "fail"
        summary = "拦截！Google 边缘节点返回了 Error 403 (Forbidden)"
        advice = "当前出口 IP 被 Google 边缘防火墙拦截！请先更换其他干净节点后再重新体检，切勿强行登录。"
    elif has_timeout_or_err:
        status = "fail"
        summary = "Antigravity 核心或 OAuth 接口握手超时 / 无法连通"
        advice = "此时启动极易出现 TLS handshake timeout 或 OAuth 授权码兑换失败，建议等待 10 秒重测或切换节点。"
    elif max_ms > 2000:
        status = "warn"
        summary = f"三大核心接口全通且无 403，但延迟偏高 (最慢 {max_ms}ms)"
        advice = "可以登录，但建议留意高峰期可能偶发加载偏慢。"
    else:
        status = "pass"
        summary = f"Google 登录、OAuth 与 Antigravity 核心接口全通无 403 (最慢 {max_ms}ms)"
        advice = "无 403、无握手超时，登录鉴权链路状态极佳！"

    return {
        "id": "google_endpoints",
        "title": "Google 登录与反重力核心接口",
        "icon": "lock",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {"has_403": has_403, "max_ms": max_ms},
    }


def _open_tls_socket(
    proxy_host: str, proxy_port: int, target_host: str, use_proxy: bool, timeout: float = 7.0
) -> tuple[socket.socket, ssl.SSLSocket]:
    ctx = ssl.create_default_context()
    if use_proxy:
        sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
        sock.settimeout(timeout)
        req = f"CONNECT {target_host}:443 HTTP/1.1\r\nHost: {target_host}:443\r\n\r\n".encode("ascii")
        sock.sendall(req)
        resp = sock.recv(1024)
        if b"200" not in resp.split(b"\r\n", 1)[0]:
            sock.close()
            raise RuntimeError(f"Proxy CONNECT refused: {resp[:60]!r}")
        ssock = ctx.wrap_socket(sock, server_hostname=target_host)
        return sock, ssock
    sock = socket.create_connection((target_host, 443), timeout=timeout)
    sock.settimeout(timeout)
    ssock = ctx.wrap_socket(sock, server_hostname=target_host)
    return sock, ssock


def _single_fresh_tls(
    proxy_host: str, proxy_port: int, target_host: str, use_proxy: bool, timeout: float = 7.0
) -> dict[str, Any]:
    t0 = time.time()
    sock = None
    ssock = None
    try:
        sock, ssock = _open_tls_socket(proxy_host, proxy_port, target_host, use_proxy, timeout)
        ms = int((time.time() - t0) * 1000)
        ver = ssock.version() or "TLS"
        return {"ok": True, "ms": ms, "ver": ver, "err": ""}
    except socket.timeout:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "ver": "", "err": "TLS handshake timeout"}
    except EOFError:
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "ver": "", "err": "EOF"}
    except Exception as exc:
        msg = str(exc)
        if "timed out" in msg.lower():
            label = "TLS handshake timeout"
        elif "eof" in msg.lower() or "10054" in msg or "reset" in msg.lower():
            label = "EOF / 连接被中转掐断"
        else:
            label = f"{type(exc).__name__}: {msg}"
        return {"ok": False, "ms": int((time.time() - t0) * 1000), "ver": "", "err": label}
    finally:
        for s in (ssock, sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass


def _keepalive_eof_probe(
    proxy_host: str, proxy_port: int, target_host: str, use_proxy: bool, rounds: int = 3
) -> dict[str, Any]:
    sock = None
    ssock = None
    passed = 0
    err_msg = ""
    latencies: list[int] = []
    try:
        sock, ssock = _open_tls_socket(proxy_host, proxy_port, target_host, use_proxy, timeout=6.0)
        for i in range(rounds):
            if i > 0:
                time.sleep(0.65)
            t1 = time.time()
            http_req = (
                f"HEAD / HTTP/1.1\r\n"
                f"Host: {target_host}\r\n"
                f"Connection: keep-alive\r\n"
                f"User-Agent: Antigravity-Checker/1.0\r\n\r\n"
            ).encode("ascii")
            ssock.sendall(http_req)
            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = ssock.recv(4096)
                if not chunk:
                    raise EOFError("unexpected EOF (长连接被中途掐断)")
                buf += chunk
            first_line = buf.split(b"\r\n", 1)[0].decode("ascii", errors="ignore")
            if "403" in first_line:
                raise RuntimeError("HTTP 403 Forbidden")
            latencies.append(int((time.time() - t1) * 1000))
            passed += 1
    except Exception as exc:
        err_msg = str(exc)
    finally:
        for s in (ssock, sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
    return {"passed": passed, "total": rounds, "latencies": latencies, "err": err_msg}


def check_stability_stress(
    proxy_host: str = "127.0.0.1", proxy_port: int = 7890, use_proxy: bool = True
) -> dict[str, Any]:
    """Check 6: 5x concurrent fresh TLS burst (startup simulation) + Keep-Alive EOF probe."""
    t0 = time.time()
    target = "daily-cloudcode-pa.googleapis.com"

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        futs = [
            pool.submit(_single_fresh_tls, proxy_host, proxy_port, target, use_proxy, 7.0)
            for _ in range(5)
        ]
        burst = [f.result() for f in futs]

    ok_burst = [r for r in burst if r["ok"]]
    avg_tls = int(sum(r["ms"] for r in ok_burst) / len(ok_burst)) if ok_burst else 0
    max_tls = max((r["ms"] for r in ok_burst), default=0)

    ka = _keepalive_eof_probe(proxy_host, proxy_port, target, use_proxy, rounds=3)

    mode_str = f"经代理 {proxy_host}:{proxy_port}" if use_proxy else "经纯 TUN 虚拟网卡"
    details = [
        f"测试路径: {mode_str}",
        f"开机并发压测 (5 路同时 TLS 握手): {len(ok_burst)}/5 成功"
        + (f"，平均 {avg_tls}ms / 最慢 {max_tls}ms" if ok_burst else ""),
    ]
    for idx, r in enumerate(burst, 1):
        if r["ok"]:
            details.append(f"  · 并发 #{idx}: 成功 {r['ms']}ms ({r['ver']})")
        else:
            details.append(f"  · 并发 #{idx}: 失败 ({r['ms']}ms) — {r['err']}")

    if ka["passed"] == ka["total"]:
        details.append(
            f"长连接防 EOF 探测: {ka['passed']}/{ka['total']} 连续保活无断连 ({'/'.join(str(x)+'ms' for x in ka['latencies'])})"
        )
    else:
        details.append(f"❌ 长连接防 EOF 探测: 仅 {ka['passed']}/{ka['total']} 通过 — {ka['err']}")

    if len(ok_burst) <= 3 or ka["passed"] < ka["total"]:
        status = "fail"
        if ka["passed"] < ka["total"]:
            summary = f"警告！检测到长连接中途 EOF 踢断（并发 {len(ok_burst)}/5，保活 {ka['passed']}/{ka['total']}）"
            advice = "当前节点长连接不稳定，登录后容易频繁重试或弹认证！建议更换同地区更稳定的节点再重测。"
        else:
            summary = f"并发握手丢包严重 ({len(ok_burst)}/5)，开机极易触发 TLS handshake timeout"
            advice = "当前节点可能处于高峰拥堵或抖动状态，建议等待 15 秒重测或切换备用节点。"
    elif len(ok_burst) == 4 or max_tls > 2500:
        status = "warn"
        summary = f"线路轻微波动（并发 {len(ok_burst)}/5，最慢 {max_tls}ms，长连接 3/3 正常）"
        advice = "可以启动，如开机瞬间提示 loadCodeAssist 超时，原地等 10~15 秒重试即可。"
    else:
        status = "pass"
        summary = f"并发压测 5/5 全通 (均值 {avg_tls}ms) + 长连接 3/3 零 EOF！"
        advice = "线路抗并发与长连接保活表现优秀，开机秒登、流式对话丝滑不掉线！"

    return {
        "id": "stability_stress",
        "title": "并发握手与防 EOF 长连接压测",
        "icon": "activity",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "burst_ok": len(ok_burst),
            "burst_total": 5,
            "avg_tls_ms": avg_tls,
            "max_tls_ms": max_tls,
            "keepalive_ok": ka["passed"],
            "keepalive_total": ka["total"],
        },
    }


def check_local_audit(proxy_port: int = 7890) -> dict[str, Any]:
    """Check 7: Verify Antigravity pre-launch state (or 0 direct external leaks if running) + read-only log peek."""
    t0 = time.time()
    agy_exe = find_antigravity_exe()
    ls_log = get_antigravity_ls_log()

    ps_code = f"""
$pPort = {int(proxy_port)}
$procs = Get-Process -ErrorAction SilentlyContinue | Where-Object {{ $_.ProcessName -match 'antigravity|language_server' }}
$pids = @($procs | ForEach-Object {{ $_.Id }})
$total = 0; $viaProxy = 0; $viaTun = 0; $directExt = 0; $directList = @()
if ($pids.Count -gt 0) {{
  $conns = Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object {{ $pids -contains $_.OwningProcess -and $_.State -eq 'Established' }}
  foreach ($c in $conns) {{
    $total++
    $ra = [string]$c.RemoteAddress
    if ($ra -eq '127.0.0.1' -and $c.RemotePort -eq $pPort) {{ $viaProxy++ }}
    elseif ($ra -like '198.18.*' -or $ra -like '172.19.*') {{ $viaTun++ }}
    elseif ($ra -notin @('127.0.0.1','::1','0.0.0.0','::') -and $ra -notlike '10.*' -and $ra -notlike '192.168.*') {{
      $directExt++
      $directList += ($ra + ':' + $c.RemotePort)
    }}
  }}
}}
[PSCustomObject]@{{
  Running = ($pids.Count -gt 0)
  ProcCount = $pids.Count
  Total = $total
  ViaProxy = $viaProxy
  ViaTun = $viaTun
  DirectExt = $directExt
  DirectList = $directList
}} | ConvertTo-Json -Compress
"""
    # Fast check via tasklist first; skip slow PowerShell when Antigravity isn't running yet
    running = False
    proc_count = 0
    total = 0
    via_proxy = 0
    via_tun = 0
    direct_ext = 0
    direct_list: list[str] = []

    fast_procs = _get_running_process_set()
    agy_running_fast = any(("antigravity" in p or "language_server" in p) for p in fast_procs)

    if agy_running_fast:
        rc, out, _ = _run_ps(ps_code, timeout=15.0)
        if rc == 0 and out.strip():
            try:
                d = json.loads(out.strip())
                running = bool(d.get("Running"))
                proc_count = int(d.get("ProcCount", 0))
                total = int(d.get("Total", 0))
                via_proxy = int(d.get("ViaProxy", 0))
                via_tun = int(d.get("ViaTun", 0))
                direct_ext = int(d.get("DirectExt", 0))
                dl = d.get("DirectList") or []
                direct_list = [dl] if isinstance(dl, str) else list(dl)
            except Exception:
                running = True

    last_log_note = "暂无历史日志"
    if ls_log.exists():
        try:
            mtime = datetime.datetime.fromtimestamp(ls_log.stat().st_mtime).strftime("%m-%d %H:%M")
            tail = ls_log.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]
            eof_cnt = sum(1 for l in tail if "eof" in l.lower() and "sidecar_manager" not in l)
            to_cnt = sum(1 for l in tail if "tls handshake timeout" in l.lower())
            e403_cnt = sum(1 for l in tail if " 403" in l or "code 403" in l.lower())
            last_log_note = f"上次运行日志 ({mtime} 末 80 行只读参考): 403={e403_cnt} 次 · TLS超时={to_cnt} 次 · EOF={eof_cnt} 次"
        except Exception:
            pass

    details = [
        f"Antigravity 进程状态: {'运行中 (' + str(proc_count) + ' 个进程)' if running else '尚未启动（理想起飞前状态）'}",
        f"程序路径校验: {'已定位（纯只读启动，绝不改动任何文件）' if agy_exe.exists() else '未在默认路径找到 Antigravity.exe（可在 config.json 指定）'}",
    ]
    if running:
        details.append(
            f"活跃连接审计: 总计 {total} 条 · 代理端口 {proxy_port}={via_proxy} 条 · Fake-IP TUN={via_tun} 条 · 外部直连={direct_ext} 条"
        )
        if direct_list:
            details.append("外部直连明细: " + ", ".join(direct_list[:6]))
    details.append(last_log_note)

    if running and direct_ext > 0:
        status = "fail"
        summary = f"警报！检测到运行中的 Antigravity 有 {direct_ext} 条外部直连！"
        advice = "请先彻底关闭 Antigravity，确认系统代理与 TUN 均已生效后再重新打开。"
    elif running:
        status = "pass"
        summary = f"Antigravity 运行中，外部直连 = 0（{via_proxy + via_tun} 条全走代理/TUN）"
        advice = "当前已运行的 Antigravity 连接安全，无直连泄漏。"
    else:
        status = "pass"
        summary = "Antigravity 尚未启动（零提前发包风险，可安全起飞）"
        advice = "体检全绿后点击下方大按钮即可一键拉起 Antigravity！"

    return {
        "id": "local_audit",
        "title": "反重力状态与零泄漏审计",
        "icon": "radar",
        "status": status,
        "summary": summary,
        "advice": advice,
        "latency_ms": int((time.time() - t0) * 1000),
        "details": details,
        "meta": {
            "agy_running": running,
            "agy_exe_exists": agy_exe.exists(),
            "direct_ext": direct_ext,
        },
    }


def compute_verdict(items: list[dict[str, Any]]) -> dict[str, Any]:
    fails = [x for x in items if x["status"] == "fail"]
    warns = [x for x in items if x["status"] == "warn"]

    if fails:
        reasons = [f"【{x['title']}】{x['summary']}" for x in fails]
        return {
            "level": "block",
            "badge": "红灯拦截 · 暂不建议登录",
            "headline": f"发现 {len(fails)} 项阻断/高危问题，建议先处理完再起飞！",
            "action_hint": fails[0]["advice"],
            "reasons": reasons,
            "fail_count": len(fails),
            "warn_count": len(warns),
            "pass_count": len(items) - len(fails) - len(warns),
        }
    if warns:
        reasons = [f"【{x['title']}】{x['summary']}" for x in warns]
        return {
            "level": "caution",
            "badge": "黄灯提醒 · 基本可用",
            "headline": f"核心通道已畅通，但有 {len(warns)} 项小提醒可顺手优化",
            "action_hint": warns[0]["advice"],
            "reasons": reasons,
            "fail_count": 0,
            "warn_count": len(warns),
            "pass_count": len(items) - len(warns),
        }
    return {
        "level": "go",
        "badge": "全绿放行 · 可以安心起飞",
        "headline": "全部 7 项起飞前体检满分通过！无 403、无超时、无 EOF、零泄漏 🐾",
        "action_hint": "现在点击「一键启动 Antigravity」即可安心登录！",
        "reasons": [],
        "fail_count": 0,
        "warn_count": 0,
        "pass_count": len(items),
    }


def run_all_checks(on_item: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Run all 7 diagnostics cleanly in two fast waves and optionally stream each result as it finishes."""
    t_start = time.time()
    results_by_id: dict[str, dict[str, Any]] = {}
    env = detect_proxy_environment()

    def emit(res: dict[str, Any]) -> None:
        results_by_id[res["id"]] = res
        if on_item:
            on_item(res)

    def safe_call(cid: str, title: str, icon: str, fn: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
        try:
            return fn(*args)
        except Exception as exc:
            return {
                "id": cid,
                "title": title,
                "icon": icon,
                "status": "warn",
                "summary": f"本项检测遇到异常：{type(exc).__name__}",
                "advice": "可点击「重新体检」重试一次。",
                "latency_ms": 0,
                "details": [f"{type(exc).__name__}: {exc}"],
                "meta": {},
            }

    # Wave 1: Local proxy core + TUN route + Local audit
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        f_core = pool.submit(safe_call, "proxy_core", "代理核心与系统代理", "shield", check_proxy_core, env)
        f_tun = pool.submit(safe_call, "tun_route", "真 TUN 虚拟网卡与全局防漏", "network", check_tun_and_config, env)
        f_audit = pool.submit(
            safe_call, "local_audit", "反重力状态与零泄漏审计", "radar", check_local_audit, env["proxy_port"]
        )
        for fut in concurrent.futures.as_completed([f_core, f_tun, f_audit]):
            emit(fut.result())

    core_meta = results_by_id["proxy_core"]["meta"]
    tun_meta = results_by_id["tun_route"]["meta"]
    proxy_host = core_meta.get("proxy_host", "127.0.0.1")
    proxy_port = core_meta.get("proxy_port", 7890)
    port_ok = bool(core_meta.get("port_ok"))
    tun_up = bool(tun_meta.get("tun_up"))
    lan_gw = tun_meta.get("lan_gateway")

    # Wave 2: Run remote checks only when proxy port OR real TUN is active (prevents accidental naked probes)
    if port_ok or tun_up:
        use_proxy = port_ok
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            f_node = pool.submit(safe_call, "node_and_lan", "节点状态与本地 Wi-Fi 健康", "wifi", check_node_and_lan, env, lan_gw)
            f_geo = pool.submit(
                safe_call, "ip_geo", "出口纯净度与 Google 地区定位", "globe",
                check_ip_and_google_geo, proxy_host, proxy_port, use_proxy
            )
            f_ep = pool.submit(
                safe_call, "google_endpoints", "Google 登录与反重力核心接口", "lock",
                check_google_endpoints, proxy_host, proxy_port, use_proxy
            )
            f_stress = pool.submit(
                safe_call, "stability_stress", "并发握手与防 EOF 长连接压测", "activity",
                check_stability_stress, proxy_host, proxy_port, use_proxy
            )
            for fut in concurrent.futures.as_completed([f_node, f_geo, f_ep, f_stress]):
                emit(fut.result())
    else:
        emit(safe_call("node_and_lan", "节点状态与本地 Wi-Fi 健康", "wifi", check_node_and_lan, env, lan_gw))
        for cid, title, icon in [
            ("ip_geo", "出口纯净度与 Google 地区定位", "globe"),
            ("google_endpoints", "Google 登录与反重力核心接口", "lock"),
            ("stability_stress", "并发握手与防 EOF 长连接压测", "activity"),
        ]:
            emit(
                {
                    "id": cid,
                    "title": title,
                    "icon": icon,
                    "status": "fail",
                    "summary": "代理端口与 TUN 均未就绪，已跳过远端测试（防止裸连）",
                    "advice": f"请先启动 {env['client_name']} 并开启代理/TUN，等待 5 秒后点击「重新体检」。",
                    "latency_ms": 0,
                    "details": ["本地代理与虚拟网卡均未激活，安全起见不发起直连探测。"],
                    "meta": {},
                }
            )

    order = [
        "proxy_core",
        "tun_route",
        "node_and_lan",
        "ip_geo",
        "google_endpoints",
        "stability_stress",
        "local_audit",
    ]
    ordered_items = [results_by_id[k] for k in order if k in results_by_id]
    verdict = compute_verdict(ordered_items)

    return {
        "checked_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_ms": int((time.time() - t_start) * 1000),
        "verdict": verdict,
        "items": ordered_items,
        "client": {
            "name": env["client_name"],
            "exe_exists": bool(env["client_exe"]),
            "antigravity_exists": find_antigravity_exe().exists(),
        },
    }


if __name__ == "__main__":
    report = run_all_checks()
    print(json.dumps(report, ensure_ascii=False, indent=2))
