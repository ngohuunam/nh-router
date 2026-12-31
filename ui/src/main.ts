import "./styles/tokens.css";
import "./styles/ui-library-bridge.css";
import "./styles/animation.css";
import "./styles/app.css";
import { LitElement, html, nothing } from "lit";
import { customElement, state } from "lit/decorators.js";
import { apiGet, startSseSubscription, type SseConnectionState, type SseSubscription } from "./api/client";
import "./components/app/command-palette";
import "./components/app/backup/nh-backup-panel";
import "./components/app/toast-warning-manager/nh-toast-warning-manager";
import type { NhToastWarningManager } from "./components/app/toast-warning-manager/nh-toast-warning-manager";
import "./components/common/badge";
import "./components/common/button";
import "./components/common/dialog";
import type { NhDialog } from "./components/common/dialog";
import "./components/common/form-field";
import "./components/common/loading";
import "./components/common/segmented";
import type { NhSegmentedOption } from "./components/common/segmented";
import "./components/common/toast";
import type { NhToast, NhToastInput } from "./components/common/toast";
import { commandShortcutHint } from "./lib/format-vi";
import { icons } from "./lib/icons";
import { applyThemeMode, getThemeMode, subscribeThemeStorage, type ThemeMode } from "./lib/theme";
import { pushToast, type NhNavigatePayload } from "./lib/toast-bus";
import { filterWarningToast } from "./lib/toast-warning-prefs";
import {
  ALL_USERS_ID,
  createUiUser,
  deleteUiUser,
  getActiveUserId,
  getWorkspaceConfig,
  loadWorkspaceConfig,
  patchUserUiState,
  readUserUiState,
  renameUiUser,
  setActiveUserId,
  type UiUser,
} from "./lib/ui-state";
import { parseLogsHash } from "./screens/screen-logs-state";
import "./screens/screen-dashboard";
import "./screens/screen-studio";
import "./screens/screen-providers";
import "./screens/screen-clients";
import "./screens/screen-logs";

declare const __NH_UI_VERSION__: string;
export const UI_VERSION = typeof __NH_UI_VERSION__ === "string" ? __NH_UI_VERSION__ : "0.0.0";

export type NavKey = "dashboard" | "studio" | "providers" | "clients" | "logs" | "backup";

const NAV_ITEMS: Array<{ key: NavKey; label: string; shortLabel: string; icon: () => ReturnType<typeof icons.dashboard> }> = [
  { key: "dashboard", label: "Tổng quan", shortLabel: "Tổng quan", icon: () => icons.dashboard(16) },
  { key: "studio", label: "Studio", shortLabel: "Studio", icon: () => icons.gitBranch(16) },
  { key: "providers", label: "Providers", shortLabel: "Providers", icon: () => icons.keyRound(16) },
  { key: "clients", label: "Clients", shortLabel: "Clients", icon: () => icons.users(16) },
  { key: "logs", label: "Nhật ký", shortLabel: "Nhật ký", icon: () => icons.scrollText(16) },
  { key: "backup", label: "Sao lưu", shortLabel: "Sao lưu", icon: () => icons.database(16) },
];

const THEME_OPTIONS: NhSegmentedOption[] = [
  { value: "light", label: "Sáng" },
  { value: "auto", label: "Tự động" },
  { value: "dark", label: "Tối" },
];

@customElement("nh-app")
export class NhApp extends LitElement {
  @state() private tab: NavKey = "dashboard";
  @state() private themeMode: ThemeMode = getThemeMode();
  @state() private activeUserId = getActiveUserId();
  @state() private uiUsers: UiUser[] = getWorkspaceConfig().users;
  @state() private clientOwners: Record<string, string> = getWorkspaceConfig().client_owners;
  @state() private usersDlgOpen = false;
  @state() private newUserName = "";
  @state() private renamingUserId = "";
  @state() private renamingUserName = "";
  @state() private usersBusy = false;
  @state() private paletteOpen = false;
  @state() private backendVersion = "";
  @state() private routingVersion: number | null = null;
  @state() private sseState: SseConnectionState = "reconnecting";
  @state() private lastSseAt = "";
  @state() private screenPayload: Partial<NhNavigatePayload> = {};
  @state() private _refreshTick = 0;

  private _sseSub: SseSubscription | null = null;
  private _unsubStorage: (() => void) | null = null;

  protected createRenderRoot() {
    return this;
  }

