# 徐峰 · AI 交互原型、效果评测与工程实践记录

这里记录我怎么用代码规则管住大模型、让 AI 交互原型和工具少出错：涵盖本地 AI-NPC 交互、评测校准与数值仿真，以及几套本地就能跑通的验证脚本。

![星海交易局 — Unity 6 URP 3D AI-NPC 实机原型](./assets/starlight-3d-theater.png)

> **30 秒速览**：
> - **本地 8B AI-NPC 原型**：用单张消费级显卡跑通 Unity 6 3D 对话博弈原型《星海交易局》（单局 **`¥0.0055`**）；去掉台词端的强制 JSON 格式后，关键对质达标率从 **`25%` 升到 `95%`**。
> - **AI 评测防虚高与抽卡仿真**：拆解早期虚高评测，区分“塞进提示词”和“模型真说出来”；用 `5,000` 盒抽卡仿真消除 **`+28.7%`** 保底通胀与尾包套利漏洞。
> - **交互减法与开源治理工具**：砍掉多 Agent 节点连线画布改用有序列表，附本地可跑的并发与过程轨迹测试；另把规则检查与跨模型审校拆成了独立工具包 [**`agent-governance-kit`**](https://github.com/feng46430-cloud/agent-governance-kit)。

---

## 按主题快速进入

- **AI 交互与智能 NPC**：[**《星海交易局》3D 实机原型**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)（[**1 分 49 秒实机录屏与拆解**](https://feng46430-cloud.github.io/starlight-market-ai-npc-blueprint/) · [**单机扩到高并发的设计文档**](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/SCALE-EVOLUTION-RFC.md)）。
- **AI 评测与数值仿真**：[**02 · 评测脚本、自动化测试沙盒与抽卡仿真**](./02-ai-eval-and-simulation/)、[**03 · 评测防虚高与规则兜底案例**](./03-deterministic-guardrails/)、[**05 · 长对话过滤无关标签降本实测**](./05-rp-narrative-and-ablation/)。
- **用代码管住 AI 与多 Agent 编排**：[**`agent-governance-kit`**](https://github.com/feng46430-cloud/agent-governance-kit)（执行前拦截误操作、自动查格式死链、跨模型独立审校）、[**01 · 多 Agent 工作台与本地测试脚本**](./01-multi-agent-orchestrator/)。
- **底层排障与跨项目决策记录**：[**04 · 4 段延迟排查与 Unity 离线检查脚本**](./04-systems-benchmark-and-governance/)、[**跨项目 23 条架构决策索引**](./ADR-INDEX.md)、[**`ai-field-notes` 踩坑笔记**](https://github.com/feng46430-cloud/ai-field-notes)。

---

## 实测后否决的 5 个直觉方案

下面 5 个方案一开始听起来都挺合理，但本机实测暴露出硬伤后直接放弃或改道了：

- **顺手用检索重排模型做安全拦截（[`SL-ADR-03`](./ADR-INDEX.md)）**：误区：省一份显存，拿通用检索精排模型兼做风控 → 实测：正常的行业黑话离误杀线只差 **`0.0356`**，很容易误封玩家 → 决断：放弃复用，线上改用专门的安全分类模型。
- **给 8B 台词输出强加严格 JSON 格式（[`SL-ADR-11`](./ADR-INDEX.md)）**：误区：用语法锁死 JSON 就能稳住格式 → 实测：`N = 20` 对照测试中，关键对质的达标率暴跌到 **`25% (5/20)`**，台词变得生硬复读 → 决断：只在前端意图分类保留严格 JSON，台词端放开自然说话，达标率升至 **`95% (19/20)`**。
- **写几百字正反规则教小模型“演得像真人”（[`SL-ADR-04`](./ADR-INDEX.md)）**：误区：规则越细越不机械 → 实测：越强调“别做什么”模型越容易踩坑，还把回复拖得很长 → 决断：砍成只留 3 行客观事实，放开自然表达，回归通过率 **`7/8 → 8/8`**。
- **多 Agent 工作台照搬节点连线画布（[`MA-ADR-005`](./ADR-INDEX.md)）**：误区：拖线看起来更直观 → 实测：高频调优其实是线性步骤加局部循环，调个顺序就要重连一堆线，而且 V1 在 `867` 条全绿的单测下藏了 7 处假接线 → 决断：砍掉画布改成有序步骤列表，用本仓可跑的并发与轨迹测试锁住核心逻辑。
- **看到综合评测报 `98%+` 就直接放行（[`EV-ADR-01`](./ADR-INDEX.md)）**：误区：总分高就等于体验好 → 实测：逐条拆开看，发现混进了小模型代跑、合规题凑分，还出现“记忆塞进提示词 `24/24`，但模型对话里压根没说出来 `0/4`” → 决断：硬红线不给基础分、违规直接判不通过，并分开统计“塞进去了没”和“说出来了没”。

---

## 3 条工程案例主线

### Case 1：本地 8B AI-NPC 原型与成本控制（[独立原型仓](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint)）

- **痛点**：光靠提示词守秘密，三句话就会被玩家套光；强行锁格式又会把 8B 憋成复读机；对话历史越滚越长，算力成本很快扛不住。
- **把底牌和算账挪出提示词**：盈亏计算和核心秘密交给 C# 代码管，玩家没查到真线索前，底牌 `0` 字节进上下文；再把公开现象和隐藏底牌分两层给模型，用 4 类意图分类做开关，在套话测试 `20/20` 零泄密的前提下，把模糊试探时有理有据的回应率从 `5.0%` 提到 **`70.0%`**。
- **放开自然口语并控住长对话成本**：去掉台词端强制 JSON 并改用标准多轮消息数组，关键对质达标率从 **`25.0%` 升到 `95.0% (19/20)`**；单卡 `Qwen3-8B` 跑 3 交易日短局实测 `P50 = 825.5 ms`、`¥0.0055/局`，100 轮长对话限制记忆容量后比无限制方案省本 **`76.5%–80.8%`**。
- **延迟实测与离线参考脚本**：本机实测流式复用前缀的首字延迟 **`P50 = 65.8 ms`**、离线意图分类耗时 **`13–18.5 ms`**；另附一套独立于 Unity C# 的 [Python 规则参考测试（`16/16`）](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/verify_s1_s6_contracts.py) 和 [记忆过期与防篡改参考脚本](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/repro/bench_memory_supersession_and_metaphor.py)（基于概念词表和过期时间戳的离线逻辑校验；高并发扩展思路见 [Scale Evolution RFC](https://github.com/feng46430-cloud/starlight-market-ai-npc-blueprint/blob/main/docs/SCALE-EVOLUTION-RFC.md)）。

---

### Case 2：AI 评测校准、测试沙盒与抽卡概率仿真（[`02`](./02-ai-eval-and-simulation/) · [`03`](./03-deterministic-guardrails/) · [`05`](./05-rp-narrative-and-ablation/)）

- **痛点**：没校准过的 LLM 裁判经常漏掉明显毛病；大地图手工跑回归费人；写错保底逻辑的抽卡池上线就会被玩家摸包套利。
- **拆开统计口径，先人工摸底再扩量**：在 [`03 · 评测校准实录`](./03-deterministic-guardrails/human-vs-ai-sparring-playbook.md) 里把“塞进提示词”和“模型真说出来”分开算，并总结了写测试用例前核对文档与源码的 5 步检查；在 [**`judge-calibration-pilot`**](./02-ai-eval-and-simulation/judge-calibration-pilot/) 做了“先人工盲标至少 20 条摸底、一致率不到 70% 就停手”的刹车脚本，配套本地盲标网页和 4 类场景均衡配比的测试题生成器。
- **为什么必须先人工摸底（负向实测）**：在 `N = 21` 条试点盲标中，原版 LLM 裁判与人工的一致率只有 `47.6%`（`κ = -0.222`），叠加上规则过滤后升到 `66.7%`（`κ = +0.039`），依然没过 `>= 70% / κ >= 0.40` 放行线，脚本自动触发 `BLOCK_EXPANSION` 叫停，避免带着坏标尺去盲跑 `100` 条评测；详细数据与 `N = 11` 未见样本的过拟合记录见 [校准实验说明](./02-ai-eval-and-simulation/judge-calibration-pilot/README.md)。
- **自动化测试沙盒与抽卡概率仿真**：[**Mock-MCP 测试沙盒**](./02-ai-eval-and-simulation/mcp-qa-gym-mve/) 用 JSON-RPC 2.0 模拟 6 个固定测试点，按“存档→传送→操作→查状态与报错日志→一键回滚”自动跑完（故意注入 3 个故障全部抓出，修好后 `6/6` 全绿）；`5,000` 盒抽卡仿真用整盒保底 + Fisher-Yates 洗牌 + 掉率补偿 + `1/1` 唯一卡上限锁，把 `28.6%` 尾包套利和 `+28.7%` 通胀压回正常（空盒 `0%`、单盒期望稳在 `1.10`）。
- **长对话过滤无关标签降本（[`05`](./05-rp-narrative-and-ablation/)）**：排查一份 201 轮长对话日志（`N = 3` 场景对照）时发现，历史消息里的思考标签和状态代码反复误触发 31 条无关知识库；检索前先把非正文标签剥掉并折叠静态表，单轮输入从 `133k` 降到 **`15k` Token（`-88.7%`）**，手动点名旧条目时仍能正常召回。

![201 轮长对话上下文降噪对照](./assets/ablation-3way-chart.svg)

---

### Case 3：多 Agent 交互减法、过程轨迹测试与开源治理工具（[`01`](./01-multi-agent-orchestrator/) · [`04`](./04-systems-benchmark-and-governance/) · [`agent-governance-kit`](https://github.com/feng46430-cloud/agent-governance-kit)）

- **砍掉画布改有序列表（[`01`](./01-multi-agent-orchestrator/)）**：放弃已经做好的节点连线画布，改成有序步骤列表 + 缩进子任务 + 拖拽重排自动修引用，调提示词流程不再动不动断线。
- **本仓可跑的并发与过程测试（[`01/mve`](./01-multi-agent-orchestrator/mve/)）**：纯 Node.js 零依赖脚本，覆盖人工确认写入与多线程并发写入不互相覆盖测试（CAS 锁，**`15/15`**，含 `64 并发 × 10 轮` 零脏写），以及拦截“结果对了但中间走偏”或 Token 暴涨 `> 15%` 的过程轨迹回归测试（**`16/16`**）。
- **把通用规则工具拆成独立开源仓**：把“命令执行前拦高危操作、自动查死链和编码格式、换另一个模型独立只读审代码”打包成零第三方 Python 依赖的 [**`agent-governance-kit`**](https://github.com/feng46430-cloud/agent-governance-kit)（自带 `22` 项自动化测试）。

| 废弃前：节点连线画布（改序易断链） | 重构后：有序步骤列表 + 缩进子任务 |
| :---: | :---: |
| ![废弃前节点连线画布](./assets/ui-evolution-canvas-before.png) | ![重构后有序步骤列表](./assets/ui-evolution-list-after.png) |

<details>
<summary><strong>展开查看：底层排障与 Unity 离线检查脚本（04 模块）</strong></summary>

- **用 4 段对照测出延迟真瓶颈（[`04`](./04-systems-benchmark-and-governance/)）**：把从输入到画面显示的整条路径拆成 4 段，配合 8 ms 高速逐帧、激光打点和双虚拟机对比，并用 Unity Profile Analyzer 开关对照排除了引擎渲染后处理（仅 `+0.39 ms`），最终靠抓包锁定主要卡在网络传输（`~110 ms`），还查出原始 UDP 跳过握手导致 `actorId` 映射错乱。
- **常见底层踩坑排查**：定位并解决了 Windows 临时文件改名时的文件锁冲突（`1/12` 偶发 `EPERM`）、Git 自动换行引发的 60 个文件哈希误报，以及跨模型接口的 `assistant_prefill` 和 `reasoning_effort` 兼容问题（详见 [`02/token-economics-audit.md`](./02-ai-eval-and-simulation/token-economics-audit.md)）。
- **写改分开审查与并发防覆盖**：4 轮独立只读代码审查拦下了大型前端启动优化里的异步竞态 Bug；多 Agent 写状态演进为“人工确认原文 + 逐条比对旧值防覆盖（CAS）+ 崩溃日志恢复”（[`01/mve`](./01-multi-agent-orchestrator/mve/)）。
- **Unity 离线查编译与防坑脚本（[`04/unity-offline-gates`](./04-systems-benchmark-and-governance/unity-offline-gates/)）**：兼容 Windows PS 5.1 和 Linux `pwsh 7`；本地装有 Unity 时直接调 `csc.dll` 编译 C#，不用抢占打开中的编辑器锁；跨平台 CI 会自动查 JSON 和 C# 对不上的漏配/多余字段，以及会卡死主线程的同步等待调用，自带 `5/5` 故障拦截自检（无 Unity 环境时明确标 `SKIPPED`，不假装通过）。

</details>

---

## 本地零依赖复现与完整目录索引

<details>
<summary><strong>展开查看：本地零依赖验证命令（Python 3.11+ / Node.js 22+）</strong></summary>

```bash
git clone https://github.com/feng46430-cloud/ai-engineering-portfolio.git
cd ai-engineering-portfolio

# 1) 5,000 盒抽卡仿真 + 1,820 步数值曲线校准 + CSV 导出格式自检
python 02-ai-eval-and-simulation/demo-simulation/run_gacha_box_sim.py
python 02-ai-eval-and-simulation/demo-simulation/run_sim.py
python 02-ai-eval-and-simulation/demo-simulation/validate_csv.py

# 2) Mock-MCP 测试沙盒自检 + 裁判校准刹车脚本与盲标/题库生成器测试
python 02-ai-eval-and-simulation/mcp-qa-gym-mve/run_qa_agent.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/run_pilot_kappa_gate.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/anti_overfit_input_gen.py --self-test
python 02-ai-eval-and-simulation/judge-calibration-pilot/test_blind_eval_toolkit.py

# 3) 01 模块本地测试（15/15 并发写入防覆盖与宽容解析 + 16/16 过程轨迹回归测试）
node --test 01-multi-agent-orchestrator/mve/mve.test.mjs
node --test 01-multi-agent-orchestrator/mve/trajectory-eval.test.mjs

# 4) 04 模块 Unity 离线检查脚本自检（5/5 故障拦截；无 Unity 环境显式跳过编译步骤）
python 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.py
```

</details>

<details>
<summary><strong>展开查看：01–05 完整目录索引</strong></summary>

- [**01 · 多 Agent 编排工作台、6 份决策记录与过程轨迹测试**](./01-multi-agent-orchestrator/)
- [**02 · AI 评测、5 步核验流程、测试沙盒、盲标工具与抽卡仿真**](./02-ai-eval-and-simulation/)
- [**03 · AI 评测校准、规则兜底案例与独立审查流程**](./03-deterministic-guardrails/)
- [**04 · 4 段延迟排查、Unity 离线检查脚本与底层排障记录**](./04-systems-benchmark-and-governance/)
- [**05 · 长对话过滤无关标签与压缩思维链实测数据**](./05-rp-narrative-and-ablation/)

</details>

---

*本仓库记录的案例、评测设计与脚本均为个人开源实验与脱敏抽象实现，不含任职企业资产或受版权保护语料。*  
*文档采用 CC BY-NC-SA 4.0 协议，代码与脚本采用 MIT 协议。*
