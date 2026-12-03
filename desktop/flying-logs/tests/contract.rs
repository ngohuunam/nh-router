use nh_flying_logs::{
    config::Config,
    protocol::{SseDecoder, parse_envelope},
    state::LiveState,
};
use serde_json::{Value, json};
fn fixture() -> Value {
    serde_json::from_str(include_str!(
        "../../../tests/fixtures/flying-logs/request-logged-v1.json"
    ))
    .unwrap()
}
#[test]
fn frozen_fixture_populates_three_tabs() {
    let event = parse_envelope(&fixture().to_string()).unwrap().unwrap();
    let mut state = LiveState::default();
    assert!(state.apply(event));
    assert_eq!(state.rows(0).len(), 1);
    assert_eq!(state.rows(1).len(), 1);
    assert_eq!(state.rows(2).len(), 1);
}
#[test]
fn revisions_replace_snapshots_without_double_counting() {
    let mut value = fixture();
    let mut state = LiveState::default();
    value["data"]["session"]["request_count"] = json!(81);
    assert!(state.apply(parse_envelope(&value.to_string()).unwrap().unwrap()));
    value["data"]["session"]["request_count"] = json!(1);
    assert!(!state.apply(parse_envelope(&value.to_string()).unwrap().unwrap()));
    assert_eq!(state.rows(2)[0].request_count, 81);
    value["data"]["session"]["revision"] = json!(2);
    value["data"]["session"]["request_count"] = json!(82);
    assert!(state.apply(parse_envelope(&value.to_string()).unwrap().unwrap()));
    assert_eq!(state.rows(2)[0].request_count, 82);
}
#[test]
fn burst_is_bounded_sorted_and_prompt_key_contains_session() {
    let mut state = LiveState::default();
    for id in (1..=1000).rev() {
        let mut value = fixture();
        for name in ["request", "prompt", "session"] {
            value["data"][name]["revision"] = json!(id);
            value["data"][name]["session_id"] = json!(format!("session-{id}"));
            value["data"][name]["timestamp"] = json!(id);
            value["data"][name]["last_at"] = json!(id);
        }
        value["data"]["request"]["request_id"] = json!(format!("request-{id}"));
        state.apply(parse_envelope(&value.to_string()).unwrap().unwrap());
    }
    for tab in 0..3 {
        assert_eq!(state.rows(tab).len(), 15);
        assert_eq!(state.rows(tab)[0].revision, 1000);
        assert_eq!(state.rows(tab)[14].revision, 986);
    }
}
#[test]
fn supplied_primary_limit_uses_allow_and_all_entries_retained() {
    let mut value = fixture();
    let limit = json!({"level":"leg","scope":"session","target_id":"leg-a","target_label":"Leg A","used":81,"allow":104,"max":120,"exceeded":false});
    value["data"]["request"]["primary_limit"] = limit.clone();
    value["data"]["request"]["limit_usage"] = json!([limit]);
    let mut state = LiveState::default();
    state.apply(parse_envelope(&value.to_string()).unwrap().unwrap());
    let rows = state.rows(0);
    assert_eq!(rows[0].counter(), "81/104 req/sess");
    assert!(rows[0].details().contains("tối đa 120"));
    assert_eq!(rows[0].severity(), 1);
}
#[test]
fn mixed_scope_primary_selection_and_boundary_colors_are_server_driven() {
    let mut value = fixture();
    let prompt = json!({"level":"provider","scope":"prompt","target_id":"p","target_label":"Provider","used":19,"allow":20,"max":30,"exceeded":false});
    let session = json!({"level":"leg","scope":"session","target_id":"l","target_label":"Leg","used":69,"allow":100,"max":120,"exceeded":false});
    value["data"]["request"]["limit_usage"] = json!([prompt, session]);
    value["data"]["request"]["primary_limit"] = value["data"]["request"]["limit_usage"][1].clone();
    for (used, severity) in [(69, 0), (70, 1), (99, 1), (100, 2), (101, 2)] {
        value["data"]["request"]["primary_limit"]["used"] = json!(used);
        let event = parse_envelope(&value.to_string()).unwrap().unwrap();
        assert_eq!(event.request.severity(), severity);
        assert_eq!(event.request.counter(), format!("{used}/100 req/sess +1"));
        assert!(event.request.details().contains("req/prompt"));
    }
    // A null primary must not be reselected from the more severe list entry.
    value["data"]["request"]["primary_limit"] = Value::Null;
    let event = parse_envelope(&value.to_string()).unwrap().unwrap();
    assert_eq!(event.request.counter(), "—");
    assert_eq!(event.request.severity(), 0);
}
#[test]
fn cache_percentage_is_already_percent_not_fraction() {
    let mut value = fixture();
    value["data"]["request"]["cache_pct"] = json!(81.25);
    assert_eq!(
        parse_envelope(&value.to_string())
            .unwrap()
            .unwrap()
            .request
            .cache(),
        "81%"
    );
    value["data"]["request"]["cache_pct"] = Value::Null;
    assert_eq!(
        parse_envelope(&value.to_string())
            .unwrap()
            .unwrap()
            .request
            .cache(),
        "—"
    );
}
#[test]
fn parser_handles_comments_crlf_multiline_and_unknown_events() {
    let mut decoder = SseDecoder::default();
    assert!(decoder.line(": heartbeat\r\n").unwrap().is_none());
    decoder.line("event: unrelated\r\n").unwrap();
    decoder.line("data: {}\r\n").unwrap();
    assert!(decoder.line("\r\n").unwrap().is_none());
    decoder.line("event: request_logged\n").unwrap();
    let text = fixture()["data"].to_string();
    decoder.line(&format!("data: {text}\n")).unwrap();
    assert!(decoder.line("\n").unwrap().is_some());
}
#[test]
fn invalid_schema_and_oversized_frames_fail_closed() {
    let mut value = fixture();
    value["data"]["schema_version"] = json!(2);
    assert!(parse_envelope(&value.to_string()).is_err());
    let mut decoder = SseDecoder::default();
    assert!(decoder.line(&"x".repeat(1_048_577)).is_err());
}
#[test]
fn credentials_are_private_and_endpoint_is_normalized() {
    let config = Config::parse(
        r#"{"url":"http://127.0.0.1:8080/","admin_token":"sensitive","expanded":true}"#,
    )
    .unwrap();
    assert_eq!(config.url, "http://127.0.0.1:8080");
    assert!(!format!("{config:?}").contains("sensitive"));
    assert!(
        Config::parse(r#"{"url":"http://user:secret@localhost:8080","admin_token":""}"#).is_err()
    );
}
