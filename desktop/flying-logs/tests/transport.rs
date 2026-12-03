#[path = "../src/network.rs"]
mod network;

use nh_flying_logs::config::Config;
use std::{
    io::{BufRead, BufReader, Read, Write},
    net::{TcpListener, TcpStream},
    thread,
    time::Duration,
};

fn request(stream: &mut TcpStream) -> String {
    stream
        .set_read_timeout(Some(Duration::from_secs(5)))
        .unwrap();
    let mut reader = BufReader::new(stream);
    let mut head = String::new();
    let mut content_length = 0;
    loop {
        let mut line = String::new();
        assert!(reader.read_line(&mut line).unwrap() > 0);
        if line == "\r\n" {
            break;
        }
        if let Some(length) = line.to_ascii_lowercase().strip_prefix("content-length:") {
            content_length = length.trim().parse::<usize>().unwrap();
        }
        head.push_str(&line);
    }
    let mut body = vec![0; content_length];
    reader.read_exact(&mut body).unwrap();
    head.push_str(&String::from_utf8(body).unwrap());
    head
}
fn response(stream: &mut TcpStream, status: &str, content_type: &str, body: &str) {
    write!(stream, "HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
    stream.flush().unwrap();
}
fn session(token: &str) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    let event: serde_json::Value = serde_json::from_str(include_str!(
        "../../../tests/fixtures/flying-logs/request-logged-v1.json"
    ))
    .unwrap();
    let sse = format!(
        ": heartbeat\r\nevent: request_logged\r\ndata: {}\r\n\r\n",
        event["data"]
    );
    let server = thread::spawn(move || {
        let (mut ticket, _) = listener.accept().unwrap();
        let first = request(&mut ticket);
        response(
            &mut ticket,
            "200 OK",
            "application/json",
            r#"{"ticket":"one-time-ticket"}"#,
        );
        drop(ticket);
        let (mut events, _) = listener.accept().unwrap();
        let second = request(&mut events);
        response(
            &mut events,
            "200 OK",
            "text/event-stream; charset=utf-8",
            &sse,
        );
        (first, second)
    });
    let config =
        Config::parse(&serde_json::json!({"url":url,"admin_token":token}).to_string()).unwrap();
    let mut emitted = 0;
    let mut statuses = Vec::new();
    network::live(config, |_| emitted += 1, |status| statuses.push(status)).unwrap();
    let (first, second) = server.join().unwrap();
    assert!(first.starts_with("POST /api/sse/ticket HTTP/1.1\r\n"));
    assert!(
        first
            .to_ascii_lowercase()
            .contains(&format!("origin: {url}\r\n"))
    );
    if token.is_empty() {
        assert!(!first.to_ascii_lowercase().contains("authorization:"));
    } else {
        assert!(first.contains(&format!("authorization: Bearer {token}\r\n")));
    }
    assert!(second.starts_with("GET /api/events?ticket=one-time-ticket HTTP/1.1\r\n"));
    let headers = second.to_ascii_lowercase();
    assert!(!headers.contains("authorization:"));
    assert!(!headers.contains("last-event-id:"));
    assert!(headers.contains("accept: text/event-stream\r\n"));
    assert!(!second.contains(token) || token.is_empty());
    assert_eq!(emitted, 1);
    assert_eq!(statuses, ["Live · đang chờ request mới"]);
    // EOF returns synchronously: there is no reconnect/replay loop left running.
}
#[test]
fn authenticated_ticket_then_one_sse_connection_and_eof() {
    session("private-admin-token");
}
#[test]
fn explicitly_unprotected_endpoint_omits_authorization() {
    session("");
}
#[test]
fn rejected_ticket_error_never_echoes_secret_response() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}", listener.local_addr().unwrap());
    let server = thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        let _ = request(&mut stream);
        response(
            &mut stream,
            "401 Unauthorized",
            "text/plain",
            "private-admin-token secret-ticket",
        );
    });
    let config = Config::parse(
        &serde_json::json!({"url":url,"admin_token":"private-admin-token"}).to_string(),
    )
    .unwrap();
    let error = network::live(config, |_| panic!("must not emit"), |_| {}).unwrap_err();
    assert_eq!(error, "Router từ chối vé SSE (kiểm tra quyền quản trị)");
    server.join().unwrap();
}
#[test]
fn explicit_fixture_supports_frozen_envelope() {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/flying-logs/request-logged-v1.json");
    let mut count = 0;
    network::fixture(&path, |_| count += 1).unwrap();
    assert_eq!(count, 1);
}
