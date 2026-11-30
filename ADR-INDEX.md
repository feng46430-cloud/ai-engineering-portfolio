# 跨项目架构决策索引（ADR Index · 共 25 条）

> 本页汇总分散在 3 个公开仓库里的全部核心架构决策（Architecture Decision Records），按工程主题归类，只保留**痛点 → 取舍 → 实证结果**精炼摘要，并单向索引回原项目完整文档与对应踩坑复盘（单一事实源，避免多处复制产生漂移）。

- **出处项目**：[`starlight-market-ai-npc-blueprint`](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)（14 条）｜[`ai-engineering-portfolio`](./README.md)（10 条）｜[`thinking-regex-shield`](https://github.com/feng46430-cloud/thinking-regex-shield)（1 条）
- **配套踩坑复盘**：[`ai-field-notes`（23 篇人机协作排雷笔记）](https://github.com/feng46430-cloud/ai-field-notes)

---

## 一、确定性规则边界与防泄漏隔离（5 条）

| 编号 | 决策主题 | 核心取舍与实证 | 出处项目原文 | 关联踩坑 |
| :--- | :--- | :--- | :--- | :--- |
| **SL-ADR-01** | 把机密隔离与账本移出 Prompt | 股价盈亏收归 `MarketEngine`；`S3 DisclosureBudget=0` 时机密物理不入上下文，`S6` 拦野生 `%` 与姓氏错乱 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-01）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | — |
| **SL-ADR-05** | 拆除业务死词表，改互斥三桶语义门禁 | 废弃 5 张 `S1` 业务词表与易触发 Yes-Bias 的二元布尔，改用 `chat \| ask_conclusion \| verify_detail`（`temperature=0` + `cache_prompt: false`）回填状态机与跨 NPC 传话 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-05）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) / [Note 16](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/16-when-ai-fixes-create-silent-regressions.md) |
| **SL-ADR-06** | 动态新颖片段重合防偷漏 | 删除源码硬编码机密词表与误杀高频词的 3-bigram，改为仅对 `UnderwaterFact` 判定连续 4 字新颖片段或 `≥5` 新颖中文 2-gram（豁免玩家原话） | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-06）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) / [Note 16](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/16-when-ai-fixes-create-silent-regressions.md) |
| **MA-ADR-001** | 控制平面与上下文平面彻底分离 | 确定性代码掌控调度、门禁与回滚；各 Agent 仅看白名单裁剪后的局部视图，否决同模型自生成自审 | [`01 / adr-highlights`（ADR-001）](./01-multi-agent-orchestrator/adr-highlights.md) | [Note 04](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/04-readonly-reviewer-and-whack-a-mole-rules.md) / [Note 21](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/21-agents-md-evolution-from-3-lines-to-mechanical-gates.md) |
| **TRS-ADR-01** | 双钩子“留壳藏芯”物理隔离思考块 | `BEFORE_REGEX` 抽芯保留 `<thinking>` 外壳、`AFTER_MARKDOWN` 还原并按 `<textarea>` 内外分治换行；覆盖闭合 / Prefill / 流式三态 + `stash > 32` 上限（`82/82` 单测） | [`thinking-regex-shield / README`](https://github.com/feng46430-cloud/thinking-regex-shield) | [Note 09](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/09-thinking-block-streaming-isolation.md) |

---

## 二、记忆、世界拓扑与自由涌现（8 条）

| 编号 | 决策主题 | 核心取舍与实证 | 出处项目原文 | 关联踩坑 |
| :--- | :--- | :--- | :--- | :--- |
| **SL-ADR-04** | 零范式协议壳 + 认知光距棱镜 + 单一自由 `bark` | 废除正反向行文范式词与 `lines[1..2]` 固定切片，回归 `{bark, emotion, action}` 与自然中文第一人称工作记忆；引入 `< 1 ms` 平方反比光距工程近似算子 `I = S / (1 + d^2)`（距离与冷却维度锚定 CLT 2010 / CPM 2001 / LeDoux 1996 / ACT-R 2004 / 双过程习惯化 1970 与情绪调节阻尼 1998；探针与对话回归 `P50=665ms`、`Cache 82.7%`、4 轮对话弧正则公文腔 `= 0`） | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-04）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | — |
| **SL-ADR-07** | 双层记忆与世界拓扑涌现闭环 | `MarketTopologyStore` 五重机制：原子事实 + `evidenceQuote` + 精确边 1-Hop；**母节点有界扇出（`≤ 4`）+ 子节点动态晋升分枝 + 冷节点 LRU 淘汰**（`N = 100` 轮浸泡最大直接子节点 `23 → 4`、动态晋升 `19` 枝、单轮注入 `~293 tok`）；`LockedFloor` / `BiasedDoubt` / VIP `PromotedSlots` / `Contested`；Delta-Only `[ROLLING_SUMMARIES]` 热窗口 + `ForeshadowingSlot` | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-07）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | — |
| **SL-ADR-08** | 显式玩家身份与双向禁教导演技契约 | 开局独立玩家姓名阻断匿名吸附，门禁拦截正/反向演技处方；**已标明阶段性边界**：剧情真匿名态后续直接收编进 `MarketTopologyStore`（`player` 一等节点 + `OwnerEntityId` 渲染分栏 + `Relationship` 边知情态），不新造身份系统 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-08）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) |
| **SL-ADR-10** | 原生 ChatML 多轮数组与移除前置短 `chain` | 废弃历史扁平拼接进单条 `user` 与前置短 `chain`（根治 8B 复读与短句坍缩），全面切原生 `[system, user, assistant, ...]` 数组 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-10）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 17](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/17-gbnf-json-mask-crushes-8b-expression.md) |
| **SL-ADR-11** | S5 台词端关闭严格 GBNF JSON 释放纯口语 | `N = 20` 五组压测证伪台词端严 JSON（破壁率仅 `25%`）；严 JSON 仅留 S3 门禁，S5 释纯口语后破壁率跃升至 **`95% (19/20)`**、双通 `90%`、B1 泄密 `0/20`，另经 SSE 探针实测暖前缀首字 `TTFT = 65.8 ms` | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-11）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 17](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/17-gbnf-json-mask-crushes-8b-expression.md) |
| **SL-ADR-12** | 4 桶互斥门禁 × `L0/L1` 分层雾度与 OID 飞轮探针 | 引入 `ambiguous_probe` 第 4 桶与 `L0` 公开无害现象，`B0/B1` 维持 `20/20` 零泄密且有据接招 `5% → 70%`；以独立探针验证固定权限底盘 × 离线 OID 飞轮将单句门禁压至 `13–18.5 ms`、`0/28` 未知泄密 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-12）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 20](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/20-tiered-fog-and-oid-gate-flywheel-probe.md) |
| **SL-ADR-13** | 双时态权威分层、抗记忆投毒与 LRU 冷归档分页 | 引入 `SlotKey + AuthorityTier` 单调权限（`EngineFact > VerifiedNpc > UntrustedPlayer`）、`valid_until` 双时态点位硬过滤、概念/1-Hop 混合召回与外部冷归档页换入（Paging-in）替代硬删 LRU；`N = 60` 三桶净室基准验证：0 词面隐喻召回 `0% → 100%`、旧真相诈尸 `100% → 0%`、抗投毒 `0% → 100%`、24-LRU 早期锚点存活 `0% → 100%` | [`starlight / bench_memory_supersession_and_metaphor.py`](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/bench_memory_supersession_and_metaphor.py) | [Note 06](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/06-long-context-three-degradations.md) |
| **SL-ADR-14** | M3 光棱镜 v2 认知内核 × 颜料吞噬凝核 × Talker 快嘴分波吐字（RFC & 离线探针） | 将动态拓扑灯阵与客观事实统一为单一事实源，叠加硬 `0/1` 遮光板、双光源干涉、4 通道性格折射率、二维 `(P, N)` 评价空间与 4 条非对称颜料法则（黑吃白 / 油水不溶 / 4 次淡灰凝黑 / 黑底反差火柴）及 Talker Wave-1 窄光束 + Wave-2 反差条件门禁；CI 固化 `10/10` 光学断言，盲盒轻量模型完成 9 组跨题材天台演变对照（本地 `Qwen3-8B` 实机待补） | [`starlight / OPTICAL-PRISM-COGNITION-RFC`](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/OPTICAL-PRISM-COGNITION-RFC.md) · [`probe_optical_prism_cognition.py`](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/probe_optical_prism_cognition.py) | [Note 22](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/22-optical-prism-cognition-and-talker-wave-emergence.md) |

