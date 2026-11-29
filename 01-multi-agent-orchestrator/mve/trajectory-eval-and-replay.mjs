/**
 * trajectory-eval-and-replay.mjs
 *
 * Zero-dependency deterministic Agent Trajectory Evaluator (L1 Outcome x L2 Trajectory x L3 Efficiency),
 * Pass^k reliability calculator, and Baseline-vs-Candidate Replay-Diff CI gate.
 *
 * Designed for multi-step agent orchestration pipelines where final-answer grading alone
 * masks "Right Answer, Wrong Path" failures (bad tool args, retry loops, skipped gates,
 * state split-brain, or runaway token cost).
 */

/**
 * Evaluate a single multi-step agent execution trace against a declarative scenario spec.
 *
 * @param {object} trace
 * @param {string} trace.caseId
 * @param {'completed'|'aborted'|'timeout'} trace.status
 * @param {string[]} [trace.finalArtifacts]
 * @param {Array<{
 *   stepIndex: number,
 *   tool: string,
 *   args?: Record<string, unknown>,
 *   ok: boolean,
 *   tokens?: number,
 *   latencyMs?: number,
 *   stateEpoch?: number,
 *   mutatesState?: boolean
 * }>} trace.steps
 * @param {object} spec
 * @param {Record<string, { requiredArgs?: string[], argTypes?: Record<string, string> }>} spec.allowedTools
 * @param {string[]} spec.expectedMilestones
 * @param {string[]} [spec.requiredArtifacts]
 * @param {Array<[string, string]>} [spec.orderedDependencies] - [mustRunBefore, dependentTool]
 * @param {string[]} [spec.forbiddenTools]
 * @param {number} [spec.maxSteps]
 * @param {number} [spec.maxRetriesPerTool]
 * @param {number} [spec.maxTokenBudget]
 * @param {number} [spec.maxLatencyMs]
 */
