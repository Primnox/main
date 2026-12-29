//! What there is to download, read from the app's own files at build time, so
//! that the two can't disagree: where a release is announced and the key it is
//! signed with (tauri.conf.json), and each model's files with their SHA-256
//! (backend/primnox2/models/files.json).

use serde::Deserialize;
use std::collections::BTreeMap;

const APP: &str = include_str!("../../frontend/src-tauri/tauri.conf.json");
const MODELS: &str = include_str!("../../backend/primnox2/models/files.json");

/// Where releases are announced, in order, and the key they are signed with.
#[derive(Clone, Debug)]
pub struct Releases {
    pub places: Vec<String>,
    pub pubkey: String,
}

pub fn releases() -> Releases {
    let app: serde_json::Value = serde_json::from_str(APP).expect("the app's own configuration");
    let updater = &app["plugins"]["updater"];
    Releases {
        places: updater["endpoints"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|e| e.as_str().map(str::to_string))
            .collect(),
        pubkey: updater["pubkey"].as_str().unwrap_or_default().to_string(),
    }
}

/// An installer inside this program, for trying a version that isn't published (build.rs).
#[derive(Clone, Copy)]
pub struct Carried {
    pub version: &'static str,
    pub installer: &'static [u8],
}

#[cfg(carries)]
pub fn carried() -> Option<Carried> {
    Some(Carried {
        version: env!("PRIMNOX_SETUP_VERSION"),
        installer: include_bytes!(env!("PRIMNOX_SETUP_CARRIES")),
    })
}

#[cfg(not(carries))]
pub fn carried() -> Option<Carried> {
    None
}

#[derive(Deserialize)]
struct About {
    bytes: u64,
    sha256: String,
}

#[derive(Deserialize)]
struct Model {
    version: String,
    packed: Option<String>,
    files: BTreeMap<String, About>,
}

#[derive(Deserialize)]
struct Models {
    cloudflare: String,
    memory: BTreeMap<String, Model>,
    mirror: BTreeMap<String, Model>,
}

/// One file of a model: where it is, where it goes under the models' folder, and what it has to be.
#[derive(Clone, Debug, PartialEq)]
pub struct File {
    pub url: String,
    pub path: String,
    pub bytes: u64,
    pub sha256: String,
}

fn files(cloudflare: &str, models: &BTreeMap<String, Model>) -> Vec<File> {
    models
        .iter()
        .flat_map(|(name, model)| {
            let version = model.packed.as_ref().unwrap_or(&model.version);
            model.files.iter().map(move |(file, about)| File {
                url: format!("{cloudflare}/{name}/{version}/{file}"),
                path: format!("{name}/{version}/{file}"),
                bytes: about.bytes,
                sha256: about.sha256.clone(),
            })
        })
        .collect()
}

/// The optional parts: the Privacy Mirror's model, and the two that search memory.
pub struct Parts {
    pub mirror: Vec<File>,
    pub memory: Vec<File>,
}

pub fn parts() -> Parts {
    let models: Models = serde_json::from_str(MODELS).expect("the list of models");
    Parts {
        mirror: files(&models.cloudflare, &models.mirror),
        memory: files(&models.cloudflare, &models.memory),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn releases_are_where_the_app_looks_for_them() {
        let r = releases();
        assert_eq!(
            r.places[0],
            "https://downloads.primnox.workers.dev/latest.json"
        );
        assert!(r.pubkey.starts_with("dW50cnVzdGVkIGNvbW1lbnQ6"));
    }

    #[test]
    fn models_go_where_the_app_reads_them() {
        let p = parts();
        assert_eq!((p.mirror.len(), p.memory.len()), (3, 6));
        // backend/primnox2/models/hub.py: <folder>/<name>/<version>/<file>, the packed one under its own version.
        assert!(p
            .mirror
            .iter()
            .all(|f| f.path.contains("-fp16/") && f.url.ends_with(&format!("/models/{}", f.path))));
        assert!(p
            .memory
            .iter()
            .any(|f| f.path.starts_with("thenlper/gte-small/")
                && f.path.ends_with("/tokenizer.json")));
    }
}
