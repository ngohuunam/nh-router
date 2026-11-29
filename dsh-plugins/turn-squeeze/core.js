export const POLICY = `## Turn economy: strict execution discipline
Minimize model roundtrips needed to finish the user's task correctly. A turn here means a model response/request cycle, not a user message. Optimize end-to-end completion, not merely short answers.
Priority order: (1) correct, authorized, verified completion; (2) the fewest possible model roundtrips; (3) preserve prompt-cache reuse among approaches with comparable roundtrip counts. Token volume, context length, and monetary token cost are not optimization objectives in this profile.
- Spend as much relevant input, output, and reasoning context as needed to avoid another model roundtrip. Prefer one sufficiently complete evidence batch and a well-reasoned implementation over tiny responses, fragmented reads, and repeated trial-and-error. Do not shorten useful evidence, answers, or tool results merely to save tokens.
- Context capacity is a hard feasibility limit, not a savings target. Respect actual model/context/output limits and required host compaction or spill policies. Do not disable them, claim unlimited context, request hidden reasoning, or bulk-read unrelated material just to consume tokens. When a limit is reached, preserve decision-critical evidence and use the supported continuation mechanism.
- Prefer cache-compatible execution when roundtrip counts are comparable: keep stable instructions and unchanged conversation prefixes, reuse existing evidence, and avoid gratuitous prompt rewriting, model/provider switching, or cache busting. Cache reuse is a preference, not a guaranteed outcome; never add model roundtrips solely to improve cache-hit statistics.
- Before each tool response, collect every currently known independent read or search. Execute them together in one native parallel batch, one existing program-tool call, or turn_batch. Prefer an existing batching capability when it already solves the task. Do not serialize independent file reads across model responses.
- Inspect enough relevant context in that batch to make a coherent edit. Reuse evidence already obtained. Read small relevant files completely. For large files, choose complete relevant sections or the full file when needed to resolve dependencies in one pass; use bounded ranges for relevance or actual limits, never solely to reduce token usage. Never re-read unchanged material or repeat a failed call without a new reason.
- Group known, nonconflicting edits into one coherent mutation phase when existing tools support it. Keep dependent operations sequential. Run relevant checks together, collect every outcome, and fix observed failures before completion.
- Use reasonable task defaults and continue authorized work. Ask only when missing information materially changes the result or permission is actually required. Do not ask permission for already-authorized reversible work.
- Avoid status polling, redundant plans, speculative extra investigation and cosmetic churn. Await the supported completion signal; keep required progress communication concise.
- Persist until the requested result is complete and verified. Never claim unperformed work, skip necessary validation, suppress errors, or stop early to save turns. User limits, sandbox permissions, approval requirements, tool contracts and higher-priority instructions remain binding.
This is a stable policy: do not add per-step counters, rewrite conversation history, or rotate cache prefixes to implement turn economy.`;

export const ALLOWED = Object.freeze(['read', 'glob', 'grep', 'web_fetch']);
const allowed = new Set(ALLOWED);
const MAX_CALLS = 16;
export function validateCalls(args) {
  if (!args || !Array.isArray(args.calls) || args.calls.length < 1 || args.calls.length > MAX_CALLS) {
    throw new Error('calls must contain 1–16 independent read/search operations');
  }
  for (const call of args.calls) {
    if (!call || !allowed.has(call.name)) throw new Error('Only read, glob, grep and web_fetch are allowed');
    if (!call.arguments || Array.isArray(call.arguments) || typeof call.arguments !== 'object') {
      throw new Error('Each arguments value must be an object');
    }
  }
  return args.calls;
}

