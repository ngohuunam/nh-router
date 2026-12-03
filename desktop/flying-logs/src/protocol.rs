use crate::state::Row;
use serde::Deserialize;

pub const MAX_FRAME: usize = 1_048_576;
#[derive(Clone, Deserialize)]
pub struct Bundle {
    pub schema_version: u32,
    pub request: Row,
    pub prompt: Option<Row>,
    pub session: Option<Row>,
}
#[derive(Deserialize)]
struct Envelope {
    event: String,
    data: Bundle,
}

pub fn parse_bundle(text: &str) -> Result<Bundle, &'static str> {
    if text.len() > MAX_FRAME {
        return Err("Event exceeds size limit");
    }
    let bundle: Bundle =
        serde_json::from_str(text).map_err(|_| "Invalid request metadata event")?;
    if bundle.schema_version != 1 {
        return Err("Unsupported log schema (expected v1)");
    }
    if bundle.request.request_id.is_empty() || bundle.request.revision < 0 {
        return Err("Invalid request metadata identity");
    }
    Ok(bundle)
}
pub fn parse_envelope(text: &str) -> Result<Option<Bundle>, &'static str> {
    if text.len() > MAX_FRAME {
        return Err("Event exceeds size limit");
    }
    let envelope: Envelope = serde_json::from_str(text).map_err(|_| "Invalid fixture event")?;
    if envelope.event != "request_logged" {
        return Ok(None);
    }
    // Keep validation identical for local fixtures and authenticated SSE.
    if envelope.data.schema_version != 1 {
        return Err("Unsupported log schema (expected v1)");
    }
    if envelope.data.request.request_id.is_empty() || envelope.data.request.revision < 0 {
        return Err("Invalid request metadata identity");
    }
    Ok(Some(envelope.data))
}
#[derive(Default)]
pub struct SseDecoder {
    event: String,
    data: String,
    bytes: usize,
}
impl SseDecoder {
    pub fn line(&mut self, line: &str) -> Result<Option<Bundle>, &'static str> {
        self.bytes = self.bytes.saturating_add(line.len());
        if self.bytes > MAX_FRAME {
            return Err("Event exceeds size limit");
        }
        let line = line.trim_end_matches(['\r', '\n']);
        if line.is_empty() {
            let result = if self.event == "request_logged" && !self.data.is_empty() {
                parse_bundle(self.data.trim_end_matches('\n')).map(Some)
            } else {
                Ok(None)
            };
            *self = Self::default();
            return result;
        }
        if line.starts_with(':') {
            return Ok(None);
        }
        let (field, value) = line.split_once(':').unwrap_or((line, ""));
        let value = value.strip_prefix(' ').unwrap_or(value);
        match field {
            "event" => self.event = value.to_owned(),
            "data" => {
                self.data.push_str(value);
                self.data.push('\n');
            }
            _ => {} // No Last-Event-ID, replay, or retry behavior.
        }
        Ok(None)
    }
}
