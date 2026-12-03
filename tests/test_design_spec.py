"""Kiểm thử đặc tả thiết kế, design tokens, cú pháp CSS và tương phản WCAG của NH Router."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS_CSS = ROOT / "docs" / "design" / "tokens.css"
ANIMATION_CSS = ROOT / "docs" / "design" / "animation.css"
UI_ANIMATION_CSS = ROOT / "ui" / "src" / "styles" / "animation.css"
COMPONENTS_MD = ROOT / "docs" / "design" / "COMPONENTS.md"
UI_SPEC_MD = ROOT / "docs" / "design" / "UI-SPEC.md"
DESIGN_MD = ROOT / "docs" / "DESIGN.md"


def _relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def linear(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _parse_theme_hex_tokens(css_text: str) -> dict[str, dict[str, str]]:
    """Tách các cặp --<name>-light và --<name>-dark trong khối :root."""
    # Chỉ lấy phần định nghĩa trong :root đầu tiên (trước @media (prefers-contrast: more))
    base_section = css_text.split("@media (prefers-contrast: more)")[0]
    tokens: dict[str, dict[str, str]] = {"light": {}, "dark": {}}
    for name, mode, value in re.findall(
        r"--([a-z0-9-]+)-(light|dark)\s*:\s*(#[0-9a-fA-F]{6})\s*;", base_section
    ):
        tokens[mode][name] = value.lower()
    return tokens


def test_core_docs_exist_and_non_empty() -> None:
    """Bộ 3 tài liệu cốt lõi và tài liệu thiết kế nền tảng đều tồn tại."""
    required = [
        ROOT / "README.md",
        ROOT / "SPEC.md",
        ROOT / "CHANGELOG.md",
        ROOT / "AGENTS.md",
        DESIGN_MD,
        ROOT / "docs" / "ATOMIC-ARCHITECTURE-RULES.md",
        ROOT / "docs" / "BACKEND-AUDIT-2026-11-20.md",
        ROOT / "docs" / "BACKEND-PLAN.md",
        ROOT / "docs" / "UI-AUDIT-2026-11-20.md",
        UI_SPEC_MD,
        COMPONENTS_MD,
        TOKENS_CSS,
        ROOT / "skills" / "routing-studio-agent" / "SKILL.md",
        ROOT / "docs" / "investigations" / "INDEX.md",
        ROOT / "docs" / "investigations" / "INVESTIGATION-GUIDE.md",
        ROOT / "skills" / "request-investigation" / "SKILL.md",
    ]
    for path in required:
        assert path.is_file(), f"Thiếu tài liệu bắt buộc: {path}"
        assert path.read_text(encoding="utf-8").strip(), f"File rỗng: {path}"


def test_mockup_index_and_current_svgs_exist() -> None:
    """Thư mục mockups có mục lục INDEX.md và đầy đủ 59 bản SVG chuẩn (-current)."""
    mockups_dir = ROOT / "docs" / "design" / "mockups"
    assert (mockups_dir / "INDEX.md").is_file()
    current_svgs = list(mockups_dir.rglob("*-current.svg"))
    assert len(current_svgs) == 59


def test_ui_audit_report_documents_all_items() -> None:
    """Báo cáo audit UI ghi đủ 10 mã hạng mục C1-C4 và M1-M6."""
    audit_text = (ROOT / "docs" / "UI-AUDIT-2026-11-20.md").read_text(encoding="utf-8")
    for code in ("C1", "C2", "C3", "C4", "M1", "M2", "M3", "M4", "M5", "M6"):
        assert f"**{code}**" in audit_text, f"Thiếu hạng mục {code} trong UI-AUDIT-2026-11-20.md"


def test_tokens_css_has_base_semantic_tokens() -> None:
    """tokens.css định nghĩa đầy đủ biến nền tảng, biến mới và color-scheme: light dark."""
    css = TOKENS_CSS.read_text(encoding="utf-8")
    assert "color-scheme: light dark;" in css
    for token in (
        "--bg:",
        "--surface:",
        "--surface-topbar:",
        "--surface-muted:",
        "--border:",
        "--border-strong:",
        "--text:",
        "--text-secondary:",
        "--muted:",
        "--faint:",
        "--accent:",
        "--accent-fill:",
        "--accent-text:",
        "--success:",
        "--success-fill:",
        "--error:",
        "--error-fill:",
        "--warning:",
        "--cache:",
        "--scrollbar-thumb:",
        "--shadow:",
        "--target-size:",
    ):
        assert token in css, f"Thiếu token {token} trong tokens.css"


def test_tokens_css_wcag_contrast_light_and_dark() -> None:
    """Toàn bộ cặp chữ (>= 4.5:1) và UI/scrollbar (>= 3.0:1) đạt WCAG 2.1 AA ở cả Light & Dark."""
    palette = _parse_theme_hex_tokens(TOKENS_CSS.read_text(encoding="utf-8"))

    text_pairs = [
        ("text", "surface"),
        ("text", "bg"),
        ("text", "surface-muted"),
        ("text", "surface-topbar"),
        ("text-secondary", "surface"),
        ("text-secondary", "surface-muted"),
        ("muted", "surface"),
        ("muted", "surface-muted"),
        ("muted", "bg"),
        ("faint", "surface"),
        ("faint", "bg"),
        ("faint", "surface-muted"),
        ("accent", "surface"),
        ("accent", "bg"),
        ("accent", "surface-muted"),
        ("accent-strong", "accent-soft"),
        ("accent-text", "accent-soft"),
        ("success", "surface"),
        ("success", "surface-muted"),
        ("error", "surface"),
        ("error-strong", "error-bg"),
        ("warning", "surface"),
        ("warning-strong", "warning-bg"),
        ("cache", "surface"),
        ("cache", "cache-bg"),
        ("info-text", "info-bg"),
        ("chain-text-fg", "chain-text-bg"),
        ("chain-vision-fg", "chain-vision-bg"),
        ("chain-image-fg", "chain-image-bg"),
        ("chain-video-fg", "chain-video-bg"),
    ]
    ui_pairs = [
        ("border-strong", "surface"),
        ("border-strong", "bg"),
        ("border-strong", "surface-muted"),
        ("scrollbar-thumb", "surface"),
        ("scrollbar-thumb", "bg"),
        ("scrollbar-thumb", "surface-muted"),
        ("scrollbar-thumb-hover", "surface"),
        ("scrollbar-thumb-hover", "bg"),
        ("accent-fill", "surface"),
        ("success-fill", "surface"),
        ("error-fill", "surface"),
        ("cache-line", "surface"),
    ]

    for mode in ("light", "dark"):
        colors = palette[mode]
        for fg_name, bg_name in text_pairs:
            ratio = _contrast_ratio(colors[fg_name], colors[bg_name])
            assert ratio >= 4.5, (
                f"[{mode}] {fg_name} ({colors[fg_name]}) trên {bg_name} ({colors[bg_name]}) "
                f"chỉ đạt {ratio:.2f}:1 (< 4.5:1)"
            )
        for fill_name in ("accent-fill", "success-fill", "error-fill"):
            ratio = _contrast_ratio("#ffffff", colors[fill_name])
            assert ratio >= 4.5, (
                f"[{mode}] chữ trắng #ffffff trên {fill_name} ({colors[fill_name]}) "
                f"chỉ đạt {ratio:.2f}:1 (< 4.5:1)"
            )
        for ui_name, bg_name in ui_pairs:
            ratio = _contrast_ratio(colors[ui_name], colors[bg_name])
            assert ratio >= 3.0, (
                f"[{mode}] thành phần UI {ui_name} ({colors[ui_name]}) trên {bg_name} "
                f"({colors[bg_name]}) chỉ đạt {ratio:.2f}:1 (< 3.0:1)"
            )


def test_tokens_css_scrollbar_fallback_isolated() -> None:
    """::-webkit-scrollbar phải nằm trong @supports not (scrollbar-color: auto) và không đặt trên *."""
    css = TOKENS_CSS.read_text(encoding="utf-8")
    assert not re.search(r"\*\s*\{[^}]*scrollbar-(width|color)", css), (
        "Không được đặt scrollbar-width/scrollbar-color trên bộ chọn *"
    )
    match = re.search(
        r"@supports\s+not\s*\(\s*scrollbar-color:\s*auto\s*\)\s*\{(?P<body>.*)\n\}",
        css,
        re.DOTALL,
    )
    assert match is not None, "Thiếu khối @supports not (scrollbar-color: auto)"
    fallback_body = match.group("body")
    assert "scrollbar-width: auto;" in fallback_body
    assert "::-webkit-scrollbar" in fallback_body
    # Không có ::-webkit-scrollbar nằm ngoài khối @supports not (scrollbar-color: auto)
    before_fallback = css[: match.start()]
    assert "::-webkit-scrollbar" not in before_fallback


def test_dialog_scroll_containment_and_no_body_lock() -> None:
    """Dialog dùng overscroll-behavior: contain thay cho body overflow: hidden."""
    css = TOKENS_CSS.read_text(encoding="utf-8")
    assert re.search(r"dialog:modal\s*\{[^}]*overscroll-behavior:\s*contain", css, re.DOTALL)
    assert re.search(
        r"dialog::backdrop\s*\{[^}]*overflow:\s*hidden;[^}]*overscroll-behavior:\s*contain",
        css,
        re.DOTALL,
    )
    comp = COMPONENTS_MD.read_text(encoding="utf-8")
    assert "body `overflow: hidden`" not in comp
    assert "CẤM khóa `body`" in comp or "Tuyệt đối KHÔNG** đặt `overflow: hidden`" in comp


def test_all_referenced_design_tokens_defined_in_tokens_css() -> None:
    """Mọi token thiết kế được nhắc trong UI-SPEC.md và COMPONENTS.md đều có mặt trong tokens.css hoặc animation.css."""
    assert ANIMATION_CSS.exists() and UI_ANIMATION_CSS.exists()
    assert ANIMATION_CSS.read_text(encoding="utf-8") == UI_ANIMATION_CSS.read_text(encoding="utf-8"), (
        "docs/design/animation.css và ui/src/styles/animation.css bị lệch nội dung"
    )
    defined = set(re.findall(r"(--[a-z][a-z0-9-]*)\s*:", TOKENS_CSS.read_text(encoding="utf-8")))
    defined |= set(re.findall(r"(--[a-z][a-z0-9-]*)\s*:", ANIMATION_CSS.read_text(encoding="utf-8")))
    non_theme_custom_props = {"--copy", "--interest-delay-start"}
    for doc in (UI_SPEC_MD, COMPONENTS_MD):
        refs = set(re.findall(r"`(--[a-z][a-z0-9-]*)`", doc.read_text(encoding="utf-8")))
        missing = sorted(refs - defined - non_theme_custom_props)
        assert not missing, f"{doc.name} tham chiếu token chưa có trong tokens.css/animation.css: {missing}"


def test_modern_web_guidance_rules_present_in_specs() -> None:
    """Các quy chuẩn M1-M6 của modern-web-guidance đã được đưa vào tài liệu đặc tả."""
    comp = COMPONENTS_MD.read_text(encoding="utf-8")
    spec = UI_SPEC_MD.read_text(encoding="utf-8")
    design = DESIGN_MD.read_text(encoding="utf-8")

    for snippet in (
        'popover="auto"',
        'popover="hint"',
        'popover="manual"',
        "interestfor",
        'focusgroup="menu nomemory"',
        "@supports (position-area: block-end)",
        "transition-behavior: allow-discrete",
        'hidden="until-found"',
        "beforematch",
        "aria-invalid",
        "<progress",
        "<search>",
    ):
        assert snippet in comp, f"Thiếu quy chuẩn `{snippet}` trong COMPONENTS.md"

    for snippet in (
        '<meta name="text-scale" content="scale">',
        '<meta name="color-scheme" content="light dark">',
        "field-sizing: content",
        "event.isComposing",
        "44×44",
        "safe-area-inset-bottom",
        'role="region"',
    ):
        assert snippet in spec, f"Thiếu quy chuẩn `{snippet}` trong UI-SPEC.md"

    for snippet in ("connectedMoveCallback()", "font: inherit", ":host-context()"):
        assert snippet in design, f"Thiếu quy chuẩn `{snippet}` trong DESIGN.md"


def test_backend_plan_completeness_for_agent_review() -> None:
    """docs/BACKEND-PLAN.md có đủ đặc tả DDL, 18+ tools, bỏ harness_atoms và checklist review."""
    plan = (ROOT / "docs" / "BACKEND-PLAN.md").read_text(encoding="utf-8")
    audit = (ROOT / "docs" / "BACKEND-AUDIT-2026-11-20.md").read_text(encoding="utf-8")

    # Phán quyết bỏ harness_atoms phải đồng bộ cả audit và plan
    assert "**BỎ**" in audit and "harness_atoms" in audit
    assert "harness_atoms" in plan and "BỎ HOÀN TOÀN" in plan

    # DDL các bảng cốt lõi trong SQLite hợp nhất
    for table in (
        "CREATE TABLE IF NOT EXISTS providers",
        "CREATE TABLE IF NOT EXISTS legs",
        "CREATE TABLE IF NOT EXISTS leg_credentials",
        "CREATE TABLE IF NOT EXISTS key_reveal_logs",
        "CREATE TABLE IF NOT EXISTS wallet_snapshots",
        "CREATE TABLE IF NOT EXISTS templates",
        "CREATE TABLE IF NOT EXISTS template_legs",
        "CREATE TABLE IF NOT EXISTS clients",
        "CREATE TABLE IF NOT EXISTS client_assignments",
        "CREATE TABLE IF NOT EXISTS routing_drafts",
        "CREATE TABLE IF NOT EXISTS routing_versions",
        "CREATE TABLE IF NOT EXISTS request_logs",
        "CREATE TABLE IF NOT EXISTS request_attempts",
        "CREATE TABLE IF NOT EXISTS log_tags",
    ):
        assert table in plan, f"Thiếu DDL bảng `{table}` trong docs/BACKEND-PLAN.md"

    # Đầy đủ các tool trong SKILL.md §2
    for tool_name in (
        "get_route_state",
        "list_catalog",
        "get_leg_stats",
        "create_draft",
        "create_template",
        "clone_template",
        "delete_template",
        "assign_template",
        "add_leg",
        "remove_leg",
        "move_leg",
        "set_attribute",
        "set_error_script",
        "discard_draft",
        "validate",
        "simulate",
        "diff",
        "commit",
    ):
        assert tool_name in plan, f"Thiếu tool `{tool_name}` trong docs/BACKEND-PLAN.md"

    # Quy tắc tách biệt bảo mật API key (COMPONENTS §R) và Token client (UI-SPEC §15)
    assert "key_reveal_logs" in plan and "sk-••••••••x7f2" in plan
    assert "KHÔNG phải bí mật" in plan
    # Mục dành cho AI Agent Reviewer & mục Chưa làm / Chưa verify
    assert "Checklist & Điểm Nóng Cho AI Agent Reviewer" in plan
    assert "Chưa làm / Chưa verify" in plan


def test_backend_plan_addresses_all_br_and_bi_audit_items() -> None:
    """docs/BACKEND-PLAN.md (0.2.0-plan-rev2) đóng đủ 20 mã BR-01..BR-10 và BI-01..BI-10."""
    plan = (ROOT / "docs" / "BACKEND-PLAN.md").read_text(encoding="utf-8")

    # Mọi mã BR-01..10 và BI-01..10 đều phải được đối chiếu trong bảng §7.2
    for idx in range(1, 11):
        br = f"BR-{idx:02d}"
        bi = f"BI-{idx:02d}"
        assert br in plan, f"Thiếu mã audit `{br}` trong docs/BACKEND-PLAN.md"
        assert bi in plan, f"Thiếu mã cải tiến `{bi}` trong docs/BACKEND-PLAN.md"

    # Kiểm tra các vá lỗi cụ thể trên DDL & thuật toán
    leg_creds_block = plan.split("CREATE TABLE IF NOT EXISTS leg_credentials")[1].split(");")[0]
    assert "provider_id" not in leg_creds_block, "BR-08: leg_credentials không được giữ cột provider_id dư thừa"
    assert "secret_ciphertext" in leg_creds_block, "BR-04: leg_credentials phải mã hóa secret_ciphertext"
    assert "oauth_refresh_ciphertext" in leg_creds_block, "BR-04: phải mã hóa oauth_refresh_ciphertext"

    req_logs_block = plan.split("CREATE TABLE IF NOT EXISTS request_logs")[1].split(");")[0]
    assert "client_token" not in req_logs_block, "BR-02: request_logs không được lưu client_token"

    attempts_block = plan.split("CREATE TABLE IF NOT EXISTS request_attempts")[1].split(");")[0]
    assert "cost_vnd" in attempts_block and "billing_certainty" in attempts_block, (
        "BI-05: request_attempts phải hạch toán chi phí ở cấp attempt"
    )

    legs_block = plan.split("CREATE TABLE IF NOT EXISTS legs")[1].split(");")[0]
    assert "entity_revision" in legs_block, "BR-07: bảng legs phải có entity_revision"

    drafts_block = plan.split("CREATE TABLE IF NOT EXISTS routing_drafts")[1].split(");")[0]
    assert "draft_revision" in drafts_block, "BR-06: routing_drafts phải có draft_revision"

    # Kiểm tra trust boundaries & classifier
    for required_snippet in (
        "InvocationContext",
        "internal_assistant",
        "validate_outbound_url",
        "max_output_tokens",
        "Cache-Control: no-store",
        "snapshot_publish_lock",
    ):
        assert required_snippet in plan, f"Thiếu đặc tả `{required_snippet}` trong docs/BACKEND-PLAN.md"


def test_atomic_architecture_rules_and_cli_agent_first_spec() -> None:
    """Bộ quy chuẩn Micro-Atom (A1-A8) và CLI Agent-First nhctl đầy đủ để agent khác review."""
    rules = (ROOT / "docs" / "ATOMIC-ARCHITECTURE-RULES.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

    # 8 quy tắc A1..A8 & các trần kích thước
    for code in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8"):
        assert code in rules, f"Thiếu quy tắc `{code}` trong docs/ATOMIC-ARCHITECTURE-RULES.md"
        assert code in agents, f"Thiếu quy tắc `{code}` trong AGENTS.md"

    assert "250" in rules and "100" in rules and "120" in rules
    assert "250" in agents and "100" in agents

    # Danh sách tên file bị cấm (Rule A4)
    for forbidden in ("utils.py", "helpers.py", "common.py", "service.py", "manager.py"):
        assert forbidden in rules, f"Thiếu tên file bị cấm `{forbidden}` trong Rules"

    # Khuôn header [ATOM] 3 dòng & lệnh 1-hop grep đã kiểm chứng trên PS 5.1 (AB-01)
    for marker in ('"""[ATOM]', "CLI:", "Tool:", "Tx:", "Get-ChildItem app -Recurse"):
        assert marker in rules and marker in agents, f"Thiếu chuẩn header/grep `{marker}`"

    # Đặc tả CLI nhctl Agent-First, JSON, Exit codes, Dual-Mode & Decomposition Map
    for cli_marker in (
        "nhctl",
        "--json",
        "next_suggested_commands",
        "Dual-Mode",
        "nhctl draft apply",
        "nhctl schema",
        "nhctl map --json",
        "stream_executor.py",
        "wallet_probe.py",
        "Checklist & Điểm Nóng Cho AI Agent Reviewer",
        "Chưa làm / Chưa verify",
    ):
        assert cli_marker in rules, f"Thiếu đặc tả `{cli_marker}` trong docs/ATOMIC-ARCHITECTURE-RULES.md"

    # Semantic exit codes 0, 2, 3, 4, 5, 6, 7
    for code_num in ("`0`", "`2`", "`3`", "`4`", "`5`", "`6`", "`7`"):
        assert code_num in rules, f"Thiếu semantic exit code {code_num} trong Rules"


