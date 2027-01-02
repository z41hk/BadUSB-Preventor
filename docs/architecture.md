# Architecture

The app has three layers. The window only shows things and passes clicks on. The service layer does the work and never imports tkinter, so it can be tested without a screen. The detection code underneath is the same code the command line version and the training use.

```mermaid
flowchart TB
    subgraph UI["Window: src/ui (main thread)"]
        PAGES[Six pages]
        WARN[Warning window<br/>mouse only]
        TRAY[Tray icon<br/>own thread]
    end
    subgraph SERVICE["Service layer: src/service (no tkinter)"]
        GUARD[Guard<br/>controller]
        MACHINE[Alert state machine]
        GATE{{Gate<br/>open or closed until...}}
        KEYS[Keyboard thread<br/>and watchdog]
        HOOK[Own keyboard hook]
        SESSION[Session watcher<br/>lock, unlock, wake up]
        SCHED[Schedule engine]
        TESTS[Typing tests<br/>and self-check]
        STORE[Settings store]
        LOOK[Light or dark]
        HIST[History reader]
    end
    subgraph CORE["Detection: unchanged model"]
        COLLECT[WindowCollector<br/>21 key presses]
        FEAT[8 timing features]
        TREE{Decision tree}
    end
    WIN([Windows key events]) --> HOOK
    HOOK -->|times only| KEYS --> GUARD
    HOOK -->|gate open| APPS([Other programs])
    GATE -->|closed: stop key presses| HOOK
    WINLOCK([Windows lock and unlock]) --> SESSION --> GUARD
    GUARD --> COLLECT --> FEAT --> TREE -->|verdict| GUARD
    GUARD <--> MACHINE --> GATE
    GUARD -->|thread-safe queue| PAGES
    GUARD -->|thread-safe queue| WARN
    PAGES -->|start, stop, settings| GUARD
    WARN -->|lock, ignore| GUARD
    TRAY -->|queue: unblock, pause| PAGES
    SCHED -->|on or off now?| GUARD
    TESTS <--> GUARD
    GUARD --> LOG[("badusb_guard_log.csv<br/>time, verdict, confidence,<br/>reason, action")]
    LOG --> HIST --> PAGES
    STORE <--> JSON[("settings.json")]
    GUARD <--> STORE
    STORE --> LOOK
    REG([Windows theme setting]) --> LOOK --> PAGES
```

Both files are in `%APPDATA%\BadUSBGuard`.

## After a detection

```mermaid
stateDiagram-v2
    [*] --> MONITORING
    MONITORING --> ALERT_BLOCKED: detection
    ALERT_BLOCKED --> MONITORING: PC unlocked
    ALERT_BLOCKED --> MONITORING: time limit
    ALERT_BLOCKED --> MONITORING: unblock now, quit, or Ignore if allowed
    MONITORING --> ALERT: detection, block is off
    ALERT --> MONITORING: popup closed in any way
    ALERT --> ALERT_BLOCKED: block switched on, next detection
```

The rules are in `src/service/lockdown.py` and need neither Windows nor a window, so every path has a test.

## What runs where

| Thread | Job | File |
|---|---|---|
| Main | Draws the window. Looks in the queues 10 times a second. | `src/ui/app.py` |
| Keyboard | Gets press and release times and runs the model. Exists only while protection or a test is on. | `src/service/keyboard.py` |
| Hook | Answers Windows for every key: let it through or stop it. Does nothing else, so it is fast. | `src/service/keyboard_hook.py` |
| Session | A hidden window that hears lock, unlock and wake up. | `src/service/session.py` |
| Schedule | Checks the clock and the time limit of a block twice a second. | `src/service/guard.py` |
| Typing test | Types the test sentence and waits for the verdict. | `src/service/typing_tests.py` |
| Tray | Shows the icon and its menu. | `src/ui/tray.py` |

tkinter may only be used from the main thread. The other threads put messages in a queue, and one repeating timer in the window picks them up. That timer is cancelled when the app quits.

## Files

| File | What it does |
|---|---|
| `badusb_guard_app.py` | Start file of the exe. Opens the window, or handles `--cli`, `--simulate`, `--selftest` and `--version`. |
| `badusb_guard.py` | Start file of the command line version, as in v1.0.0. |
| `src/features.py`, `src/classifier.py` | The 8 features and the decision tree. Unchanged. |
| `src/monitor.py` | The command line version and `WindowCollector`, which the app also uses. |
| `src/service/guard.py` | The controller: start, stop, pause, detections, tests. |
| `src/service/lockdown.py` | What happens after a detection: popup, block, release. |
| `src/service/keyboard.py` | Passes on key times and makes the hook again if it is lost. |
| `src/service/schedule.py` | Decides whether protection should be on at a given time. |
| `src/service/settings.py` | Loads, repairs, saves and takes over old settings. |
| `src/service/history.py` | Reads, filters, exports and clears the log. |
| `src/service/typing_tests.py`, `self_check.py` | The tests, their PASS or FAIL rules and the report. |
| `src/service/startup.py`, `single_instance.py` | Start with Windows, and only one app at a time. |
| `src/service/appearance.py` | Light or dark: the choice in Settings, or else what Windows says in the registry. |
| `src/ui/` | One file per page, plus the icons, tray, questions and warning window. |
| `src/ui/palette.py` | Every colour by name, once for light and once for dark. |
| `src/ui/theme.py` | Makes the widgets and switches all of them to the other theme. |
| `src/ui/title_bar.py` | Asks Windows for a dark title bar. |

## Decisions

- **plain tkinter, not customtkinter.** Flat colours and our own switch pictures already give a modern look. customtkinter would add another library and more megabytes for rounded corners.
- **Widgets know names, not colours.** A button remembers "danger", not a red. To switch the theme, the app goes through all widgets once and looks each name up in the other palette. No restart, and Tk draws only at the end, so nothing flickers.
- **No extra timer for the Windows theme.** The existing repeating timer also looks at the registry every 2 seconds.
- **Protection controls are mouse only.** Otherwise a BadUSB device could press Stop with Tab and Space.
- **Our own keyboard hook, not pynput.** pynput's callback also works out which key it was, hides a refused hook and cannot be asked whether it still lives. Ours reads only the time and one answer. The command line version still uses pynput.
- **Only presses are stopped, never releases.** A Shift key that was down before the block would otherwise stay pressed for every program.
- **The time limit is checked inside the hook.** The keyboard comes back on time even if the rest of the app hangs.
- **The hook is asked, not trusted.** Windows removes a slow hook without telling anyone. After unlocking, after sleep and now and then, the app presses a key that does not exist and checks that the hook hears it. The hook swallows that key.
- **The gate opens as soon as the PC is locked.** So the password can be typed, whatever else happens.
- **Tests go through the real keyboard path.** They press real keys, so a PASS covers Windows, the hook, the features and the model. Before every key, the test checks that its own box still has the focus.