---

## 三、算力、延迟与缓存经济学（3 条）

| 编号 | 决策主题 | 核心取舍与实证 | 出处项目原文 | 关联踩坑 |
| :--- | :--- | :--- | :--- | :--- |
| **SL-ADR-02** | 4 端口 GPU 同驻 → 单 `Qwen3-8B` 按需分层 | RX 7900 GRE 实测 `Qwen3-8B` 比 `Qwen3.5-4B` 快 **4.7 倍**；切 `-Profile lean` 单主脑后显存 `9.30 → 5.22 GiB`，3 交易日短局 `P50=825.5ms`、`¥0.0055/局`；`N=100` 轮长程打点累计 `¥0.0875–0.1073`（峰值 `820 tok`，省本 `76.5%–80.8%`）；`N=2→50` NPC 扩张按需活跃集成本持平 `¥0.0046→¥0.0050`（`289 tok`，较全员注入省 `87.3%`） | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-02）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | — |
| **SL-ADR-03** | **负向选型**：放弃复用检索精排做安全拦截 | `N=10` 实机探针中 `bge-reranker-v2-m3` 对股市黑话“死叉/梭哈”距误杀线仅差 `0.0356` logit，遂放弃复用，线上改用专用安全分类器 | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-03）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) | [Note 03](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/03-anti-sycophancy-and-search-before-build.md) |
| **MA-ADR-004** | 静动分层 Prefix Cache 与无偏差 U 型注意力 | 静态规则前移 + 动态状态贴尾 + 固定字典键序保护 KV Cache 与 Thinking Signature；剥离 `data.tools` 单独统计防挤偏注意力区间 | [`01 / adr-highlights`（ADR-004）](./01-multi-agent-orchestrator/adr-highlights.md) | [Note 10](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/10-multi-agent-writing-four-antipatterns.md) |