def test_atomic_rules_address_all_ab_and_ai_audit_items() -> None:
    """docs/ATOMIC-ARCHITECTURE-RULES.md (0.1.1-rules) đóng đủ AB-01..10 & AI-01..10."""
    rules = (ROOT / "docs" / "ATOMIC-ARCHITECTURE-RULES.md").read_text(encoding="utf-8")
    skill = (ROOT / "skills" / "routing-studio-agent" / "SKILL.md").read_text(encoding="utf-8")

    for idx in range(1, 11):
        ab = f"AB-{idx:02d}"
        ai = f"AI-{idx:02d}"
        assert ab in rules, f"Thiếu mã audit `{ab}` trong docs/ATOMIC-ARCHITECTURE-RULES.md"
        assert ai in rules, f"Thiếu mã cải tiến `{ai}` trong docs/ATOMIC-ARCHITECTURE-RULES.md"

    # AB-02: Số đếm chuẩn 76 Micro-Atoms / 9 Thin Facades
    assert "76 Micro-Atoms" in rules and "9 Thin Facades" in rules

    # AB-03: Đủ 4 file legacy bổ sung trong Decomposition Map
    for legacy_file in (
        "schema_migration.py",
        "failover_policy.py",
        "provider_admin_endpoints.py",
        "main.py",
    ):
        assert legacy_file in rules, f"Thiếu phân rã `{legacy_file}` trong Decomposition Map"

    # AB-04: Parity 2 chiều với SKILL.md §2
    for added_tool in ("rename_template", "reorder_templates", "stage_client_changes", "undo_version"):
        assert f"`{added_tool}`" in skill, f"Thiếu tool `{added_tool}` trong SKILL.md"
        assert added_tool in rules, f"Thiếu tool `{added_tool}` trong ATOMIC-ARCHITECTURE-RULES.md"

    # AB-05, AB-06, AB-08, AB-09, AB-10
    for snippet in (
        "--expected-revision",
        "pytest.skip(",
        "FORBIDDEN_IMPORTS",
        "process_start_time",
        "Single Writer Path",
        "Ma Trận Hướng Dịch Giao Thức Một Chiều",
        '"schema_version": "1.0"',
        "INTERNAL_ERROR",
    ):
        assert snippet in rules, f"Thiếu bản vá `{snippet}` trong ATOMIC-ARCHITECTURE-RULES.md"


