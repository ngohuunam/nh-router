import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

// Linked bundles resolve from their checkout, outside the Host's node_modules.
// Anchor fallback resolution to Node's actual Host entry, never a fixed install path.
function resolveHost(spec, hostEntry) {
  const local = createRequire(import.meta.url);
  try {
    return local.resolve(spec);
  } catch (error) {
    if (error.code !== 'MODULE_NOT_FOUND' || !hostEntry) throw error;
    return createRequire(hostEntry).resolve(spec);
  }
}

export async function loadHostModule(spec, hostEntry = process.argv[1]) {
  return import(pathToFileURL(resolveHost(spec, hostEntry)).href);
}

export async function loadHostSdk(hostEntry = process.argv[1]) {
  return loadHostModule('@deepseek-ai/dsh-tools/pipeline', hostEntry);
}

export async function loadHostSchema(hostEntry = process.argv[1]) {
  return loadHostModule('@deepseek-ai/schemastery', hostEntry);
}