  connectedCallback() {
    super.connectedCallback();
    applyThemeMode(this.themeMode, false);
    document.title = `NH Router v${UI_VERSION} — Điều phối LLM thông minh`;
    this._unsubStorage = subscribeThemeStorage((m) => { this.themeMode = m; });
    const rawHash = typeof window !== "undefined" ? window.location.hash : "";
    if (!rawHash || rawHash.trim() === "#") {
      const savedTab = readUserUiState(this.activeUserId).tab;
      if (savedTab && NAV_ITEMS.some((n) => n.key === savedTab)) {
        this.tab = savedTab;
      }
    } else {
      this._applyHashRoute(rawHash);
    }
    window.addEventListener("keydown", this._onGlobalKey);
    window.addEventListener("hashchange", this._onHashChange);
    window.addEventListener("nh-toast-push", this._onToastPush as EventListener);
    window.addEventListener("nh-navigate", this._onNavigate as EventListener);
    window.addEventListener("nh-user-changed", this._onUserChanged);
    window.addEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
    void this._init();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.removeEventListener("keydown", this._onGlobalKey);
    window.removeEventListener("hashchange", this._onHashChange);
    window.removeEventListener("nh-toast-push", this._onToastPush as EventListener);
    window.removeEventListener("nh-navigate", this._onNavigate as EventListener);
    window.removeEventListener("nh-user-changed", this._onUserChanged);
    window.removeEventListener("nh-workspace-updated", this._onWorkspaceUpdated);
    this._sseSub?.close();
    this._unsubStorage?.();
  }

  private _onUserChanged = (): void => {
    this.activeUserId = getActiveUserId();
    this.themeMode = getThemeMode();
  };

  private _onWorkspaceUpdated = (): void => {
    const cfg = getWorkspaceConfig();
    this.uiUsers = cfg.users;
    this.clientOwners = cfg.client_owners;
  };

  private _applyHashRoute(hash: string): void {
    const clean = (hash || "").trim();
    if (!clean || clean === "#") return;
    const logsParsed = parseLogsHash(clean);
    if (logsParsed) {
      this.tab = "logs";
      this.screenPayload = {
        tab: "logs",
        logView: logsParsed.viewMode,
        logFilter: logsParsed.filterMap,
      };
      return;
    }
    const bare = clean.replace(/^#/, "").split("?")[0] as NavKey;
    if (NAV_ITEMS.some((n) => n.key === bare)) {
      this.tab = bare;
      this.screenPayload = {};
    }
  }

  private _onHashChange = (): void => {
    this._applyHashRoute(window.location.hash);
  };

  private _applyHealth(h: { version?: string; routing_version?: number }): void {
    this.backendVersion = h.version ?? "";
    this.routingVersion = typeof h.routing_version === "number" ? h.routing_version : null;
    const v = this.backendVersion || UI_VERSION;
    document.title = this.backendVersion && this.backendVersion !== UI_VERSION
      ? `NH Router BE v${this.backendVersion} ≠ UI v${UI_VERSION}`
      : `NH Router v${v} — Điều phối LLM thông minh`;
  }

  private async _init(): Promise<void> {
    void loadWorkspaceConfig().then((cfg) => {
      this.uiUsers = cfg.users;
      this.clientOwners = cfg.client_owners;
      this.activeUserId = getActiveUserId();
    });
    try {
      const h = await apiGet<{ version: string; routing_version: number }>("/health");
      this._applyHealth(h);
    } catch {
      // keep UI_VERSION badge when offline
    }
    this._connectSse();
  }

  private _connectSse(): void {
    this._sseSub?.close();
    this._sseSub = startSseSubscription(
      (ev, data) => {
        this.lastSseAt = new Date().toLocaleTimeString("vi-VN");
        window.dispatchEvent(new CustomEvent("nh-sse-event", { detail: { ev, data } }));
        if (ev === "routing_committed" || ev === "snapshot_reloaded") {
          void this._refreshVersion();
        }
      },
      (st) => {
        const prev = this.sseState;
        this.sseState = st;
        // Notify screens (Logs) about connection-state transitions only.
        // client.ts reports "connected" on every event, so gate on real change.
        if (prev !== st) {
          window.dispatchEvent(new CustomEvent("nh-sse-status", { detail: { state: st } }));
        }
        if (prev !== "connected" && st === "connected") {
          void this._refreshVersion();
        }
      },
    );
  }

  private async _refreshVersion(): Promise<void> {
    try {
      const h = await apiGet<{ version: string; routing_version: number }>("/health");
      this._applyHealth(h);
    } catch {
      // ignore
    }
  }

  private _onGlobalKey = (e: KeyboardEvent): void => {
    if (e.isComposing) return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      this.paletteOpen = !this.paletteOpen;
    }
  };

