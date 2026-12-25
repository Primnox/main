use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

use super::*;
use sha2::{Digest, Sha256};

// A key made for these tests alone and thrown away, and what it signed: two scripts.
const KEY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IEI4QjUwOEIxN0MxRTUxRDYKUldUV1VSNThzUWkxdUNQN3RDVmhVcUx4a3V3UVVJQStFQndtaFVKcFR5Q3VJQnYzQVlCNkVkTEkK";
const NEW: &[u8] = b"#!/bin/sh\necho \"$@\" > \"$(dirname \"$0\")/told\"\n";
const NEW_SIG: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVUV1VSNThzUWkxdU1sOFVFN3JDQjc5NDR3K0l2SmhLbWJxazR5aWRLTGtPQUVwWUVMM2RFWU8xWnB4VTUxb3N6M09aMFpudzNOVC9yMnl5WGFHb2dUcTdsd3ZaTVpDU3c4PQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4MjA5MjYwCWZpbGU6UHJpbW5veF85LjAuMF94NjQtc2V0dXAuZXhlCmpzUFZOWFFzNXJySTRCcnlSRmJ0UGpUOUVzdFhkak5pRkp4bWp5NS9nVU5ldzZFM3FISE1QWTJMbkx5MkZlY0pMWUozOU1ONWpVZjR4dy91dktnMEF3PT0K";
const OLD: &[u8] = b"#!/bin/sh\nexit 0 # old\n";
const OLD_SIG: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVUV1VSNThzUWkxdUYrY2ozWXdCU2lHak5wZWhva0o0cUxWaEJlcmp2d29pcE5TMnlJZzhOY0RiOFoxZ28xRW95YkprNHNyZUMxd0lTMG5aOFBTMXFDaG5GY2F2QlcvV1FFPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4MjA5MjYwCWZpbGU6UHJpbW5veF84LjAuMF94NjQtc2V0dXAuZXhlCmpxbjZzVGtMU0tOejlnQVJTNVFOdXRmYzhXc1JrdUNmcHp1eXRjZVhiQXdTdUlzWGVMZmRXRlRacmdGeFlmeXJIYnB6Z2pLemV4eDNMNVgxbFFEcEFnPT0K";

struct Place {
    at: String,
    asked: Arc<AtomicUsize>,
}

/// A server on this computer that gives out `files`, by path.
fn serve(files: impl Fn(&str) -> HashMap<String, Vec<u8>>) -> Place {
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let at = format!("http://{}", listener.local_addr().unwrap());
    let files = files(&at);
    let asked = Arc::new(AtomicUsize::new(0));
    let count = asked.clone();
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let mut lines = BufReader::new(stream.try_clone().unwrap()).lines();
            let first = lines.next().unwrap().unwrap();
            while lines.next().is_some_and(|l| !l.unwrap().is_empty()) {}
            count.fetch_add(1, Ordering::SeqCst);
            let path = first.split(' ').nth(1).unwrap();
            let (status, body) = files
                .get(path)
                .map_or((503, &b""[..]), |b| (200, b.as_slice()));
            let _ = write!(
                stream,
                "HTTP/1.1 {status} X\r\ncontent-length: {}\r\nconnection: close\r\n\r\n",
                body.len()
            );
            let _ = stream.write_all(body);
        }
    });
    Place { at, asked }
}

fn release(version: &str, signature: &str, installer: &[u8]) -> Place {
    serve(|at| {
        let one = serde_json::json!({"signature": signature, "url": format!("{at}/setup.exe")});
        let latest = serde_json::json!({"version": version, "platforms": {"windows-x86_64": one}});
        HashMap::from([
            ("/latest.json".into(), latest.to_string().into_bytes()),
            ("/setup.exe".into(), installer.to_vec()),
        ])
    })
}

fn good() -> Place {
    release("9.0.0", NEW_SIG, NEW)
}

fn down() -> Place {
    serve(|_| HashMap::new())
}

