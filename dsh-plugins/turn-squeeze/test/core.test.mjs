import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import {
  ALLOWED, POLICY, budgetSection, createBatchTool, createBudgetState, installTurnNoticePolicy,
  normalizeBudget, noticeBody, projectBudget, turnUnit, validateCalls, warningLadder,
} from '../core.js';

test('allowlist rejects mutations, recursive batches and invalid inputs', () => {
  for (const name of ['pwsh', 'write', 'edit', 'turn_batch', 'run_code']) {
    assert.throws(() => validateCalls({calls:[{name, arguments:{}}]}));
  }
  for (const calls of [[], Array(17).fill({name:'read',arguments:{}}), [{name:'read',arguments:[]}], [{name:'read',arguments:null}]]) {
    assert.throws(() => validateCalls({calls}));
  }
  assert.deepEqual(validateCalls({calls: ALLOWED.map(name => ({name,arguments:{}}))}).map(c => c.name), ALLOWED);
});

test('stable policy requires completion, permission and evidence', () => {
  assert.equal(typeof POLICY, 'string');
  for (const word of ['independent', 'verified', 'approval', 'higher-priority', 'Never claim']) assert.ok(POLICY.includes(word));
});

test('roundtrip-first policy excludes token savings and preserves cache and hard limits', () => {
  for (const clause of [
    'fewest possible model roundtrips',
    'Token volume, context length, and monetary token cost are not optimization objectives',
    'Context capacity is a hard feasibility limit',
    'required host compaction or spill policies',
    'keep stable instructions and unchanged conversation prefixes',
    'never add model roundtrips solely to improve cache-hit statistics',
  ]) assert.ok(POLICY.includes(clause), clause);
});

test('nested batch preserves scope, admission, parent, filtered content and contexts', async () => {
  const scope = {}, admission = {}, token = Symbol('parent');
  const controller = new AbortController();
  const contexts = [], inputs = [];
  let concluded = false;
  const tool = createBatchTool({}, {
    createPipeline: () => ({
      executionMode: input => {inputs.push(input); return {kind:'exclusive'};},
      prepare: async input => ({kind:'dispatch', exec:input}),
      dispatch: async () => ({kind:'post-result',result:{isError:false,value:{secret:'must-not-leak'},content:[{type:'text',text:'filtered'}]}}),
      complete: async (_exec,outcome) => outcome.result,
    }),
    executeToolBatch: async (input,pipeline) => {
      assert.equal(input.maxParallelToolCalls,4);
      for (const call of input.calls) {
        const exec = {callId:call.id,name:call.name,arguments:JSON.parse(call.arguments)};
        pipeline.executionMode(exec);
        const prepared = await pipeline.prepare(exec);
        await pipeline.complete(prepared.exec, await pipeline.dispatch(prepared.exec));
      }
      return {additionalContexts:[{role:'user',content:[{type:'text',text:'policy context'}]}],concluded:true};
    },
  });
  const result = await tool.execute({calls:[{name:'read',arguments:{file_path:'a'}},{name:'grep',arguments:{pattern:'x'}}]}, {
    callId:'outer',rootCallId:'root',token,agent:scope,toolSet:admission,signal:controller.signal,
    deferContext: context => contexts.push(context), concludeTurn: () => {concluded=true;},
  });
  assert.equal(inputs.length,2);
  for (const input of inputs) {
    assert.equal(input.agent,scope); assert.equal(input.toolSet,admission);
    assert.equal(input.parent,token); assert.equal(input.rootCallId,'root'); assert.equal(input.signal,controller.signal);
  }
  assert.deepEqual(result.results.map(r => r.name),['read','grep']);
  assert.ok(!JSON.stringify(result).includes('must-not-leak'));
  assert.equal(contexts.length,1); assert.equal(concluded,true);
  assert.equal(tool.output.render({},result).filter(block => block.text==='filtered').length,2);
});

test('partial scheduler failure forwards contexts without retrying', async () => {
  let calls = 0;
  const contexts = [];
  const problem = Object.assign(new Error('scheduler failed'), {partial:{additionalContexts:[{role:'user',content:[]}]}});
  const tool = createBatchTool({}, {createPipeline: () => ({}), executeToolBatch: async () => {calls++; throw problem;}});
  await assert.rejects(tool.execute({calls:[{name:'read',arguments:{}}]}, {
    callId:'outer',rootCallId:'outer',signal:new AbortController().signal, deferContext:c=>contexts.push(c),
  }), problem);
  assert.equal(calls,1); assert.equal(contexts.length,1);
});

