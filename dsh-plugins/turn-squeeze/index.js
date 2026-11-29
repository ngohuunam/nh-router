import { loadHostModule, loadHostSchema, loadHostSdk } from './sdk.js';
import {
  POLICY, budgetSection, createBatchTool, createConfigSchema,
  installTurnNoticePolicy, normalizeBudget,
} from './core.js';

const { ToolExecutionPipeline, executeToolBatch } = await loadHostSdk();
const { default: Schema } = await loadHostSchema();
// The Host owns message identity and notice-summary bounds; never rebuild them here.
const { createUserMessage, boundContextSummary } = await loadHostModule('@deepseek-ai/dsh-llm');

export const Config = createConfigSchema(Schema);
export const inject = ['systemPrompt', 'tools'];

export function apply(ctx, config = {}) {
  const budget = normalizeBudget(config);
  ctx.effect(() => ctx.systemPrompt.section({
    name: 'local-turn-squeeze', order: 950,
    text: POLICY + '\n\n' + budgetSection(budget), interpolate: false,
  }));
  ctx.effect(() => ctx.tools.register(createBatchTool(ctx, {
    createPipeline: () => new ToolExecutionPipeline(ctx), executeToolBatch,
  })));
  installTurnNoticePolicy(ctx, budget, { createUserMessage, boundContextSummary });
}
