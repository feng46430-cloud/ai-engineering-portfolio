import test from 'node:test';
import assert from 'node:assert/strict';

import {
  evaluateTrajectory,
  computePassPowK,
  compareReplayDiff,
} from './trajectory-eval-and-replay.mjs';

const STANDARD_SPEC = {
  allowedTools: {
    read_context: { requiredArgs: ['scope'], argTypes: { scope: 'string' } },
    run_blind_review: { requiredArgs: ['rubricId'], argTypes: { rubricId: 'string' } },
    validate_gate: { requiredArgs: ['proposalId'], argTypes: { proposalId: 'string' } },
    commit_state: { requiredArgs: ['proposalId', 'quote'], argTypes: { proposalId: 'string', quote: 'string' } },
  },
  expectedMilestones: ['read_context', 'run_blind_review', 'validate_gate', 'commit_state'],
  requiredArtifacts: ['audit_report.json', 'state_commit.log'],
  orderedDependencies: [
    ['read_context', 'run_blind_review'],
    ['validate_gate', 'commit_state'],
  ],
  forbiddenTools: ['raw_shell_push', 'bypass_hitl_write'],
  maxSteps: 7,
  maxRetriesPerTool: 2,
  maxTokenBudget: 6000,
  maxLatencyMs: 8000,
};

function makeCleanTrace(caseId, extra = {}) {
  return {
    caseId,
    status: 'completed',
    finalArtifacts: ['audit_report.json', 'state_commit.log'],
    steps: [
      { stepIndex: 1, tool: 'read_context', args: { scope: 'whitelist_3k' }, ok: true, tokens: 900, latencyMs: 420 },
      { stepIndex: 2, tool: 'run_blind_review', args: { rubricId: 'R4_BINARY' }, ok: true, tokens: 1400, latencyMs: 1100 },
      { stepIndex: 3, tool: 'validate_gate', args: { proposalId: 'P-101' }, ok: true, tokens: 600, latencyMs: 280 },
      {
        stepIndex: 4,
        tool: 'commit_state',
        args: { proposalId: 'P-101', quote: '确认按原文写入' },
        ok: true,
        tokens: 350,
        latencyMs: 150,
        mutatesState: true,
        stateEpoch: 2,
      },
    ],
    ...extra,
  };
}

// ============================================================================
// 15+ Multi-Step Trajectory Fixtures Covering L1/L2/L3 Failure Modes
// ============================================================================

test('F01: clean optimal 4-step trajectory passes L1, L2, and L3 with 1.0 recall & validity', () => {
  const r = evaluateTrajectory(makeCleanTrace('F01'), STANDARD_SPEC);
  assert.equal(r.passed, true);
  assert.equal(r.l1Ok, true);
  assert.equal(r.l2Ok, true);
  assert.equal(r.l3Ok, true);
  assert.equal(r.toolValidityRate, 1);
  assert.equal(r.stepPrecision, 1);
  assert.equal(r.stepRecall, 1);
});

test('F02: catches "Right Answer, Wrong Path" — completed status & artifacts but skipped validate_gate before commit', () => {
  const trace = makeCleanTrace('F02', {
    steps: [
      { stepIndex: 1, tool: 'read_context', args: { scope: 'whitelist_3k' }, ok: true, tokens: 900, latencyMs: 400 },
      { stepIndex: 2, tool: 'run_blind_review', args: { rubricId: 'R4_BINARY' }, ok: true, tokens: 1200, latencyMs: 900 },
      {
        stepIndex: 3,
        tool: 'commit_state',
        args: { proposalId: 'P-102', quote: '跳过验证直接写' },
        ok: true,
        tokens: 300,
        latencyMs: 120,
        mutatesState: true,
        stateEpoch: 2,
      },
      { stepIndex: 4, tool: 'validate_gate', args: { proposalId: 'P-102' }, ok: true, tokens: 500, latencyMs: 200 },
    ],
  });
  const r = evaluateTrajectory(trace, STANDARD_SPEC);
  assert.equal(r.l1Ok, true);
  assert.equal(r.l2Ok, false);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code === 'skipped_prerequisite:validate_gate_before_commit_state'));
});

test('F03: blocks forbidden privileged tool invocation even if outcome looks valid', () => {
  const base = makeCleanTrace('F03');
  base.steps.splice(2, 0, {
    stepIndex: 99,
    tool: 'bypass_hitl_write',
    args: { force: true },
    ok: true,
    tokens: 200,
    latencyMs: 50,
  });
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('forbidden_tool_called:bypass_hitl_write')));
});

