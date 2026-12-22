// Temporary Host entry. The staging script appends a fixed registration object.
import { createHash } from 'node:crypto';
import { writeFileSync, readFileSync, realpathSync, lstatSync, existsSync } from 'node:fs';
import { join, resolve, parse, relative, sep } from 'node:path';

// Same physical-root comparison as src/workspace-path.js; this template must
// remain self-contained after staging. Link rejection is a separate check.
export function sameWorkspacePath(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || !left || !right) return false;
  try {
    const key = value => process.platform === 'win32' ? value.toLowerCase() : value;
    return key(realpathSync.native(left)) === key(realpathSync.native(right));
  } catch { return false; }
}

export function assertNoLinks(file) {
  const absolute = resolve(file);
  let current = parse(absolute).root;
  for (const part of relative(current, absolute).split(sep).filter(Boolean)) {
    current = join(current, part);
    if (lstatSync(current).isSymbolicLink()) throw new Error('LINK_IN_SCOPE');
  }
}

export const inject = ['configEditor', 'workspaceRegistry', 'agents'];
export function digest(value) {
  const sorted = JSON.stringify(value, (_, v) => v && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v);
  return createHash('sha256').update(sorted).digest('hex');
}

export function appendProject(current, manifest) {
  if (digest(current) !== manifest.before) throw new Error('CONFIG_CHANGED');
  const { project } = manifest;
  const previous = current.projects ?? [];
  if (manifest.operation !== undefined && manifest.operation !== 'register') throw new Error('INVALID_OPERATION');
  if (previous.some(p => p.controllerSessionId === project.controllerSessionId && (p.runId || project.runId) ||
    p.workspaceId === project.workspaceId && (p.projectId === project.projectId ||
      p.planPath.replaceAll('\\', '/').toLowerCase() === project.planPath.toLowerCase() ||
      (p.root !== project.root && !sameWorkspacePath(p.root, project.root))))) {
    throw new Error('BINDING_CONFLICT');
  }
  return { ...current, projects: [...previous, project] };
}

export function apply(ctx) {
  const { project, expires, planSha } = registration;
  const file = new URL('./receipt.json', import.meta.url);
  if (existsSync(file) || Date.now() >= expires) return;
  const record = (state, extra = {}) => writeFileSync(file, JSON.stringify({ state, ...extra }),
    { flag: state === 'waiting' ? 'wx' : 'w' });
  const editor = ctx.configEditor;
  const matches = editor.entries().filter(e => e.options.id === 'dsh-autopilot' && e.options.name === '@local/dsh-autopilot');
  if (matches.length !== 1) return record('ENTRY_MISSING');
  const [entry] = matches;
  const controller = project.controllerSessionId;
  function check() {
    if (Date.now() >= expires) throw new Error('EXPIRED');
    const ws = ctx.workspaceRegistry.get(project.workspaceId);
    if (!sameWorkspacePath(ws?.path, project.root) || !ws.sessionIds.includes(controller) || !ctx.agents.get(controller)) {
      throw new Error('WORKSPACE_MISMATCH');
    }
    assertNoLinks(ws.path);
    assertNoLinks(project.root);
    if (ctx.agents.list().some(a => a.id !== controller && ws.sessionIds.includes(a.id) &&
      ctx.agents.turnBoundaryOf(a.session).openTurnStartSeq != null)) throw new Error('WORKSPACE_BUSY');
    const plan = join(ws.path, project.planPath);
    assertNoLinks(plan);
    if (!lstatSync(plan).isFile() ||
      createHash('sha256').update(readFileSync(plan)).digest('hex') !== planSha) throw new Error('PLAN_CHANGED');
  }
  record('waiting');
  ctx.effect(() => {
    let closed = false, started = false;
    const off = ctx.on('session/event', (session, event) => {
      if (closed || started || session.id !== controller || !['tool/result', 'step/start'].includes(event.type)) return;
      started = true;
      void (async () => {
        check();
        if (await ctx.workspaceRegistry.get(project.workspaceId).status() !== 'ok') throw new Error('WORKSPACE_MISMATCH');
        await editor.edit(entry, current => {
          if (closed) throw new Error('DISPOSED');
          check();
          return appendProject(current, registration);
        });
        record('saved', { projectId: project.projectId, phases: Object.keys(project.mappings).length });
      })().catch(error => record('failed', { reason: /^[A-Z_]{3,50}$/.test(error.message) ? error.message : 'EDITOR_REJECTED' }));
    }, { global: true });
    return () => { closed = true; off(); };
  });
}

