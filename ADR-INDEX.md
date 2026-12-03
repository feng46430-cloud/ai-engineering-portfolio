# 跨项目架构决策索引（ADR Index · 共 23 条）

> 本页汇总分散在 2 个公开仓里的核心架构决策（Architecture Decision Records），按主题分类，只留一句话取舍与实测结果，正文细节直接链回原仓库文档与踩坑笔记。

- **出处项目**：[`starlight-market-ai-npc-blueprint`](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)（13 条）· [`ai-engineering-portfolio`](./README.md)（10 条）
- **关联仓库**：[`agent-governance-kit`（规则检查与跨模型审校工具包）](https://github.com/feng46430-cloud/agent-governance-kit) · [`ai-field-notes`（工程踩坑笔记）](https://github.com/feng46430-cloud/ai-field-notes)

---

## 一、把规则和秘密管在代码里（4 条）

| 编号与主题 | 一句话取舍与实测 | 原文与笔记 |
| :--- | :--- | :--- |
| **SL-ADR-01** · 把算账和底牌移出提示词 | 盈亏交给 `MarketEngine` 算，条件未到时底牌 0 字节进上下文，输出前用规则拦乱编数字和姓氏 | [SL ADR-01](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) |
| **SL-ADR-05** · 用 3 类意图分类替代硬编码词表 | 废掉词表匹配和容易乱答“是”的布尔判断，改用 `temperature=0` 的 3 类分类驱动状态机 | [SL ADR-05](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) |
| **SL-ADR-06** · 动态检测新出现的底牌片段 | 删掉写死的敏感词表，改成对比底牌连续 4 字或 `>=5` 组 2 字片段（放行玩家原话） | [SL ADR-06](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 16](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/16-when-ai-fixes-create-silent-regressions.md) |
| **MA-ADR-001** · 调度代码与 Agent 视野分开 | 代码管流程和回滚，Agent 只看白名单裁剪后的局部内容，禁止同一模型自写自审 | [01 ADR-001](./01-multi-agent-orchestrator/adr-highlights.md) · [Note 04](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/04-readonly-reviewer-and-whack-a-mole-rules.md) |

---

## 二、记忆管理、状态组织与自然说话（7 条）

| 编号与主题 | 一句话取舍与实测 | 原文与笔记 |
| :--- | :--- | :--- |
| **SL-ADR-04** · 删掉长篇演法规则，放开自然说话 | 砍掉几百字正反教条，只留 3 行客观事实说明，回归 `P50 665ms`、消掉公文腔 | [SL ADR-04](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) |
| **SL-ADR-07** · 限制记忆图谱容量防越聊越贵 | 单节点最多挂 4 个子节点，冷数据自动淘汰，百轮对话每轮注入稳在 `~293 tok` | [SL ADR-07](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) |
| **SL-ADR-08** · 开局绑定玩家名字，不教模型演戏 | 开局定死玩家名防角色名字串线，代码拦截教模型演戏的指令，后续匿名剧情归入统一图谱 | [SL ADR-08](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) |
| **SL-ADR-10** · 改用标准多轮消息数组 | 不再把历史对话拼成一大段 `user` 文本，切回标准 `[system, user, assistant]` 防复读 | [SL ADR-10](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 17](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/17-gbnf-json-mask-crushes-8b-expression.md) |
| **SL-ADR-11** · 台词端去掉强制 JSON 格式 | 只在意图分类保留严格 JSON，台词放开自然说话后达标率 `25%→95%`（`N=20`），首字 `65.8ms` | [SL ADR-11](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 17](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/17-gbnf-json-mask-crushes-8b-expression.md) |
| **SL-ADR-12** · 公开线索与核心底牌分两层给 | 新增模糊试探分支和公开线索层，有理有据回应 `5%→70%`；离线分类耗时 `13–18.5ms` | [SL ADR-12](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 20](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/20-tiered-fog-and-oid-gate-flywheel-probe.md) |
| **SL-ADR-13** · 记忆按来源防篡改、过期过滤与按需加载 | 按来源权威度防篡改、按 `valid_until` 过滤旧事实、冷记忆按需换入（`N=60` 离线校验） | [SL 记忆参考脚本](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/bench_memory_supersession_and_metaphor.py) · [Note 06](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/06-long-context-three-degradations.md) |

---

## 三、显存、延迟与缓存成本（3 条）

| 编号与主题 | 一句话取舍与实测 | 原文与笔记 |
| :--- | :--- | :--- |
| **SL-ADR-02** · 单卡跑一个 `Qwen3-8B` 按需切换 | 不常驻 4 个服务端口，显存 `9.30→5.22 GiB`，短局 `¥0.0055`，百轮省本 `76.5%–80.8%` | [SL ADR-02](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) |
| **SL-ADR-03** · 放弃用检索精排模型兼做风控 | `bge-reranker` 对行业黑话离误杀线仅差 `0.0356`，线上改用专门的安全分类模型 | [SL ADR-03](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [Note 03](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/03-anti-sycophancy-and-search-before-build.md) |
| **MA-ADR-004** · 静态规则放前面保住 Prefix Cache | 固定规则置顶、动态状态放末尾保护 KV Cache，工具定义单算防挤占注意力 | [01 ADR-004](./01-multi-agent-orchestrator/adr-highlights.md) · [Note 10](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/10-multi-agent-writing-four-antipatterns.md) |

---

## 四、评测防虚高、测试沙盒与抽卡概率（5 条）

| 编号与主题 | 一句话取舍与实测 | 原文与笔记 |
| :--- | :--- | :--- |
| **MA-ADR-003** · 用 3–5 轮滑动窗口看对话趋势 | 不卡死单轮指标，改看 3–5 轮整体趋势，同时防过度迎合和过度抬杠两种跑偏 | [01 ADR-003](./01-multi-agent-orchestrator/adr-highlights.md) · [Note 07](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/07-over-mechanized-checklist-backfire.md) |
| **EV-ADR-01** · 拆开统计口径并先人工盲标摸底 | 分开统计“塞进提示词”和“说出来”，`N=21` 试点未达 70% 自动 `BLOCK_EXPANSION` 停手 | [03 校准实录](./03-deterministic-guardrails/human-vs-ai-sparring-playbook.md) · [02 校准试点](./02-ai-eval-and-simulation/judge-calibration-pilot/) · [Note 01](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/01-fake-98pct-eval-and-injection-vs-expression.md) |
| **EV-ADR-02** · 整盒保底加洗牌修抽卡漏洞 | 整盒保底 + Fisher-Yates 洗牌 + 掉率补偿 + `1/1` 唯一锁，5,000 盒空盒 `0%`、期望 `1.10` | [02 README](./02-ai-eval-and-simulation/README.md) · [仿真脚本](./02-ai-eval-and-simulation/demo-simulation/run_gacha_box_sim.py) |
| **EV-ADR-03** · 用 Mock-MCP 沙盒自动跑 6 个定点回归 | JSON-RPC 2.0 模拟“存档→操作→查日志→一键回滚”，3 个注入故障全抓出，修好 `6/6` 全绿 | [02 测试沙盒](./02-ai-eval-and-simulation/mcp-qa-gym-mve/) |
| **MA-ADR-007** · 检查过程轨迹而不只看最终答案 | 分层检查结果、工具调用顺序/参数和成本预算，配合 `Pass^k` 与回放对比拦截退化（`16/16`） | [01 轨迹测试](./01-multi-agent-orchestrator/mve/trajectory-eval-and-replay.mjs) |

---

## 五、安全配置、交互减法与并发防冲突（4 条）

| 编号与主题 | 一句话取舍与实测 | 原文与笔记 |
| :--- | :--- | :--- |
| **MA-ADR-002** · 用声明式配置替代可执行脚本 | 用 YAML/JSON 和静态解析代替动态执行外部代码，防注入且支持毫秒级回滚 | [01 ADR-002](./01-multi-agent-orchestrator/adr-highlights.md) |
| **MA-ADR-005** · 砍掉节点连线画布改有序列表 | 放弃节点连线画布，改为有序步骤列表 + 缩进子任务 + 拖拽自动修引用 | [01 ADR-005](./01-multi-agent-orchestrator/adr-highlights.md) |
| **MA-ADR-006** · 宽容解析输出加并发写入锁 | 容错切分漏闭合标签、优先认“不通过”；人工确认原文后逐条 CAS 加日志恢复（`15/15`） | [01 ADR-006](./01-multi-agent-orchestrator/adr-highlights.md) · [Note 11](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/11-llm-state-and-judge-five-pitfalls.md) |
| **SL-ADR-09** · 三层状态一键回滚与 Unity 离线检查 | 状态机/记忆/图谱同步快照回滚；离线调 `csc.dll` 查编译加配置/防卡死扫描（`5/5`） | [SL ADR-09](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [04 离线检查](./04-systems-benchmark-and-governance/unity-offline-gates/) |
