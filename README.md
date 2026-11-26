# pi Manager

<div align="center">

桌面端 π 管理工具 — 配置 API、浏览会话、统计用量

[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?logo=python&logoColor=white)](https://python.org)
[![Platform](https://img.shields.io/badge/Windows%20%7C%20macOS-supported-22c55e?logo=windows&logoColor=white)]()
[![License](https://img.shields.io/badge/License-MIT-eab308?logo=opensourceinitiative&logoColor=white)](LICENSE)
[![Framework](https://img.shields.io/badge/UI-CustomTkinter-6366f1)](https://customtkinter.tomschimansky.com/)

</div>

---

## 功能

| 模块 | 说明 |
|------|------|
| 🏠 **首页** | 用量概览、快捷操作入口 |
| 🔌 **API 管理** | 提供商 CRUD、模型管理、远端 `/models` 拉取、批量导入导出 |
| 📊 **统计** | 请求量柱状图、日趋势折线图、最近会话表 |
| 💬 **会话** | 查看/删除/导出聊天记录、批量操作、关键词搜索 |
| 📦 **扩展包** | 管理 `settings.json` 中的 packages |
| 💻 **设备** | 本机 IP、macOS/Windows 版本、pi 路径信息、右键复制 |

## 截图

> 现代深色主题 · 中文界面 · 蓝色强调色

<p align="center">
  <em>（截图待补充 — 运行后截图放入仓库即可）</em>
</p>

## 快速开始

### 环境要求

- Python **3.10+**
- **tkinter**（Windows 自带；macOS 需额外安装）

```bash
# macOS 安装 tkinter
brew install python-tk
```

### 安装依赖

```bash
pip install -r requirements.txt
```

### 运行

**Windows**

```bat
scripts\win\run.cmd
```

**macOS**

```bash
chmod +x scripts/mac/run.sh
./scripts/mac/run.sh
```

## 打包

### Windows → `.exe`

```bat
scripts\win\package.cmd
```

输出：`dist/pi-Manager.exe`

### macOS → `.app`

```bash
chmod +x scripts/mac/package.sh
./scripts/mac/package.sh
```

输出：`dist/pi-Manager.app`

若被系统拦截：

```bash
xattr -dr com.apple.quarantine dist/pi-Manager.app
```

## 项目结构

```
pi-api-manager/
├── main.py                  # 主窗口、侧边栏、标签页路由
├── pages.py                 # 6 个页面 UI（首页/API/统计/会话/扩展/设备）
├── dialogs.py               # 弹窗（提供商管理、模型对比、批量操作）
├── ui_theme.py              # 自定义组件（Card、DataTable、SoftButton 等）
├── api_manager.py           # models.json 读写 + 远端模型拉取
├── session_manager.py       # 聊天会话 JSONL 解析
├── extension_manager.py     # 扩展包 / 压缩设置管理
├── stats.py                 # 统计引擎（用量汇总、趋势、排行榜）
├── pi_paths.py              # 自动发现 ~/.pi/agent 路径
├── platform_util.py         # 跨平台终端启动、文件操作
├── requirements.txt         # Python 依赖
└── scripts/
    ├── win/                 # Windows 运行/打包脚本
    └── mac/                 # macOS 运行/打包脚本
```

## 配置路径

| 路径 | 用途 |
|------|------|
| `~/.pi/agent/models.json` | 提供商与模型 |
| `~/.pi/agent/settings.json` | 默认模型、扩展包、压缩设置 |
| `~/.pi/agent/sessions/` | 聊天会话历史 |

## 许可证

[MIT](LICENSE)