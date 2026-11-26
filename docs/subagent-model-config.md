# 主代理 / 子代理模型分工配置

本目录记录了 pi 的"监工 + 工人"模型分工配置方式。

## 核心思路

| 角色 | 用途 | 模型 |
|------|------|------|
| **主代理（监工）** | 验收、点评、最终决策 | `基元律动/glm-5.2`（最强） |
| **子代理 worker** | 实际干活（编码/实现） | `基元律动/deepseek-v4-flash-0731`（便宜快速） |
| **子代理 reviewer** | 中间代码审查 | `基元律动/deepseek-v4-flash-0731` |
| **子代理 scout** | 只读侦察/找信息 | `基元律动/deepseek-v4-flash-0731` |
| **子代理 planner** | 制定实现计划 | `基元律动/deepseek-v4-flash-0731` |

## 配置文件位置

- **主代理模型**：`~/.pi/agent/settings.json` 的 `defaultProvider` + `defaultModel`
- **子代理模型**：`~/.pi/agent/agents/*.md` 的 frontmatter `model:` 字段

## 子代理文件格式

每个 agent 是一个 markdown 文件，带 YAML frontmatter：

```markdown
---
name: worker
description: 通用执行工人子代理
model: 基元律动/deepseek-v4-flash-0731
tools: read, grep, find, ls, bash, write, replace
---

你的系统提示词...
```

- `name`（必填）：agent 名称，与内置 agent 同名会覆盖
- `description`（必填）：agent 描述
- `model`（可选）：`provider/model` 或纯 model id，不填则继承主代理模型
- `tools`（可选）：允许的工具列表
- `thinkingLevel`（可选）：`off`~`max`
- `timeoutMs`（可选）：超时毫秒

## 依赖扩展

需要安装 `@narumitw/pi-subagents`：

```bash
pi install npm:@narumitw/pi-subagents
```

## 常用流程

在 pi 会话中直接说：

- 「用 worker 实现 XX」→ 便宜模型干活
- 「用 reviewer 审查刚改的代码」→ 便宜模型审查
- 「验收一下刚才的改动，点评质量」→ 主代理（glm-5.2）亲自验收点评

## 备份

settings.json 修改前已备份到 `~/.pi/agent/settings.json.bak`。
