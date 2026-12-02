# `<nh-antigravity-sync-card>`

- Light DOM component (`createRenderRoot() { return this; }`), scoped `.nh-agy-sync`.
- **Props:**
  - `status`: `AntigravitySyncStatus | null`
  - `clients`: `Array<{ id: string; name: string }>`
  - `busy`: `boolean`
  - `unlockOrchestrator`: `boolean`
  - `modelPrefix`: `string`
  - `clientId`: `string`
- **Events:**
  - `nh-agy-client-change` (`{ clientId: string }`)
  - `nh-agy-prefix-change` (`{ modelPrefix: string }`)
  - `nh-agy-toggle-unlock` (`{ unlock: boolean }`)
  - `nh-agy-sync` (void)
  - `nh-agy-unsync` (void)
- **A11y:** explicit `<button type="button">`, `aria-busy`, `<label>` bound controls.