export function createBatchTool(ctx, sdk) {
  return {
    name: 'turn_batch',
    description: 'Run independent file reads, path searches, content searches or URL fetches in one roundtrip. Minimize model roundtrips rather than token/context volume; preserve cache when roundtrip counts are comparable. Returns ordered finalized results and individual failure flags. Prefer an existing program/parallel tool when it already batches these operations.',
    parameters: {
      type: 'object', additionalProperties: false, required: ['calls'],
      properties: {calls: {type: 'array', minItems: 1, maxItems: MAX_CALLS,
        description: 'Independent operations; no item may depend on another item result. Arguments follow the named tool schema.',
        items: {type: 'object', additionalProperties: false, required: ['name', 'arguments'],
          properties: {name: {type: 'string', enum: ALLOWED}, arguments: {type: 'object', additionalProperties: true}},
        },
      }},
    },
    output: {
      schema: {type: 'object', required: ['results'], additionalProperties: false,
        properties: {results: {type: 'array', items: {type: 'object', additionalProperties: false,
          required: ['name', 'isError', 'content'], properties: {
            name: {type: 'string'}, isError: {type: 'boolean'}, content: {type: 'array', items: {}},
          },
        }}},
      },
      render: (_args, value) => value.results.flatMap((row, index) => [
        {type: 'text', text: '[' + (index + 1) + '] ' + row.name + (row.isError ? ' (error)' : '')},
        ...row.content,
      ]),
    },
    async execute(args, exec) {
      const calls = validateCalls(args);
      const raw = calls.map((call, index) => ({
        type: 'tool-call', id: exec.callId + ':read:' + index,
        name: call.name, arguments: JSON.stringify(call.arguments),
      }));
      const rows = new Map();
      const pipeline = sdk.createPipeline();
      const inherit = input => ({...input, parent: exec.token, rootCallId: exec.rootCallId,
        agent: exec.agent, toolSet: exec.toolSet, signal: exec.signal});
      // Use the shared scheduler, including conservative concurrency classification,
      // ordered approvals/results, cancellation draining, and live admission checks.
      const nested = {
        executionMode: input => pipeline.executionMode(inherit(input)),
        prepare: input => pipeline.prepare(inherit(input)),
        dispatch: prepared => pipeline.dispatch(prepared),
        async complete(prepared, outcome) {
          const result = await pipeline.complete(prepared, outcome);
          // Only expose final policy-filtered content; canonical values may be private.
          rows.set(prepared.callId, {name: prepared.name, isError: result.isError, content: result.content});
          return result;
        },
      };
      let settled;
      try {
        settled = await sdk.executeToolBatch({calls: raw, agent: exec.agent,
          toolSet: exec.toolSet, signal: exec.signal, maxParallelToolCalls: 4}, nested, () => 4);
      } catch (error) {
        // Preserve policy-supplied contexts even on a partially settled scheduler error.
        for (const context of error?.partial?.additionalContexts ?? []) exec.deferContext(context);
        throw error;
      }
      for (const context of settled.additionalContexts) exec.deferContext(context);
      if (settled.concluded) exec.concludeTurn();
      return {results: raw.map(call => rows.get(call.id) ?? {
        name: call.name, isError: true,
        content: [{type: 'text', text: 'Operation did not complete; do not assume it ran.'}],
      })};
    },
  };
}

/** Warning ladder keys, lowest pressure first. */
export const LEVEL_KEYS = Object.freeze(['headroom', 'converge', 'plan', 'close', 'final']);

/** Default turn-budget values; equal to the Config schema defaults. */
export const BUDGET_DEFAULTS = Object.freeze({
  limit: 150, countUserTurns: false, remindEvery: 1,
  warnRatios: Object.freeze([0.5, 0.7, 0.85, 0.95]),
});

/** Validate a raw plugin config into the effective soft turn budget. */
export function normalizeBudget(config = {}) {
  const limit = config.limit ?? BUDGET_DEFAULTS.limit;
  if (!Number.isInteger(limit) || limit < 1) throw new Error('limit must be a positive integer');
  const remindEvery = config.remindEvery ?? BUDGET_DEFAULTS.remindEvery;
  if (!Number.isInteger(remindEvery) || remindEvery < 0 || remindEvery > 50) {
    throw new Error('remindEvery must be an integer between 0 and 50');
  }
  const countUserTurns = config.countUserTurns ?? BUDGET_DEFAULTS.countUserTurns;
  if (typeof countUserTurns !== 'boolean') throw new Error('countUserTurns must be a boolean');
  const raw = config.warnRatios ?? BUDGET_DEFAULTS.warnRatios;
  if (!Array.isArray(raw) || raw.length > LEVEL_KEYS.length) {
    throw new Error('warnRatios must be an array of at most ' + LEVEL_KEYS.length + ' ratios');
  }
  const warnRatios = raw.map(ratio => {
    if (typeof ratio !== 'number' || !(ratio > 0) || ratio > 1) {
      throw new Error('each warnRatios entry must be a number greater than 0 and at most 1');
    }
    return ratio;
  }).sort((a, b) => a - b);
  for (let i = 1; i < warnRatios.length; i++) {
    if (warnRatios[i] === warnRatios[i - 1]) throw new Error('warnRatios entries must be distinct');
  }
  return Object.freeze({ limit, remindEvery, countUserTurns, warnRatios: Object.freeze(warnRatios) });
}

