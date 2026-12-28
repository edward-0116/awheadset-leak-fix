# Fixing the `AWHeadsetService.exe` memory leak

An unofficial patch for the memory and handle leak in Alienware's AW988 headset service
(`AWHeadsetService.exe`, built by Nahimic / A-Volute).

**This is not affiliated with or endorsed by Dell, Alienware or Nahimic. Use it at your own risk.**
The repository contains no vendor files: the script patches your own copy. Your software licence
may restrict modifying the program.

## Background

I found this leak while using an **Alienware Wireless Gaming Headset AW988**.

As far as I know, this headset stays on Alienware Command Center 5.x and cannot move to the latest
Command Center, so it keeps using this older headset service. The same may apply to other older
Alienware headsets. Newer Alienware software might already have fixed the leak.

I have only seen and tested the problem with the AW988. I have not checked other headsets or the
newer Command Center.

## Symptom

`AWHeadsetService.exe` grows without limit. On the affected machine it had reached about
132,000 handles and 2.9 GB of private memory.

## Affected build

| | |
|---|---|
| File | `C:\Windows\System32\AWHeadsetService.exe` |
| File version | 2.2.104.63654 (May 2020) |
| SHA-256 | `1bd4bfe4baca562955e62b39f656d13e16f4c53859e3061b1eefb51ff3004c6a` |
| Tested on | Windows 11 Pro, build 26300 |

The script refuses to patch any other build.

## Result

Measured with the headset **not connected**:

| | Original | Patched |
|---|---|---|
| Private memory | 2.9 GB and growing | about 7 MB, flat |
| Handles | about 132,000 and growing | about 565, flat |

Measured with the headset **connected**, about an hour after patching:

- The headset configuration was still available.
- The large leak did not return. Private memory was 8.4 to 8.9 MB before tracing tools were attached.
- A much smaller handle leak remains. See [Known remaining issue](#known-remaining-issue).

These are short measurements, not a multi-day test.

## Known remaining issue

With the headset connected, registry key handles can still build up, mainly when the headset is
disconnected and reconnected. **This patch does not fix it.** The effect is small.

- In a controlled test, unplugging and replugging the headset added 25 key handles. A Frida trace
  recorded exactly 25 unclosed ones, all opened by the Windows audio library (`MMDevApi.dll`) on
  behalf of `AudioDeviceAPIDaemonModule.dll`, a module loaded into the service. These are device
  property keys under `MMDevices`.
- The module is a separate file, which this patch does not modify. Which of its calls fails to
  release the keys was not investigated.
- Handles also built up under `HKLM\SOFTWARE\Nahimic\AWHeadset\NahimicSettings` in an earlier
  stretch (the total rose from 975 to 1,370 in about 13 minutes while the headset was being
  reconnected). The code responsible for those was not identified.

For scale, the original leak reached about 132,000 handles. Restarting the service or the computer
releases them.

## Root cause

A 5-second timer checks that the headset software is running:

1. For each product it asks Task Scheduler whether the helper tasks are running.
2. The 32-bit helper, `AWHeadsetSvc32.exe` (task `AWHeadsetTask32`), exits shortly after launch
   with exit code 0. The check reports "not running" (return value 16).
3. The service treats that as a failure, clears its "started" flags and repeats the **whole
   product startup**, although that startup returns success every time.
4. The startup path leaks, so every repeat loses more memory and handles.

Why the 32-bit helper exits on this machine was not investigated.

## What the patch changes

Addresses are relative virtual addresses (RVAs) in the original file.

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | `0x23f94` | Watchdog requires the 32-bit helper to stay running, so startup repeats every 5 s | Treat that one check as passed (5 bytes: `xor eax,eax` + 3 `nop`) |
| 2 | `0x47d1c` | `HKLM\SOFTWARE\Nahimic` is opened and never closed (11 times per tick) | `RegCloseKey` after reading the value |
| 3 | `0x24528`, `0x2459a` | `SetupDiGetClassDevsW` without `SetupDiDestroyDeviceInfoList` | Destroy the list on both exits from the loop |
| 4 | `0x39f43`, `0x3a123` | Signature check never releases the certificate store, message handle, signer buffer or certificate | `CertCloseStore`, `CryptMsgClose`, `LocalFree`, `CertFreeCertificateContext` |

Fix 1 stops the repetition and is the important one. Fixes 2 to 4 remove leaks that still occur
each time startup legitimately runs. Fix 1 was added last and has not been tested on its own.

The extra code goes in a new section, `.awfix`. The original digital signature is removed because
it can no longer be valid.

## How to apply

No programming knowledge is needed. You type a few commands, one line at a time, pressing Enter
after each. You need Windows, an internet connection and an administrator account.

### 1. Check that this patch is for you

Open **PowerShell** (press the Windows key, type `powershell`, press Enter) and run:

```powershell
(Get-FileHash C:\Windows\System32\AWHeadsetService.exe).Hash
```

It must show `1BD4BFE4BACA562955E62B39F656D13E16F4C53859E3061B1EEFB51FF3004C6A`. If it shows
anything else, or says the file does not exist, stop here: this patch will not work on your version.

### 2. Download this project

On the project's GitHub page, click the green **Code** button, then **Download ZIP**. Right-click
the downloaded file, choose **Extract All** and extract it to a folder you will keep, because your
backup of the original program will be stored there.

### 3. Install Python

In PowerShell, run:

```powershell
winget install -e --id Python.Python.3.14
```

If `winget` is not recognised, download the Windows installer from
<https://www.python.org/downloads/windows/> instead, run it and tick **Add python.exe to PATH**.

**Close PowerShell and open it again**, then check that Python is installed:

```powershell
py --version
```

It should print a version number such as `Python 3.14.x`.
The steps have been used successfully with Python 3.13 and 3.14.

### 4. Open PowerShell in the project folder

In File Explorer, open the extracted folder, the one that contains `patch_awheadset.py`.
Right-click an empty space and choose **Open in Terminal**.

### 5. Create an environment and install `pefile`

A virtual environment keeps the add-on this project needs inside the project folder, away from the
rest of your computer.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install pefile
```

The second command should end with `Successfully installed pefile-...`.

### 6. Create the patched file

```powershell
.\.venv\Scripts\python.exe patch_awheadset.py
```

This does not change anything in Windows yet. It puts two files in the project folder:
`AWHeadsetService.original.exe` (your backup, **do not delete it**) and
`AWHeadsetService.patched.exe`.

### 7. Install the patched file

This step needs administrator rights. Press the Windows key, type `powershell`, choose
**Run as administrator** and click **Yes**. Go to the project folder (replace the example path with
yours; File Explorer's address bar shows it):

```powershell
cd "C:\Users\YourName\Downloads\awheadset-leak-fix"
powershell -ExecutionPolicy Bypass -File .\swap.ps1 patched
```

Wait about a minute. `OK: patched version is running` means it worked.

`swap.ps1` stops the service, ends leftover copies, replaces the file and starts the service. If
the service does not stay running for 30 seconds, it puts the original back. The log is `swap.log`.

### 8. Check the result

Open Task Manager, go to the **Details** tab and find `AWHeadsetService.exe`. Its memory should
stay at a few MB instead of growing. Then check that your headset still works.

### To undo

Double-click `RESTORE-original.cmd` in the project folder and click **Yes**.
Keep `AWHeadsetService.original.exe`; it is your only backup.

## Caveats

- **Unsigned file.** Smart App Control reported as on and still allowed the patched file on the test
  machine. It may be blocked elsewhere. `swap.ps1` should then roll back, but that path has not
  been exercised.
- **Limited testing with the headset connected.** Check sound, effects and settings after patching.
- **The 32-bit helper is no longer monitored.** If it is needed and crashes, the service will not
  restart it. The 64-bit helper is still monitored.
- **Updates** from Dell or Windows may restore the original file.
- **Restoring the original** (`swap.ps1 original`) uses the same code as installing, but was not
  run separately to completion.
- **Simpler alternative:** if you do not use the software's features, disable the service or
  uninstall it instead of patching:
  `Stop-Service AWHeadsetService -Force; Set-Service AWHeadsetService -StartupType Disabled`

## Made by vibe coding

I vibe coded this with [Claude Code](https://claude.com/claude-code), using Claude Sonnet 5.6. I
described the problem in plain language, set the direction (back up first, keep tracing until the
leak stops), approved the administrator prompts and tested the headset. The AI did the analysis and
disassembly, and wrote the patch, the scripts and this write-up.

The patch has not had an independent expert review. Read the code and the caveats before you run it.

## Methodology and tech stack

The approach was: measure, find the leaking resource, trace it to the code, patch a copy, measure
again, and repeat until the growth stopped. The original file was backed up before anything changed.

| Purpose | Tool |
|---|---|
| Count and name open handles | Python `ctypes` with the Windows calls `NtQuerySystemInformation`, `DuplicateHandle` and `NtQueryObject` |
| Read the program's machine code | `pefile` and `capstone` |
| Trace allocations and handles not released | [Frida](https://frida.re) |
| Modify the program | Python and `pefile`: a binary patch with a new `.awfix` section |
| Install and roll back | PowerShell (`swap.ps1`) and a batch file (`RESTORE-original.cmd`) |
| Version control | Git |

To apply the patch you only need Python and `pefile`. The other analysis tools are not required.
The steps of the investigation are below.

## How it was found

1. **Measure.** The service's memory kept growing, and its handle count was far out of proportion
   to 19 threads. `tools/handles.py PID 90` counts handles by type without administrator rights.
   Keys, events and mutexes were rising in a burst every 5 seconds.
2. **Name the handles** (elevated): `DuplicateHandle` + `NtQueryObject`. Most were the same
   registry key, `HKLM\SOFTWARE\Nahimic`.
3. **Disassemble** with `pefile` + `capstone`. The program logs its own function names, which
   labels much of the code. This showed the 5-second timer and the missing device list cleanup.
4. **Reproduce.** Calling the same SetupAPI function without cleanup in a test process leaked
   exactly 2 events and 2 mutexes per call, matching part of the service's growth.
5. **First patch (fixes 2 and 3).** Handle growth fell, but memory still rose about 5.5 MB a
   minute. Fixing handles is not the same as fixing memory.
6. **Look inside the heap** (elevated, read-only). It was full of thousands of copies of
   code-signing certificates, which led to fix 4. Growth fell to about 1.5 MB a minute.
7. **Trace allocations** with [Frida](https://frida.re): hook the heap and handle functions, and
   report what is still unreleased, grouped by call stack. Almost everything led back to one chain:
   timer → `StartModules` → `CModulesLauncher::Start`.
8. **Ask why it runs at all.** Probing the live service showed nothing had changed between ticks,
   startup succeeded, and then the task check cleared the "started" flag. That gave fix 1.

The lesson: after fixing several real leaks, the breakthrough was asking why the leaking code was
running every 5 seconds.

## Problems met along the way

- **Stopping the leaking service spawned hundreds of copies of itself**, which locked the file and
  made the first install and its rollback both fail. `swap.ps1` now ends the leftover copies.
- **The original program crashed while being stopped** (`0xc0000409`, offset `0x5ca01`), as did the
  first patched version. This was seen twice and not investigated.
