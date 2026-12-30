//! Python backend lifecycle.
//!
//! Ported from V1's `src-tauri/src/backend.rs`, whose port-reclaiming and
//! process-tree-killing logic is unchanged — only the port and the bundled
//! executable's name differ, because V2's backend is a separate PyInstaller
//! build (`backend/primnox_backend.spec`) from V1's. In dev the backend is
//! already running (started separately via `python backend/run.py`) and
//! must not be spawned twice.

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::sync::atomic::{AtomicU16, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;

/// The port the backend prefers. Sign-in callbacks registered with GitHub,
/// Google and the account service name it, so it is used whenever it is free;
/// `src/lib/crs.ts` falls back to it when the shell says nothing (dev builds).
pub const BACKEND_PORT: u16 = 4109;

/// The port this launch's backend was started on: BACKEND_PORT, or a free one
/// when something else holds it (`choose_port`). The window is told it
/// (`api_script`), and quitting asks the backend on it to let go of windows.
static PORT: AtomicU16 = AtomicU16::new(BACKEND_PORT);

pub fn port() -> u16 {
    PORT.load(Ordering::Relaxed)
}

/// Is `port` free on loopback? Something answering there is a no, and so is a
/// bind that fails. Both are asked because on Windows a listener on 0.0.0.0
/// and one on 127.0.0.1 can share a port without either erroring (a
/// gateway once sat on 0.0.0.0:4109 beside the backend), so a
/// successful bind alone proved nothing.
pub fn port_is_free(port: u16) -> bool {
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    if TcpStream::connect_timeout(&address, Duration::from_millis(300)).is_ok() {
        return false;
    }
    TcpListener::bind(address).is_ok()
}

/// The preferred port if it is free, else one the system hands out. Before
/// this the port was fixed, and the shell killed whatever Python held it: a
/// dev backend (Primnox Code working on Primnox's own source, say) died the
/// moment the installed app opened. Now the installed app moves aside instead.
pub fn choose_port(
    preferred: u16,
    is_free: impl Fn(u16) -> bool,
    any_free: impl FnOnce() -> Option<u16>,
) -> u16 {
    if is_free(preferred) {
        return preferred;
    }
    any_free().unwrap_or(preferred)
}

fn any_free_port() -> Option<u16> {
    TcpListener::bind(SocketAddr::from(([127, 0, 0, 1], 0)))
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .ok()
}

/// This launch's key (backend/primnox2/local_key.py): what tells a request from
/// Primnox's own window from one any other program on the PC makes to the same
/// port. Kept for `release_computer_control`.
static KEY: OnceLock<String> = OnceLock::new();

/// 32 random bytes from the system, in hex. None if the system has none to
/// give, which it always has; then the backend asks for no key, as in dev.
pub fn new_key() -> Option<String> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).ok()?;
    Some(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

pub fn key() -> Option<&'static str> {
    KEY.get().map(String::as_str)
}

/// Run in the window before any of the page's own scripts, so `crs.ts` knows
/// the backend's address, and the key it asks for, from its first line. A
/// number and hex only: nothing here comes from outside the shell.
///
/// On Windows such a script runs in every frame of the page, and an artifact is
/// a frame with a model's scripts in it. So the key is for the top one, and only
/// while that is the app itself.
pub fn api_script(port: u16, key: Option<&str>) -> String {
    let mut script = format!("window.__PRIMNOX_API__ = 'http://127.0.0.1:{port}';");
    if let Some(key) = key {
        script.push_str(&format!(
            "if (window.top === window && (location.protocol === 'tauri:' || location.hostname === 'tauri.localhost')) window.__PRIMNOX_KEY__ = '{key}';"
        ));
    }
    script
}

/// Handle to the spawned backend, so it can be killed on quit.
pub static BACKEND_CHILD: Mutex<Option<Child>> = Mutex::new(None);

/// Executable name for the current platform.
pub fn backend_exe_name() -> &'static str {
    if cfg!(target_os = "windows") {
        "primnox_backend.exe"
    } else {
        "primnox_backend"
    }
}