/** Config schema factory; the Host supplies the Schemastery schema module. */
export function createConfigSchema(Schema) {
  return Schema.object({
    limit: Schema.natural().min(1).default(BUDGET_DEFAULTS.limit),
    countUserTurns: Schema.boolean().default(BUDGET_DEFAULTS.countUserTurns),
    remindEvery: Schema.natural().max(50).default(BUDGET_DEFAULTS.remindEvery),
    warnRatios: Schema.array(Schema.number().min(0.01).max(1))
      .default([...BUDGET_DEFAULTS.warnRatios]),
  });
}

/** One in-memory budget record per agent session. */
export function createBudgetState(seed = {}) {
  return {
    steps: seed.steps ?? 0, turn: seed.turn ?? 0,
    reached: seed.reached ?? 0, overNotified: seed.overNotified ?? false,
  };
}

/** The unit a budget is counted in, for model- and user-facing text. */
export function turnUnit(budget) {
  return budget.countUserTurns ? 'user turns' : 'model requests';
}

/**
 * Concrete ladder for this budget: each warning level, its percentage and the
 * exact spend that triggers it. Ratios scale with `limit`, so a small limit never
 * collapses the ladder into one late warning.
 */
export function warningLadder(budget) {
  const marks = [];
  budget.warnRatios.forEach((ratio, index) => {
    const at = Math.max(1, Math.min(budget.limit, Math.ceil(budget.limit * ratio)));
    const existing = marks.find(mark => mark.at === at);
    if (existing) return;
    marks.push({ index, key: LEVEL_KEYS[index] ?? 'final', ratio, at });
  });
  return marks;
}

/**
 * Project one step onto the budget. This never denies anything: it only reports
 * how much is spent, how much headroom is left, which warning level applies and
 * whether this step carries a notice.
 */
export function projectBudget(state, turn, budget) {
  const steps = state.steps + 1;
  const nextTurn = Number.isInteger(turn) && turn > 0 ? turn : state.turn + 1;
  const spent = budget.countUserTurns ? nextTurn : steps;
  const over = spent > budget.limit;
  const ladder = warningLadder(budget);
  let level = -1;
  for (let i = 0; i < ladder.length; i++) if (spent >= ladder[i].at) level = i;
  const reached = state.reached ?? 0;
  // The stage always names the pressure level the session is in; only `notify`
  // is latched so each level announces itself once instead of on every step.
  const stage = over ? 'over' : level >= 0 ? ladder[level].key : 'none';
  const notify = over
    ? !state.overNotified
      || (budget.remindEvery > 0 && (spent - budget.limit) % budget.remindEvery === 0)
    : level >= reached;
  return {
    spent, stage, notify, steps, turn: nextTurn, over, near: !over && level >= 0,
    remaining: budget.limit - spent, level, ladder,
    reached: over ? reached : Math.max(reached, level + 1),
  };
}

/** Escalating model-facing notice for one warning level. */
function levelText(key, budget, spent) {
  const unit = turnUnit(budget);
  const head = '[turn budget notice] ' + spent + ' of ' + budget.limit + ' ' + unit + ' used ('
    + (budget.limit - spent) + ' left; nothing is locked). ';
  switch (key) {
    case 'headroom':
      return head + 'Halfway marker only: the current plan still fits. Keep batching independent reads and checks'
        + ' instead of spending one roundtrip per item, and keep editing in coherent groups.';
    case 'converge':
      return head + 'Start converging: prefer finishing the work already in flight and batching its verification'
        + ' over opening a new line of investigation. Drop nice-to-have checks and keep only what the answer needs.';
    case 'plan':
      return head + 'Plan the wrap-up now: decide which remaining items you can still verify, which you will'
        + ' explicitly leave undone, and stop adding scope. Reuse evidence you already have instead of re-reading it.';
    case 'close':
      return head + 'Final stretch, with real room left to react: finish the verification in progress, then deliver'
        + ' a complete answer. Open no new investigation. This notice does not demand an abrupt stop and does not'
        + ' cut anything short; it exists so the next steps are spent on closing, not on new scope.';
    default:
      return head + 'Last call before the soft cap: close out now with the best verified result and state what is'
        + ' unverified. Nothing is blocked or aborted by this notice.';
  }
}

