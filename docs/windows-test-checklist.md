# Windows manual test checklist

Automatic tests cannot press keys in a real window, see the tray or lock a PC. Do these on your own Windows PC with the exe from `badusb-guard-windows.zip`. It takes about 40 minutes. Write PASS or FAIL next to each one.

Quit any older BadUSB Guard first.

## Start and stop

- [ ] Double-click `badusb-guard.exe`. If SmartScreen appears, click "More info", then "Run anyway". The app opens with **no black console window**.
- [ ] The Dashboard shows a green **Protected** within a few seconds.
- [ ] Type a few sentences in Notepad. HUMAN lines appear under Live activity, and "Windows analysed" goes up.
- [ ] Click **Stop protection**. The card says **Protection off**, and typing in Notepad adds no new lines. Click **Start protection** again.
- [ ] Start the exe a second time. No second app opens, and the first window comes to the front.
- [ ] Make the window smaller and larger. Nothing important is cut off.

## Test page

- [ ] **Automated typing**: click Run and do not touch anything. Expect PASS with about 100% confidence.
- [ ] **Harder attack**: run it 3 times. It is often missed, so FAIL is a normal result here. Write down how many were caught.
- [ ] **Held key**: hold Backspace for 5 seconds, then let go. Expect PASS.
- [ ] **Normal human typing**: type three or four sentences, then click Finish. Expect PASS.
- [ ] Start **Harder attack** and quickly click on another window. Expect NOT FINISHED, and nothing typed in the other window.
- [ ] **Run all tests**, then **Export report** once as text and once as CSV. Open both files.
- [ ] No warning appeared, the PC did not lock, and History has no lines from these tests.

- [ ] The PASS details say "Outside a test, the keyboard would have been blocked", but the keyboard still works.

## Keyboard block

**Save your work first.** If anything goes wrong: press Ctrl+Alt+Delete, or right-click the shield near the clock and choose **Unblock keyboard now**.

"Attack" below means: open a terminal in the repository folder, run `python tools/type_like_script.py` and click inside an empty Notepad window before the countdown ends. Spamming the keyboard by hand can also work, but only if the Dashboard shows AUTOMATED without "below the warning limit".

**Start with the safe demo**

- [ ] Test page > **Lockdown demo**. A popup counts down from 5. Typing does nothing for 5 seconds, then works again. History has no new line.

**Main test, 5 rounds.** Settings as installed: block on, Ignore not allowed, 10 minutes.

- [ ] Attack. A popup appears, the Dashboard shows a red **Keyboard blocked** with a countdown, and the shield has a lock.
- [ ] Type into Notepad by hand. Nothing appears, and "Key presses stopped" goes up.
- [ ] The mouse still works everywhere.
- [ ] Click **Lock this PC** in the popup. Your password or PIN can be typed on the sign-in screen.
- [ ] After signing in, the popup is gone, the keyboard works and the Dashboard shows a green **Protected**.
- [ ] Attack again. The popup and the block come back. Do 5 rounds, and change one thing each time:
  - [ ] Round 1: lock with the button in the popup.
  - [ ] Round 2: click the X of the popup first. It must stay open and tell you to lock the PC. Then lock with the button on the Dashboard.
  - [ ] Round 3: lock with Start > your picture > Lock.
  - [ ] Round 4: press Ctrl+Alt+Delete while blocked. The Windows screen must appear. Choose **Lock** there.
  - [ ] Round 5: turn on **Allow Ignore to release the block**, attack, click **Ignore**, then **Yes, unblock the keyboard**. Turn the setting off again.

**Ways out**

- [ ] Set **Maximum block time** to 1 minute and attack. Wait. After 1 minute the keyboard works again and a message says why. Set it back to 10.
- [ ] Attack, then right-click the shield > **Unblock keyboard now**. The keyboard works at once.
- [ ] Attack, then click **Quit** in the menu of the app. The keyboard works at once. Start the app again.
- [ ] Attack, then press Ctrl+Alt+Delete, open Task Manager and end both `badusb-guard.exe` entries with the mouse. The keyboard works at once. Start the app again.

**The popup bug, with the block off**

- [ ] Turn off **Block keyboard when automated typing is detected**. Attack, then close the popup with **Ignore**. Attack again at once. The popup must come back.
- [ ] Do the same with the **X**, with **Escape** and with **Lock this PC**.
- [ ] Choose the response **Lock the PC automatically** and attack. Windows locks by itself. Set the response back and turn the block on again.

**Sleep and switching users**

- [ ] Put the PC to sleep and wake it. Within a few seconds the Dashboard shows **Protected**. Attack: popup and block appear.
- [ ] If you have a second Windows account: switch to it and back, then do the same.

## Schedule

- [ ] Choose **Only at chosen times** and add a window for today that starts in 2 minutes and ends in 4. The Dashboard shows an amber **Paused by schedule** with the next start.
- [ ] It turns green by itself at the start time and amber again at the end time.
- [ ] Add a window from 22:00 to 06:00. It is listed as "(next day)". Remove it again.
- [ ] Turn on the self-check for 2 minutes from now. The result appears at that time. **Run now** also gives PASS.
- [ ] Choose **Off**, then **Always on**. The status changes each time.

## Tray

- [ ] Click the X of the window. The shield stays near the clock (maybe behind the ^ arrow), and a notification says it is still running.
- [ ] Right-click the shield: **Open**, **Stop protection**, **Start protection** and **Pause for 15 minutes** work. The shield changes colour.
- [ ] After 15 minutes of pause, protection comes back by itself.
- [ ] **Quit** removes the shield. Task Manager shows no `badusb-guard.exe` after a few seconds.

## Settings

- [ ] Turn on **Start with Windows**, sign out and in. The app is in the tray. Turn it off and repeat: the app does not start.
- [ ] Turn on **Start minimised**, quit and start the exe. Only the shield appears.
- [ ] Change a few settings, quit and start again. They are still there.

## History

- [ ] The detections from above are listed with time, verdict, confidence, action and reason. Blocked ones say "keyboard blocked". Try each filter.
- [ ] **Export** and open the CSV file.
- [ ] Open `%APPDATA%\BadUSBGuard\badusb_guard_log.csv`. It holds only time, verdict, confidence, reason and action.
- [ ] **Clear history** asks first. "No" keeps everything, "Yes" empties the table.

## Command line

- [ ] `.\badusb-guard.exe --simulate | Out-Host` prints the demo in the terminal.
- [ ] `.\badusb-guard.exe --cli` opens a console window that shows verdicts. Ctrl+C stops it.

- [ ] Look for `%APPDATA%\BadUSBGuard\errors.log`. It should not exist. If it does, send its lines along with your results.

## Results

| Date | Windows version | Tester | Passed | Problems |
|---|---|---|---|---|
| | | | | |
