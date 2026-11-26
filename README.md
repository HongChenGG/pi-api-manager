# pi Manager

<div align="center">

**桌面端 π 配置管理工具** — 管理提供商与模型、浏览聊天上下文、统计 Token 用量

[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?logo=python&logoColor=white)](https://python.org)
[![UI](https://img.shields.io/badge/UI-CustomTkinter-6366f1)](https://customtkinter.tomschimansky.com/)
[![Platform](https://img.shields.io/badge/Windows%20%7C%20macOS-supported-22c55e)]()
[![License](https://img.shields.io/badge/License-MIT-eab308)](LICENSE)

</div>

---

## 这是什么

`pi` 是一个本地 AI 编码 agent，配置散落在 `~/.pi/agent/` 下的几个 JSON 文件里，会话记录是几十上百个 JSONL。
**pi Manager** 把这些东西收进一个桌面窗口：改模型、换密钥、看花了多少 token、翻历史对话、清理会话、配置子代理。

纯 Python + Tkinter 实现，无 Electron、无浏览器内核，启动快、内存小。

## 截图

| 概览 | API 管理 |
|---|---|
| ![概览](docs/screenshots/home.png) | ![API 管理](docs/screenshots/api.png) |

| 聊天上下文 | 用量统计 |
|---|---|
| ![聊天上下文](docs/screenshots/context.png) | ![用量统计](docs/screenshots/stats.png) |

| 批量导入模型 | 子代理 |
|---|---|
| ![批量导入模型](docs/screenshots/model-picker.png) | ![子代理](docs/screenshots/subagent.png) |

## 功能

| 模块 | 说明 |
|------|------|
| 🏠 **概览** | KPI 卡片、快捷入口、当前生效配置一目了然 |
| 🔌 **API 管理** | 提供商增删改、模型增删、远端 `/models` 拉取、**批量导入（多选 / 搜索 / 全选反选）**、导出导入、模型对比、连通性测速 |
| 🖼 **图片能力标记** | 模型可标记 vision 支持，写入 `compat.supportsImages`，导出给 pi 使用 |
| 💬 **聊天上下文** | 会话列表、关键词搜索、预览、别名、导出 Markdown、会话对比、批量删除、在对应目录直接 `pi` 续聊 |
| 📊 **用量统计** | 请求量、Token 总量、每日趋势、提供商 / 模型排行、错误率 |
| 📦 **依赖包** | 管理 `settings.json` 中的 packages，一键安装 / 卸载 |
| 💻 **设备信息** | 系统版本、本机 IP、pi 路径、终端环境诊断 |
| 🤖 **子代理** | 主代理 / 子代理的模型配置，自动生成 agent markdown |
| ⚙️ **设置** | 默认模型、thinking level、上下文压缩阈值、重试参数、备份恢复、主题切换 |

## 本次重构做了什么

这是一次完整的 **BUG 修复 + 界面重做**，不是换皮：

**界面**
- 全新设计系统：统一色板（深色/浅色两套）、8pt 间距网格、四级字号、圆角与描边规范
- 侧边栏改为分组导航（工作区 / 工具 / 系统）+ Segoe MDL2 图标 + 激活态高亮条
- 新增组件：`PageHeader`、`SectionHeader`、`StatCard`、`ActionCard`、`Badge`、`EmptyState`、`Toast`（带图标与淡入淡出）
- 表格重做：表头分层、斑马纹、鼠标悬停高亮、列宽随窗口自适应、空数据占位
- 窗口尺寸按屏幕工作区自适应并 clamp，修复 150% DPI / 多屏下窗口跑到屏幕外的问题

**功能**
- 模型导入改为真正的**批量选择**：多选、搜索过滤、全选/反选、双击切换，一次写入
- 模型支持**图片输入能力**标记（`compat.supportsImages` / `input: ["text","image"]`），并对 gemini / claude / gpt-4o 等自动预判
- 快捷键：`Ctrl/Cmd+1..8` 切页、`Ctrl+F` 搜索、`Ctrl+R` 刷新、`Ctrl+N` 新建提供商、`Ctrl+B` 备份、`Esc` 关闭弹窗

**稳定性**
- 所有后台线程的 UI 回调改为队列投递（`post_ui`），修掉 `main thread is not in main loop` 崩溃
- 配置文件改为**原子写**（tmp → fsync → replace），并加写前备份
- `models.json` / `settings.json` 读取失败时**禁止写入**，不再出现"一次保存清空全部提供商"
- 页面构建失败不再静默吞掉异常，而是显示错误原因 + 重试按钮
- 修复窗口失焦再回来后输入框无法输入的问题（焦点恢复 + 模态 grab 释放）
- 修复会话列表缓存不刷新、会话时间显示 UTC 偏差、删除会话残留副本等问题

详见 [CHANGELOG.md](CHANGELOG.md)。

## 快速开始

### 环境要求

- Python **3.10+**
- Tkinter（Windows 自带；macOS 需 `brew install python-tk`）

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

| 目标 | 命令 | 产物 |
|---|---|---|
| Windows | `scripts\win\package.cmd` | `dist\pi-Manager.exe` |
| macOS | `./scripts/mac/package.sh` | `dist/pi-Manager.app` |

## 项目结构

```
pi-api-manager/
├── main.py                # 主窗口、侧边栏、页面路由、快捷键
├── pages.py               # 8 个页面（概览/API/上下文/统计/依赖/设备/子代理/设置）
├── dialogs.py             # 弹窗（提供商管理、模型对比等）
├── ui_theme.py            # 设计系统：色板、字体、图标、基础组件、Toast、弹窗
├── nav_button.py          # 侧边栏导航项
├── api_manager.py         # models.json 读写、远端模型拉取、图片能力
├── session_manager.py     # 会话 JSONL 解析、别名、导入导出
├── extension_manager.py   # packages / 压缩 / 重试设置
├── stats.py               # 用量聚合、趋势、排行
├── pi_paths.py            # 自动发现 ~/.pi 路径
└── scripts/               # win / mac 运行与打包脚本
```

## 配置路径

| 路径 | 用途 |
|------|------|
| `~/.pi/agent/models.json` | 提供商与模型（含 API Key） |
| `~/.pi/agent/settings.json` | 默认模型、扩展包、压缩与重试设置 |
| `~/.pi/agent/sessions/` | 聊天会话历史（JSONL） |

> 所有写入都是原子的，并保留 `.bak` 备份；文件损坏时程序拒绝写入而不是覆盖。

## 许可证

[MIT](LICENSE)
