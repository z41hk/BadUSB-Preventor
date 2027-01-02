# Architecture

The app has three layers. The window only shows things and passes clicks on. The service layer does the work and never imports tkinter, so it can be tested without a screen. The detection code underneath is the same code the command line version and the training use.

```mermaid
flowchart TB
    subgraph UI["Window: src/ui (main thread)"]
        PAGES[Six pages]
        WARN[Warning window]
        TRAY[Tray icon<br/>own thread]
    end
    subgraph SERVICE["Service layer: src/service (no tkinter)"]
        GUARD[Guard<br/>controller]
        SCHED[Schedule engine]
        TESTS[Typing tests<br/>and self-check]
        STORE[Settings store]
        HIST[History reader]
        KEYS[Keyboard thread]
    end
    subgraph CORE["Detection: unchanged model"]
        COLLECT[WindowCollector<br/>21 key presses]
        FEAT[8 timing features]
        TREE{Decision tree}
    end
    HOOK([Windows keyboard hook]) -->|times only,<br/>key thrown away| KEYS
    KEYS --> GUARD
    GUARD --> COLLECT --> FEAT --> TREE -->|verdict| GUARD
    PAGES -->|start, stop, change settings| GUARD
    GUARD -->|thread-safe queue| PAGES
    GUARD --> WARN
    TRAY -->|thread-safe queue| PAGES
    SCHED -->|on or off now?| GUARD
    TESTS <--> GUARD
    GUARD --> LOG[("badusb_guard_log.csv<br/>time, verdict, confidence, reason")]
    LOG --> HIST --> PAGES
    STORE <--> JSON[("settings.json")]
    GUARD <--> STORE
```

Both files are in `%APPDATA%\BadUSBGuard`.

## What runs where

| Thread | Job | File |
|---|---|---|
| Main | Draws the window. Looks in the queues 10 times a second. | `src/ui/app.py` |
| Keyboard | Gets press and release times and runs the model. Exists only while protection or a test is on. | `src/service/keyboard.py` |
| Schedule | Checks the clock twice a second. | `src/service/guard.py` |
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
| `src/service/schedule.py` | Decides whether protection should be on at a given time. |
| `src/service/settings.py` | Loads, repairs, saves and takes over old settings. |
| `src/service/history.py` | Reads, filters, exports and clears the log. |
| `src/service/typing_tests.py`, `self_check.py` | The tests, their PASS or FAIL rules and the report. |
| `src/service/startup.py`, `single_instance.py` | Start with Windows, and only one app at a time. |
| `src/ui/` | One file per page, plus the theme, icons, tray and warning window. |

## Decisions

- **plain tkinter, not customtkinter.** Flat colours and our own switch pictures already give a modern look. customtkinter would add another library and more megabytes for rounded corners.
- **The app checks that the keyboard hook really exists.** pynput does not report it when Windows refuses the hook. Without this check the app could say "Protected" and hear nothing.
- **Tests go through the real keyboard path.** They press real keys, so a PASS covers Windows, the hook, the features and the model. Before every key, the test checks that its own box still has the focus.
