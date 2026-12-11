'use strict';
// Read-only offline probe: evaluate only unchanged installed function bodies.
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const sourcePath = process.env.NH_ZCODE_BUNDLE || 'C:/Users/ngohu/AppData/Local/Programs/ZCode/resources/glm/zcode.cjs';
const source = fs.readFileSync(sourcePath, 'utf8');
const digest = () => crypto.createHash('sha256').update(fs.readFileSync(sourcePath)).digest('hex');
const before = digest();
const functions = {};
function original(name) {
  const match = new RegExp('(?:async )?function ' + name + '\\(').exec(source);
  if (!match) throw new Error('Installed ZCode function missing: ' + name);
  const next = /}(?:async )?function |}var /g;
  next.lastIndex = match.index + 15;
  const end = next.exec(source);
  if (!end) throw new Error('Function boundary missing: ' + name);
  const text = source.slice(match.index, end.index + 1);
  functions[name] = {offset: match.index, line: source.slice(0, match.index).split('\n').length,
    sha256: crypto.createHash('sha256').update(text).digest('hex')};
  return text;
}
const names = ['Oxa', '_8e', 'eko', 'Jwo', 'tko', 'Dxa', 'nko', 'Kwo', 'YL', 'y8e', 'rko', '_An',
  'mke', 'fke', 'oko', 'xP', 'zy', 'hAa', '_Aa', 'pCo', 'vAa', 'kbt', 'OOa', 'C1o', 'bPn', 'rUe'];
const context = vm.createContext({Mxa: /^[A-Za-z0-9_.:-]{1,64}$/, hxa: 'PROVIDER_BUSINESS_ERROR', Bvt: 1000,
  IOa: new Set(['start', 'text_start', 'text_end', 'reasoning_start', 'reasoning_end', 'tool_input_start',
    'tool_input_delta', 'tool_input_end']), gs: {Cancelled: 'cancelled'},
  // Explicit seam inputs isolate the unchanged post-output gate from error classification.
  EM: error => ({providerErrorCode: error.providerCode}),
  Wvt: (budget, attempt, maximum) => budget === 'unbounded' || attempt < maximum,
  pSt: failure => failure.retryable, MOa: () => false});
vm.runInContext(names.map(original).join('\n'), context, {timeout: 1000});
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = input.cases.map(row => {
  let detected;
  for (const frame of row.wire.split(/\r?\n\r?\n/)) {
    const value = context.Oxa(frame);
    if (value) { detected = value; break; }
  }
  const raw = detected || {};
  const status = context.hAa({statusCode: raw.statusCode, responseStatus: 200, responseBodySummary: raw.responseBodySummary});
  // Actual output milestone accumulator; tool argument deltas alone remain retry safe.
  const pending = [];
  const events = row.content === false ? [{type: 'start'}, {type: 'tool_input_delta', delta: '{'}]
    : [{type: 'start'}, {type: 'text_delta', text: 'visible'}, {type: 'tool_input_delta', delta: '{'}];
  const milestone = context.bPn({emittedRetryBoundaryEvent: false, events, pendingRetrySafeEvents: pending,
    preserveProviderStreamBoundaries: false});
  const base = {attempt: 1, maxAttempts: 11, retryBudget: 'default', error: {providerCode: raw.providerCode},
    emittedRetryBoundaryEvent: milestone.emittedRetryBoundaryEvent, failure: {reason: 'server_error', retryable: true},
    preserveProviderStreamBoundaries: false};
  return {name: row.name, detected: !!detected, providerCode: raw.providerCode, status,
    emittedRetryBoundaryEvent: milestone.emittedRetryBoundaryEvent,
    retryForTransient: context.OOa(base), retryUnbounded: context.OOa({...base, retryBudget: 'unbounded'}),
    retryBeforeContent: context.OOa({...base, emittedRetryBoundaryEvent: false})};
});
console.log(JSON.stringify({sourcePath, sourceHashBefore: before, sourceHashAfter: digest(), functions, results}));
