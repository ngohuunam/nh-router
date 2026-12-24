from app.atoms.L4b_http.http_backup_apply import router


def test_apply_route_is_registered_on_backup_adapter():
    assert any(route.path == "/api/backup/apply" and "POST" in route.methods for route in router.routes)
