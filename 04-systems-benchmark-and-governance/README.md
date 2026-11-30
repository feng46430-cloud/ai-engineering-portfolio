# 04 · 端到端延迟控变量拆解、研发分支治理与底层根因排障

本模块记录游戏质量工程（QA Lead）与底层排障过程中沉淀的系统工程基本功——**多段延迟控变量拆解、协议级抓包定责、跨平台并发/哈希排障与多分支验收治理**，这些排查方法与 AI 系统的端到端延迟定位和质量门禁直接同源。

---

## 1. 全链路端到端延迟 4 段控变量拆解

面对横跨「数据采集 → 重建软件 → 传输协议 → 客户端引擎后处理」的端到端延迟黑盒，凭主观体感无法区分主瓶颈所在：
- **分段隔离测量**：拆分为 4 段独立可测区间，结合同机双虚拟机有线/无线对照、8 ms 高速逐帧与激光触发标定起止点；
- **引擎 Profiler A/B 证伪与协议抓包**：用 Unity Profile Analyzer 开关对照排除客户端后处理怀疑（实测后处理帧开销极低），锁定主耗时在传输段；抓包对比 TCP 与原始 UDP 路径，定位到原始 UDP 跳过握手导致固定魔数 `actorId` 映射失效，修正协议映射后打通直测链路。

```mermaid
flowchart LR
    P["采集端"] -->|"段 1: 逐帧标定"| SW["重建软件"]
    SW -->|"段 2: 抓包与对照"| G["客户端接收"]
    G -->|"段 3: 协议映射"| IK["引擎后处理"]
    IK -->|"段 4: 开关对照"| OUT["终端呈现"]
```

---

## 2. 多分支研发防返工治理与引擎单机多端直测

- **9 周分支验收节奏**：针对开发分支不稳定时过早关单导致主干合入冲突与返工无追踪，推动落地「开发分支冒烟 → 周迭代合入 → 封版 → QA 统一主干/发布分支验收」流程，保障大型跨国虚拟赛事稳定完赛。
- **引擎内单机多端直测**：将需要多人多台设备联调的手工冒烟，推动改造为引擎内单机模拟裁判与多选手端直测，把单次冒烟从多人 20–30 分钟压到单人 5–10 分钟。

---

## 3. 精选 5 大底层工程根因排障复盘

详单见 [**`engineering-postmortems.md`**](./engineering-postmortems.md)，涵盖：
1. **协议层**：原始 UDP 无握手跳过初始化导致魔数 `actorId` 映射失效；
2. **操作系统并发层**：V1 单测 `rewind` 1/12 概率失败 → 定位为 Windows `tmp+rename` 原子写与文件索引锁冲突触发 `EPERM`；
3. **跨平台 CI 层**：修改 3 个文件却报全仓 60 文件变更 → 定位为 `core.autocrlf=true` CRLF vs 基准 LF 哈希错配；
4. **多 Agent 可观测性层**：流水线降级只报 `"pipeline failed"` → 补齐前置异常捕获与精确 `stepId` 追踪；
5. **前端 DOM 与状态层**：全局同名 DOM ID 绑定隐藏层与 `</textarea>` 未转义串台修复。

---

## 4. 净室离线工程门禁（Unity 无锁 Roslyn 编译 × 零假配置 × 防主线程死锁）

详单与可运行脚本见 [**`./unity-offline-gates/`**](./unity-offline-gates/)（兼容 Windows PowerShell 5.1 与 Linux/macOS `pwsh 7`）：

- **Gate A — 离线无锁 Roslyn 编译（仅本地 Windows Unity 运行机）**：[`unity-offline-roslyn-and-config-gate.ps1`](./unity-offline-gates/unity-offline-roslyn-and-config-gate.ps1) 直读 `Library/Bee/artifacts/*.dag/*.rsp`，将产物重定向至临时目录后调用 Unity 自带 `dotnet.exe` + `csc.dll` 无锁验编，不抢占 Unity Editor 工程锁；在无 Bee 缓存或 Linux CI 上显式标记 **`SKIPPED`**（绝不伪装通过，传 `-RequireRoslyn` 则直接以退出码 `1` 拦截）。
- **Gate B — 零假配置双向静态校验（跨平台便携 CI）**：剥离 C# 注释并保留字符串字面量，双向排查 JSON 中从未被脚本读取的死配置（`[dead-config]`）与脚本中引用但 JSON 未定义的幽灵配置（`[phantom-config]`）。
- **Gate C — Unity 主线程防死锁扫描（跨平台便携 CI）**：扫描运行期 C# 阻塞同步等待（`.GetAwaiter().GetResult()`、`.Result`、`.Wait(`）防止 `UnitySynchronizationContext` 死锁，支持 `Tests/` 路径白名单与行级 `// ALLOW_BLOCKING_WAIT` 显式豁免。
- **受控红 → 绿自检套件（`5/5` 全绿）**：使用 [`test-fixtures/`](./unity-offline-gates/test-fixtures/) 合成夹具验证 3 项受控红阻断与 2 项绿通/诚实跳过，运行 [`test_unity_offline_gates.py`](./unity-offline-gates/test_unity_offline_gates.py) 或 [`test_unity_offline_gates.ps1`](./unity-offline-gates/test_unity_offline_gates.ps1)：
  - `python 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.py`
  - `pwsh -NoProfile -File 04-systems-benchmark-and-governance/unity-offline-gates/test_unity_offline_gates.ps1`