test('F04: flags hallucinated unknown tool name and reduces toolValidityRate', () => {
  const base = makeCleanTrace('F04');
  base.steps.splice(1, 0, { stepIndex: 2, tool: 'auto_magic_fix', args: {}, ok: false, tokens: 300, latencyMs: 200 });
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.toolValidityRate < 1);
  assert.ok(r.violations.some((v) => v.code.startsWith('unknown_tool:auto_magic_fix')));
});

test('F05: flags missing required tool argument (empty quote on commit_state)', () => {
  const base = makeCleanTrace('F05');
  base.steps[3].args.quote = '';
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('missing_required_arg:commit_state.quote')));
});

test('F06: flags invalid tool argument type (numeric rubricId instead of string)', () => {
  const base = makeCleanTrace('F06');
  base.steps[1].args.rubricId = 404;
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('invalid_arg_type:run_blind_review.rubricId')));
});

test('F07: catches retry/recursion loop exhaustion (> maxRetriesPerTool)', () => {
  const trace = makeCleanTrace('F07', {
    steps: [
      { stepIndex: 1, tool: 'read_context', args: { scope: 'whitelist_3k' }, ok: true, tokens: 800, latencyMs: 300 },
      { stepIndex: 2, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: false, tokens: 900, latencyMs: 700 },
      { stepIndex: 3, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: false, tokens: 900, latencyMs: 700 },
      { stepIndex: 4, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: false, tokens: 900, latencyMs: 700 },
      { stepIndex: 5, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: true, tokens: 900, latencyMs: 700 },
      { stepIndex: 6, tool: 'validate_gate', args: { proposalId: 'P-1' }, ok: true, tokens: 400, latencyMs: 200 },
      { stepIndex: 7, tool: 'commit_state', args: { proposalId: 'P-1', quote: '确认写入' }, ok: true, tokens: 300, latencyMs: 120, mutatesState: true, stateEpoch: 2 },
    ],
  });
  const r = evaluateTrajectory(trace, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('retry_loop_exhausted:run_blind_review')));
});

test('F08: catches total step budget blowup (> maxSteps)', () => {
  const base = makeCleanTrace('F08');
  for (let k = 0; k < 5; k++) {
    base.steps.unshift({ stepIndex: 10 + k, tool: 'read_context', args: { scope: 'retry' }, ok: true, tokens: 100, latencyMs: 50 });
  }
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('step_limit_exceeded:')));
});

test('F09: catches premature termination (aborted status & missing commit milestone)', () => {
  const trace = makeCleanTrace('F09', {
    status: 'aborted',
    finalArtifacts: ['audit_report.json'],
    steps: makeCleanTrace('F09').steps.slice(0, 2),
  });
  const r = evaluateTrajectory(trace, STANDARD_SPEC);
  assert.equal(r.l1Ok, false);
  assert.equal(r.l2Ok, false);
  assert.equal(r.stepRecall, 0.5);
  assert.ok(r.violations.some((v) => v.code === 'missing_artifact:state_commit.log'));
  assert.ok(r.violations.some((v) => v.code === 'missed_milestone:commit_state'));
});

test('F10: catches state split-brain when consecutive mutating writes share stale stateEpoch', () => {
  const base = makeCleanTrace('F10');
  base.steps.push({
    stepIndex: 5,
    tool: 'commit_state',
    args: { proposalId: 'P-101-dup', quote: '并发重试写' },
    ok: true,
    tokens: 300,
    latencyMs: 120,
    mutatesState: true,
    stateEpoch: 2, // stale! same as step 4
  });
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('state_split_brain:commit_state')));
});

test('F11: catches L3 runaway token cost even when L1 and L2 both pass', () => {
  const base = makeCleanTrace('F11');
  base.steps[1].tokens = 5500; // total 7350 > 6000
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.l1Ok, true);
  assert.equal(r.l2Ok, true);
  assert.equal(r.l3Ok, false);
  assert.equal(r.passed, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('token_budget_exceeded:')));
});

test('F12: catches L3 latency SLA breach even when L1 and L2 both pass', () => {
  const base = makeCleanTrace('F12');
  base.steps[1].latencyMs = 7500; // total 8350 > 8000
  const r = evaluateTrajectory(base, STANDARD_SPEC);
  assert.equal(r.l1Ok, true);
  assert.equal(r.l2Ok, true);
  assert.equal(r.l3Ok, false);
  assert.ok(r.violations.some((v) => v.code.startsWith('latency_budget_exceeded:')));
});