---

## 四、AI 评测校准、QA 沙盒与概率守恒（5 条）

| 编号 | 决策主题 | 核心取舍与实证 | 出处项目原文 | 关联踩坑 |
| :--- | :--- | :--- | :--- | :--- |
| **MA-ADR-003** | 滑动窗口趋势评估 + 双向漂移检查 | 废弃单轮刚性配额（防 Goodhart 机械化），改用 3–5 轮滑动窗口并同步监控过度附和与过度对抗双端漂移 | [`01 / adr-highlights`（ADR-003）](./01-multi-agent-orchestrator/adr-highlights.md) | [Note 07](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/07-over-mechanized-checklist-backfire.md) |
| **EV-ADR-01** | AI 评测口径校准、注入/表达拆轨与先试点后扩张门禁 | 拆解早期 `98%+` 虚高通过率，确立 Gate 0 零加分否决、空载单玩家延迟与“注入率 ≠ 表达率”拆轨核算；进一步落盘 `N >= 20 / >= 70%` 双阶段校准门禁、L1 6 维 AI 味检测与净室盲标/反过拟合工具链（`N = 21` 实证 `BLOCK_EXPANSION` 并证实 `OR` 翻案特异度崩塌） | [`03 / human-vs-ai-sparring-playbook`](./03-deterministic-guardrails/human-vs-ai-sparring-playbook.md) · [`02 / judge-calibration-pilot`](./02-ai-eval-and-simulation/judge-calibration-pilot/) | [Note 01](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/01-fake-98pct-eval-and-injection-vs-expression.md) |
| **EV-ADR-02** | 五层卡池整盒保底、期望守恒与 `1/1` 唯一锁 | 废弃引发 `28.6%` 尾包摸包与 `+28.7%` 期望通胀的尾包死保底，改用整盒保底 + Fisher-Yates 洗牌 + 掉率补偿 + 全局耗尽锁（5,000 盒验证：空盒 `0%`、期望 `1.10`、尾包 `8.26%`） | [`02 / README`](./02-ai-eval-and-simulation/README.md) · [`run_gacha_box_sim.py`](./02-ai-eval-and-simulation/demo-simulation/run_gacha_box_sim.py) | — |
| **EV-ADR-03** | 引擎无关 Mock-MCP QA 沙盒与快照原子回滚闭环 | 以 JSON-RPC 2.0 模拟引擎接口 + 6 站声明式测试清单（`TP_QA_01`–`06`）执行「快照 → 传送 → 动作 → 不变量与新增错误日志断言 → 原子回滚 → 洁净验真」，替代大地图手工回归；自检验证 3 故障受控红捕获 → 6/6 全绿 | [`02 / mcp-qa-gym-mve`](./02-ai-eval-and-simulation/mcp-qa-gym-mve/) | — |
| **MA-ADR-007** | 多步 Agent 轨迹评测（L1/L2/L3）与 Replay-Diff CI 门禁 | 解决仅评最终结果掩盖“答对但走错路”问题，拆解 L1 结果、L2 工具参数/依赖序/重试死循环/状态纪元轨迹与 L3 Token/延迟预算，并串联 `Pass^k` 可靠度与 `Replay-Diff` 回归门禁（功能退化或 Token 膨胀 `>15%` 即拦，`16/16` 单测） | [`01 / mve / trajectory-eval-and-replay.mjs`](./01-multi-agent-orchestrator/mve/trajectory-eval-and-replay.mjs) | — |

