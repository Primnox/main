fn main() {
    carry();
    tauri_build::build()
}

/// For trying a version that isn't published: PRIMNOX_SETUP_INSTALLER names an installer, and this Setup
/// installs that one, from inside itself. The Setup people download is built without it.
fn carry() {
    println!("cargo:rustc-check-cfg=cfg(carries)");
    println!("cargo:rerun-if-env-changed=PRIMNOX_SETUP_INSTALLER");
    let Ok(path) = std::env::var("PRIMNOX_SETUP_INSTALLER") else {
        return;
    };
    let path = std::fs::canonicalize(path).expect("PRIMNOX_SETUP_INSTALLER is not a file");
    let name = path.file_name().unwrap().to_string_lossy();
    let version = name
        .strip_prefix("Primnox_")
        .and_then(|n| n.strip_suffix("_x64-setup.exe"))
        .expect("PRIMNOX_SETUP_INSTALLER has to be a Primnox_<version>_x64-setup.exe");
    println!("cargo:rerun-if-changed={}", path.display());
    println!("cargo:rustc-cfg=carries");
    println!("cargo:rustc-env=PRIMNOX_SETUP_CARRIES={}", path.display());
    println!("cargo:rustc-env=PRIMNOX_SETUP_VERSION={version}");
}