def test_version_single_source_of_truth_synced() -> None:
    """Version trong app/__init__.py, config.py, pyproject.toml, ui/package.json, SPEC.md và AGENTS.md phải khớp 100%."""
    import json
    import tomllib

    import app
    from app.config import get_settings

    ver = app.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", ver), f"app.__version__ phải theo SemVer X.Y.Z, nhận {ver!r}"
    settings = get_settings()
    assert settings.version == ver, f"Settings.version ({settings.version!r}) != app.__version__ ({ver!r})"
    assert settings.frontend_version == ver, (
        f"Settings.frontend_version ({settings.frontend_version!r}) != app.__version__ ({ver!r})"
    )

    pyproj = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproj["project"]["version"] == ver, (
        f"pyproject.toml version ({pyproj['project']['version']!r}) != {ver!r}"
    )

    ui_pkg = json.loads((ROOT / "ui" / "package.json").read_text(encoding="utf-8"))
    assert ui_pkg["version"] == ver, f"ui/package.json version ({ui_pkg['version']!r}) != {ver!r}"

    native_root = ROOT / "desktop" / "flying-logs"
    native_pkg = tomllib.loads((native_root / "Cargo.toml").read_text(encoding="utf-8"))
    assert native_pkg["package"]["version"] == ver
    native_ui = (native_root / "ui" / "main.slint").read_text(encoding="utf-8")
    assert not re.search(r"NH Router[^\n]*v\d+\.\d+\.\d+", native_ui), (
        "Native title/footer must use Cargo package version, not a stale literal"
    )
    assert 'root.app-version' in native_ui
    native_main = (native_root / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'ui.set_app_version(env!("CARGO_PKG_VERSION").into());' in native_main

    spec_txt = (ROOT / "SPEC.md").read_text(encoding="utf-8")
    assert f"**Phiên bản:** `{ver}`" in spec_txt, f"SPEC.md thiếu **Phiên bản:** `{ver}`"

    agents_txt = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "MANDATORY VERSION BUMP RULE" in agents_txt, "AGENTS.md thiếu MANDATORY VERSION BUMP RULE"


def test_request_investigation_system_and_cases_synced() -> None:
    """Hệ thống điều tra request có rules IR-01..IR-05, chỉ mục đồng bộ và hồ sơ đủ mục cho Agent."""
    agents_txt = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    guide_txt = (ROOT / "docs" / "investigations" / "INVESTIGATION-GUIDE.md").read_text(encoding="utf-8")
    index_txt = (ROOT / "docs" / "investigations" / "INDEX.md").read_text(encoding="utf-8")

    assert "MANDATORY REQUEST INVESTIGATION RULE" in agents_txt
    for rule_id in ("IR-01", "IR-02", "IR-03", "IR-04", "IR-05"):
        assert rule_id in agents_txt, f"Thiếu {rule_id} trong AGENTS.md"
        assert rule_id in guide_txt, f"Thiếu {rule_id} trong INVESTIGATION-GUIDE.md"

    cases_dir = ROOT / "docs" / "investigations" / "cases"
    case_files = sorted(cases_dir.glob("INV-*.md"))
    assert case_files, "Thư mục docs/investigations/cases/ phải có ít nhất 1 hồ sơ INV-*.md"
    for case_path in case_files:
        m = re.match(r"^(INV-\d{8}-\d{3})-", case_path.name)
        assert m is not None, f"Tên file hồ sơ không đúng chuẩn INV-YYYYMMDD-NNN-<slug>.md: {case_path.name}"
        inv_id = m.group(1)
        assert inv_id in index_txt, f"Hồ sơ {inv_id} chưa được đăng ký trong docs/investigations/INDEX.md"
        case_txt = case_path.read_text(encoding="utf-8")
        for required_sec in ("Nhận định SAI", "Điều kiện dừng", "Chưa làm / Chưa verify"):
            assert required_sec in case_txt, f"Hồ sơ {case_path.name} thiếu mục bắt buộc '{required_sec}'"
