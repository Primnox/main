// No console window beside ours.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    primnox_setup::run()
}
