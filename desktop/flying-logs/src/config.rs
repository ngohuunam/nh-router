use serde::Deserialize;
use std::fmt;

#[derive(Deserialize)]
pub struct Config {
    pub url: String,
    #[serde(default)]
    pub admin_token: String,
    #[serde(default)]
    pub expanded: bool,
}
impl fmt::Debug for Config {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Config")
            .field("url", &self.url)
            .field("admin_token", &"[REDACTED]")
            .field("expanded", &self.expanded)
            .finish()
    }
}
impl Config {
    pub fn parse(text: &str) -> Result<Self, &'static str> {
        if text.len() > 65536 {
            return Err("Configuration is too large");
        }
        let mut config: Self =
            serde_json::from_str(text).map_err(|_| "Invalid private configuration JSON")?;
        let url = reqwest::Url::parse(&config.url).map_err(|_| "Invalid router endpoint")?;
        if !matches!(url.scheme(), "http" | "https")
            || url.host_str().is_none()
            || !url.username().is_empty()
            || url.password().is_some()
            || url.query().is_some()
            || url.fragment().is_some()
            || url.path() != "/"
        {
            return Err(
                "Router endpoint must be an HTTP(S) origin without credentials, path, query or fragment",
            );
        }
        if config.admin_token.contains(['\r', '\n']) {
            return Err("Invalid private credential");
        }
        config.url = url.origin().ascii_serialization();
        Ok(config)
    }
}