/// Path to the bundled backend inside the app's resource directory.
pub fn backend_path(resource_dir: &Path) -> PathBuf {
    resource_dir
        .join("primnox_backend")
        .join(backend_exe_name())
}

/// Would we kill this process to reclaim the backend port?
///
/// Only reclaim the port from our own bundled backend, left over from a run
/// that didn't close cleanly. Never from anything else, Python included: that
/// was a dev backend, which the installed app used to kill on opening. Now the
/// app starts its own backend on another port instead (`choose_port`).
/// `primnox2_backend` is the name earlier V2 builds gave it; an orphan of one
/// holds the port just the same.
pub fn is_our_backend_process(image_name: &str) -> bool {
    let name = image_name.trim().to_ascii_lowercase();
    name.contains("primnox_backend") || name.contains("primnox2_backend")
}

/// Extract listening PIDs for `port` from Windows `netstat -ano -p tcp` output.
///
/// Split out from the syscall so the parsing can be tested on every platform.
pub fn parse_netstat_pids(output: &str, port: u16) -> Vec<u32> {
    let needle = format!(":{port}");
    let mut pids = Vec::new();
    for line in output.lines() {
        if !line.contains(&needle) || !line.contains("LISTENING") {
            continue;
        }
        // The PID is the last whitespace-separated column.
        if let Some(pid) = line.split_whitespace().next_back() {
            if let Ok(pid) = pid.parse::<u32>() {
                // PID 0 is the system idle process — never a target.
                if pid != 0 && !pids.contains(&pid) {
                    pids.push(pid);
                }
            }
        }
    }
    pids
}

/// Kill any orphaned backend still holding the port from a previous run.
pub fn free_port(port: u16) {
    #[cfg(target_os = "windows")]
    {
        let Ok(out) = unseen("netstat").args(["-ano", "-p", "tcp"]).output() else {
            return;
        };
        let stdout = String::from_utf8_lossy(&out.stdout);
        for pid in parse_netstat_pids(&stdout, port) {
            let Ok(info) = unseen("tasklist")
                .args(["/FI", &format!("PID eq {pid}"), "/FO", "CSV", "/NH"])
                .output()
            else {
                continue;
            };
            let info = String::from_utf8_lossy(&info.stdout);
            let name = info.split(',').next().unwrap_or("").replace('"', "");
            if is_our_backend_process(&name) {
                let _ = unseen("taskkill")
                    .args(["/PID", &pid.to_string(), "/T", "/F"])
                    .output();
            }
        }
    }

    #[cfg(not(target_os = "windows"))]
    {
        // `lsof -ti tcp:PORT` prints one PID per line; kill each that is ours.
        let Ok(out) = Command::new("lsof")
            .args(["-ti", &format!("tcp:{port}")])
            .output()
        else {
            return;
        };
        for line in String::from_utf8_lossy(&out.stdout).lines() {
            if let Ok(pid) = line.trim().parse::<u32>() {
                let name = Command::new("ps")
                    .args(["-p", &pid.to_string(), "-o", "comm="])
                    .output()
                    .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
                    .unwrap_or_default();
                if is_our_backend_process(&name) {
                    let _ = Command::new("kill").args(["-9", &pid.to_string()]).output();
                }
            }
        }
    }
}

/// Spawn the bundled backend, and return the port it was started on. In dev
/// it is already running (on 4109, or where VITE_PRIMNOX_API says), so nothing
/// is spawned and None comes back: the page keeps its own idea of the address.
pub fn start(resource_dir: &Path, is_dev: bool, version: &str) -> Option<u16> {
    if is_dev {
        println!("Dev mode: using already-running backend on http://127.0.0.1:{BACKEND_PORT}");
        return None;
    }

    free_port(BACKEND_PORT);
    let port = choose_port(BACKEND_PORT, port_is_free, any_free_port);
    PORT.store(port, Ordering::Relaxed);
    if port != BACKEND_PORT {
        eprintln!(
            "Port {BACKEND_PORT} is in use by another program; the backend starts on {port}."
        );
    }

    let exe = backend_path(resource_dir);
    if !exe.exists() {
        eprintln!("Backend binary not found at {}", exe.display());
        return Some(port);
    }

    let cwd = exe.parent().map(Path::to_path_buf).unwrap_or_default();
    let mut command = Command::new(&exe);
    command
        .current_dir(cwd)
        .env("PRIMNOX2_APP_VERSION", version)
        .env("PRIMNOX2_PORT", port.to_string());
    if let Some(key) = new_key() {
        command.env("PRIMNOX2_LOCAL_KEY", KEY.get_or_init(|| key));
    }
    match command.spawn() {
        Ok(child) => {
            if let Ok(mut slot) = BACKEND_CHILD.lock() {
                *slot = Some(child);
            }
        }
        Err(e) => eprintln!("Backend spawn error: {e}"),
    }
    Some(port)
}

