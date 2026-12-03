use nh_flying_logs::{
    config::Config,
    protocol::{Bundle, MAX_FRAME, SseDecoder, parse_envelope},
};
use serde::Deserialize;
use std::{
    fs::File,
    io::{BufRead, BufReader, Read},
    path::Path,
    time::Duration,
};

pub fn live(
    config: Config,
    mut emit: impl FnMut(Bundle),
    mut status: impl FnMut(&'static str),
) -> Result<(), &'static str> {
    let client = reqwest::blocking::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(Duration::from_secs(10))
        .timeout(None)
        .build()
        .map_err(|_| "Không thể khởi tạo kết nối")?;
    let mut request = client
        .post(format!("{}/api/sse/ticket", config.url))
        .timeout(Duration::from_secs(10))
        .header("Origin", &config.url)
        .json(&serde_json::json!({}));
    if !config.admin_token.is_empty() {
        request = request.bearer_auth(&config.admin_token);
    }
    let response = request.send().map_err(|_| "Không thể xin vé SSE")?;
    if !response.status().is_success() {
        return Err("Router từ chối vé SSE (kiểm tra quyền quản trị)");
    }
    #[derive(Deserialize)]
    struct Ticket {
        ticket: String,
    }
    let ticket: Ticket =
        serde_json::from_reader(response.take(65537)).map_err(|_| "Vé SSE không hợp lệ")?;
    if ticket.ticket.is_empty() || ticket.ticket.len() > 4096 {
        return Err("Vé SSE không hợp lệ");
    }
    let response = client
        .get(format!("{}/api/events", config.url))
        .query(&[("ticket", &ticket.ticket)])
        .header("Accept", "text/event-stream")
        .header("Origin", &config.url)
        .send()
        .map_err(|_| "Không thể mở luồng SSE")?;
    if !response.status().is_success() {
        return Err("Router từ chối luồng SSE");
    }
    if !response
        .headers()
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("")
        .starts_with("text/event-stream")
    {
        return Err("Router không trả luồng SSE");
    }
    status("Live · đang chờ request mới");
    let mut reader = BufReader::new(response);
    let mut decoder = SseDecoder::default();
    loop {
        // read_until via Take prevents an unterminated malicious line growing without bound.
        let mut bytes = Vec::new();
        let count = reader
            .by_ref()
            .take((MAX_FRAME + 1) as u64)
            .read_until(b'\n', &mut bytes)
            .map_err(|_| "Luồng SSE đã kết thúc")?;
        if count == 0 {
            return Ok(());
        }
        if count > MAX_FRAME {
            return Err("Sự kiện vượt giới hạn an toàn");
        }
        let line = std::str::from_utf8(&bytes).map_err(|_| "Sự kiện SSE không hợp lệ")?;
        if let Some(bundle) = decoder.line(line)? {
            emit(bundle);
        }
    }
}
pub fn fixture(path: &Path, mut emit: impl FnMut(Bundle)) -> Result<(), &'static str> {
    let mut file = File::open(path).map_err(|_| "Không thể mở fixture")?;
    let mut text = String::new();
    file.by_ref()
        .take(64 * 1024 * 1024 + 1)
        .read_to_string(&mut text)
        .map_err(|_| "Không thể đọc fixture")?;
    if text.len() > 64 * 1024 * 1024 {
        return Err("Fixture vượt 64 MiB");
    }
    if text.trim_start().starts_with('[') {
        let events: Vec<serde_json::Value> =
            serde_json::from_str(&text).map_err(|_| "Fixture không hợp lệ")?;
        for event in events {
            if let Some(bundle) = parse_envelope(&event.to_string())? {
                emit(bundle);
            }
        }
    } else if let Ok(Some(bundle)) = parse_envelope(&text) {
        emit(bundle);
    } else {
        for line in text.lines().filter(|v| !v.trim().is_empty()) {
            if let Some(bundle) = parse_envelope(line)? {
                emit(bundle);
            }
        }
    }
    Ok(())
}