  private _onToastPush = (e: CustomEvent<NhToastInput>): void => {
    const input = filterWarningToast(e.detail, this.activeUserId);
    if (input) this.querySelector<NhToast>("#nh-global-toast")?.push(input);
  };

  private _openWarningManager = async (): Promise<void> => {
    const manager = this.querySelector<NhToastWarningManager>("nh-toast-warning-manager");
    if (!manager) return;
    await manager.openForUser(this.activeUserId);
  };

  private _onNavigate = (e: CustomEvent<NhNavigatePayload>): void => {
    this._switchTab(e.detail.tab as NavKey, e.detail);
  };

  private _switchTab(next: NavKey, payload: Partial<NhNavigatePayload> = {}): void {
    if (!NAV_ITEMS.some((n) => n.key === next)) return;
    if (next === this.tab && Object.keys(payload).length === 0) return;
    if (next !== "backup") patchUserUiState({ tab: next }, this.activeUserId);
    const apply = () => {
      this.tab = next;
      this.screenPayload = payload;
    };
    const waitScreenReady = async () => {
      await this.updateComplete;
      const screen = this.querySelector<HTMLElement & { whenReady?: Promise<void>; updateComplete?: Promise<boolean> } & { tagName?: string }>(
        "main > nh-screen-dashboard, main > nh-screen-studio, main > nh-screen-providers, main > nh-screen-clients, main > nh-screen-logs, main > nh-backup-panel",
      );
      if (screen?.whenReady) {
        await Promise.race([screen.whenReady, new Promise<void>((r) => setTimeout(r, 160))]);
      }
      if (screen?.updateComplete) {
        await screen.updateComplete;
      }
    };
    const reduce = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const docAny = document as Document & { startViewTransition?: (cb: () => void | Promise<void>) => { finished: Promise<void> } };
    if (typeof docAny.startViewTransition === "function" && !reduce) {
      const vt = docAny.startViewTransition(async () => {
        apply();
        await waitScreenReady();
      });
      void vt.finished.then(() => this._focusScreenHeading()).catch(() => {});
    } else {
      apply();
      void this.updateComplete.then(() => this._focusScreenHeading());
    }
  }

  private _focusScreenHeading(): void {
    queueMicrotask(() => {
      this.querySelector<HTMLElement>("main h1")?.focus();
    });
  }

  private _cycleTheme(): void {
    const order: ThemeMode[] = ["light", "auto", "dark"];
    const next = order[(order.indexOf(this.themeMode) + 1) % order.length];
    this.themeMode = next;
    applyThemeMode(next, true);
  }

  private async _openUsersDlg(): Promise<void> {
    this.usersDlgOpen = true;
    this.newUserName = "";
    this.renamingUserId = "";
    this.renamingUserName = "";
    void loadWorkspaceConfig();
    // Apply form resets before showModal measures the dialog and moves focus.
    await this.updateComplete;
    const dlg = this.querySelector<NhDialog>("#nh-users-dlg");
    if (!dlg) return;
    await dlg.updateComplete;
    if (this.usersDlgOpen && this.isConnected) dlg.show();
  }

  private _closeUsersDlg(): void {
    this.usersDlgOpen = false;
    // Keep the body (including an active rename form) intact during exit.
    this.querySelector<NhDialog>("#nh-users-dlg")?.close();
  }