/// The request that asks the backend to let go of every window it controls.
pub fn release_request(key: Option<&str>) -> String {
    let key = key
        .map(|k| format!("X-Primnox-Key: {k}\r\n"))
        .unwrap_or_default();
    format!(
        "POST /computer/release HTTP/1.1\r\n\
         Host: 127.0.0.1\r\n\
         Content-Length: 0\r\n\
         {key}Connection: close\r\n\
         \r\n"
    )
}

/// Ask the backend to let go of any window it controls, before it is killed.
///
/// The kill below is by force, so none of the backend's own clean-up runs —
/// and the Cua Driver's cursor lives in the driver's process, not the
/// backend's: it stayed on screen for up to a minute over a Primnox that was
/// gone. Asking first takes it (and the glow, and any held input) away.
/// Bounded, because quitting must not hang on a backend that is stuck.
pub fn release_computer_control(port: u16) -> bool {
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&address, Duration::from_millis(500)) else {
        return false;
    };
    let _ = stream.set_write_timeout(Some(Duration::from_secs(1)));
    let _ = stream.set_read_timeout(Some(Duration::from_secs(3)));
    if stream.write_all(release_request(key()).as_bytes()).is_err() {
        return false;
    }
    let mut reply = [0u8; 64];
    matches!(stream.read(&mut reply), Ok(n) if n > 0 && reply[..n].starts_with(b"HTTP/1.1 200"))
}

/// A command of Windows' own, without the black window it opens when a program that has none starts it: after the app's
/// window has gone, that would be all there is to see.
#[cfg(target_os = "windows")]
fn unseen(program: &str) -> Command {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let mut command = Command::new(program);
    command.creation_flags(CREATE_NO_WINDOW);
    command
}

