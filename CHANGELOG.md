# Changelog

## v2.1.0 (January 2027)

Dark mode and a more polished look. Detection, keyboard lockdown, schedule and tests work exactly as in v2.0.0.

**Added**

- Settings > Appearance: Light, Dark or Use Windows setting, which is the default. The app switches at once, also when Windows changes while it is open.
- Dark title bars, and tray icons for light and dark taskbars.
- The shield of the app has a thin white edge, so it is clear on dark backgrounds.
- Buttons and menu items react to the mouse. Harmless ones can also be reached with Tab and show an outline.

**Changed**

- The warning window has a full red header.
- The question before clearing the history now has the colours of the app.
- Green and amber words are slightly darker in the light theme, so all text meets the WCAG AA contrast of 4.5 to 1. A test checks this for both themes.
- At large display scaling, the window no longer starts larger than the screen.
- "Maximum block time" can no longer be reached with Tab. Everything that stops or weakens the protection is now mouse only, so a fake keyboard cannot use it.

## v2.0.0 (January 2027)

The desktop app. Nobody needs PowerShell any more.

**Added**

- A window with six screens: Dashboard, Schedule, Test, History, Settings and About.
- A tray icon with Open, Start or Stop, Pause for 15 minutes, Unblock keyboard now and Quit.
- Keyboard lockdown: a detection blocks every key press in Windows until the PC is locked and unlocked. The mouse keeps working.
- Safety nets for the lockdown: a time limit (10 minutes by default), "Unblock keyboard now" in the tray, and release when the app quits or crashes. Ctrl+Alt+Delete always works.
- A watchdog that checks the keyboard hook and restarts it if Windows dropped it.
- Protection times and a daily self-check.
- Typing tests inside the app, with a report as text or CSV, and a 5-second Lockdown demo.
- The log now also holds the reason and the action, such as "keyboard blocked".
- Settings and history are stored in `%APPDATA%\BadUSBGuard`. An existing `config.json` and log are taken over.

**Fixed**

- Every detection now shows a warning. The first test build of the app stayed silent for 10 seconds after a warning was closed.

**Not changed**

- The model and its scores are the same as in v1.0.0: 95.3% accuracy, tested by person.
- The command line version works as before, with `badusb_guard.py` or `badusb-guard.exe --cli`. The exe itself now opens the app.

There is no v1.1.0. The desktop app had that number while it was being built, but it was never published.

## v1.0.0 (1 January 2027)

The command line version.

- Watches key timings live, checks every 21 key presses with a decision tree and gives a reason for each warning.
- Shows a warning with a Lock button, locks the PC, or only writes to the log (`config.json`).
- `--simulate` shows a demo without any hardware.
- Tested by person: nobody is in both training and test. This is more honest than the random split.
- Improved model: a generator that is harder to memorise and the new feature `delay_cv`. Accuracy went from 93.3% to 95.3%, and false alarms from 5.0% to 3.3%.
