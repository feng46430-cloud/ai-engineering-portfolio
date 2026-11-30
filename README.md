# 徐峰 · AI 玩法原型、评测体系与产品策略工作记录

这里汇总了我将 **6 年大型开放世界质量工程（防系统失控与数值崩盘）** 与 **150 万字商业互动叙事监制（控信息差与心流）** 结合后，在 **AI 交互玩法原型、AI 评测校准与多 Agent 工作流减法** 上的实战案例、负向选型与可复现脚本。

[![Portfolio CI](https://github.com/feng46430-cloud/ai-engineering-portfolio/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/ai-engineering-portfolio/actions/workflows/verify.yml)
[![Starlight CI](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/actions/workflows/verify.yml)

![星海交易局 — Unity 6 URP 3D AI-NPC 实机原型](./assets/starlight-3d-theater.png)

> **30 秒核心成果速览**：
> - **AI 玩法与成本破局**：交付 Unity 6 3D 盲测博弈原型《星海交易局》（单局算力 **`¥0.0055`**、`N = 100` 轮省本 **`76.5%–80.8%`**），摘除台词端严格 JSON 掩码使关键真相破壁率由 **`25% → 95%`**，配 `L0/L1` 悬疑信息雾度使模糊试探有据承接 **`5% → 70%`**（`0` 泄密）；单机实测 SSE 暖前缀首字延迟 **`65.8 ms`**、离线门禁飞轮 **`13–18.5 ms`**。
> - **AI 评测纠偏与降本**：拆穿早期 **`98%`** 虚高通过率并建立“注入率 ≠ 表达率”双轨核算；修复长对话标签误触，201 轮单次 API 输入成本砍掉 **`88.7%`**（`133k → 15k` Token）且核心指令召回不降反升。
> - **产品减法与数值安全**：主动废弃已完成的多 Agent 节点连线画布改有序列表（引擎代码压减 `78%`）；`5,000` 盒五层卡池仿真消除 `+28.7%` 保底通胀与尾包摸包漏洞（空盒 `0%`）。

---

## 按视角快速进入

- **AI 玩法与智能 NPC 策划**：看 [**《星海交易局》3D 实机原型**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)（[**▶ 1 分 49 秒一刀未剪录屏与原理解析页**](https://feng46430-cloud.github.io/starlight-market-ai-npc-blueprint/) · [**单机→高 DAU 演进白皮书 RFC**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/SCALE-EVOLUTION-RFC.md) · [**M3 光棱镜 v2 认知架构 RFC**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/OPTICAL-PRISM-COGNITION-RFC.md)）。
- **AI 评测（Eval）与策略产品**：看 [**02 · 评测、5-Gate 与概率仿真**](./02-ai-eval-and-simulation/)、[**03 · 评测校准与止损记录**](./03-deterministic-guardrails/human-vs-ai-sparring-playbook.md)、[**05 · 长对话降噪消融**](./05-rp-narrative-and-ablation/) 与 [**01 · 多 Agent 工作台**](./01-multi-agent-orchestrator/)。
- **游戏 QA、延迟排障与架构决策**：看 [**04 · 延迟拆解、离线门禁与底层排障**](./04-systems-benchmark-and-governance/)、[**跨项目 25 条 ADR 总索引**](./ADR-INDEX.md) 与开源工具 [**`thinking-regex-shield`**（`82/82` 单测全绿）](https://github.com/feng46430-cloud/thinking-regex-shield)（独立踩坑复盘见 [`ai-field-notes` 23 篇](https://github.com/feng46430-cloud/ai-field-notes)，含 [Note #21：`AGENTS.md` 机械门禁演进](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/21-agents-md-evolution-from-3-lines-to-mechanical-gates.md)、[Note #22：光棱镜 v2 与快嘴分波涌现](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/22-optical-prism-cognition-and-talker-wave-emergence.md) 与 [Note #23：跨厂商铁面班主任与双系路由](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/23-cross-vendor-headmaster-and-dual-family-routing.md)）。

---

## 反直觉实证与果断止损（Negative Selections & Trade-offs）

比起堆砌技术名词，AI 产品落地更考验“敢用实测数据否决直觉方案”。以下 5 项均经本机实跑证伪并完成止损：

| 常见行业直觉 | 实机数据打脸 | 最终产品与架构决断 | 证据锚点 |
| :--- | :--- | :--- | :--- |
| 用检索精排模型零显存兼做安全风控 | 股市黑话（梭哈/死叉）距误杀线仅差 `0.0356` logit，易误封正常玩家 | 一票否决复用通用精排，线上改用专用安全分类器 | `SL-ADR-03` |
| 给 8B 台词输出挂严格 JSON 掩码保格式 | `N = 20` 压测中真相破壁率暴跌至 `25% (5/20)`，台词被压成僵尸句 | 严 JSON 仅留门禁分类，台词端释纯口语，破壁率跃升至 **`95% (19/20)`** | `SL-ADR-11` |
| 堆 350 字正反向演法规则教小模型演活人 | 触发粉红大象出戏且字数臃肿 | 砍成 3 行客观物理容器壳 + 解锁全量动作情绪，通过率 `7/8 → 8/8`（`678 ms`） | `SL-ADR-04` |
| 多 Agent 工作台用节点连线画布更直观 | 高频调优是线性心智，改顺序易断链且 V1 `867` 绿测藏 7 处假接线 | 果断止损沉没成本，废弃画布改有序列表，重构为 `5,290` 行引擎 | `MA-ADR-005` |
| 综合批测报 `98%+` 全绿即可放行 | 拆出 8B 替考、合规灌水与“记忆注入 `24/24`、对话表达 `0/4`” | 改建 Gate 0 零加分一票否决 + 注入/表达拆轨核算 | `EV-ADR-01` |

---

## 3 条完整案例主线（问题 → 策略取舍 → 实测收益）

### Case 1：AI-NPC 体验与成本破局——既不泄密，又不木讷，且单局 `< ¥0.01`（[独立原型仓](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)）

- **业务与体验痛点**：AI 游戏角色面临经典“不可能三角”——纯 Prompt 控秘密容易被社工套话套光；挂严格格式掩码与硬规则又会把小模型憋成复读机；放任历史对话增长则会击穿高频互动的算力毛利。
- **策略解法与演进**：
  1. **把账本与机密彻底移出 Prompt（空金库 + 分层迷雾）**：确定性规则层管盈亏与真底牌，未达盘问门槛时真机密 `0` 字节进上下文；针对模糊试探增加 **4 桶互斥门禁 + `L0` 公开无害现象层**，既死守底牌又保留悬疑拉扯张力（`B0/B1` `20/20` 零泄密，模糊试探有据承接由 `5.0%` 升至 **`70.0%`**）。
  2. **释放口语涌现（`25% → 95%`）**：`N = 20` 五组压测证实 GBNF 严格 JSON 会压垮 8B 表达力；摘除台词端掩码并切换原生多轮协议后，关键对质破壁率由 **`25.0%` 跃升至 `95.0% (19/20)`**。
  3. **算力、长程记忆与合约回归验真**：单卡 `Qwen3-8B` 3 交易日短局实测 **`P50 = 825.5 ms` / `¥0.0055`**；`N = 100` 轮有界拓扑浸泡（最大子节点 `23 → 4`）累计 **`¥0.0875–0.1073`**（较无界省本 **`76.5%–80.8%`**）；`N = 50` NPC 按 Simulation LOD 稳守 **`¥0.0050`**（省本 `87.3%`）。另接入可离线复跑的 [**`S1–S6` 确定性合约回归（`16/16`）**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/verify_s1_s6_contracts.py)、[**`N = 60` 长程记忆完整性基准**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/bench_memory_supersession_and_metaphor.py)（0 词面隐喻召回 `0% → 100%`、双时态旧真相诈尸 `100% → 0%`、抗投毒 `100%`、24-LRU 冷归档页换入 `100%`），以及面向高 DAU 的两条独立物理探针：**SSE 暖前缀首字 `TTFT P50 = 65.8 ms`** 与 **离线 OID 门禁飞轮 `13–18.5 ms`**（完整演进见 [Scale Evolution RFC](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/SCALE-EVOLUTION-RFC.md)）。

---

### Case 2：AI 评测纠偏、上下文降本与商业数值守恒（[`02`](./02-ai-eval-and-simulation/) + [`03`](./03-deterministic-guardrails/) + [`05`](./05-rp-narrative-and-ablation/)）

- **业务与体验痛点**：生成式评测易被虚假高分蒙蔽；长程对话中的非正文标签会让 API 费用无声飙升；商业抽卡若用朴素尾包保底，上线即遭“摸包套利”与隐性通胀。
- **策略解法与收益**：
  1. **评测口径校准、净室盲标与 QA 沙盒**：在 [`03 · 评测校准实录`](./03-deterministic-guardrails/human-vs-ai-sparring-playbook.md) 中拆穿早期 `98%+` 虚高报告，改用 Gate 0 一票否决、单玩家空载耗时与注入/表达拆轨核算，沉淀 **5-Gate 文档×源码核验流程** 与引擎无关 [**Mock-MCP QA 沙盒自回滚 MVE**](./02-ai-eval-and-simulation/mcp-qa-gym-mve/)（JSON-RPC 2.0 + 6 站 `TP_QA_*` 清单，3 故障受控红捕获 → `6/6` 全绿）；在 [**`judge-calibration-pilot`**](./02-ai-eval-and-simulation/judge-calibration-pilot/) 落地 `N >= 20 / >= 70%` 双阶段校准门禁（`N = 21` 检出 `11/100` 串角色幻觉触发 `BLOCK_EXPANSION`，L1 6 维 AI 味检测捕获 `7/9` `ai_cs_tone`、挽回 `4/6` 假阳性，一致率 `47.62% → 66.67%` / `κ -0.222 → +0.039`）、**净室盲标工作台 + `40/20/20/20` 反过拟合生成器**，并记录负向实证（`N = 21` 开发集调至 `95.24% / κ = +0.877` 在 `N = 11` 未见盲测暴露过拟合，`OR` 翻案因困惑度偏置令特异度由 `72.7%` 崩至 `45.5%`、放过 5 条 AI 腔回复；因 `0/11` 正例，仅确认负向结论，`AND` 召回与 Kappa 保持未验状态）。
  2. **长对话 API 成本砍掉 `88.7%`**：定位历史思考块与状态标签误触 31 条无关知识库的根因，201 轮单存档 `N = 3` 消融使单轮输入由 `133k` 回落至 **`15k` Token（`-88.7%`）**，且显式点名召回不受影响（[原始 JSON](./05-rp-narrative-and-ablation/real-ablation-results.json)）。
  3. **五层商业卡池防套利仿真**：在 [`02 · 概率仿真`](./02-ai-eval-and-simulation/) 用 `5,000` 盒零依赖仿真证明尾包死保底会引发 `28.6%` 尾包摸包漏洞与 `+28.7%` 隐性通胀，改为整盒保底 + Fisher-Yates 洗牌 + 反向掉率补偿 + `1/1` 全局唯一锁，实测空盒 `0%`、期望守恒 `1.10`、尾包回归 `8.26%`。

![201 轮长对话上下文降噪对照](./assets/ablation-3way-chart.svg)

---

### Case 3：产品交互减法与高可用底层排障底座（[`01`](./01-multi-agent-orchestrator/) + [`04`](./04-systems-benchmark-and-governance/)）

- **产品减法决策（[`01`](./01-multi-agent-orchestrator/)）**：多 Agent 工作台原本已完成节点连线画布的坐标防冲突与曲线渲染，但实测发现提示词高频调优属于“线性流程 + 局部循环”心智，拉线繁琐且改顺序易断链；叠加 V1 遗留的 7 处假接线，遂果断斩断沉没成本，推倒重构为 **有序步骤列表 + 缩进子 Agent + 拖拽引用自愈**，引擎代码压减至 **`5,290` 行**，核心单测收敛为 **`306/306 < 1s`**，并配套 [**`16/16` 多步 Agent 轨迹评测（L1/L2/L3）与 `Replay-Diff` 回归门禁**](./01-multi-agent-orchestrator/mve/trajectory-eval-and-replay.mjs)（拦“答对但走错路”与 Token 膨胀 `> 15%`）。

| 废弃前：节点连线画布（改序易断链） | 重构后：有序步骤列表 + 缩进子 Agent |
| :---: | :---: |
| ![废弃前节点连线画布](./assets/ui-evolution-canvas-before.png) | ![重构后有序步骤列表](./assets/ui-evolution-list-after.png) |

<details>
<summary><strong>展开查看：底层工程与极端边界排障底座（4 段延迟拆解、UDP 抓包、并发写盘与行为防劣化）</strong></summary>

- **4 段控变量延迟拆解（[`04`](./04-systems-benchmark-and-governance/)）**：8 ms 高速逐帧 + 激光标定 + 双 VM 对照 + Unity Profile Analyzer A/B 证伪引擎后处理嫌疑（`+0.39 ms`），抓包锁定传输耗时（`~110 ms`）与原始 UDP 跳过握手引发的 `actorId` 映射失效。
- **底层边界排障集**：解决 Windows `tmp+rename` 原子写句柄锁冲突导致的 `1/12` 偶发 `EPERM`、Git `core.autocrlf=true` 导致的 60 文件哈希误报，以及跨模型网关（Claude → Gemini）`assistant_prefill` 与 `reasoning_effort` 兼容缺陷（详见 [`02/token-economics-audit.md`](./02-ai-eval-and-simulation/token-economics-audit.md)）。
- **双盲只读复审与并发防脏写**：4 轮独立只读复审拦下 1.7 万行前端启动优化中的异步竞态 Bug；多 Agent 写盘演进为 HITL 原话提案逐条 CAS + WAL 恢复（`64 并发 × 10 轮` 零脏写，[`01/mve`](./01-multi-agent-orchestrator/mve/)）。
- **Unity 离线工程门禁与治理闭环**：沉淀领域无关的 [**Unity 离线无锁 Roslyn 编译、零假配置与防主线程死锁门禁**](./04-systems-benchmark-and-governance/unity-offline-gates/)（兼容 Windows PS 5.1 与 Linux `pwsh 7`；本地 Unity 运行机直调 `csc.dll` 无锁验编，跨平台 CI 静态扫描死配置/幽灵配置与 `.GetAwaiter().GetResult()`/`.Result`/`.Wait()` 阻塞等待，受控红→绿 `5/5` 自检，无 Unity 环境显式标 `SKIPPED` 不伪装通过）；人机协作规则从 3 行软口号演进为 `25.7 KB` 薄宪法、规则准入 4 重滤网与 CI `<= 12` 字 Mermaid / 真渲核验的完整复盘见 [`ai-field-notes` Note #21](https://github.com/feng46430-cloud/ai-field-notes/blob/main/notes/21-agents-md-evolution-from-3-lines-to-mechanical-gates.md)。

</details>

---

## 本地零依赖复现与完整目录索引

<details>
<summary><strong>展开查看：30 秒本地零依赖验证命令（Python 3 / Node.js）</strong></summary>

```bash
git clone https://github.com/feng46430-cloud/ai-engineering-portfolio.git
cd ai-engineering-portfolio

# 1) 5,000 盒五层卡池防摸包、期望守恒与 1/1 全局唯一锁仿真
python 02-ai-eval-and-simulation/demo-simulation/run_gacha_box_sim.py

# 2) 长周期数值曲线校准 + T-04 Mock-MCP QA 沙盒自检 + T-01 裁判校准与净室盲标/反过拟合工具链自检
python 02-ai-eval-and-simulation/demo-simulation/run_sim.py
python 02-ai-eval-and-simulation/mcp-qa-gym-mve/run_qa_agent.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/run_pilot_kappa_gate.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/anti_overfit_input_gen.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/test_blind_eval_toolkit.py

# 3) 01 模块内存态校验（15/15 CAS 并发）+ 多步 Agent 轨迹评测与 Replay-Diff 回归门禁（16/16）
node --test 01-multi-agent-orchestrator/mve/mve.test.mjs
node --test 01-multi-agent-orchestrator/mve/trajectory-eval.test.mjs

# 4) 04 模块 Unity 离线静态门禁自检（受控红→绿 5/5；跨平台验证零假配置与防死锁，无 Unity 环境显式跳过 Roslyn）
python 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.py

# 5) 核验《星海交易局》脱敏诊断 JSON + S1-S6 确定性合约回归（16/16）+ N=60 长程记忆基准 + M3 光棱镜 v2 认知探针（10/10）
git clone https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint.git
python starlight-market-ai-npc-blueprint/repro/verify_scorecard.py
python starlight-market-ai-npc-blueprint/repro/verify_s1_s6_contracts.py
python starlight-market-ai-npc-blueprint/repro/bench_memory_supersession_and_metaphor.py
python starlight-market-ai-npc-blueprint/repro/probe_optical_prism_cognition.py
```

</details>

<details>
<summary><strong>展开查看：01–05 完整目录索引</strong></summary>

- [**01 · 多 Agent 编排工作台、6 份 ADR 与轨迹 Replay-Diff 门禁**](./01-multi-agent-orchestrator/)
- [**02 · AI 评测、5-Gate 核验流程、QA 沙盒、净室盲标与概率仿真**](./02-ai-eval-and-simulation/)
- [**03 · AI 评测校准、产品止损记录与双 Agent 只读复审**](./03-deterministic-guardrails/)
- [**04 · 4 段延迟拆解、Unity 离线静态门禁与 5 大根因排障**](./04-systems-benchmark-and-governance/)
- [**05 · 长对话标签误触降噪与 CoT 瘦身实测数据**](./05-rp-narrative-and-ablation/)

</details>

---

*注：本仓库记录的问题拆解、评测设计与脚本由个人在业余或脱敏抽象场景下整理，协同 AI Coding 工具实现，不含前/现任职企业 NDA 资产或受版权保护语料。文档采用 CC BY-NC-SA 4.0，脚本采用 MIT 协议。*
