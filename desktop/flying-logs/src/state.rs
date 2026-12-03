use crate::protocol::Bundle;
use chrono::{Local, TimeZone};
use serde::Deserialize;

#[derive(Clone, Deserialize)]
pub struct Limit {
    pub level: String,
    pub scope: String,
    pub target_id: String,
    #[serde(alias = "label")]
    pub target_label: String,
    pub used: i64,
    pub allow: i64,
    pub max: i64,
    pub exceeded: bool,
}
impl Limit {
    fn caption(&self) -> String {
        let scope = if self.scope == "session" {
            "req/sess"
        } else {
            "req/prompt"
        };
        format!("{}/{} {}", self.used, self.allow, scope)
    }
}
#[derive(Clone, Default, Deserialize)]
#[serde(default)]
pub struct Row {
    pub request_id: String,
    pub trace_id: String,
    pub session_id: String,
    pub turn_id: String,
    pub revision: i64,
    pub timestamp: f64,
    pub last_at: f64,
    pub started_at: f64,
    pub client_id: String,
    pub client_label: String,
    pub provider_id: String,
    pub leg_id: String,
    pub model_id: String,
    pub models: Vec<String>,
    pub providers: Vec<String>,
    pub legs: Vec<String>,
    pub request_count: i64,
    pub turn_count: i64,
    pub input_tokens: i64,
    pub output_tokens: i64,
    pub cached_tokens: i64,
    pub cache_write_tokens: i64,
    pub reasoning_tokens: i64,
    pub total_tokens: i64,
    pub cache_pct: Option<f64>,
    pub cost_vnd: f64,
    pub official_cost_vnd: f64,
    pub saved_vnd: f64,
    pub latency_ms: f64,
    pub status_code: i64,
    pub outcome_category: String,
    pub final_error_class: String,
    pub final_error_message: String,
    pub error_classes: Vec<String>,
    pub warning_count: i64,
    pub drift_count: i64,
    pub limit_usage: Vec<Limit>,
    pub primary_limit: Option<Limit>,
    pub billing_certainty: String,
    pub path_summary: String,
    pub src_proto: String,
    pub protocol: String,
    pub session_source: String,
    pub turn_source: String,
    pub session_status: String,
    pub turn_status: String,
}
impl Row {
    fn key(&self, tab: usize) -> String {
        match tab {
            0 => self.request_id.clone(),
            1 => format!("{}\0{}", self.session_id, self.turn_id),
            _ => self.session_id.clone(),
        }
    }
    fn time(&self) -> f64 {
        if self.request_id.is_empty() {
            self.last_at
        } else {
            self.timestamp
        }
    }
    pub fn clock(&self) -> String {
        Local
            .timestamp_opt(self.time() as i64, 0)
            .single()
            .map(|t| t.format("%H:%M:%S").to_string())
            .unwrap_or_else(|| "—".into())
    }
    pub fn label(&self) -> String {
        let client = if self.client_label.is_empty() {
            &self.client_id
        } else {
            &self.client_label
        };
        let leg = if self.leg_id.is_empty() {
            self.legs.join(", ")
        } else {
            self.leg_id.clone()
        };
        let model = if self.model_id.is_empty() {
            self.models.join(", ")
        } else {
            self.model_id.clone()
        };
        format!(
            "{} · {} · {}",
            nonempty(client),
            nonempty(&leg),
            nonempty(&model)
        )
    }
    pub fn counter(&self) -> String {
        match &self.primary_limit {
            Some(limit) => format!(
                "{}{}",
                limit.caption(),
                if self.limit_usage.len() > 1 {
                    format!(" +{}", self.limit_usage.len() - 1)
                } else {
                    String::new()
                }
            ),
            None => "—".into(),
        }
    }
    pub fn severity(&self) -> i32 {
        match &self.primary_limit {
            Some(l) if l.exceeded || l.used >= l.allow => 2,
            Some(l) if l.allow > 0 && l.used as f64 / l.allow as f64 >= 0.7 => 1,
            _ => 0,
        }
    }
    pub fn status(&self) -> String {
        if !self.request_id.is_empty() {
            format!(
                "{}{}",
                self.status_code,
                if self.warning_count + self.drift_count > 0 {
                    " ⚠"
                } else {
                    ""
                }
            )
        } else {
            format!(
                "{} req{}",
                self.request_count,
                if self.turn_count > 0 {
                    format!(" · {} lượt", self.turn_count)
                } else {
                    String::new()
                }
            )
        }
    }
    pub fn cache(&self) -> String {
        self.cache_pct
            .map(|v| format!("{v:.0}%"))
            .unwrap_or_else(|| "—".into())
    }
    pub fn details(&self) -> String {
        let limits: Vec<String> = self
            .limit_usage
            .iter()
            .map(|l| {
                format!(
                    "{} {} ({}): {} · ngưỡng {} · tối đa {}{}",
                    l.level,
                    l.target_label,
                    l.target_id,
                    l.caption(),
                    l.allow,
                    l.max,
                    if l.exceeded {
                        " · vượt ngưỡng"
                    } else {
                        ""
                    }
                )
            })
            .collect();
        let summary = format!(
            "{}\nProvider {} · Models {} · Legs {} · Sources {}/{} · started {:.3} / last {:.3}\n",
            self.label(),
            if self.provider_id.is_empty() {
                self.providers.join(", ")
            } else {
                self.provider_id.clone()
            },
            self.models.join(", "),
            self.legs.join(", "),
            self.session_source,
            self.turn_source,
            self.started_at,
            self.last_at
        );
        summary
            + &format!(
                "Request {} · Session {} · Prompt {} · Trace {}\n{} ms · {} → {} · {} · {} · rev {} · In {} / Out {} · cache {} · write {} · reasoning {} · total {} · {:.2} ₫ (gốc {:.2}, tiết kiệm {:.2}) · {}\n{} · warnings {} / drift {} · {} {} · {}",
                nonempty(&self.request_id),
                nonempty(&self.session_id),
                nonempty(&self.turn_id),
                nonempty(&self.trace_id),
                self.latency_ms,
                self.src_proto,
                self.protocol,
                self.path_summary,
                self.status(),
                self.revision,
                self.input_tokens,
                self.output_tokens,
                self.cached_tokens,
                self.cache_write_tokens,
                self.reasoning_tokens,
                self.total_tokens,
                self.cost_vnd,
                self.official_cost_vnd,
                self.saved_vnd,
                self.billing_certainty,
                self.outcome_category,
                self.warning_count,
                self.drift_count,
                self.final_error_class,
                self.final_error_message,
                if limits.is_empty() {
                    "Không cấu hình giới hạn".into()
                } else {
                    limits.join(" | ")
                }
            )
    }
}
fn nonempty(value: &str) -> &str {
    if value.is_empty() { "—" } else { value }
}
#[derive(Clone, Default)]
pub struct LiveState {
    tabs: [Vec<Row>; 3],
}
impl LiveState {
    pub fn rows(&self, tab: usize) -> &[Row] {
        &self.tabs[tab.min(2)]
    }
    pub fn apply(&mut self, bundle: Bundle) -> bool {
        let mut changed = self.upsert(0, bundle.request);
        if let Some(row) = bundle.prompt
            && !row.session_id.is_empty()
            && !row.turn_id.is_empty()
        {
            changed |= self.upsert(1, row);
        }
        if let Some(row) = bundle.session
            && !row.session_id.is_empty()
        {
            changed |= self.upsert(2, row);
        }
        changed
    }
    fn upsert(&mut self, tab: usize, row: Row) -> bool {
        let key = row.key(tab);
        let rows = &mut self.tabs[tab];
        if let Some(index) = rows.iter().position(|old| old.key(tab) == key) {
            if rows[index].revision >= row.revision {
                return false;
            }
            rows[index] = row;
        } else {
            rows.push(row);
        }
        rows.sort_by(|a, b| {
            b.time()
                .total_cmp(&a.time())
                .then_with(|| b.revision.cmp(&a.revision))
                .then_with(|| a.key(tab).cmp(&b.key(tab)))
        });
        rows.truncate(15);
        true
    }
}
