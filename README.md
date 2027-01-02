# BadUSB Guard

BadUSB Guard warns you when a "keyboard" types like a machine, and blocks it.

A BadUSB or Rubber Ducky device looks like a USB stick, but tells the computer it is a keyboard and types commands at machine speed. BadUSB Guard is a Windows app that watches the **timing** of typing. A small machine learning model decides whether a HUMAN typed it or whether it was AUTOMATED. If it looks automated, the app shows a warning and blocks the keyboard until you lock and unlock the PC.

It never looks at which keys you press.

University project for BAXI 1113 Artificial Intelligence, Cluster 2: AI for Cybersecurity.

## Features

Version 2.1.0 is a normal Windows app with a window and a tray icon. You do not need PowerShell. What is new is in the [changelog](CHANGELOG.md).

- **Live protection** with a clear status, counters and the latest verdicts
- **A reason for every warning**, such as "keys released too quickly"
- **Keyboard lockdown** after a detection, with several [ways to get the keyboard back](#keyboard-lockdown-safety)
- **Schedule** for protection times and a daily self-check
- **Tests inside the app**, with a report you can export, and a safe 5-second Lockdown demo
- **History** of detections with filters and export
- **Settings** for the response, lockdown, sensitivity, start with Windows and the tray
- **Light and dark theme** that follows Windows, or your own choice
- **Private**: only key timings are used, and nothing you type is stored or sent
- **Command line version** for scripts and demos

## Screenshots

<!-- Replace each picture with a screenshot from a real Windows PC. Keep the same file names. -->
*These pictures are placeholders. They were made on a Linux test screen with sample data, so the window looks a little different on Windows.*

| | Light | Dark |
|---|---|---|
| **Dashboard** | ![Dashboard with a green Protected card, light](docs/ui-dashboard.png) | ![Dashboard with a green Protected card, dark](docs/ui-dashboard-dark.png) |
| **Test page** | ![Test page with results, light](docs/ui-test.png) | ![Test page with results, dark](docs/ui-test-dark.png) |
| **History** | ![History page with a table of detections, light](docs/ui-history.png) | ![History page with a table of detections, dark](docs/ui-history-dark.png) |
| **Settings** | ![Settings page, light](docs/ui-settings.png) | ![Settings page, dark](docs/ui-settings-dark.png) |
| **Schedule** | ![Schedule page with chosen times, light](docs/ui-schedule.png) | ![Schedule page with chosen times, dark](docs/ui-schedule-dark.png) |
| **Warning popup** | ![Warning window with a red header and a Lock button, light](docs/ui-warning.png) | ![Warning window with a red header and a Lock button, dark](docs/ui-warning-dark.png) |
| **Keyboard blocked** | ![Dashboard with a red Keyboard blocked card, light](docs/ui-blocked.png) | ![Dashboard with a red Keyboard blocked card, dark](docs/ui-blocked-dark.png) |

## Demo of the command line version

Screenshots from a real Windows PC with version 1.0.0, cropped to the relevant part. The typing comes from `tools/type_like_script.py`, which types one harmless sentence at machine speed.

**1. Start the program.**

![BadUSB Guard starting in PowerShell](docs/demo-1-start.png)

**2. A script types into Notepad, and the warning appears.**

![Warning window with the reason "keys released too quickly" and 100% confidence](docs/demo-2-warning.png)

**3. The console shows each detection.** This run was before a small fix to a console error that appeared when the warning was closed.

![Console with three AUTOMATED lines](docs/demo-3-console.png)

## Privacy

- The program uses **only the times** at which keys are pressed and released. It never records which keys they were. In the app, the keyboard hook (`src/service/keyboard_hook.py`) does not read which key it was. In the command line version, `on_press` and `on_release` (`src/monitor.py`) ignore the key and keep the time.
- Timings stay in memory and are thrown away after each check. **Keystrokes and timings are never written to disk.**
- The log file holds five things per detection: time, verdict, confidence, a short reason such as "keys released too quickly", and what the program did, such as "keyboard blocked".
- If the app has a problem, it notes the time, the error and the place in the code in `errors.log`. Nothing about typing.
- Nothing is sent over the network.

## How it works

```mermaid
flowchart LR
    A[Key press and<br/>release times] --> B[Window of<br/>21 key presses]
    B --> C[8 timing<br/>features]
    C --> D{Decision tree}
    D -->|HUMAN| E[Do nothing]
    D -->|AUTOMATED, at least<br/>80% confidence| F[Log it, warn, block the<br/>keyboard or lock the PC]
```

| Feature | Meaning |
|---|---|
| `mean_delay_ms` | average time from one key press to the next |
| `std_delay_ms` | how much those delays vary (standard deviation) |
| `min_delay_ms`, `max_delay_ms` | shortest and longest delay |
| `mean_hold_ms` | average time a key is held down |
| `keys_per_second` | typing speed |
| `burst_length` | most keys in a row with less than 50 ms between them |
| `delay_cv` | how uneven the rhythm is: the variation divided by the average delay (coefficient of variation) |

The app is built in layers: the window, a service layer without any window code, and the detection code. [`docs/architecture.md`](docs/architecture.md) has the full diagram.

Training and live monitoring use the same function, `extract_features()` in `src/features.py`.

**Why a decision tree?** It is a short list of yes/no questions, so every warning can be explained. KNN is trained as a comparison.

## Install and run

**The exe.** Download `badusb-guard-windows.zip` from the [Releases page](https://github.com/z41hk/BadUSB-Preventor/releases), unzip it and double-click `badusb-guard.exe`. The app opens with protection on. Closing the window keeps it running in the tray. To quit, use Quit in the menu or right-click the shield.

> **Windows and antivirus warnings.** The exe is not signed with a paid certificate, so SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**. Antivirus software may also flag it, because a program that listens to the keyboard looks suspicious. Only download it from this repository. You can read the code and build the exe yourself.

**From source.** Install Python 3.13, then in this folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python badusb_guard_app.py     the app with a window
python badusb_guard.py         the command line version
```

### Keyboard lockdown safety

When automated typing is detected, the app blocks every key press in Windows and shows a warning that you use with the mouse. Click **Lock this PC** and sign in again. Unlocking proves that a person is there, so the keyboard works again. Protection stays on and can warn and block again at once.

You can never be locked out:

| Way out | What to do |
|---|---|
| Lock and unlock | Click "Lock this PC" in the warning or on the Dashboard, then sign in. Typing works on the Windows sign-in screen. |
| Time limit | Wait. The block ends by itself after 10 minutes. You can choose 1 to 60 minutes, or "Until unlock". |
| Tray menu | Right-click the shield near the clock and choose "Unblock keyboard now". |
| Quit | Click Quit, or end the app in Task Manager. Windows removes the block together with the program, also after a crash. |
| Ctrl+Alt+Delete | Always works. Windows handles it before any program, so no normal program can block it. |

Settings: "Block keyboard when automated typing is detected" is on, and "Allow Ignore to release the block" is off. If you allow it, Ignore needs a second click. With "Only add it to History" nothing is blocked. **Lockdown demo** on the Test page blocks the keyboard for 5 seconds, so you can show it safely.

If you turn the block off, the warning comes at most once every 3 seconds. A detection inside those 3 seconds is not lost: its warning appears as soon as they are over.

The app uses its own small Windows keyboard hook for this (`src/service/keyboard_hook.py`). It only notes the time and answers "let it through" or "stop it". A watchdog checks that the hook is still alive after unlocking, after sleep and about every 30 seconds while you use the PC. If Windows dropped it, the Dashboard shows "Protection interrupted, restarting..." until it works again.

### Light and dark

**Settings > Appearance** has three choices: Light, Dark and Use Windows setting, which is the default. With the default, the app also changes when you change Windows, within about 2 seconds. Your choice is saved.

All colours are in one file, [`src/ui/palette.py`](src/ui/palette.py), once for light and once for dark. Tests check that no other window file holds a colour and that all text is easy to read (WCAG AA). The "Save as" window belongs to Windows and has its own colours.

Harmless controls, such as the menu, can be used with Tab and Space. Everything that stops or weakens the protection is mouse only, so that a fake keyboard cannot use it.

### Schedule

BadUSB Guard watches typing live. It has no files to scan, so there is no "scheduled scan". You can schedule two other things:

- **Protection times.** *Always on*, *Only at chosen times* (days plus start and end), or *Off*, where only the Start and Stop buttons decide. A window that ends earlier than it starts, such as 22:00 to 06:00, runs until the next morning and belongs to the day it starts.
- **A daily self-check.** It runs 80 built-in generated samples through the model and reports PASS or FAIL. It checks the model, not the keyboard. If the app was closed at the chosen time, the check runs when it opens later that day.

The Start and Stop buttons overrule the schedule until its next change. The schedule runs inside the app, so the app must be running, for example in the tray. It needs no admin rights and does not use the Windows Task Scheduler.

### Test page

| Test | What happens | Expected |
|---|---|---|
| Automated typing | the app types a sentence at 10 ms per key | AUTOMATED |
| Harder attack | the same sentence with random delays of 90 to 290 ms and 70 ms key holds | AUTOMATED, but **often missed** |
| Held key | you hold Backspace for 5 seconds | no warning |
| Normal human typing | you type freely, then click Finish | HUMAN |

The automated tests press real keys, so they check the whole path from Windows to the model. They only type into the app's own test box and stop as soon as it loses the focus. Tests never block the keyboard, never lock the PC and are not added to History. The result says if the keyboard would have been blocked.

**A FAIL on the harder attack is honest, not a bug.** With these delays and the standard sensitivity, a calculation with 2,000 generated runs caught about 4 in 10. Higher sensitivity catches more of them.

### Sensitivity

The levels change how sure the model must be before it warns. The model itself stays the same. Measured with the saved model on the 15 people kept out of its training:

| Level | Warns from | `random-delay` caught | False alarms on humans |
|---|---|---|---|
| Low | 99% | 54.4% | 0.0% |
| Standard | 80% | 77.1% | 0.1% |
| High | 50% | 82.4% | 0.7% |

### Where the app keeps its files

`%APPDATA%\BadUSBGuard` holds `settings.json`, `badusb_guard_log.csv` and, only after a problem, `errors.log`. Damaged settings go back to their defaults, and the app tells you.

### Command line

The command line version still works as before, from source or with the exe. It warns or locks, but it does not block the keyboard:

```
python badusb_guard.py                       watch the keyboard in the terminal
python badusb_guard.py --simulate            classify generated samples
python badusb_guard.py --simulate --popup    also show the warning window
python badusb_guard.py --simulate --seed 1   the same samples every time

.\badusb-guard.exe --cli                     opens its own console window
.\badusb-guard.exe --simulate | Out-Host     Out-Host makes PowerShell wait for it
```

The `demo-human` samples in this mode are generated too. They are not real typing and were not used for training.

### Settings of the command line version (`config.json`)

The app has its own Settings page. On its first start it takes over the `config.json` and log that are next to the exe.

| Setting | Default | Meaning |
|---|---|---|
| `response` | `"popup"` | `"popup"`, `"lock"`, `"popup_and_lock"` or `"log_only"` |
| `min_confidence` | `0.8` | ignore detections less certain than this |
| `check_whole_burst` | `true` | keep checking every 21 keys; `false` checks only the first 21 of each burst |
| `alert_cooldown_seconds` | `10` | wait this long before responding again |
| `log_file` | `"badusb_guard_log.csv"` | log file of the command line version, next to the program |
| `log_human_verdicts` | `false` | also log windows that were not a detection |

## Train the model

```
python -m training.download_data
python -m training.train
```

The first command downloads the human data. The second creates the synthetic automated data, trains both models, prints the scores, and saves the charts in `results/` and the model in `models/`. To repeat the comparison of features and tree depths, run `python -m training.compare_features`. `training/train_notebook.ipynb` runs the same steps with explanations.

**Human data:** the [CMU Keystroke Dynamics Benchmark](https://www.cs.cmu.edu/~keystroke/) ([author's page](https://roymaxion.github.io/projects/keystroke-benchmark/benchmark-data-set.html)), from Killourhy and Maxion, "Comparing Anomaly Detectors for Keystroke Dynamics", DSN 2009. It is not included in this repository.

**Automated data:** generated by `training/data_generator.py`. It contains timing numbers only, no commands or payloads. Every window draws its own speed, range, noise and pauses, so the tree cannot simply memorise one limit of the generator.

## Results

**Main result: tested by person.** The 51 people are cut into 5 groups. Each group is tested by a model trained only on the other 4, so nobody is ever tested by a model that has seen them. Full output: [`results/report.txt`](results/report.txt).

| Tested by person (main result) | Accuracy | Precision | Recall | F1 | False alarms on humans |
|---|---|---|---|---|---|
| Decision tree (depth 3) | 95.3% | 96.6% | 94.0% | 95.3% | 3.3% |
| KNN (k = 5) | 96.0% | 96.1% | 95.9% | 96.0% | 3.9% |

| Random split (for comparison) | Accuracy | Precision | Recall | F1 | False alarms on humans |
|---|---|---|---|---|---|
| Decision tree (depth 3) | 96.1% | 98.4% | 93.7% | 96.0% | 1.6% |
| KNN (k = 5) | 97.6% | 99.2% | 96.1% | 97.6% | 0.8% |

**Why the random split looks better.** It puts windows of the same person in both training and test, so the model is partly tested on typing habits it already knows. False alarms show it best: they double for the tree and are almost five times higher for KNN when the people are new.

| Automated windows caught, by person | `fixed` | `bursty` | `random-delay` |
|---|---|---|---|
| Decision tree | 100% | 100% | 81.9% |
| KNN | 100% | 100% | 87.6% |

**The saved model** was trained without 15 of the 51 people. On those 15, the tree scores 96.7% accuracy and KNN 97.1%. This is higher than the main result because this group happens to be easy. Results for the 5 groups range from 93.5% to 96.2% for the tree, which is why the 5-group average is the main result.

**Hard test (a), an attack it was not trained on:** without `random-delay` in training, the tree catches 52.5% of it and KNN 2.3%. Do not rely on the 52.5%: with other random seeds the same tree catches anything from 0.5% to 52.5%, depending on which first question it happens to pick.

**Hard test (b), the 5 fastest typists, left out of training:** the tree wrongly calls 14.7% of their windows automated, and KNN 9.2%.

With the 80% confidence limit of the live program, the saved tree raises an alert on 0.1% of windows from its 15 unseen people and on 77.1% of `random-delay` windows. For the 5 fastest typists, it is 12.8%.

![Confusion matrix](results/confusion_matrix.png)
![Decision tree](results/decision_tree.png)

## How the model was improved

These changes were made for v1.0.0. Newer versions use the same model.

All rows are the decision tree, tested by person.

| Step | Accuracy | False alarms | `random-delay` caught |
|---|---|---|---|
| 1. Same model as before, tested by person | 93.3% | 5.0% | 74.5% |
| 2. Generator that is harder to memorise | 93.6% | 5.4% | 75.9% |
| 3. New feature `delay_cv`, depth 3 instead of 4 | 95.3% | 3.3% | 81.9% |

1. **Testing by person.** Before this change, the random split gave the tree 93.2% and KNN 96.1%. Tested by person, the same models scored 93.3% and 94.8%. KNN dropped because it compares with stored examples, so it gained from knowing the people. The small tree did not drop, because 4 questions are too few to remember a person.
2. **Harder generator.** The old tree had learned a limit of 438.6 ms, close to the longest random delay the generator could make (450 ms). Now every window has its own ranges, some releases arrive late, and random delays come in two shapes.
3. **One new feature.** `delay_cv` asks whether the rhythm is too even, whatever the typing speed. It improved detection and false alarms together, and the tree became smaller.

**What we tried and did not keep** ([`results/feature_comparison.txt`](results/feature_comparison.txt), chosen using only the training people):

- **A deeper tree.** Depth 5 catches 83.8% instead of 81.9% of `random-delay`, but with more false alarms and 7 final boxes to explain instead of 5. Not worth it.
- **Hold-time variation.** Almost no gain once `delay_cv` is there.
- **Delay autocorrelation.** It measures the order of the keys in the CMU password. Shuffle the same delays and the human value changes from 0.13 to -0.06.
- **Delay skew.** It raised the score to 87.6%, but only by recognising the shape of our own generator. On a new attacker with human-shaped delays it caught 17.2%, less than the 19.6% without it.

## Limitations

- **Some keys always get through.** The model needs 21 key presses to decide, so those have already been typed when the app reacts. A short attack can be over by then.
- **The block is for all keyboards.** Windows does not tell a normal program which keyboard a blocked key came from. Blocking only the bad device needs a driver.
- **A false alarm costs more now.** If a very fast typist is taken for a script, the keyboard stops until the PC is locked and unlocked. Hard test (b) in the results shows how often this can happen. You can choose the Low sensitivity or turn the block off.
- **Mimicry.** An attacker who copies human timing well can get past it. An attacker with human-shaped random delays and faked key-hold times was caught only about 20% of the time in our check.
- **Most of the remaining misses are one kind of attack:** random delays with faked key-hold times. Attackers who release keys as fast as a normal script are still caught.
- **Fast typists** get more false alarms, as hard test (b) shows.
- **Human data is one fixed password** typed by 51 people. Normal typing of sentences is different, so real-world scores will differ.
- **Automated data is simulated.** It is more varied now, but it is still our own idea of an attack. It has not been tested with a real BadUSB device.
- **The features were chosen with 36 of the 51 people.** The 5-group result includes those people, so it may be slightly optimistic. The 15 others were not used for any choice.
- **Other software also types automatically.** Password managers, text expanders and barcode scanners can trigger a warning.
- **Windows protects some programs.** Unless BadUSB Guard runs as administrator, it may not see or block typing into administrator windows.
- **Antivirus and SmartScreen may warn about it.** The exe is not signed, and keyboard hooks and PyInstaller exes both look suspicious to antivirus software. The source code is here to check, and you can build the exe yourself.

## Test on Windows

Follow the [Windows manual test checklist](docs/windows-test-checklist.md). It covers the app, the tray, the schedule, the lock and the command line.

**Tested on a real Windows PC.**

- **1 January 2027, version 1.0.0:** the script typed into Notepad, the warning window appeared, and the console showed the AUTOMATED lines.
- **2 January 2027, the app of version 2.0.0:** the keyboard lockdown, the warning popup, the tray, locking and unlocking, and the Test page passed the manual tests.
- **Version 2.1.0** changed only the look. Dark title bars, tray icons, the live switch and display scaling still need the checklist on a real PC.

On every push, GitHub's Windows machine also checks with real key presses that the hook hears keys, blocks them, and lets go when the time is over or the app is killed.

Unit tests: `python -m pytest`. Tests that open a real window are skipped on GitHub Actions, because Tk does not start reliably there.

## Build the exe

GitHub Actions builds it on every push (Actions tab, newest run, Artifacts). Pushing a version tag such as `v2.1.0` also creates a Release with the zip, the exe, their SHA-256 checksums and the text of [`RELEASE_NOTES.md`](RELEASE_NOTES.md). Change the version in `src/version.py` first; the tests name every other file that must match. To build it yourself on Windows:

```
pyinstaller --onefile --noconsole --name badusb-guard --icon assets/icon.ico --version-file packaging/version_info.txt --add-data "models/badusb_model.joblib:models" --add-data "results/report.txt:results" --add-data "assets/icon.ico:assets" --exclude-module pandas --exclude-module matplotlib badusb_guard_app.py
```

The result is `dist\badusb-guard.exe`. `dist\badusb-guard.exe --selftest | Out-Host` checks that everything is inside. Copy `config.json` next to it if you use `--cli`.

## Ethical use

This is a defensive tool for learning. Only run and test it on your own computer, or where you have clear permission. This repository contains no attack payloads.

## License

[MIT](LICENSE). The CMU dataset has its own terms and is not part of this repository.