/// Kill the backend on app quit.
pub fn stop() {
    let Ok(mut slot) = BACKEND_CHILD.lock() else {
        return;
    };
    if let Some(mut child) = slot.take() {
        release_computer_control(port());
        #[cfg(target_os = "windows")]
        {
            // kill() only signals the direct child; PyInstaller leaves
            // grandchildren behind, so kill the whole tree.
            let _ = unseen("taskkill")
                .args(["/PID", &child.id().to_string(), "/T", "/F"])
                .output();
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Stop the backend and start the whole app again, for Settings' "Restart
/// now" (turning database encryption on or off converts primnox.db at the
/// next start: backend/primnox2/storage/vault.py `prepare()`). The backend
/// is killed, not asked, which `prepare()` is built to cope with.
#[tauri::command]
pub fn restart_app(app: tauri::AppHandle) {
    crate::closing::begin(&app, true);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recognises_our_own_backend() {
        assert!(is_our_backend_process("primnox_backend.exe"));
        assert!(is_our_backend_process("PRIMNOX2_BACKEND.EXE"));
    }

    #[test]
    fn refuses_to_kill_unrelated_processes() {
        assert!(!is_our_backend_process("node.exe"));
        assert!(!is_our_backend_process("postgres.exe"));
        assert!(!is_our_backend_process(""));
        // A dev backend: the installed app moves to another port rather than kill it.
        assert!(!is_our_backend_process("python.exe"));
        assert!(!is_our_backend_process("python3.11"));
    }

    #[test]
    fn keeps_the_usual_port_when_it_is_free() {
        assert_eq!(choose_port(4109, |_| true, || Some(51234)), 4109);
    }

    #[test]
    fn moves_aside_when_the_usual_port_is_taken() {
        assert_eq!(choose_port(4109, |p| p != 4109, || Some(51234)), 51234);
        // With nowhere else to go it tries the usual port anyway, as before.
        assert_eq!(choose_port(4109, |_| false, || None), 4109);
    }

    #[test]
    fn a_port_someone_is_listening_on_is_not_free() {
        let held = TcpListener::bind(SocketAddr::from(([127, 0, 0, 1], 0))).unwrap();
        let port = held.local_addr().unwrap().port();
        assert!(!port_is_free(port));
        drop(held);
        assert!(port_is_free(port));
        assert!(port_is_free(any_free_port().unwrap()));
    }

    #[test]
    fn tells_the_page_the_address() {
        assert_eq!(
            api_script(51234, None),
            "window.__PRIMNOX_API__ = 'http://127.0.0.1:51234';"
        );
    }

    #[test]
    fn tells_only_the_apps_own_top_page_the_key() {
        let script = api_script(51234, Some("ab12"));
        let (_, keyed) = script.split_once("if (").unwrap();
        // An artifact is a frame, and on Windows this script runs in frames too.
        assert!(keyed.starts_with("window.top === window && ("));
        assert!(keyed.ends_with("window.__PRIMNOX_KEY__ = 'ab12';"));
        assert_eq!(script.matches("ab12").count(), 1);
    }

    #[test]
    fn makes_a_new_key_each_time() {
        let (a, b) = (new_key().unwrap(), new_key().unwrap());
        assert_eq!(a.len(), 64);
        assert!(a.bytes().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(a, b);
    }

    #[test]
    fn says_the_key_when_asking_the_backend_to_let_go() {
        assert_eq!(
            release_request(Some("ab12")),
            "POST /computer/release HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\nX-Primnox-Key: ab12\r\nConnection: close\r\n\r\n"
        );
    }

    #[test]
    fn parses_listening_pids() {
        let out = "\
  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:4109           0.0.0.0:0              LISTENING       1234
  TCP    127.0.0.1:4109         127.0.0.1:5555         ESTABLISHED     9999
  TCP    0.0.0.0:80             0.0.0.0:0              LISTENING       4321
";
        assert_eq!(parse_netstat_pids(out, 4109), vec![1234]);
        assert_eq!(parse_netstat_pids(out, 80), vec![4321]);
        assert!(parse_netstat_pids(out, 9999).is_empty());
    }

    #[test]
    fn skips_pid_zero_and_dedupes() {
        let out = "\
  TCP    0.0.0.0:4109    0.0.0.0:0    LISTENING       0
  TCP    [::]:4109       [::]:0       LISTENING       777
  TCP    0.0.0.0:4109    0.0.0.0:0    LISTENING       777
";
        assert_eq!(parse_netstat_pids(out, 4109), vec![777]);
    }

    #[test]
    fn asks_the_backend_to_let_go_before_it_is_killed() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let server = std::thread::spawn(move || {
            let (mut conn, _) = listener.accept().unwrap();
            let mut request = [0u8; 256];
            let n = conn.read(&mut request).unwrap();
            conn.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                .unwrap();
            String::from_utf8_lossy(&request[..n]).to_string()
        });
        assert!(release_computer_control(port));
        // Byte for byte: a stray "\r\r\n" is a request uvicorn rejects.
        assert_eq!(
            server.join().unwrap(),
            "POST /computer/release HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        );
    }

    #[test]
    fn a_backend_that_is_not_there_does_not_hold_up_quitting() {
        // Bind then drop: a port nothing is listening on.
        let port = std::net::TcpListener::bind("127.0.0.1:0")
            .unwrap()
            .local_addr()
            .unwrap()
            .port();
        let started = std::time::Instant::now();
        assert!(!release_computer_control(port));
        assert!(started.elapsed() < Duration::from_secs(2));
    }

    #[test]
    fn backend_path_is_nested_under_resources() {
        let p = backend_path(Path::new("/opt/app/resources"));
        assert!(p.ends_with(backend_exe_name()));
        assert!(p.to_string_lossy().contains("primnox_backend"));
    }
}