test('bundle exports required runtime, locale and original SVG resources', async () => {
  const base = new URL('../',import.meta.url);
  const manifest = JSON.parse(await readFile(new URL('package.json',base),'utf8'));
  assert.match(manifest.version,/^\d+\.\d+\.\d+$/);
  assert.ok(manifest.files.includes('sdk.js'));
  for (const name of ['index.js','core.js','sdk.js','cordis.patch.yml','README.md','icon.svg','locale/en.json','locale/vi.json']) {
    assert.ok((await readFile(new URL(name,base))).length > 0);
  }
  for (const locale of ['en','vi']) {
    const data = JSON.parse(await readFile(new URL('locale/'+locale+'.json',base),'utf8'));
    assert.ok(data.meta.title && data.meta.description);
  }
  const svg = await readFile(new URL('icon.svg',base),'utf8');
  assert.ok(svg.includes('viewBox="0 0 36 36"'));
  assert.ok(!/<(?:script|style|image|foreignObject|text)\b/i.test(svg));
});

test('budget defaults normalize and invalid config is rejected', () => {
  assert.deepEqual(normalizeBudget(), {
    limit:150, remindEvery:1, countUserTurns:false, warnRatios:[0.5,0.7,0.85,0.95],
  });
  for (const bad of [
    {limit:0}, {limit:2.5}, {remindEvery:-1}, {remindEvery:51}, {countUserTurns:'yes'},
    {warnRatios:'0.5'}, {warnRatios:[0]}, {warnRatios:[1.2]},
    {warnRatios:[0.5,0.5]}, {warnRatios:[0.2,0.4,0.6,0.8,0.9,1]},
  ]) {
    assert.throws(() => normalizeBudget(bad));
  }
  assert.deepEqual(normalizeBudget({warnRatios:[]}).warnRatios, [], 'no early warning is legal');
  assert.deepEqual(normalizeBudget({warnRatios:[0.9,0.5]}).warnRatios, [0.5,0.9]);
  assert.equal(turnUnit(normalizeBudget({countUserTurns:true})), 'user turns');
  assert.equal(turnUnit(normalizeBudget()), 'model requests');
});

test('warning ladder scales with the cap and leaves room before it', () => {
  const budget = normalizeBudget();
  assert.deepEqual(warningLadder(budget).map(m => [m.key, m.at]), [
    ['headroom',75],['converge',105],['plan',128],['close',143],
  ]);
  // The last warning still leaves 7 of 150 turns, never a 149-of-150 scramble.
  assert.equal(150 - warningLadder(budget).at(-1).at, 7);
  // A tiny cap collapses duplicates instead of emitting several notices in one step.
  const tiny = warningLadder(normalizeBudget({limit:3}));
  assert.deepEqual(tiny.map(m => [m.key, m.at]), [['headroom',2],['converge',3]]);
});

test('soft cap never denies: every level warns once, in order, before the cap', () => {
  const budget = normalizeBudget();
  const state = createBudgetState();
  const notices = [];
  const stages = [];
  for (let step = 1; step <= budget.limit; step++) {
    const projected = projectBudget(state, 1, budget);
    assert.equal(projected.over, false);
    assert.equal(projected.remaining, budget.limit - step);
    stages.push(projected.stage);
    if (projected.notify) notices.push([projected.spent, projected.stage]);
    state.steps = projected.steps;
    state.turn = projected.turn;
    state.reached = projected.reached;
  }
  assert.deepEqual(notices, [[75,'headroom'],[105,'converge'],[128,'plan'],[143,'close']]);
  assert.equal(stages[0], 'none');
  assert.equal(stages.at(-1), 'close');
  const over = projectBudget(state, 1, budget);
  assert.equal(over.over, true);
  assert.equal(over.stage, 'over');
  assert.equal(over.notify, true);
  // remindEvery 1 repeats every step past the cap, and stays non-blocking.
  assert.equal(projectBudget({...state, steps:151, overNotified:true}, 1, budget).notify, true);
  assert.equal(projectBudget({...state, steps:151, overNotified:true}, 1, budget).over, true);
});

