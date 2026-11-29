// Run with the installed Electron binary in ELECTRON_RUN_AS_NODE mode.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createBatchTool, createConfigSchema, installTurnNoticePolicy } from '../core.js';
import { loadHostModule, loadHostSchema, loadHostSdk } from '../sdk.js';
const require = createRequire(import.meta.url);
const sdkRoot = dirname(require.resolve('@deepseek-ai/dsh-tools/package.json',{paths:[process.env.DSH_INSTALL_DIR]}));
const sdk = await import(pathToFileURL(join(sdkRoot,'lib/pipeline.js')).href);
const linkedSdk = await loadHostSdk(join(process.env.DSH_INSTALL_DIR, 'package.json'));
assert.equal(linkedSdk.ToolExecutionPipeline, sdk.ToolExecutionPipeline);
assert.equal(linkedSdk.executeToolBatch, sdk.executeToolBatch);
console.log('PASS linked bundle SDK resolution: uses the installed Host SDK');
const schemaModule = await loadHostSchema(join(process.env.DSH_INSTALL_DIR, 'package.json'));
const Config = createConfigSchema(schemaModule.default);
const defaults = Config({});
assert.equal(defaults.limit, 150);
assert.equal(defaults.countUserTurns, false);
assert.deepEqual(defaults.warnRatios, [0.5, 0.7, 0.85, 0.95]);
assert.equal(defaults.remindEvery, 1);
const overridden = Config({limit:7, countUserTurns:true, remindEvery:3, warnRatios:[0.5, 0.9]});
assert.equal(overridden.limit, 7);
assert.deepEqual(overridden.warnRatios, [0.5, 0.9]);
assert.throws(() => Config({limit:0}));
console.log('PASS host Schemastery Config: defaults, overrides and validation');
// The real Host llm package owns notice message identity and summary bounds.
const llm = await loadHostModule('@deepseek-ai/dsh-llm', join(process.env.DSH_INSTALL_DIR, 'package.json'));
const handlers = {};
const warnings = [];
const noticeCtx = {on(event, fn) { handlers[event] = fn; }, logger: {warn: message => warnings.push(message)}};
const runtime = installTurnNoticePolicy(noticeCtx, {limit:4, remindEvery:0}, llm);
const noticeAgent = {id:'notice-agent'};
const signal = new AbortController().signal;
const step = () => handlers['agent/pre-step']({agent:noticeAgent, turn:1, step:1, signal},
  async () => ({kind:'enter', messages:[llm.createUserMessage({content:[{type:'text',text:'hi'}]})]}));