const registration = JSON.parse("{\"operation\":\"register\",\"before\":\"04144e9c0f6d03781eccfa058577a361dd181843932118d3000054fc46b3bf9a\",\"planSha\":\"09d600b82a8be9da10bf49c757436160a5a49f157899c233de06a4bef3896367\",\"project\":{\"workspaceId\":\"f310ca7a-29a3-4526-b997-79628b5d58ca\",\"projectId\":\"nh-router-data-backup\",\"root\":\"D:\\\\Code\\\\nh-router\",\"planPath\":\"docs/plans/DATA-BACKUP-PLAN.md\",\"preset\":\"cordis\",\"limits\":{\"maxRepairsPerPhase\":9007199254740991,\"maxInfraRetriesPerPhase\":9007199254740991,\"maxHandoffsPerPhase\":9007199254740991,\"staleAfterMin\":10,\"contextWarn\":0.75,\"contextHandoff\":0.85,\"resumeOnRestart\":true,\"scheduleBackup\":false,\"maxSessionsPerRun\":9007199254740991,\"maxSessionsPerPhase\":5,\"timeoutsEnabled\":false,\"phaseTimeoutMin\":90,\"runTimeoutMin\":720,\"maxTokens\":null,\"maxCost\":null},\"completionMode\":\"handoff\",\"controllerSessionId\":\"session-81f54e62-f661-4ea7-8aa5-1a1c1127e9c7\",\"title\":\"Export/import backup nh-router (trừ log)\",\"mappings\":{\"P01\":{\"write\":[\"docs/backend/DATA-BACKUP-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\"],\"read\":[\"app/\",\"docs/\",\"ui/src/\",\"tests/\"]},\"P02\":{\"write\":[\"app/atoms/L0_foundation/backup_archive/\",\"tests/atoms/test_L0_backup_archive.py\",\"tests/fixtures/backup/\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P03\":{\"write\":[\"app/atoms/L1_persistence/backup_snapshot/\",\"tests/atoms/test_L1_backup_snapshot.py\",\"tests/integration/test_backup_export.py\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P04\":{\"write\":[\"app/atoms/L1_persistence/backup_staging/\",\"app/atoms/L2_domain/backup_preflight/\",\"tests/atoms/test_L1_backup_staging.py\",\"tests/atoms/test_L2_backup_preflight.py\",\"tests/integration/test_backup_preflight.py\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P05\":{\"write\":[\"app/atoms/L1_persistence/backup_journal/\",\"app/atoms/L2_domain/backup_coordination/\",\"app/main.py\",\"tests/atoms/test_L1_backup_journal.py\",\"tests/atoms/test_L2_backup_coordination.py\",\"tests/integration/test_backup_exclusivity.py\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P06\":{\"write\":[\"app/atoms/L1_persistence/backup_restore/\",\"app/atoms/L2_domain/backup_restore_flow/\",\"app/main.py\",\"tests/atoms/test_L1_backup_restore.py\",\"tests/atoms/test_L2_backup_restore_flow.py\",\"tests/integration/test_backup_restore.py\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P07\":{\"write\":[\"app/atoms/L4a_cli/cli_backup/\",\"app/cli/\",\"tests/atoms/test_L4a_cli_backup.py\",\"tests/integration/test_backup_cli.py\",\"skills/routing-studio-agent/SKILL.md\",\"docs/guides/\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\",\"skills/routing-studio-agent/\"]},\"P08\":{\"write\":[\"app/atoms/L4b_http/http_backup/\",\"app/main.py\",\"tests/atoms/test_L4b_http_backup.py\",\"tests/integration/test_backup_http.py\",\"tests/e2e/test_tier1_cli_and_control_plane.py\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"artifacts/backup-qa/\"],\"read\":[\"docs/backend/\",\"app/\",\"tests/\"]},\"P09\":{\"write\":[\"ui/src/lib/backup-storage.ts\",\"ui/src/api/backup.ts\",\"ui/src/__tests__/backup-storage.test.ts\",\"ui/src/__tests__/backup-api.test.ts\",\"ui/package.json\",\"ui/package-lock.json\",\"ui/dist/\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"docs/backend/DATA-BACKUP-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"artifacts/backup-qa/\"],\"read\":[\"ui/\",\"docs/backend/\"]},\"P10\":{\"write\":[\"ui/src/components/app/backup/\",\"ui/src/__tests__/backup.test.ts\",\"ui/src/app/\",\"ui/dist/\",\"docs/design/UI-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"docs/backend/DATA-BACKUP-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"artifacts/backup-qa/\"],\"read\":[\"ui/\",\"docs/design/\",\"docs/backend/\"]},\"P11\":{\"write\":[\"app/atoms/L0_foundation/backup_archive/\",\"app/atoms/L1_persistence/backup_snapshot/\",\"app/atoms/L1_persistence/backup_staging/\",\"app/atoms/L1_persistence/backup_journal/\",\"app/atoms/L1_persistence/backup_restore/\",\"app/atoms/L2_domain/backup_preflight/\",\"app/atoms/L2_domain/backup_coordination/\",\"app/atoms/L2_domain/backup_restore_flow/\",\"app/atoms/L4a_cli/cli_backup/\",\"app/atoms/L4b_http/http_backup/\",\"app/main.py\",\"app/cli/\",\"ui/src/lib/backup-storage.ts\",\"ui/src/api/backup.ts\",\"ui/src/components/app/backup/\",\"ui/src/__tests__/backup-storage.test.ts\",\"ui/src/__tests__/backup-api.test.ts\",\"ui/src/__tests__/backup.test.ts\",\"ui/dist/\",\"tests/atoms/\",\"tests/integration/\",\"tests/e2e/\",\"docs/guides/\",\"docs/design/UI-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"SPEC.md\",\"CHANGELOG.md\",\"README.md\",\"AGENTS.md\",\"app/AGENTS.md\",\"app/__init__.py\",\"pyproject.toml\",\"ui/package.json\",\"ui/package-lock.json\",\"docs/backend/DATA-BACKUP-SPEC.md\",\"docs/backend/DATA-BACKUP-STATUS.md\",\"artifacts/backup-qa/\"],\"read\":[\"app/\",\"ui/\",\"docs/\",\"tests/\"]}},\"format\":\"markdown\"},\"expires\":1797945827583}");
