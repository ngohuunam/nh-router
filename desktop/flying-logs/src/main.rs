#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]
mod network;
mod platform;
slint::include_modules!();
use nh_flying_logs::{
    config::Config,
    protocol::Bundle,
    state::{LiveState, Row},
};
use slint::ComponentHandle;
use std::{
    io::Read,
    path::PathBuf,
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
    },
};

struct Args {
    config: Option<Config>,
    fixture: Option<PathBuf>,
    expanded: bool,
    ready: Option<PathBuf>,
}
fn parse_args() -> Result<Args, &'static str> {
    let mut args = std::env::args().skip(1);
    let (mut config_stdin, mut fixture, mut expanded, mut ready) = (false, None, false, None);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--config-stdin" => config_stdin = true,
            "--fixture" => {
                fixture = Some(PathBuf::from(args.next().ok_or("--fixture cần đường dẫn")?))
            }
            "--expanded" => expanded = true,
            "--ready-file" => {
                ready = Some(PathBuf::from(
                    args.next().ok_or("--ready-file cần đường dẫn")?,
                ))
            }
            "--db" => return Err("--db đã bị loại bỏ: Rust chỉ nhận URL SSE, không đọc SQLite"),
            _ => return Err("Tham số không hỗ trợ; dùng --config-stdin hoặc --fixture PATH"),
        }
    }
    let config = if config_stdin {
        let mut text = String::new();
        std::io::stdin()
            .take(65537)
            .read_to_string(&mut text)
            .map_err(|_| "Không đọc được cấu hình riêng tư từ stdin")?;
        Some(Config::parse(&text)?)
    } else {
        None
    };
    expanded |= config.as_ref().is_some_and(|value| value.expanded);
    if config.is_none() && fixture.is_none() {
        return Err("Cần --config-stdin (JSON {url,admin_token}) hoặc --fixture PATH");
    }
    if config.is_some() && fixture.is_some() {
        return Err("Chọn một nguồn: --config-stdin hoặc --fixture PATH");
    }
    Ok(Args {
        config,
        fixture,
        expanded,
        ready,
    })
}
fn row_model(row: &Row) -> LogRow {
    LogRow {
        clock: row.clock().into(),
        label: row.label().into(),
        tokens: format!("{} / {}", row.input_tokens, row.output_tokens).into(),
        cache: row.cache().into(),
        cost: format!("{:.2}", row.cost_vnd).into(),
        counter: row.counter().into(),
        status: row.status().into(),
        details: row.details().into(),
        severity: row.severity(),
    }
}
#[derive(Default)]
struct Shared {
    state: LiveState,
    queued: bool,
    status: String,
}
#[derive(Clone)]
struct Dispatcher {
    shared: Arc<Mutex<Shared>>,
    weak: slint::Weak<FlyingLogs>,
}
impl Dispatcher {
    fn publish(&self, bundle: Option<Bundle>, status: Option<&str>) {
        let mut shared = self.shared.lock().unwrap();
        let changed = bundle.is_some_and(|bundle| shared.state.apply(bundle));
        if let Some(status) = status {
            shared.status = status.to_owned();
        }
        if (!changed && status.is_none()) || shared.queued {
            return;
        }
        shared.queued = true;
        let this = self.clone();
        let _ = slint::invoke_from_event_loop(move || {
            let mut shared = this.shared.lock().unwrap();
            if let Some(ui) = this.weak.upgrade() {
                update_visible(&ui, &shared.state);
                ui.set_connection_status(shared.status.clone().into());
            }
            shared.queued = false;
        });
    }
}
fn main() {
    let args = match parse_args() {
        Ok(value) => value,
        Err(message) => {
            platform::error(message);
            std::process::exit(7);
        }
    };
    // Hold this guard for the entire UI lifetime, not only during startup.
    let _singleton = if let Some(config) = args.config.as_ref() {
        match platform::Singleton::acquire(&config.url) {
            Ok(Some(guard)) => Some(guard),
            Ok(None) => std::process::exit(1),
            Err(message) => {
                platform::error(message);
                std::process::exit(7);
            }
        }
    } else {
        None
    };
    if slint::BackendSelector::new()
        .backend_name("winit".into())
        .renderer_name("software".into())
        .select()
        .is_err()
    {
        platform::error("Không khởi tạo được Slint software renderer");
        std::process::exit(7);
    }
    let ui = match FlyingLogs::new() {
        Ok(value) => value,
        Err(_) => {
            platform::error("Không tạo được cửa sổ Slint");
            std::process::exit(7);
        }
    };
    ui.set_app_version(env!("CARGO_PKG_VERSION").into());
    ui.set_expanded(args.expanded);
    // Ready file: prefer a real "after rendering" notification; the software renderer may
    // accept the notifier without ever calling it, so a bounded fallback writes after a
    // successful offscreen snapshot instead of hanging forever.
    let presented = std::sync::Arc::new(AtomicBool::new(false));
    let ready_path = args.ready;
    if let Some(path) = ready_path.as_ref() {
        let flag = presented.clone();
        let notifier_path = path.clone();
        let _ = ui.window().set_rendering_notifier(move |state, _api| {
            if matches!(state, slint::RenderingState::AfterRendering)
                && !flag.swap(true, Ordering::Relaxed)
            {
                let _ = std::fs::write(&notifier_path, b"presented\n");
            }
        });
    }
    let dispatcher = Dispatcher {
        shared: Arc::new(Mutex::new(Shared::default())),
        weak: ui.as_weak(),
    };
    let close = ui.as_weak();
    ui.on_close_requested(move || {
        if let Some(ui) = close.upgrade() {
            let _ = ui.hide();
        }
        let _ = slint::quit_event_loop();
    });
    let tabs = dispatcher.clone();
    ui.on_change_tab(move |tab| {
        if let Some(ui) = tabs.weak.upgrade() {
            ui.set_tab(tab);
            ui.set_selected_details("".into());
            update_visible(&ui, &tabs.shared.lock().unwrap().state);
        }
    });
    let expand = dispatcher.clone();
    let live_expanded = std::rc::Rc::new(std::cell::Cell::new(args.expanded));
    let toggle_expanded = live_expanded.clone();
    ui.on_expand_requested(move |expanded| {
        toggle_expanded.set(expanded);
        if let Some(ui) = expand.weak.upgrade() {
            ui.set_expanded(expanded);
            platform::fit(ui.window(), expanded, false);
            update_visible(&ui, &expand.shared.lock().unwrap().state);
        }
    });
    let select = dispatcher.clone();
    ui.on_select_row(move |index| {
        if let Some(ui) = select.weak.upgrade() {
            let shared = select.shared.lock().unwrap();
            if let Some(row) = shared
                .state
                .rows(ui.get_tab().max(0) as usize)
                .get(index as usize)
            {
                ui.set_selected_details(row.details().into());
            }
        }
    });
    // Set the target geometry before the window is mapped; winit would otherwise keep
    // the OS default initial placement (centre of the primary monitor).
    platform::fit(ui.window(), args.expanded, true);
    if ui.show().is_err() {
        platform::error("Không thể mở cửa sổ Slint");
        std::process::exit(7);
    }
    // winit may re-apply its own initial geometry while mapping the window, so re-assert the
    // target rectangle right after show() and then force one software render.
    platform::fit(ui.window(), args.expanded, true);
    platform::settle(ui.window(), args.expanded, true);
    if let Some(path) = ready_path.as_ref() {
        let secondary = path.with_extension("probe");
        let _ = std::fs::write(&secondary, b"settled\n");
        let rendered = ui.window().take_snapshot().is_ok();
        let payload: &[u8] = if rendered {
            b"software-snapshot-rendered\n"
        } else {
            b"settled-without-snapshot\n"
        };
        let _ = std::fs::write(path, payload);
    }
    std::thread::spawn(move || {
        let emit = {
            let dispatcher = dispatcher.clone();
            move |bundle| dispatcher.publish(Some(bundle), None)
        };
        let status = {
            let dispatcher = dispatcher.clone();
            move |message: &'static str| dispatcher.publish(None, Some(message))
        };
        let result = match (args.config, args.fixture) {
            (Some(config), None) => network::live(config, emit, status),
            (None, Some(path)) => network::fixture(&path, emit),
            _ => unreachable!(),
        };
        dispatcher.publish(
            None,
            Some(match result {
                Ok(()) => "Luồng đã kết thúc",
                Err(message) => message,
            }),
        );
    });
    if ui.run().is_err() {
        platform::error("Cửa sổ Slint gặp lỗi");
        std::process::exit(7);
    }
}
fn update_visible(ui: &FlyingLogs, state: &LiveState) {
    let count = if ui.get_expanded() { 15 } else { 4 };
    let rows: Vec<LogRow> = state
        .rows(ui.get_tab().max(0) as usize)
        .iter()
        .take(count)
        .map(row_model)
        .collect();
    ui.set_rows(slint::ModelRc::new(slint::VecModel::from(rows)));
}
