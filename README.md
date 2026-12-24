# 🐾 Antigravity-Checker

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-blueviolet?style=flat-square)](https://github.com/)
[![Python](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20Deps)-3776AB?style=flat-square)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-34d399?style=flat-square)](LICENSE)
[![Read-Only](https://img.shields.io/badge/Safety-100%25%20Read--Only-10b981?style=flat-square)](#-安全与隐私承诺)

**Antigravity-Checker** 是一款专为 **Google Antigravity** Windows 用户打造的**轻量级桌面起飞前可视化体检启动器**。  
在打开或登录 Antigravity **之前**，自动用 5 秒钟完成 7 项网络与防泄漏体检，提前拦截 **HTTP 403 Forbidden**、**Google 地区漂移**、**`TLS handshake timeout`**、**长连接 `EOF` 断连** 与 **TUN 未生效** 等常见踩坑，确认全绿后再一键启动 Antigravity！

## 🖼️ 界面预览（已开启「隐藏 IP」隐私模式）

<p align="center">
  <img src="assets/preview.jpg" alt="Antigravity-Checker 界面预览" width="900" />
</p>

---

## ✨ 核心特性

- **⚡ 零第三方依赖**：纯 Python 标准库 + 系统自带 Edge/Chrome 独立应用窗口（`--app`），无需 `pip install`，不装 Electron，双击无黑框秒开，关窗自动退出不常驻内存。
- **🔒 100% 纯只读安全**：**绝不修改** Antigravity 任何安装目录、配置或数据文件，也不改 Windows 注册表/环境变量。
- **🙈 一键隐藏 IP（截图隐私模式）**：右上角内置 **「隐藏 IP」** 开关，实时脱敏界面中的所有公网/局域网/代理/网关 IP 信息并自动记住偏好，截图发帖或反馈零隐私顾虑。
- **🧭 通用 Windows 代理兼容**：自动识别主流代理客户端与任意 TUN 虚拟网卡，开箱即用：
  - **Clash Verge Rev** / **FlClash** / **Mihomo Party** / **Clash Nyanpasu** / **CuteCloud** / **v2rayN** / **sing-box** / 任意标准 HTTP/Mixed 代理 + Wintun/Meta TUN。
- **🚦 红 / 黄 / 绿三色起飞判定**：
  - 🟢 **绿灯放行**：7 项全过，直接点 **「🚀 一键启动 Antigravity」** 并自动关闭体检窗；
  - 🟡 **黄灯提醒**：核心可通但有小项建议优化（如规则模式 / 节点组未对齐 / 机房 IP）；
  - 🔴 **红灯拦截**：默认锁定启动按钮防止误登，并给出清晰原因与修复建议。

---

## 🔍 7 项起飞前体检一览

| # | 检查项 | 提前拦截的问题 |
|---|---|---|
| 1 | **代理核心与系统代理** | 代理未开、端口未监听、TUN 后台服务停止、遗留死端口环境变量 |
| 2 | **真 TUN 虚拟网卡与全局防漏** | 假开启 TUN、默认路由未置顶、误切 `DIRECT` 直连、IPv6/Fake-IP 偏差 |
| 3 | **节点状态与本地 Wi-Fi 健康** | 策略组节点未对齐、区分「本地 Wi-Fi 丢包」还是「远端节点抽风」 |
| 4 | **出口纯净度与 Google 地区定位** | 代理/TUN 双通道出口一致校验、原生家宽 vs 机房识别、**Google `GL` 地区漂移警报** |
| 5 | **Google 登录与反重力核心接口** | 提前探测 `accounts.google.com`、`oauth2/v2/userinfo` (`401`)、`daily-cloudcode-pa.googleapis.com` (`404`)，专拦 **`Error 403`** |
| 6 | **并发握手与防 EOF 长连接压测** | **5 路并发全新 TLS 握手**（模拟开机突发）+ **3 轮 Keep-Alive 保活探测**（提前抓 `TLS handshake timeout` 与中转 `EOF` 踢断） |
| 7 | **反重力状态与零泄漏审计** | 确认未启动零提前发包风险，或审计已运行 Antigravity 进程外部直连是否为 `0` |

---

## 🚀 快速开始

### 前置要求
- Windows 10 / 11
- Python 3.10+（仅使用标准库，无需安装任何第三方包）
- Microsoft Edge（Windows 自带）或 Google Chrome

### 1. 下载代码
```powershell
git clone https://github.com/zekia0104/antifravity-Checker.git
cd antifravity-Checker
```

### 2. 直接运行
- **无黑框桌面窗口模式**：直接双击 `launch.vbs`
- **终端调试模式**：双击 `launch.bat` 或运行 `python server.py`

### 3. 一键创建桌面快捷方式（推荐）
在项目目录下运行 PowerShell 脚本，即可在桌面生成 **`Antigravity-Checker`** 图标：
```powershell
powershell -ExecutionPolicy Bypass -File .\create_shortcut.ps1
```
以后每次准备用 Antigravity 之前，双击桌面上的 **`Antigravity-Checker`**，全绿再一键启动即可！

### 4. 可选自定义配置
如果你把 Antigravity 或代理客户端装在了自定义路径，或者使用了非默认代理端口：
1. 复制 `config.example.json` 为 `config.json`；
2. 填写自己的路径或端口即可（`config.json` 已加入 `.gitignore`，不会被提交）。

---

## 🔒 安全与隐私承诺

1. **绝不改动 Antigravity**：仅在点击「一键启动」时调用系统标准方式启动 `Antigravity.exe`，零文件写入、零注入、零 Hook。
2. **绝不触碰隐私凭据**：不读取也不展示任何订阅链接、账号密码、邮箱或服务器域名；所有对 Google 接口的连通性探测均为匿名无状态请求，绝不携带登录 Cookie 或 Token。
3. **仅监听本机回环**：内置微型后端严格绑定 `127.0.0.1` 随机端口，关闭窗口后心跳守护会自动结束进程。

---

## 📁 项目结构

```text
Antigravity-Checker/
├── assets/
│   └── preview.jpg       # README 实机预览图（已开启隐藏 IP 模式）
├── checks.py             # 7 项只读诊断、Google 定位与并发 TLS/EOF 压测引擎
├── server.py             # 127.0.0.1 本地微型服务、SSE 实时流与自动退出守护
├── index.html            # 暗紫星海风可视化仪表盘（含一键隐藏 IP 隐私模式）
├── launch.vbs            # Windows 无黑框静默启动器
├── launch.bat            # 终端调试启动脚本
├── create_shortcut.ps1   # 一键创建 Antigravity-Checker 桌面快捷方式
├── config.example.json   # 可选自定义路径/端口配置模板
├── LICENSE               # MIT 开源协议
└── README.md
```

---

## 📄 License

本项目基于 [MIT License](LICENSE) 开源，欢迎提 Issue 或 PR 一起完善！
