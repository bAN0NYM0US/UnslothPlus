// aarch64 MSVC needs clang on PATH.
// UnslothPlus: the fork purges Windows assets, so the manifest include only
// compiles on Windows targets; Linux/macOS build without it.
fn main() {
    #[cfg(windows)]
    {
        println!("cargo:rerun-if-changed=windows/app-manifest.xml");
        let windows = tauri_build::WindowsAttributes::new()
            .app_manifest(include_str!("windows/app-manifest.xml"));
        tauri_build::try_build(tauri_build::Attributes::new().windows_attributes(windows))
            .expect("failed to build Tauri application resources");
    }
    #[cfg(not(windows))]
    {
        tauri_build::try_build(tauri_build::Attributes::new())
            .expect("failed to build Tauri application resources");
    }
}