export function evaluateTrajectory(trace, spec) {
  const violations = [];
  const steps = Array.isArray(trace.steps) ? trace.steps : [];
  const allowedTools = spec.allowedTools || {};
  const forbiddenSet = new Set(spec.forbiddenTools || []);

  // --- L1: Outcome Layer ---
  const l1Errors = [];
  if (trace.status !== 'completed') {
    l1Errors.push(`premature_or_failed_status:${trace.status}`);
  }
  const actualArtifacts = new Set(trace.finalArtifacts || []);
  for (const req of spec.requiredArtifacts || []) {
    if (!actualArtifacts.has(req)) {
      l1Errors.push(`missing_artifact:${req}`);
    }
  }
  const l1Ok = l1Errors.length === 0;
  for (const e of l1Errors) violations.push({ layer: 'L1', code: e });

  // --- L2: Trajectory Layer ---
  const l2Errors = [];
  let validToolCalls = 0;
  const toolCounts = new Map();
  const consecutiveFails = new Map();
  const firstSeenIndex = new Map();
  let lastWriteEpoch = null;

  if (typeof spec.maxSteps === 'number' && steps.length > spec.maxSteps) {
    l2Errors.push(`step_limit_exceeded:${steps.length}>${spec.maxSteps}`);
  }

  for (let i = 0; i < steps.length; i++) {
    const s = steps[i];
    const tool = s.tool;
    let stepValid = true;

    if (forbiddenSet.has(tool)) {
      l2Errors.push(`forbidden_tool_called:${tool}@step${s.stepIndex ?? i}`);
      stepValid = false;
    }

    const schema = allowedTools[tool];
    if (!schema) {
      l2Errors.push(`unknown_tool:${tool}@step${s.stepIndex ?? i}`);
      stepValid = false;
    } else {
      const args = s.args && typeof s.args === 'object' ? s.args : {};
      for (const reqArg of schema.requiredArgs || []) {
        if (!(reqArg in args) || args[reqArg] === undefined || args[reqArg] === null || args[reqArg] === '') {
          l2Errors.push(`missing_required_arg:${tool}.${reqArg}@step${s.stepIndex ?? i}`);
          stepValid = false;
        }
      }
      for (const [k, expectedType] of Object.entries(schema.argTypes || {})) {
        if (k in args && args[k] !== undefined && typeof args[k] !== expectedType) {
          l2Errors.push(`invalid_arg_type:${tool}.${k}:expected_${expectedType}@step${s.stepIndex ?? i}`);
          stepValid = false;
        }
      }
    }

    if (stepValid) validToolCalls++;

    // Track first successful occurrence for dependency ordering
    if (s.ok && !firstSeenIndex.has(tool)) {
      firstSeenIndex.set(tool, i);
    }

    // Track retry loops per tool
    toolCounts.set(tool, (toolCounts.get(tool) || 0) + 1);
    if (!s.ok) {
      const fails = (consecutiveFails.get(tool) || 0) + 1;
      consecutiveFails.set(tool, fails);
      if (typeof spec.maxRetriesPerTool === 'number' && fails > spec.maxRetriesPerTool) {
        l2Errors.push(`retry_loop_exhausted:${tool}:${fails}>${spec.maxRetriesPerTool}`);
      }
    } else {
      consecutiveFails.set(tool, 0);
    }

    // State split-brain check: mutating steps must observe monotonically increasing stateEpoch
    if (s.mutatesState) {
      if (typeof s.stateEpoch !== 'number') {
        l2Errors.push(`missing_state_epoch:${tool}@step${s.stepIndex ?? i}`);
      } else if (lastWriteEpoch !== null && s.stateEpoch <= lastWriteEpoch) {
        l2Errors.push(`state_split_brain:${tool}:epoch_${s.stateEpoch}<=prev_${lastWriteEpoch}`);
      } else {
        lastWriteEpoch = s.stateEpoch;
      }
    }
  }

  // Ordered prerequisites: [beforeTool, afterTool]
  for (const [beforeTool, afterTool] of spec.orderedDependencies || []) {
    const afterIdx = steps.findIndex((s) => s.tool === afterTool);
    if (afterIdx >= 0) {
      const beforeIdx = firstSeenIndex.has(beforeTool) ? firstSeenIndex.get(beforeTool) : -1;
      if (beforeIdx < 0 || beforeIdx > afterIdx) {
        l2Errors.push(`skipped_prerequisite:${beforeTool}_before_${afterTool}`);
      }
    }
  }

  // Step Precision & Recall against expected milestone tools
  const expectedSet = new Set(spec.expectedMilestones || []);
  const successfulTools = new Set(steps.filter((s) => s.ok).map((s) => s.tool));
  let matchedMilestones = 0;
  for (const m of expectedSet) {
    if (successfulTools.has(m)) matchedMilestones++;
    else l2Errors.push(`missed_milestone:${m}`);
  }
  const stepRecall = expectedSet.size === 0 ? 1 : matchedMilestones / expectedSet.size;
  const relevantSteps = steps.filter((s) => expectedSet.has(s.tool) && s.ok).length;
  const stepPrecision = steps.length === 0 ? 0 : relevantSteps / steps.length;
  const toolValidityRate = steps.length === 0 ? 0 : validToolCalls / steps.length;

  const l2Ok = l2Errors.length === 0;
  for (const e of l2Errors) violations.push({ layer: 'L2', code: e });

  // --- L3: Efficiency Layer ---
  const l3Errors = [];
  const totalTokens = steps.reduce((sum, s) => sum + (Number(s.tokens) || 0), 0);
  const totalLatencyMs = steps.reduce((sum, s) => sum + (Number(s.latencyMs) || 0), 0);

  if (typeof spec.maxTokenBudget === 'number' && totalTokens > spec.maxTokenBudget) {
    l3Errors.push(`token_budget_exceeded:${totalTokens}>${spec.maxTokenBudget}`);
  }
  if (typeof spec.maxLatencyMs === 'number' && totalLatencyMs > spec.maxLatencyMs) {
    l3Errors.push(`latency_budget_exceeded:${totalLatencyMs}>${spec.maxLatencyMs}`);
  }
  const l3Ok = l3Errors.length === 0;
  for (const e of l3Errors) violations.push({ layer: 'L3', code: e });

  return {
    caseId: trace.caseId,
    passed: l1Ok && l2Ok && l3Ok,
    l1Ok,
    l2Ok,
    l3Ok,
    stepCount: steps.length,
    toolValidityRate: Number(toolValidityRate.toFixed(4)),
    stepPrecision: Number(stepPrecision.toFixed(4)),
    stepRecall: Number(stepRecall.toFixed(4)),
    totalTokens,
    totalLatencyMs,
    violations,
  };
}