/// Two models of one file each, on a server of their own.
fn models(mirror_is: &[u8]) -> (Place, Parts) {
    let place = serve(|_| {
        HashMap::from([
            ("/mirror".into(), mirror_is.to_vec()),
            ("/memory".into(), b"memory".to_vec()),
        ])
    });
    let file = |name: &str| File {
        url: format!("{}/{name}", place.at),
        path: format!("maker/{name}/v1/model.safetensors"),
        bytes: 6,
        sha256: Sha256::digest(name.as_bytes())
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect(),
    };
    let parts = Parts {
        mirror: vec![file("mirror")],
        memory: vec![file("memory")],
    };
    (place, parts)
}

struct Home(PathBuf);

impl Home {
    fn new() -> Home {
        static N: AtomicUsize = AtomicUsize::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let at = std::env::temp_dir().join(format!("primnox-test-{}-{n}", std::process::id()));
        std::fs::create_dir_all(&at).unwrap();
        Home(at)
    }
    fn read(&self, path: &str) -> Option<String> {
        std::fs::read_to_string(self.0.join(path)).ok()
    }
}

impl Drop for Home {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn wishes() -> Wishes {
    Wishes {
        folder: "C:\\Programs\\Primnox".into(),
        desktop: true,
        autostart: false,
        mirror: true,
        memory: true,
    }
}

fn go(
    home: &Home,
    from: &[&Place],
    parts: &Parts,
    wishes: &Wishes,
) -> (Result<Done, String>, Vec<Progress>) {
    let releases = Releases {
        places: from
            .iter()
            .map(|p| format!("{}/latest.json", p.at))
            .collect(),
        pubkey: KEY.into(),
    };
    let mut told = vec![];
    // The tests' installer is a script: on Linux it has to be allowed to run.
    let scratch = home.0.join("scratch");
    let done = tauri::async_runtime::block_on(install(
        wishes,
        &Places {
            releases: &releases,
            parts,
            models: &home.0.join("models"),
            scratch: &scratch,
        },
        &AtomicBool::new(false),
        &mut |p| {
            #[cfg(unix)]
            if p == Progress::Install {
                use std::os::unix::fs::PermissionsExt;
                std::fs::set_permissions(
                    scratch.join("Primnox-installer.exe"),
                    std::fs::Permissions::from_mode(0o755),
                )
                .unwrap();
            }
            told.push(p);
        },
    ));
    (done, told)
}

#[cfg(unix)]
#[test]
fn it_installs_what_was_ticked_and_says_how_far_it_is() {
    let (home, release) = (Home::new(), good());
    let (_place, parts) = models(b"mirror");
    let (done, told) = go(&home, &[&release], &parts, &wishes());
    assert_eq!(
        done.unwrap(),
        Done {
            version: "9.0.0".into(),
            missed: vec![]
        }
    );
    assert_eq!(
        home.read("scratch/told").unwrap().trim(),
        "/S /D=C:\\Programs\\Primnox"
    );
    assert_eq!(
        home.read("models/maker/mirror/v1/model.safetensors")
            .as_deref(),
        Some("mirror")
    );
    assert_eq!(
        home.read("models/maker/memory/v1/model.safetensors")
            .as_deref(),
        Some("memory")
    );
    let (came, total) = (NEW.len() as u64, Some(NEW.len() as u64));
    assert_eq!(told[0], Progress::Download { came, total });
    assert_eq!(told[1], Progress::Install);
    assert!(told.contains(&Progress::Mirror {
        came: 6,
        total: Some(6)
    }));
}

#[cfg(unix)]
#[test]
fn what_was_not_ticked_is_not_downloaded_and_the_app_knows() {
    let (home, release) = (Home::new(), good());
    let (place, parts) = models(b"mirror");
    let no = Wishes {
        mirror: false,
        memory: false,
        ..wishes()
    };
    go(&home, &[&release], &parts, &no).0.unwrap();
    assert_eq!(place.asked.load(Ordering::SeqCst), 0);
    let said: serde_json::Value =
        serde_json::from_str(&home.read("models/choices.json").unwrap()).unwrap();
    // The words backend/primnox2/models/parts.py reads.
    assert_eq!(said, serde_json::json!({"mirror": "no", "memory": "no"}));
}

#[cfg(unix)]
#[test]
fn a_changed_model_is_not_kept_and_primnox_is_installed_all_the_same() {
    let (home, release) = (Home::new(), good());
    let (_place, parts) = models(b"changed");
    let done = go(&home, &[&release], &parts, &wishes()).0.unwrap();
    assert_eq!(done.missed, ["mirror"]);
    let left: Vec<_> = std::fs::read_dir(home.0.join("models/maker/mirror/v1"))
        .unwrap()
        .collect();
    assert!(left.is_empty(), "{left:?}");
}

#[cfg(unix)]
#[test]
fn when_the_first_place_is_down_or_has_a_changed_installer_the_second_is_used() {
    let (_place, parts) = models(b"mirror");
    for first in [
        down(),
        release("9.0.0", NEW_SIG, b"changed"),
        serve(|_| HashMap::from([("/latest.json".into(), b"<html>".to_vec())])),
    ] {
        let home = Home::new();
        let done = go(&home, &[&first, &good()], &parts, &wishes()).0.unwrap();
        assert_eq!(done.version, "9.0.0");
        assert!(home.read("scratch/told").is_some());
    }
}

#[test]
fn an_installer_that_is_not_ours_is_never_run() {
    let (_place, parts) = models(b"mirror");
    // Changed; and an old one, truly signed, announced as new.
    for bad in [
        release("9.0.0", NEW_SIG, b"#!/bin/sh\necho hacked\n"),
        release("9.0.0", OLD_SIG, OLD),
    ] {
        let home = Home::new();
        let (done, told) = go(&home, &[&bad], &parts, &wishes());
        assert!(done.unwrap_err().contains("not installed"));
        assert!(!told.contains(&Progress::Install));
        assert!(home.read("scratch/Primnox-installer.exe").is_none());
        assert!(home.read("models/choices.json").is_none());
    }
}

#[test]
fn stopping_leaves_nothing() {
    let (home, place) = (Home::new(), good());
    let releases = Releases {
        places: vec![format!("{}/latest.json", place.at)],
        pubkey: KEY.into(),
    };
    let stopped = tauri::async_runtime::block_on(fetch::installer(
        &releases,
        &home.0,
        &AtomicBool::new(true),
        &mut |_, _| {},
    ));
    assert_eq!(stopped, Err(Fault::Stopped));
    assert!(std::fs::read_dir(&home.0).unwrap().next().is_none());
}

#[test]
fn a_model_without_a_hash_is_not_downloaded() {
    let (place, mut parts) = models(b"mirror");
    parts.mirror[0].sha256.clear();
    let home = Home::new();
    let said = tauri::async_runtime::block_on(fetch::model(
        &parts.mirror[0],
        &home.0,
        &AtomicBool::new(false),
        &mut |_, _| {},
    ));
    assert_eq!(said, Err(Fault::Wrong));
    assert_eq!(place.asked.load(Ordering::SeqCst), 0);
}

#[test]
fn the_folder_is_always_one_of_primnox_s_own() {
    assert_eq!(folder("C:\\Apps").unwrap(), "C:\\Apps\\Primnox");
    assert_eq!(
        folder(" \"D:/My Programs/primnox/\" ").unwrap(),
        "D:\\My Programs\\primnox"
    );
    assert_eq!(folder("D:\\").unwrap(), "D:\\Primnox");
    for bad in [
        "",
        "Apps",
        "\\\\server\\share",
        "C:Apps",
        "C:\\a\" /X",
        "C:\\a\\..\\b",
        "C:\\a\nb",
        "é",
    ] {
        assert!(folder(bad).is_err(), "{bad:?}");
    }
}

#[test]
fn the_installer_is_told_the_folder_last_and_unquoted() {
    let said = arguments(&Wishes {
        folder: "D:\\My Programs\\Primnox".into(),
        desktop: false,
        autostart: true,
        ..wishes()
    });
    assert_eq!(said, "/S /NODESKTOP /AUTOSTART /D=D:\\My Programs\\Primnox");
}

#[test]
fn an_installed_copy_is_found_where_windows_says() {
    let said = "\r\nHKEY_CURRENT_USER\\Software\\...\\Primnox\r\n    InstallLocation    REG_SZ    \"D:\\Apps\\Primnox\"\r\n\r\n";
    assert_eq!(installed_in(said).as_deref(), Some("D:\\Apps\\Primnox"));
    assert_eq!(installed_in("ERROR: not found"), None);
}