const s1 = await step();
assert.equal(s1.kind, 'enter');
assert.equal(s1.messages.length, 1);
const s2 = await step();
const notice = s2.messages.at(-1);
assert.equal(notice.source.kind, 'turn-squeeze');
assert.equal(notice.source.form, 'notice');
assert.ok(notice.source.summary.length <= 120);
assert.equal(typeof notice.id, 'string');
assert.ok(Object.isFrozen(notice));
assert.ok(notice.content[0].text.includes('Halfway marker'));
const s3 = await step();
assert.ok(s3.messages.at(-1).content[0].text.includes('Start converging'));
assert.equal(warnings.length, 0, 'warnings escalate before the cap without logging');
const s4 = await step();
assert.ok(s4.messages.at(-1).content[0].text.includes('Plan the wrap-up'));
const s5 = await step();
assert.equal(s5.kind, 'enter', 'past the cap the step is still admitted');
assert.ok(s5.messages.at(-1).content[0].text.includes('not a wall'));
assert.equal(warnings.length, 1);
assert.equal(warnings[0].includes('nothing was blocked'), true);
console.log('PASS escalating notice ladder: real Host message identity, no lock, warn logged once');
let active = 0, peak = 0, starts = 0;
const checked = [], completed = [];
const definitions = new Map();
const baseDefinition = {
  output: {schema:{type:'object'}, render:(_args,value)=>[{type:'text',text:value.text}]},
  isConcurrencySafe:()=>true,
  async execute(args, exec) {
    starts++; active++; peak=Math.max(peak,active);
    try {await new Promise(resolve=>setTimeout(resolve,10)); return {text:args.label??'ok', secret:'CANONICAL_SECRET'};}
    finally {active--;}
  },
};
for (const name of ['read','grep','glob','web_fetch']) definitions.set(name,{...baseDefinition,name});
const agent = {id:'integration'}, admission = {}, parent = Symbol('parent');
let rejected = false;
const ctx = {
  tools: {
    executable(name, scope, toolSet) {
      assert.equal(scope,agent); assert.equal(toolSet,admission);
      return definitions.get(name);
    },
    checkGuards(exec) {checked.push(exec); return rejected ? {reason:'test guard denied'} : undefined;},
  },
  async waterfall(_target,event,...args) {
    const next=args.pop();
    if (event==='tools/post-execute') {
      const [exec,result]=args;
      assert.equal(exec.parent,parent); assert.equal(exec.rootCallId,'outer');
      if (result.isError) return {kind:'accept'};
      return {kind:'accept',content:[{type:'text',text:'REDACTED'}],additionalContexts:[{role:'user',content:[{type:'text',text:'context'}]}]};
    }
    return next();
  },
  events:{dispatch(_mode,[_target,event,...args]) {if(event==='tools/result') completed.push(args); return [];}},
  logger:{warn:message=>{throw new Error(message);}},
};
const tool = createBatchTool(ctx,{createPipeline:()=>new sdk.ToolExecutionPipeline(ctx),executeToolBatch:sdk.executeToolBatch});
function execution(signal=new AbortController().signal) {
  const contexts=[];
  return {callId:'outer',rootCallId:'outer',token:parent,agent,toolSet:admission,signal,contexts,
    deferContext:context=>contexts.push(context),concludeTurn:()=>{throw new Error('unexpected conclusion');}};
}
const calls=Array.from({length:9},(_,index)=>({name:'read',arguments:{label:String(index)}}));
let exec=execution();
let value=await tool.execute({calls},exec);
assert.equal(value.results.length,9);
assert.equal(peak,4); assert.equal(active,0);
assert.equal(exec.contexts.length,9);
assert.ok(value.results.every(r=>!r.isError && r.content[0].text==='REDACTED'));
assert.ok(!JSON.stringify(value).includes('CANONICAL_SECRET'));
assert.equal(completed.length,9);
assert.ok(checked.every(x=>x.parent===parent && x.agent===agent && x.toolSet===admission));
console.log('PASS real DSH pipeline: bounded concurrency, policy redaction, scope, admission, parent correlation, contexts');
rejected=true;
const before=starts;
value=await tool.execute({calls:[calls[0]]},execution());
assert.equal(value.results[0].isError,true); assert.equal(starts,before);
console.log('PASS guard denial: body never runs');
rejected=false;
const controller=new AbortController(); controller.abort();
value=await tool.execute({calls},execution(controller.signal));
assert.ok(value.results.every(r=>r.isError)); assert.equal(starts,before); assert.equal(active,0);
console.log('PASS cancellation before dispatch: no side effects');
// Default-exclusive tools must not be forced into parallel execution.
definitions.set('read',{...definitions.get('read'),isConcurrencySafe:()=>false});
peak=0;
await tool.execute({calls:calls.slice(0,3)},execution());
assert.equal(peak,1);
console.log('PASS exclusive classifier: serialized bodies inside one model roundtrip');
// Cancellation after dispatch must drain the started bodies.
definitions.set('read',{...definitions.get('read'),isConcurrencySafe:()=>true});
const during=new AbortController();
const pending=tool.execute({calls},execution(during.signal));
setTimeout(()=>during.abort(),2);
value=await pending;
assert.equal(active,0); assert.ok(value.results.every(r=>r.isError));
console.log('PASS in-flight cancellation: drained before return');