  private async _createUser(): Promise<void> {
    const name = this.newUserName.trim();
    if (!name || this.usersBusy) return;
    this.usersBusy = true;
    try {
      const { user } = await createUiUser(name);
      this.newUserName = "";
      setActiveUserId(user.id);
      pushToast({ variant: "success", title: `Đã tạo user "${user.name}"` });
    } catch (err) {
      pushToast({ variant: "error", title: "Tạo user thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.usersBusy = false;
    }
  }

  private async _saveRenameUser(userId: string): Promise<void> {
    const name = this.renamingUserName.trim();
    if (!name || this.usersBusy) return;
    this.usersBusy = true;
    try {
      const { user } = await renameUiUser(userId, name);
      this.renamingUserId = "";
      this.renamingUserName = "";
      pushToast({ variant: "success", title: `Đã đổi tên thành "${user.name}"` });
    } catch (err) {
      pushToast({ variant: "error", title: "Đổi tên thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.usersBusy = false;
    }
  }

  private async _deleteUser(user: UiUser): Promise<void> {
    if (this.usersBusy) return;
    this.usersBusy = true;
    try {
      await deleteUiUser(user.id);
      pushToast({ variant: "success", title: `Đã xóa user "${user.name}"` });
    } catch (err) {
      pushToast({ variant: "error", title: "Xóa user thất bại", description: err instanceof Error ? err.message : String(err) });
    } finally {
      this.usersBusy = false;
    }
  }

  render() {
    const sseMeta =
      this.sseState === "connected"
        ? { variant: "success" as const, label: "LIVE" }
        : this.sseState === "lost"
          ? { variant: "error" as const, label: "Mất SSE" }
          : { variant: "warning" as const, label: "Đang nối SSE" };

    const versionBadge = !this.backendVersion
      ? {
          variant: "neutral" as const,
          label: `UI v${UI_VERSION}`,
          title: `Web UI v${UI_VERSION} (chưa đọc được phiên bản Backend từ /health)`,
        }
      : this.backendVersion !== UI_VERSION
        ? {
            variant: "warning" as const,
            label: `BE v${this.backendVersion} ≠ UI v${UI_VERSION}`,
            title: `Lệch phiên bản! Backend v${this.backendVersion} ≠ Web UI v${UI_VERSION} · Routing r${this.routingVersion ?? "?"}. Hãy build lại ui/dist/ hoặc tải lại trang (Ctrl+Shift+R).`,
          }
        : {
            variant: "info" as const,
            label: `v${this.backendVersion} · r${this.routingVersion ?? "?"}`,
            title: `NH Router v${this.backendVersion} (Backend & Web UI khớp) · Routing r${this.routingVersion ?? "?"}`,
          };

    return html`<div class="nh-app">
      <header class="nh-topbar">
        <div class="nh-topbar__left">
          <span class="nh-brand">${icons.zap(18)} NH Router</span>
          <nav class="nh-nav-desktop" aria-label="Điều hướng chính">
            ${NAV_ITEMS.map(
              (n) => html`<button
                type="button"
                class="nh-nav-tab"
                data-nav-tab=${n.key}
                aria-current=${this.tab === n.key ? "page" : "false"}
                @click=${() => this._switchTab(n.key)}
              >
                ${n.label}
              </button>`,
            )}
          </nav>
          <nh-badge
            class="nh-version-badge"
            size="sm"
            variant=${versionBadge.variant}
            label=${versionBadge.label}
            title=${versionBadge.title}
            data-app-version=${this.backendVersion || UI_VERSION}
            data-ui-version=${UI_VERSION}
          ></nh-badge>
          <nh-badge size="sm" variant=${sseMeta.variant} dot label=${sseMeta.label}></nh-badge>
        </div>

        <div class="nh-topbar__right">
          <div class="nh-user-switcher">
            <select
              class="nh-user-select"
              aria-label="Người dùng"
              title="Chọn User để lọc Dashboard/Clients/Logs (state UI lưu riêng theo trình duyệt & user)"
              .value=${this.activeUserId}
              @change=${(e: Event) => {
                setActiveUserId((e.currentTarget as HTMLSelectElement).value);
              }}
            >
              <option value=${ALL_USERS_ID} ?selected=${this.activeUserId === ALL_USERS_ID}>Tất cả</option>
              ${this.uiUsers.map(
                (u) => html`<option value=${u.id} ?selected=${this.activeUserId === u.id}>${u.name}</option>`,
              )}
            </select>
            <nh-button
              size="sm"
              variant="ghost"
              icon-only
              aria-label="Quản lý người dùng"
              title="Quản lý người dùng (Workspace)"
              .icon=${icons.users(14)}
              @nh-click=${() => this._openUsersDlg()}
            ></nh-button>
          </div>
          <nh-button
            size="sm"
            variant="ghost"
            icon-only
            aria-label="Quản lý cảnh báo"
            title="Quản lý cảnh báo đã gặp"
            .icon=${icons.alertTriangle(15)}
            @nh-click=${() => void this._openWarningManager()}
          ></nh-button>
          <div class="nh-desktop-only">
            <nh-button
              size="sm"
              variant="secondary"
              label=${`Hộp lệnh (${commandShortcutHint()})`}
              .icon=${icons.search(14)}
              @nh-click=${() => { this.paletteOpen = true; }}
            ></nh-button>
          </div>
          <div class="nh-mobile-only">
            <nh-button
              size="sm"
              variant="secondary"
              icon-only
              aria-label=${`Hộp lệnh (${commandShortcutHint()})`}
              .icon=${icons.search(14)}
              @nh-click=${() => { this.paletteOpen = true; }}
            ></nh-button>
          </div>
          <div class="nh-desktop-only">
            <nh-segmented
              size="sm"
              label="Chế độ giao diện"
              .options=${THEME_OPTIONS}
              .value=${this.themeMode}
              @nh-change=${(e: CustomEvent<{ value: string }>) => {
                const m = e.detail.value as ThemeMode;
                this.themeMode = m;
                applyThemeMode(m, true);
              }}
            ></nh-segmented>
          </div>
          <div class="nh-mobile-only">
            <nh-button
              size="sm"
              variant="ghost"
              icon-only
              aria-label=${`Giao diện (${this.themeMode})`}
              .icon=${this.themeMode === "dark" ? icons.moon(15) : this.themeMode === "light" ? icons.sun(15) : icons.monitor(15)}
              @nh-click=${() => this._cycleTheme()}
            ></nh-button>
          </div>
        </div>
      </header>

      <main class="nh-main">
        ${this.sseState === "lost"
          ? html`<nh-loading variant="live-lost" last-updated=${this.lastSseAt} @nh-retry=${() => this._connectSse()}></nh-loading>`
          : nothing}
        ${this.tab === "dashboard" ? html`<nh-screen-dashboard .refreshTick=${this._refreshTick}></nh-screen-dashboard>` : nothing}
        ${this.tab === "studio" ? html`<nh-screen-studio .focusLegId=${this.screenPayload.legId ?? ""} .refreshTick=${this._refreshTick}></nh-screen-studio>` : nothing}
        ${this.tab === "providers" ? html`<nh-screen-providers .refreshTick=${this._refreshTick}></nh-screen-providers>` : nothing}
        ${this.tab === "clients" ? html`<nh-screen-clients .refreshTick=${this._refreshTick}></nh-screen-clients>` : nothing}
        ${this.tab === "logs" ? html`<nh-screen-logs
          .initialLegId=${this.screenPayload.legId ?? ""}
          .initialClientId=${this.screenPayload.clientId ?? ""}
          .initialProviderId=${this.screenPayload.providerId ?? ""}
          .initialFilter=${this.screenPayload.logFilter?.outcome ?? ""}
          .initialFilterMap=${this.screenPayload.logFilter}
          .initialView=${this.screenPayload.logView ?? ""}
          .openRequestId=${this.screenPayload.openRequestId ?? ""}
          .openTurnKey=${this.screenPayload.openTurnKey ?? ""}
          .openSessionId=${this.screenPayload.openSessionId ?? ""}
          .refreshTick=${this._refreshTick}
          @nh-logs-nav-consumed=${() => {
            if (this.screenPayload.openRequestId || this.screenPayload.openTurnKey || this.screenPayload.openSessionId) {
              this.screenPayload = { ...this.screenPayload, openRequestId: undefined, openTurnKey: undefined, openSessionId: undefined };
            }
          }}
        ></nh-screen-logs>` : nothing}
        ${this.tab === "backup" ? html`<nh-backup-panel class="nh-backup-panel"></nh-backup-panel>` : nothing}
      </main>

      <nav class="nh-bottom-nav" aria-label="Điều hướng di động">
        ${NAV_ITEMS.map(
          (n) => html`<button
            type="button"
            class="nh-bottom-btn"
            aria-current=${this.tab === n.key ? "page" : "false"}
            @click=${() => this._switchTab(n.key)}
          >
            <span aria-hidden="true">${n.icon()}</span>
            <span>${n.shortLabel}</span>
          </button>`,
        )}
      </nav>

      <nh-toast id="nh-global-toast"></nh-toast>
      <nh-toast-warning-manager></nh-toast-warning-manager>
      <nh-dialog
        id="nh-users-dlg"
        heading="Quản lý người dùng (Workspace)"
        closedby="closerequest"
        .body=${html`<div class="nh-stack">
          <p class="nh-kpi-sub" style="margin:0;">
            Danh sách user và gán Client dùng chung trên server; trạng thái giao diện (theme, bộ lọc, đóng/mở) lưu riêng trên từng trình duyệt.
          </p>
          <div class="nh-row-wrap" style="align-items:flex-end;">
            <div style="flex:1 1 12rem;min-width:0;">
              <nh-form-field
                label="Thêm người dùng mới"
                placeholder="vd: Huy, Team QA..."
                .value=${this.newUserName}
                @nh-input=${(e: CustomEvent<{ value: string }>) => { this.newUserName = e.detail.value; }}
              ></nh-form-field>
            </div>
            <nh-button
              variant="primary"
              size="sm"
              label="Thêm User"
              ?loading=${this.usersBusy}
              ?disabled=${!this.newUserName.trim()}
              @nh-click=${() => void this._createUser()}
            ></nh-button>
          </div>
          ${this.uiUsers.length === 0
            ? html`<p class="nh-kpi-sub" style="margin:0;">Chưa có user nào. Tạo user rồi gán client ở trang Clients.</p>`
            : html`<div class="nh-user-mgr-list">
                ${this.uiUsers.map((u) => {
                  const ownedCnt = Object.values(this.clientOwners).filter((oid) => oid === u.id).length;
                  const isRenaming = this.renamingUserId === u.id;
                  return html`<div class="nh-user-mgr-row" data-user-id=${u.id}>
                    <div class="nh-user-mgr-row__info">
                      ${isRenaming
                        ? html`<nh-form-field
                            label="Tên mới"
                            .value=${this.renamingUserName}
                            @nh-input=${(e: CustomEvent<{ value: string }>) => { this.renamingUserName = e.detail.value; }}
                          ></nh-form-field>`
                        : html`<strong>${u.name}</strong>
                            <code style="font-size:0.75rem;color:var(--muted);">${u.id}</code>
                            <nh-badge size="xs" variant="neutral" label=${`${ownedCnt} client`}></nh-badge>`}
                    </div>
                    <div class="nh-row-wrap" style="gap:0.25rem;">
                      ${isRenaming
                        ? html`
                            <nh-button size="sm" variant="primary" label="Lưu" ?loading=${this.usersBusy} ?disabled=${!this.renamingUserName.trim()} @nh-click=${() => void this._saveRenameUser(u.id)}></nh-button>
                            <nh-button size="sm" variant="ghost" label="Hủy" @nh-click=${() => { this.renamingUserId = ""; }}></nh-button>
                          `
                        : html`
                            <nh-button size="sm" variant="ghost" label="Chọn" @nh-click=${() => { setActiveUserId(u.id); this._closeUsersDlg(); }}></nh-button>
                            <nh-button size="sm" variant="ghost" label="Đổi tên" @nh-click=${() => { this.renamingUserId = u.id; this.renamingUserName = u.name; }}></nh-button>
                            <nh-button size="sm" variant="secondary-danger" label="Xóa" ?loading=${this.usersBusy} @nh-click=${() => void this._deleteUser(u)}></nh-button>
                          `}
                    </div>
                  </div>`;
                })}
              </div>`}
        </div>`}
        .footer=${html`
          <nh-button variant="ghost" label="Mở Clients & Gán User" @nh-click=${() => { this._closeUsersDlg(); this._switchTab("clients"); }}></nh-button>
          <nh-button variant="secondary" label="Đóng" @nh-click=${() => this._closeUsersDlg()}></nh-button>
        `}
        @nh-dialog-close=${() => this._closeUsersDlg()}
      ></nh-dialog>
      <nh-command-palette
        ?open=${this.paletteOpen}
        @close=${() => { this.paletteOpen = false; }}
        @nh-palette-navigate=${(e: CustomEvent<Partial<NhNavigatePayload> & { tab: string }>) => {
          const { tab, ...rest } = e.detail;
          this._switchTab(tab as NavKey, rest);
        }}
        @nh-palette-action=${(e: CustomEvent<{ action: string }>) => {
          if (e.detail.action === "cycle-theme") this._cycleTheme();
        }}
        @committed=${() => {
          this._refreshTick += 1;
          void this._refreshVersion();
        }}
      ></nh-command-palette>
    </div>`;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    "nh-app": NhApp;
  }
}
