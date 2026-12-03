use raw_window_handle::{HasWindowHandle, RawWindowHandle};
#[cfg(windows)]
use windows_sys::Win32::{
    Foundation::{CloseHandle, ERROR_ALREADY_EXISTS, GetLastError, HANDLE, HWND, POINT, RECT},
    Graphics::Gdi::{
        GetMonitorInfoW, MONITOR_DEFAULTTONEAREST, MONITOR_DEFAULTTOPRIMARY, MONITORINFO,
        MonitorFromPoint, MonitorFromWindow,
    },
    System::Threading::CreateMutexW,
    UI::{
        HiDpi::{GetDpiForSystem, GetDpiForWindow},
        WindowsAndMessaging::{GetWindowRect, MB_ICONERROR, MB_OK, MessageBoxW},
    },
};

pub struct Singleton {
    #[cfg(windows)]
    handle: HANDLE,
}
impl Singleton {
    pub fn acquire(endpoint: &str) -> Result<Option<Self>, &'static str> {
        #[cfg(windows)]
        unsafe {
            let hash = endpoint.bytes().fold(0xcbf29ce484222325u64, |hash, byte| {
                (hash ^ u64::from(byte)).wrapping_mul(0x100000001b3)
            });
            let name: Vec<u16> = format!("Local\\NHRouterFlyingLogs-{hash:016x}\0")
                .encode_utf16()
                .collect();
            let handle = CreateMutexW(std::ptr::null(), 0, name.as_ptr());
            if handle.is_null() {
                return Err("Cannot create native endpoint mutex");
            }
            if GetLastError() == ERROR_ALREADY_EXISTS {
                CloseHandle(handle);
                return Ok(None);
            }
            Ok(Some(Self { handle }))
        }
        #[cfg(not(windows))]
        {
            let _ = endpoint;
            Ok(Some(Self {}))
        }
    }
}
impl Drop for Singleton {
    fn drop(&mut self) {
        #[cfg(windows)]
        unsafe {
            CloseHandle(self.handle);
        }
    }
}
#[cfg(windows)]
fn hwnd(window: &slint::Window) -> Option<HWND> {
    match window.window_handle().window_handle().ok()?.as_raw() {
        RawWindowHandle::Win32(handle) => Some(handle.hwnd.get() as HWND),
        _ => None,
    }
}
/// Pre-map placement. `ui.show()` lets winit map the window, so the target geometry
/// must already be set here; otherwise the OS initial placement wins.
pub fn place_before_show(window: &slint::Window, expanded: bool) -> Option<(i32, i32, i32, i32)> {
    #[cfg(windows)]
    unsafe {
        let point = POINT { x: 0, y: 0 };
        let monitor = MonitorFromPoint(point, MONITOR_DEFAULTTOPRIMARY);
        let mut info = MONITORINFO {
            cbSize: std::mem::size_of::<MONITORINFO>() as u32,
            ..Default::default()
        };
        if GetMonitorInfoW(monitor, &mut info) == 0 {
            return None;
        }
        let scale = f64::from(GetDpiForSystem().max(96)) / 96.0;
        let work = info.rcWork;
        let target = geometry(
            (work.left, work.top, work.right, work.bottom),
            (0, 0, 0, 0),
            scale,
            expanded,
            true,
        );
        apply(window, target);
        Some(target)
    }
    #[cfg(not(windows))]
    {
        let _ = (window, expanded);
        None
    }
}
fn apply(window: &slint::Window, target: (i32, i32, i32, i32)) {
    window.set_size(slint::PhysicalSize::new(target.2 as u32, target.3 as u32));
    window.set_position(slint::PhysicalPosition::new(target.0, target.1));
}
/// Current native window rectangle in physical pixels.
pub fn rect(window: &slint::Window) -> Option<(i32, i32, i32, i32)> {
    #[cfg(windows)]
    unsafe {
        let handle = hwnd(window)?;
        let mut rect = RECT::default();
        if GetWindowRect(handle, &mut rect) == 0 {
            return None;
        }
        Some((rect.left, rect.top, rect.right, rect.bottom))
    }
    #[cfg(not(windows))]
    {
        let _ = window;
        None
    }
}
/// Re-apply the target placement once. Returns true when the native rectangle already
/// matches, so the caller can stop its bounded settle timer.
pub fn settle(window: &slint::Window, expanded: bool, initial: bool) -> bool {
    #[cfg(windows)]
    {
        if let Some(target) = target_for(window, expanded, initial) {
            if rect(window) == Some(target) {
                return true;
            }
            apply(window, target);
        }
    }
    #[cfg(not(windows))]
    let _ = expanded;
    false
}
#[cfg(windows)]
fn target_for(
    window: &slint::Window,
    expanded: bool,
    initial: bool,
) -> Option<(i32, i32, i32, i32)> {
    unsafe {
        let handle = hwnd(window)?;
        let monitor = MonitorFromWindow(handle, MONITOR_DEFAULTTONEAREST);
        let mut info = MONITORINFO {
            cbSize: std::mem::size_of::<MONITORINFO>() as u32,
            ..Default::default()
        };
        let mut rect = RECT::default();
        if GetMonitorInfoW(monitor, &mut info) == 0 || GetWindowRect(handle, &mut rect) == 0 {
            return None;
        }
        let scale = f64::from(GetDpiForWindow(handle).max(96)) / 96.0;
        let work = info.rcWork;
        Some(geometry(
            (work.left, work.top, work.right, work.bottom),
            (rect.left, rect.top, rect.right, rect.bottom),
            scale,
            expanded,
            initial,
        ))
    }
}
/// Physical workarea geometry, including negative origins on secondary monitors.
pub fn fit(window: &slint::Window, expanded: bool, initial: bool) {
    #[cfg(windows)]
    {
        if initial {
            let _ = place_before_show(window, expanded);
            return;
        }
        if let Some(target) = target_for(window, expanded, false) {
            // Update Slint/winit's state too: raw SetWindowPos is overwritten at map time.
            apply(window, target);
        }
    }
    #[cfg(not(windows))]
    {
        let _ = (window, expanded, initial);
    }
}
/// Chrome height above/below the rows: padding 10 + top bar 24 + 2 dividers + header 16
/// + 2 footer lines 26 + layout gaps 12.
const CHROME: i32 = 90;
const ROW_HEIGHT: i32 = 22;
const COMPACT_ROWS: i32 = 4;
const EXPANDED_ROWS: i32 = 15;
pub fn geometry(
    work: (i32, i32, i32, i32),
    old: (i32, i32, i32, i32),
    scale: f64,
    expanded: bool,
    initial: bool,
) -> (i32, i32, i32, i32) {
    let inset = (12.0 * scale).round() as i32;
    let avail_w = (work.2 - work.0 - 2 * inset).max(100);
    let avail_h = (work.3 - work.1 - 2 * inset).max(100);
    // Slint dimensions are logical pixels; Win32 workarea/rect and apply() are physical.
    // Clamp in logical units before converting back, including the resizable minimum.
    let logical_width = if initial {
        (f64::from(work.2 - work.0) / scale / 3.0).clamp(460.0, 720.0)
    } else {
        (f64::from(old.2 - old.0) / scale).max(380.0)
    };
    let width = ((logical_width * scale).round() as i32).clamp(100, avail_w);
    let rows = if expanded {
        EXPANDED_ROWS
    } else {
        COMPACT_ROWS
    };
    let height = ((CHROME + rows * ROW_HEIGHT) as f64 * scale)
        .round()
        .max(150.0 * scale) as i32;
    let height = height.clamp(100, avail_h);
    let x = if initial {
        work.2 - inset - width
    } else {
        old.0.clamp(work.0 + inset, work.2 - inset - width)
    };
    let bottom = if initial {
        work.3 - inset
    } else {
        old.3.min(work.3 - inset)
    };
    let y = (bottom - height).clamp(work.1 + inset, work.3 - inset - height);
    (x, y, width, height)
}
pub fn error(message: &str) {
    #[cfg(windows)]
    unsafe {
        let text: Vec<u16> = format!("{message}\0").encode_utf16().collect();
        let title: Vec<u16> = "NH Router — Flying Logs\0".encode_utf16().collect();
        MessageBoxW(
            std::ptr::null_mut(),
            text.as_ptr(),
            title.as_ptr(),
            MB_OK | MB_ICONERROR,
        );
    }
    #[cfg(not(windows))]
    eprintln!("{message}");
}
#[cfg(test)]
mod tests {
    use super::geometry;
    #[test]
    fn compact_width_is_one_third_of_workarea_and_limited() {
        // 1920 wide -> 640, 3840 -> clamped to 720, 1200 -> 460 minimum.
        assert_eq!(
            geometry((0, 0, 1920, 1040), (0, 0, 1, 1), 1.0, false, true).2,
            640
        );
        assert_eq!(
            geometry((0, 0, 3840, 1040), (0, 0, 1, 1), 1.0, false, true).2,
            720
        );
        assert_eq!(
            geometry((0, 0, 1200, 1040), (0, 0, 1, 1), 1.0, false, true).2,
            460
        );
        let wide = geometry((0, 0, 1920, 1040), (0, 0, 1, 1), 1.0, false, true);
        assert_eq!(wide.0 + wide.2, 1920 - 12);
        assert_eq!(wide.1 + wide.3, 1040 - 12);
    }
    #[test]
    fn height_follows_four_or_fifteen_single_line_rows() {
        let compact = geometry((0, 0, 1920, 1040), (0, 0, 1, 1), 1.0, false, true);
        let expanded = geometry((0, 0, 1920, 1040), (0, 0, 1, 1), 1.0, true, true);
        assert_eq!(compact.3, 90 + 4 * 22);
        assert_eq!(expanded.3, 90 + 15 * 22);
        assert_eq!(compact.0, expanded.0);
        assert_eq!(compact.1 + compact.3, expanded.1 + expanded.3);
    }
    #[test]
    fn expansion_keeps_bottom_at_150_percent() {
        let first = geometry((0, 0, 1920, 1040), (0, 0, 1, 1), 1.5, false, true);
        let next = geometry(
            (0, 0, 1920, 1040),
            (first.0, first.1, first.0 + first.2, first.1 + first.3),
            1.5,
            true,
            false,
        );
        assert_eq!(first.1 + first.3, next.1 + next.3);
        assert_eq!(next.0 + next.2, 1902);
    }
    #[test]
    fn logical_dimensions_scale_for_initial_resize_and_moved_anchor() {
        for scale in [1.0, 1.5, 2.0] {
            let px = |value: i32| (f64::from(value) * scale).round() as i32;
            for (logical_work_width, logical_width) in [(1200, 460), (1920, 640), (3840, 720)] {
                let work = (-px(logical_work_width), -px(100), 0, px(1040));
                let first = geometry(work, (0, 0, 1, 1), scale, false, true);
                assert_eq!(first.2, px(logical_width), "initial width at scale {scale}");
                assert_eq!(first.3, px(178));
                assert_eq!(first.0 + first.2, work.2 - px(12));
                assert_eq!(first.1 + first.3, work.3 - px(12));
                // A resized/moved window retains its left/bottom anchor within the workarea.
                let old = (-px(900), px(400), -px(400), px(900));
                let expanded = geometry(work, old, scale, true, false);
                assert_eq!(expanded, (old.0, old.3 - px(420), px(500), px(420)));
                let collapsed = geometry(work, old, scale, false, false);
                assert_eq!(collapsed, (old.0, old.3 - px(178), px(500), px(178)));
                // Slint's 380 logical px minimum applies to an undersized native rectangle too.
                let narrow = geometry(work, (-px(900), 0, -px(700), px(900)), scale, false, false);
                assert_eq!(narrow.2, px(380), "resize minimum at scale {scale}");
                let offscreen = geometry(
                    work,
                    (-px(9999), 0, -px(9499), px(9999)),
                    scale,
                    true,
                    false,
                );
                assert!(offscreen.0 >= work.0 + px(12));
                assert!(offscreen.1 >= work.1 + px(12));
                assert!(offscreen.0 + offscreen.2 <= work.2 - px(12));
                assert!(offscreen.1 + offscreen.3 <= work.3 - px(12));
            }
        }
    }
    #[test]
    fn negative_origin_and_short_workarea_are_clamped() {
        let result = geometry(
            (-1280, -100, 0, 600),
            (-1000, 0, -100, 276),
            2.0,
            true,
            true,
        );
        assert!(result.0 >= -1256 && result.1 >= -76);
        assert!(result.0 + result.2 <= -24 && result.1 + result.3 <= 576);
    }
}