---

## 五、工程安全、交互减法与并发容错（4 条）

| 编号 | 决策主题 | 核心取舍与实证 | 出处项目原文 | 关联踩坑 |
| :--- | :--- | :--- | :--- | :--- |
| **MA-ADR-002** | 声明式配置 + 静态 AST 解析，禁执行外部脚本 | 以 YAML/JSON + 静态解析器（`zod.mjs`）替代可执行业务脚本，消除任意代码执行风险并支持毫秒级快照回滚 | [`01 / adr-highlights`（ADR-002）](./01-multi-agent-orchestrator/adr-highlights.md) | — |
| **MA-ADR-005** | **产品减法**：废弃节点连线画布改有序列表 | 推倒已实现的曲线防冲突连线画布，改为有序步骤列表 + 缩进子 Agent + 拖拽引用自愈与单/多 Agent 无损切换 | [`01 / adr-highlights`（ADR-005）](./01-multi-agent-orchestrator/adr-highlights.md) | — |
| **MA-ADR-006** | 宽容输出解析与跨代写盘安全演进 | 四态宽容分块免无谓重跑 + `readVerdict` 否定优先；写盘从 V1 `409` 乐观锁演进为 V2–V4 HITL 原话提案逐条 CAS + `WAL` 崩溃幂等恢复（`15/15` 单测，含 `concurrency = 64 × 10` 轮抢写每轮严格 1 胜 / 63 冲突零脏写） | [`01 / adr-highlights`（ADR-006）](./01-multi-agent-orchestrator/adr-highlights.md) | [Note 11](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/11-llm-state-and-judge-five-pitfalls.md) / [Note 12](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/12-dont-blame-the-model-config-split-brain.md) |
| **SL-ADR-09** | 三层原子快照回滚 + 离线无锁 Roslyn 编译与静态门禁 | 状态机、记忆索引与拓扑图谱三层同步 `CaptureSnapshot/RollbackSnapshot` + `stateEpoch` 乐观锁；契约门禁直调 Unity Roslyn 零锁工程完成 5 程序集离线编译，并沉淀为领域无关的净室脚本（含跨平台零假配置与防主线程死锁扫描，`5/5` 受控红→绿自检） | [`starlight / ARCHITECTURE-BLUEPRINT`（ADR-09）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/ARCHITECTURE-BLUEPRINT.md) · [`04 / unity-offline-gates`](./04-systems-benchmark-and-governance/unity-offline-gates/) | [Note 15](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/15-npc-dialogue-six-live-playtest-pitfalls.md) / [Note 21](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/21-agents-md-evolution-from-3-lines-to-mechanical-gates.md) |