test('remindEvery throttles repeats past the cap', () => {
  const budget = normalizeBudget({limit:10, remindEvery:3});
  const base = {turn:0, reached:4, overNotified:true};
  assert.equal(
    projectBudget({...base, steps:10, overNotified:false}, 1, budget).notify,
    true, 'first pass of the cap always notifies',
  );
  assert.equal(projectBudget({...base, steps:11}, 1, budget).notify, false, 'spent 12 is throttled');
  assert.equal(projectBudget({...base, steps:12}, 1, budget).notify, true, 'spent 13 repeats every 3');
  assert.equal(projectBudget({...base, steps:13}, 1, budget).notify, false, 'spent 14 is throttled');
  assert.equal(projectBudget({...base, steps:13}, 1, budget).over, true);
  const silent = normalizeBudget({limit:10, remindEvery:0});
  assert.equal(projectBudget({...base, steps:20}, 1, silent).notify, false);
});

test('notice text escalates and always says nothing is locked', () => {
  const budget = normalizeBudget();
  const seen = [];
  for (const [stage, spent] of [['headroom',75],['converge',105],['plan',128],['close',143],['over',151]]) {
    const body = noticeBody(budget, stage, spent);
    assert.ok(body.text.includes('nothing is locked') || body.text.includes('Nothing is blocked'));
    assert.ok(body.text.includes(String(budget.limit)));
    assert.ok(body.summary.length <= 120);
    seen.push(body.text);
  }
  assert.ok(seen[0].includes('Halfway marker'));
  assert.ok(seen[1].includes('Start converging'));
  assert.ok(seen[2].includes('Plan the wrap-up'));
  assert.ok(seen[3].includes('room left to react'));
  assert.ok(seen[4].includes('not a wall'));
  const section = budgetSection(budget);
  assert.ok(section.includes('never locks'));
  assert.ok(section.includes('150 model requests'));
  for (const mark of ['75 (50%)','105 (70%)','128 (85%)','143 (95%)']) assert.ok(section.includes(mark));
  assert.ok(budgetSection(normalizeBudget({warnRatios:[], limit:7})).includes('no early warning'));
});

test('installTurnNoticePolicy escalates notices without denying or rejecting', async () => {
  const handlers = {};
  const logs = [];
  const ctx = {
    on(event, fn) { handlers[event] = fn; },
    logger: {warn: message => logs.push(message)},
  };
  const host = {
    createUserMessage: input => ({role:'user', ...input}),
    boundContextSummary: text => text.slice(0, 120),
  };
  const runtime = installTurnNoticePolicy(ctx, {limit:4, remindEvery:0}, host);
  const agent = {id:'a1'};
  const signal = new AbortController().signal;
  const step = () => handlers['agent/pre-step']({agent, turn:1, step:1, signal},
    async () => ({kind:'enter', messages:[{role:'user', content:[]}]}));
  const texts = [];
  for (let i = 1; i <= 4; i++) {
    const decision = await step();
    assert.equal(decision.kind, 'enter');
    assert.equal(decision.messages.length, i === 1 ? 1 : 2);
    const notice = decision.messages.at(-1);
    if (i > 1) {
      assert.equal(notice.source.kind, 'turn-squeeze');
      assert.equal(notice.source.form, 'notice');
      texts.push(notice.content[0].text);
    }
  }
  assert.ok(texts[0].includes('Halfway marker'));
  assert.ok(texts[1].includes('Start converging'));
  assert.ok(texts[2].includes('Plan the wrap-up'));
  assert.equal(logs.length, 0);
  const over = await step();
  assert.equal(over.kind, 'enter', 'past the cap the step is still admitted');
  assert.ok(over.messages.at(-1).content[0].text.includes('not a wall'));
  assert.equal(logs.length, 1);
  assert.equal((await step()).messages.length, 1, 'remindEvery 0 disables repeats');
});

test('policy preserves downstream rejection and empty steps without spending budget', async () => {
  const handlers = {};
  const ctx = {on(event, fn) { handlers[event] = fn; }, logger: {warn() {}}};
  const host = {createUserMessage: input => ({role:'user', ...input}), boundContextSummary: t => t};
  const runtime = installTurnNoticePolicy(ctx, {limit:1}, host);
  const signal = new AbortController().signal;
  assert.equal((await handlers['agent/pre-step']({agent:{id:'b'}, turn:1, step:1, signal}, async () => ({kind:'reject'}))).kind, 'reject');
  assert.equal((await handlers['agent/pre-step']({agent:{id:'b'}, turn:1, step:1, signal}, async () => ({kind:'enter', messages:[]}))).messages.length, 0);
  assert.equal(runtime.states.get('b').steps, 0);
  handlers['agent/disposed']({agent:{id:'b'}});
  assert.equal(runtime.states.has('b'), false);
});
