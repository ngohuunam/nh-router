/* Offline compatibility probe. Reads installed ASAR only; never modifies it.
 * The load hook adds test-only exports to the shipped bundle in memory. Every
 * parser and classification function body remains the installed implementation.
 */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { pathToFileURL } = require('node:url');
const { registerHooks } = require('node:module');

async function main() {
  const root = process.env.NH_SDK_NODE_MODULES || path.resolve(process.env.DSH_INSTALL_DIR, '../..');
  const adapterPath = path.join(root, '@deepseek-ai/dsh-llm-pi-ai/lib/index.js');
  const sdkPath = path.join(root, '@earendil-works/pi-ai/dist/api/openai-responses.js');
  const original = fs.readFileSync(adapterPath, 'utf8');
  if (!original.includes('function mapStopReason(') || !original.includes('function* toStreamChunks(')) {
    throw new Error('Installed adapter no longer exposes expected function declarations');
  }
  const digest = (p) => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
  const before = { adapter: digest(adapterPath), sdk: digest(sdkPath) };
  registerHooks({ load(url, context, nextLoad) {
    if (url === pathToFileURL(adapterPath).href) {
      return { format: 'module', shortCircuit: true,
        source: original + '\nexport { mapStopReason as acceptanceMapStopReason, toStreamChunks as acceptanceToStreamChunks };\n' };
    }
    return nextLoad(url, context);
  }});
  // A missed mock must fail locally, never contact a provider.
  globalThis.fetch = async () => { throw new Error('Unmocked network forbidden by offline acceptance probe'); };
  const sdk = await import(pathToFileURL(sdkPath).href);
  const adapter = await import(pathToFileURL(adapterPath).href);
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  const results = [];
  const model = { id: 'gpt-5', name: 'offline', api: 'openai-responses', provider: 'openai',
    baseUrl: 'https://offline.invalid/v1', reasoning: true, input: ['text'],
    contextWindow: 128000, maxTokens: 16384,
    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 } };
  for (const testCase of input.cases) {
    let calls = 0;
    const chunks = [];
    const events = sdk.stream(model, { messages: [{role:'user', content:'offline synthetic', timestamp:0}] }, {
      apiKey: 'sk-offline-synthetic', maxRetries: 0,
      fetch: async (url) => {
        if (!String(url).startsWith('https://offline.invalid/')) throw new Error('Unexpected mock URL');
        calls += 1;
        return new Response(testCase.wire, { status: testCase.httpStatus || 200,
          headers: { 'content-type': testCase.httpStatus ? 'application/json' : 'text/event-stream' } });
      },
    });
    for await (const chunk of adapter.acceptanceToStreamChunks(events)) chunks.push(chunk);
    results.push({ name: testCase.name, calls, chunks });
  }
  const after = { adapter: digest(adapterPath), sdk: digest(sdkPath) };
  if (JSON.stringify(before) !== JSON.stringify(after)) throw new Error('Installed modules changed during probe');
  console.log(JSON.stringify({
    versions: { sdk: JSON.parse(fs.readFileSync(path.join(root, '@earendil-works/pi-ai/package.json'))).version,
      adapter: JSON.parse(fs.readFileSync(path.join(root, '@deepseek-ai/dsh-llm-pi-ai/package.json'))).version,
      node: process.versions.node, electron: process.versions.electron },
    files: { adapter: adapterPath, sdk: sdkPath }, hashes: before,
    hashes_before: before, hashes_after: after, results,
  }));
}
main().catch(error => { console.error(error.stack); process.exitCode = 1; });
