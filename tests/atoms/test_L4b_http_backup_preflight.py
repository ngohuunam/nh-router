from app.atoms.L4b_http.http_backup_preflight.atom import MAX_UPLOAD, TTL_SECONDS, router


def test_preflight_upload_contract_is_bounded_and_short_lived():
    assert MAX_UPLOAD == 256 * 1024 * 1024
    assert TTL_SECONDS == 900
    assert any(route.path == "/api/backup/preflight" for route in router.routes)
