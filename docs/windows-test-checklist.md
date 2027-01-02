# Windows manual test checklist

Automatic tests cannot press keys in a real window, see the tray or lock a PC. Do these on your own Windows PC with the exe from `badusb-guard-windows.zip`. It takes about 20 minutes. Write PASS or FAIL next to each one.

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

## Real detection and lock

From a terminal in the repository folder, run `python tools/type_like_script.py` and click inside an empty Notepad window. Wait 10 seconds between tries.

- [ ] A warning window and a tray notification appear. Close it once with **Ignore** and once with **X**.
- [ ] **Lock this PC** in the warning locks Windows.
- [ ] Settings > **Show a warning**: the warning has no Lock button.
- [ ] Settings > **Lock the PC automatically**: save your work, then run the script. Windows locks by itself, and the warning is waiting after you sign in. Set the choice back afterwards.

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

- [ ] The detections from above are listed with time, verdict, confidence and reason. Try each filter.
- [ ] **Export** and open the CSV file.
- [ ] Open `%APPDATA%\BadUSBGuard\badusb_guard_log.csv`. It holds only time, verdict, confidence and reason.
- [ ] **Clear history** asks first. "No" keeps everything, "Yes" empties the table.

## Command line

- [ ] `.\badusb-guard.exe --simulate | Out-Host` prints the demo in the terminal.
- [ ] `.\badusb-guard.exe --cli` opens a console window that shows verdicts. Ctrl+C stops it.

## Results

| Date | Windows version | Tester | Passed | Problems |
|---|---|---|---|---|
| | | | | |