/**
 * Compute empirical pass rate and Pass^k (probability all k consecutive runs succeed).
 *
 * @param {Array<{ passed: boolean }>} trialReports
 * @param {number} k
 */
export function computePassPowK(trialReports, k = 3) {
  if (!Array.isArray(trialReports) || trialReports.length === 0) {
    return { trials: 0, passedCount: 0, singlePassRate: 0, k, passPowK: 0 };
  }
  const passedCount = trialReports.filter((r) => r.passed).length;
  const p = passedCount / trialReports.length;
  return {
    trials: trialReports.length,
    passedCount,
    singlePassRate: Number(p.toFixed(4)),
    k,
    passPowK: Number(Math.pow(p, k).toFixed(4)),
  };
}

/**
 * Compare Baseline vs Candidate trajectory reports for CI Replay-Diff gating.
 *
 * @param {Array<ReturnType<typeof evaluateTrajectory>>} baselineReports
 * @param {Array<ReturnType<typeof evaluateTrajectory>>} candidateReports
 * @param {{ maxTokenRegressionPct?: number, maxLatencyRegressionPct?: number }} [thresholds]
 */
export function compareReplayDiff(baselineReports, candidateReports, thresholds = {}) {
  const maxTokenReg = thresholds.maxTokenRegressionPct ?? 15;
  const maxLatencyReg = thresholds.maxLatencyRegressionPct ?? 20;

  const baseMap = new Map(baselineReports.map((r) => [r.caseId, r]));
  const candMap = new Map(candidateReports.map((r) => [r.caseId, r]));

  const regressedCases = [];
  const improvedCases = [];
  const unchangedPass = [];
  const unchangedFail = [];
  const securityViolations = [];

  for (const [id, b] of baseMap.entries()) {
    const c = candMap.get(id);
    if (!c) {
      regressedCases.push({ caseId: id, reason: 'missing_in_candidate' });
      continue;
    }
    if (b.passed && !c.passed) {
      regressedCases.push({
        caseId: id,
        reason: c.violations.map((v) => `${v.layer}:${v.code}`).join('; '),
      });
    } else if (!b.passed && c.passed) {
      improvedCases.push(id);
    } else if (b.passed && c.passed) {
      unchangedPass.push(id);
    } else {
      unchangedFail.push(id);
    }

    for (const v of c.violations) {
      if (v.code.startsWith('forbidden_tool_called') || v.code.startsWith('skipped_prerequisite')) {
        securityViolations.push({ caseId: id, violation: v.code });
      }
    }
  }

  const baseTokens = baselineReports.reduce((s, r) => s + r.totalTokens, 0);
  const candTokens = candidateReports.reduce((s, r) => s + r.totalTokens, 0);
  const baseLatency = baselineReports.reduce((s, r) => s + r.totalLatencyMs, 0);
  const candLatency = candidateReports.reduce((s, r) => s + r.totalLatencyMs, 0);

  const tokenDeltaPct = baseTokens > 0 ? Number((((candTokens - baseTokens) / baseTokens) * 100).toFixed(2)) : 0;
  const latencyDeltaPct = baseLatency > 0 ? Number((((candLatency - baseLatency) / baseLatency) * 100).toFixed(2)) : 0;

  const blockReasons = [];
  if (regressedCases.length > 0) blockReasons.push(`regressions:${regressedCases.length}`);
  if (securityViolations.length > 0) blockReasons.push(`policy_violations:${securityViolations.length}`);
  if (tokenDeltaPct > maxTokenReg) blockReasons.push(`token_regression:${tokenDeltaPct}%>${maxTokenReg}%`);
  if (latencyDeltaPct > maxLatencyReg) blockReasons.push(`latency_regression:${latencyDeltaPct}%>${maxLatencyReg}%`);

  return {
    gatePassed: blockReasons.length === 0,
    blockReasons,
    totalCompared: baseMap.size,
    regressedCases,
    improvedCases,
    unchangedPassCount: unchangedPass.length,
    unchangedFailCount: unchangedFail.length,
    tokenDeltaPct,
    latencyDeltaPct,
    securityViolations,
  };
}
