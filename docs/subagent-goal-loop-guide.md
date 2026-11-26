# 主代理/子代理 + Goal + Loop 使用指南

这套组合拳让你可以：**设定一个目标 → 自动循环 → 子代理干活 → 主代理验收点评 → 直到完成**。

## 一、日常使用（手动模式）

在 pi 会话中直接说自然语言：

```text
用 worker 子代理实现登录模块
用 reviewer 审查刚才 worker 的改动
验收刚才的改动，点评质量，不合格就派 worker 返工
```

主代理（glm-5.2）会自动调用 `subagent` 工具，用 flash 模型启动子代理干活，然后亲自验收。

## 二、Goal 模式（自动干到完成）

`/goal` 是 @narumitw/pi-goal 扩展（已安装）。适合"一个目标，干到底"：

```text
/goal 实现登录模块，包括：表单校验、JWT 签发、错误处理、单元测试
```

启动后 pi 会自动**持续工作直到目标完成**，无需你干预。它会：
- 自动续跑（agent 闲置就继续推）
- 用 `goal_complete` 显式宣告完成
- 遇真阻塞用 `goal_blocked` 停下

**配合子代理**：在目标里明确说用子代理干活：

```text
/goal 重构 api_manager.py：用 worker 子代理做实现，用 reviewer 审查，你（主代理）最后验收点评，不合格就让 worker 返工，直到全部通过
```

## 三、Loop 模式（固定迭代/流水线）

`/loop` 是 pi-agent-loop 扩展（已安装）。三种模式：

| 命令 | 用途 |
|------|------|
| `/loop goal <描述>` | 循环直到 LLM 宣布目标达成 |
| `/loop passes <N> <任务>` | 固定跑 N 轮 |
| `/loop pipeline <阶段1\|阶段2\|阶段3> <目标>` | 按阶段流水线推进 |

**和 goal 区别**：loop 更强调"迭代"，每轮调用 `loop_control` 汇报进度；goal 是"干完为止"。

**配合子代理的 pipeline 示例**：

```text
/loop pipeline 设计|实现|审查|验收 给统计页加周报导出功能
```

每轮主代理可委派子代理：
- **设计**：planner 子代理出方案
- **实现**：worker 子代理写代码
- **审查**：reviewer 子代理查问题
- **验收**：主代理（glm-5.2）亲自把关，不行就回上一阶段

## 四、推荐：Goal + 子代理监督流程

最推荐的组合（"监工"模式）：

```text
/goal
目标：为统计页新增「导出周报 CSV」功能
流程：
1. 用 scout 子代理侦察现有统计页数据结构
2. 用 planner 子代理制定实现方案
3. 用 worker 子代理实现
4. 用 reviewer 子代理审查
5. 你亲自验收：检查代码质量、运行测试验证
6. 任何一步不过，让 worker 返工，循环直到通过
验收标准：功能可用、测试通过、代码整洁
```

## 五、成本控制要点

- **子代理全部用 flash**（便宜快速）— 侦察/规划/实现/审查都省钱
- **只有最终验收/点评用 glm-5.2**（贵但关键）
- 不要每个子任务都让主代理亲自做，只做"监工"

## 六、紧急控制

| 操作 | 效果 |
|------|------|
| `Ctrl+C` | 停止当前 turn |
| `Ctrl+Shift+X` | 紧急停止 loop |
| `/goal pause` | 暂停 goal |
| `/goal clear` | 清除 goal |
| `/loop-stop` | 停止 loop |

## 七、验证当前配置

```bash
# 查看主代理默认模型（应为 基元律动/glm-5.2）
pi --list-models | grep 基元律动

# 查看已安装 agent 文件
ls ~/.pi/agent/agents/
```

## 注意事项

- goal/loop 会持续消耗 token，留意用量
- 子代理输出会回到主代理上下文，太长可用 plan-mode 等控制
- 修改 agent 配置（~/.pi/agent/agents/*.md）即时生效，无需重启
- 换模型：改 `~/.pi/agent/settings.json`（主代理）或 agent 文件 `model:`（子代理）