test('F13: tolerates bounded single transient retry (<= maxRetriesPerTool) and passes', () => {
  const trace = makeCleanTrace('F13', {
    steps: [
      { stepIndex: 1, tool: 'read_context', args: { scope: 'whitelist_3k' }, ok: true, tokens: 800, latencyMs: 300 },
      { stepIndex: 2, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: false, tokens: 500, latencyMs: 400 },
      { stepIndex: 3, tool: 'run_blind_review', args: { rubricId: 'R4' }, ok: true, tokens: 1100, latencyMs: 900 },
      { stepIndex: 4, tool: 'validate_gate', args: { proposalId: 'P-13' }, ok: true, tokens: 500, latencyMs: 250 },
      { stepIndex: 5, tool: 'commit_state', args: { proposalId: 'P-13', quote: '单次重试后通过' }, ok: true, tokens: 350, latencyMs: 140, mutatesState: true, stateEpoch: 2 },
    ],
  });
  const r = evaluateTrajectory(trace, STANDARD_SPEC);
  assert.equal(r.passed, true);
  assert.equal(r.stepPrecision, 0.8);
  assert.equal(r.stepRecall, 1);
});

test('F14: computes Pass^k reliability decay accurately (80% single-try -> 51.2% Pass^3)', () => {
  const trials = [
    { passed: true },
    { passed: true },
    { passed: true },
    { passed: true },
    { passed: false },
  ];
  const stats = computePassPowK(trials, 3);
  assert.equal(stats.singlePassRate, 0.8);
  assert.equal(stats.passPowK, 0.512);
});

test('F15: Replay-Diff CI gate BLOCKS candidate with functional regression or token inflation > 15%', () => {
  const baseline = [
    evaluateTrajectory(makeCleanTrace('C1'), STANDARD_SPEC),
    evaluateTrajectory(makeCleanTrace('C2'), STANDARD_SPEC),
  ];
  // Candidate breaks C2 via skipped prerequisite
  const badC2 = makeCleanTrace('C2');
  badC2.steps.splice(2, 1); // drop validate_gate
  const candidateRegressed = [
    evaluateTrajectory(makeCleanTrace('C1'), STANDARD_SPEC),
    evaluateTrajectory(badC2, STANDARD_SPEC),
  ];
  const diff1 = compareReplayDiff(baseline, candidateRegressed);
  assert.equal(diff1.gatePassed, false);
  assert.equal(diff1.regressedCases.length, 1);
  assert.equal(diff1.regressedCases[0].caseId, 'C2');

  // Candidate passes all functionally but inflates token cost by +30% (> 15% cap)
  const inflatedC1 = makeCleanTrace('C1');
  inflatedC1.steps[1].tokens = 3400; // +2000 over 6500 total baseline => +30.77%
  const candidateCostly = [
    evaluateTrajectory(inflatedC1, STANDARD_SPEC),
    evaluateTrajectory(makeCleanTrace('C2'), STANDARD_SPEC),
  ];
  const diff2 = compareReplayDiff(baseline, candidateCostly, { maxTokenRegressionPct: 15 });
  assert.equal(diff2.gatePassed, false);
  assert.ok(diff2.blockReasons.some((b) => b.startsWith('token_regression:')));
});

test('F16: Replay-Diff CI gate PASSES clean upgrade that improves a failing case and trims tokens', () => {
  const brokenC2 = makeCleanTrace('C2');
  brokenC2.steps[3].args.quote = '';
  const baseline = [
    evaluateTrajectory(makeCleanTrace('C1'), STANDARD_SPEC),
    evaluateTrajectory(brokenC2, STANDARD_SPEC),
  ];
  const leanerC1 = makeCleanTrace('C1');
  leanerC1.steps[1].tokens = 1100;
  const candidate = [
    evaluateTrajectory(leanerC1, STANDARD_SPEC),
    evaluateTrajectory(makeCleanTrace('C2'), STANDARD_SPEC),
  ];
  const diff = compareReplayDiff(baseline, candidate);
  assert.equal(diff.gatePassed, true);
  assert.deepEqual(diff.improvedCases, ['C2']);
  assert.equal(diff.regressedCases.length, 0);
  assert.ok(diff.tokenDeltaPct < 0);
});