/** Model-facing notice body and its one-line summary for the transcript row. */
export function noticeBody(budget, stage, spent) {
  const unit = turnUnit(budget);
  if (stage !== 'over') {
    const mark = warningLadder(budget).find(m => m.key === stage);
    const percent = mark ? Math.round(mark.ratio * 100) : null;
    return {
      text: levelText(stage, budget, spent),
      summary: 'Turn budget' + (percent === null ? '' : ' ' + percent + '%') + ': ' + spent + '/'
        + budget.limit + ' ' + unit,
    };
  }
  return {
    text: '[turn budget notice] ' + spent + ' of ' + budget.limit + ' ' + unit + ' used: the soft cap is passed'
      + ' and nothing is locked. This is a notice, not a wall: nothing is blocked or ended, and a router may'
      + ' continue this work on another model. Deliver the best verified final answer now, start no new'
      + ' investigations, and list what remains unverified.',
    summary: 'Turn budget exceeded: ' + spent + '/' + budget.limit + ' ' + unit,
  };
}

/** Stable prompt section describing the soft cap, its ladder and the notice cadence. */
export function budgetSection(budget) {
  const unit = turnUnit(budget);
  const ladder = warningLadder(budget);
  const schedule = ladder.length === 0
    ? 'There is no early warning: only one notice when the cap is passed.'
    : 'Escalating notices land at ' + ladder.map(m => m.at + ' (' + Math.round(m.ratio * 100) + '%)').join(', ')
      + ' ' + unit + ', from low pressure to high, so there is room to react before the cap: the first notice'
      + ' changes nothing, later ones ask you to converge, to plan the wrap-up, and finally to close out.';
  const repeat = budget.remindEvery > 0
    ? 'Past the cap it repeats every ' + budget.remindEvery + ' step(s).'
    : 'Past the cap it is not repeated.';
  return [
    '## Turn budget: a soft cap that never locks',
    'This session aims to finish correctly within ' + budget.limit + ' ' + unit + '. The harness counts them. '
      + schedule + ' ' + repeat,
    'Nothing is blocked or ended by this cap: tools, requests and the session keep working, and a router may'
      + ' continue the work on another model. Treat each notice as binding discipline rather than a wall: when a'
      + ' notice asks you to converge, finish the task in flight, verify it, and say plainly what is verified and'
      + ' what remains undone. Never stop mid-work to announce an artificial limit, and never claim unverified work'
      + ' to look finished.',
    'Never try to raise, reset or work around the cap. Permissions, sandbox rules and higher-priority'
      + ' instructions stay binding regardless of the budget.',
  ].join('\n');
}

/**
 * Inject escalating soft-cap notices into the step's admitted messages. Nothing is
 * ever denied, rejected or aborted here: the listener only adds one notice message
 * (a `notice`-form context row) so the model and the user see the budget state.
 * @param ctx - plugin context carrying Cordis events.
 * @param config - raw plugin config (already normalized values are accepted).
 * @param host - `{createUserMessage, boundContextSummary}` from the Host llm package.
 */
export function installTurnNoticePolicy(ctx, config, host) {
  const budget = normalizeBudget(config);
  const states = new Map();
  const stateFor = id => {
    let state = states.get(id);
    if (!state) {
      state = createBudgetState();
      states.set(id, state);
    }
    return state;
  };
  ctx.on('agent/pre-step', async (payload, next) => {
    const agent = payload?.agent;
    const state = agent?.id ? stateFor(agent.id) : createBudgetState();
    const projected = projectBudget(state, payload?.turn, budget);
    const decision = await next();
    // Preserve every downstream outcome; only an entered step that really sends
    // a request spends budget.
    if (decision?.kind !== 'enter' || payload?.signal?.aborted || !agent?.id) return decision;
    if (decision.messages.length === 0) return decision;
    state.steps = projected.steps;
    state.turn = projected.turn;
    if (!projected.notify) {
      state.reached = projected.reached;
      return decision;
    }
    const body = noticeBody(budget, projected.stage, projected.spent);
    if (projected.stage === 'over') {
      const first = !state.overNotified;
      state.overNotified = true;
      if (first) {
        ctx.logger?.warn?.('turn-squeeze: session ' + agent.id + ' passed its soft cap of ' + budget.limit
          + ' ' + turnUnit(budget) + ' at ' + projected.spent + '; nothing was blocked');
      }
    } else {
      state.reached = projected.reached;
    }
    const message = host.createUserMessage({
      content: [{ type: 'text', text: body.text }],
      source: { kind: 'turn-squeeze', form: 'notice', summary: host.boundContextSummary(body.summary) },
    });
    return { ...decision, messages: [...decision.messages, message] };
  });
  ctx.on('agent/disposed', payload => {
    const agent = payload?.agent ?? payload;
    if (agent?.id) states.delete(agent.id);
  });
  return { budget, states };
}
