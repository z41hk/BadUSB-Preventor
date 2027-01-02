# BadUSB Guard 2.0.0

BadUSB Guard warns you when a "keyboard" types like a machine, and now blocks it. It looks only at typing rhythm and never records which keys you press.

## What's new

- **A real Windows app.** Dashboard, Schedule, Test, History, Settings and About, plus a tray icon. No PowerShell needed.
- **Keyboard lockdown.** When automated typing is detected, the keyboard is blocked until you lock and unlock the PC. The mouse keeps working.
- **Protection times and a daily self-check.**
- **Tests inside the app**, with a report you can export, and a safe 5-second Lockdown demo.
- **Every detection shows a warning**, also right after the last one.

The detection model is the same as in v1.0.0. On people it had never seen, it reaches 95.3% accuracy with 3.3% false alarms on human typing. It catches 100% of the simulated simple scripts and 81.9% of those with random delays.

## How to run

1. Download `badusb-guard-windows.zip` below and unzip it.
2. Double-click `badusb-guard.exe`. The app opens with protection on.
3. Open the Test page and click "Run all tests" to see it work.

`HOW TO RUN.txt` in the zip has the same steps and more. If you used v1.0.0, quit it first.

**"Windows protected your PC"?** The exe is not signed with a paid certificate. Click **More info**, then **Run anyway**.

**Antivirus warning?** A program that listens to the keyboard looks suspicious. Only download it from this page. You can check the file with the SHA-256 checksum below, read the source code, or build the exe yourself.

## Keyboard lockdown: how to get your keyboard back

- **Normal way:** click "Lock this PC", then sign in again.
- **Tray:** right-click the shield near the clock and choose "Unblock keyboard now".
- **Wait:** the block ends by itself after 10 minutes, unless you chose another limit in Settings.
- **Quit the app**, or end it in Task Manager.
- **Ctrl+Alt+Delete** always works. No normal program can block it.

You can turn the lockdown off in Settings.

## Known limitations

- The first 21 keys get through before the app can decide. A very short attack can be over by then.
- The block is for all keyboards. Blocking only one device needs a driver.
- An attacker who copies human rhythm and key-hold times often gets past it.
- Very fast typists get more false alarms, and a false alarm now blocks the keyboard.
- The human training data is one fixed password typed by 51 people. The attacks are simulated. It has not been tested with a real BadUSB device.
- Password managers and text expanders can also trigger it.
- It may not see or block typing into administrator windows, unless it runs as administrator.

This is a defensive university project. Only test it on your own computer, or where you have clear permission. Full details are in the [README](https://github.com/z41hk/BadUSB-Preventor#readme) and the [changelog](https://github.com/z41hk/BadUSB-Preventor/blob/main/CHANGELOG.md).
