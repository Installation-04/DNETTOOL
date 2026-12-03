<p align="center">
  <img src="docs/images/dnet-diag-banner-en.png" alt="DNET Diag — DeviceNet diagnostics, straight from the PLC" width="1200">
</p>

<h1 align="center">DNET Diag</h1>

<p align="center">
  <strong>DeviceNet diagnostics for Allen-Bradley Logix controllers.</strong><br>
  Fault counters, a 20-event journal with timestamps and plain-language fix suggestions, read straight from the PLC.
</p>

<p align="center">
  <a href="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml"><img src="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/Installation-04/DNETTOOL/releases"><img src="https://img.shields.io/github/v/release/Installation-04/DNETTOOL?include_prereleases&amp;label=version&amp;color=0f5d8c" alt="Latest version, including prereleases"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0f5d8c" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Windows-x64-0f5d8c" alt="Windows x64">
  <img src="https://img.shields.io/badge/EtherNet%2FIP%20%7C%20DF1%20serial-0f5d8c" alt="EtherNet/IP and DF1 serial">
</p>

<p align="center"><strong>English</strong> · <a href="README.fr.md" lang="fr">Français</a></p>

<p align="center">
  <a href="#install-dnet-diag"><strong>Install DNET Diag</strong></a> ·
  <a href="#screenshots">Explore the app</a> ·
  <a href="docs/STANDARD.md">PLC standard guide</a> ·
  <a href="https://github.com/Installation-04/DNETTOOL/releases">Downloads</a>
</p>

When a DeviceNet node drops out, the scanner display only shows a number. DNET Diag reads the scanner of a **1769-SDN/B** (CompactLogix, ControlLogix or a remote module) and turns it into a clear picture: which node, which error code, since when, how many times, and what to check first.

It has two parts: a small **PLC standard** (a user-defined type, a few tags and one Structured Text routine that logs faults) and a **Windows tool** that reads those tags over EtherNet/IP or a serial cable. The standard is generated from a single source file, so the same logic goes into any client's project in minutes. Nothing is hard-coded to one site, slot or scanner name.

> [!NOTE]
> **Beta software.** The decoders, journal logic, exports, UI and both protocols are covered by automated tests, but reading real module tags, the `DNET_Log` structure, the serial DF1 link and the Studio 5000 imports have **not yet been validated on a real controller**. Try it on a bench or with the client's agreement before relying on it. See the [limitations](docs/STANDARD.md#7-limites-connues).

## Install DNET Diag

**Windows (recommended)**

1. Download `DNET_Diag-…-windows-x64.exe` from [Releases](https://github.com/Installation-04/DNETTOOL/releases) and check it against `SHA256SUMS.txt`.
2. The executable is **unsigned**: if SmartScreen warns you, choose *More info → Run anyway*.
3. Try it without a controller: `DNET_Diag.exe --demo`.
4. Click **Client settings…**, enter the client name, the PLC address and the node names, then click **Connect**. The app **remembers every client automatically**: there is no file to edit, copy or keep next to the executable.

**From source** (Python 3.11+, with `tkinter`)

```sh
git clone https://github.com/Installation-04/DNETTOOL.git
cd DNETTOOL/app
pip install -r requirements.txt
python run_dnet_diag.py --demo
```

To install the **PLC standard** in a client's project, download `DNET-Standard-automate.zip` from the release (or run `python plc/make_l5x.py`) and follow the [step-by-step guide](docs/STANDARD.md).

<details>
<summary>Command-line options</summary>

<br>

```sh
DNET_Diag.exe --demo                                  # simulated data, no controller needed
DNET_Diag.exe --connect                               # connect on startup to the last client used
DNET_Diag.exe --ip 192.168.1.10                       # override the PLC address
DNET_Diag.exe --config acme.json                      # advanced: start from an exported settings file
DNET_Diag.exe --serial COM3 --baud 19200              # serial DF1 instead of EtherNet/IP
DNET_Diag.exe --theme light                           # light theme (dark by default)
```

</details>

## What you can do

| For your service call | In DNET Diag |
| --- | --- |
| **See the state at a glance** | A large banner: green *DeviceNet OK*, red *DEVICENET FAULT*, plus the scanner state (Run, Idle, Faulted, Disabled) and the node count in fault. |
| **Find the failing node** | Node grid with name, MAC ID, status color, error code in plain French, fault counter and the duration of the active fault. Click a node for the probable cause and recommended actions. |
| **Know when it happened** | Journal of the last 20 faults, newest first, with appearance time, disappearance time and duration, computed from the **PLC clock** (not the laptop's). Filter by node. |
| **Understand the scanner** | Every `StatusRegister` bit explained, scanner address and status, scrolling device. Nothing is invented: `DnetPowerDetect` is shown as read, marked *to be validated*. |
| **Trust the times** | If the PLC clock was never set (times like 1998-01-01), the tool says so instead of showing a 29-year fault, and warns when the PLC clock differs from your laptop's. |
| **Look up any code** | Searchable dictionary of the DeviceNet status codes 65–99 with cause and action; unknown codes point to the 1769-UM009 manual. |
| **Get fix suggestions** | A **Diagnostic** tab with leads to check on site: many nodes down at once points to the 24 V supply, the trunk cable or the terminations rather than to as many failed devices; code 72 vs 78 tells a recent outage from a node that never came up; repeated faults suggest an intermittent connector. They are leads, not conclusions. |
| **See the whole network** | An 8×8 **map** of all 64 addresses colored by state (fault, warning, OK, absent, scanner); click a cell for the details. |
| **Catch what the journal misses** | A **Session** tab that notes every change while you are connected (node falls, comes back, code changes, scanner mode changes, link lost), with an optional **sound alert**. Useful when the PLC clock is wrong. |
| **Monitor overnight** | Leave the laptop connected: the **Session** log is saved per site and survives closing the app, a node that **drops three times in an hour** is flagged as intermittent in the Diagnostic tab, and Windows is kept from going to sleep (switchable). |
| **Spot the troublemakers** | A **Statistics** tab ranking nodes by fault count, with average and total duration. |
| **Organize clients and sites** | A **Clients and sites** panel with **folders and sub-folders**, a search box and move/rename/delete. Each site keeps its connection settings, **node names and descriptions** (equipment, notes), **site notes**, and its own history. Nothing to save by hand: everything is remembered automatically. |
| **Keep a history** | A **History** tab with dated intervention notes and saved **visits** (a snapshot of the network and counters). The Statistics tab then shows the change since your last visit. |
| **Back up and restore** | A copy of everything is made **automatically every day** (last 14 kept); **Back up all…** and **Restore…** move it to another PC. A restore never overwrites anything: it goes into a new folder. |
| **Write the report** | CSV of the journal and counters, PDF report, and a **Copy summary** button that puts a short text in the clipboard for your intervention report. |
| **Reset the counters** | **Reset counters** is available by default and always asks for confirmation on screen. It is the only thing the tool ever writes (`DNET_ResetCmd`), and it can be switched off per site in the client settings to keep the tool strictly read-only. |
| **Work anywhere** | EtherNet/IP (CompactLogix: IP only; ControlLogix: IP and slot) or serial DF1 over RS-232 or a USB-serial adapter. Reads run in a background thread with automatic reconnection and a latency indicator. |

If the standard is not installed in the controller, the tool says so clearly and still shows the scanner state instead of failing. If the installed standard is newer than the tool supports, it warns you.

## Screenshots

### Your network at a glance

The banner and the node grid. Here, node 16 has been absent (code 78) for 17 minutes. Shown in demo mode with the dark theme.

![Node grid with an active fault on node 16, dark theme](docs/images/noeuds-dark.png)

### Probable cause and what to do

Click a node to see the cause and the recommended actions, how long the fault has been active and how many times it happened since the last reset.

![Node detail with probable cause and recommended action](docs/images/detail-noeud-dark.png)

### See the whole network

All 64 DeviceNet addresses at a glance. Here a network outage takes down nodes 12 to 19 at the same time (simulated data).

![Network map with nodes 12 to 19 in fault](docs/images/reseau-dark.png)

### Fix suggestions

When many nodes drop together, the tool points to a common cause and lists what to check, in order.

![Diagnostic tab with suggested leads](docs/images/diagnostic-dark.png)

### The journal of the last 20 faults

Newest first, with appearance and disappearance times and the duration of each fault. The active fault is highlighted.

![Fault journal, dark theme](docs/images/journal-dark.png)

### What changed while you were connected

![Session tab listing live events](docs/images/session-dark.png)

### Folders, sites and node descriptions

Clients and sites in folders and sub-folders on the left, with an equipment column filled in from the node descriptions. Everything is remembered automatically.

![Clients and sites panel with folders, and the equipment column](docs/images/noeuds-dark.png)

### History of the site

Dated notes and saved visits for each site.

![History tab with notes and a saved visit](docs/images/historique-dark.png)

### Per-site settings, remembered automatically

![Client settings window](docs/images/reglages-dark.png)

### Scanner status and the code dictionary

Every status bit with its explanation, and a searchable dictionary of the DeviceNet codes.

![Scanner tab with the status register bits](docs/images/scanner-dark.png)
![Searchable code dictionary](docs/images/codes-dark.png)

### Light theme, for a bright plant floor

![Node grid with the light theme](docs/images/noeuds-light.png)

## How it works

```
Scanner 1769-SDN/B ──► PLC routine DNET_STATUS ──► tags DNET_Count / DNET_Log / …
                                                         │
                         EtherNet/IP  (pycomm3)  ◄───────┤
                         serial DF1   (RS-232)   ◄───────┘
                                   │
                                   ▼
                         DNET Diag (Windows)  ──►  screen · CSV · PDF · clipboard
```

The routine detects the rising and falling edge of each node's failure bit, counts the faults and writes them into a circular journal of 20 events. The tool only reads those tags and the scanner's module tags (`Local:1:I.Status…`).

## Choose how you connect

| Access | How to use it |
| --- | --- |
| **EtherNet/IP** | Default. Enter the controller's IP address in **Client settings…**. For a quick service call, a direct Ethernet cable and a fixed IP on your laptop is enough. |
| **Serial DF1** | For controllers without Ethernet. RS-232 port of the CPU, optionally through a USB-serial adapter (`--serial COM3`). Same tags, slower cycle. [Serial guide](docs/STANDARD.md#4-branchement-du-portable-à-lautomate). |
| **CPU USB port** | Not supported: it is not a COM port and uses Rockwell's own USB driver. |
| **Demo** | `--demo`: simulated data with a node in fault, past events and varied counters. |

## Install the PLC standard

The standard version is stored in `DNET_StdVersion` (currently **1**); the tool reads it and warns if it is missing or newer than it supports. Generate the files for a client:

```sh
python plc/make_l5x.py --scanner "Local:1" --program MainProgram --routine DNET_STATUS --controller-name PCL_200
```

`--scanner` also accepts a remote module name (for example `SDN_Remote`), and tags can live in the program or the controller scope. The generator refuses a routine that breaks the known Logix constraints (array element used as an index, non-simple bit index).

The safe path is the **UDT L5X + tag CSV + pasted routine**. A complete L5X program is also generated but is **experimental**. The full procedure, the Logix constraints and the troubleshooting table are in the [PLC standard guide](docs/STANDARD.md) (in French).

## Documentation and contributing

The interface and the detailed guides are in French; this page is also [available in French](README.fr.md).

- **Install and configure:** [PLC standard guide](docs/STANDARD.md). Optional settings files to import or export: [EtherNet/IP example](config/exemple_client.json), [serial example](config/exemple_serie.json).
- **Develop and contribute:** [contribution guide](CONTRIBUTING.md); run the tests with `python -m pytest -q` (on Linux without a display: `xvfb-run -a python -m pytest -q`).
- **Follow the project:** [changelog](CHANGELOG.md), [releases](https://github.com/Installation-04/DNETTOOL/releases), [issue tracker](https://github.com/Installation-04/DNETTOOL/issues) and [security policy](SECURITY.md).

Field feedback is the most useful contribution right now: a screenshot or the exact message from a real controller helps more than anything.

## License

DNET Diag is released under the [MIT license](LICENSE). It is a diagnostic aid and does not replace the controller's own documentation or your plant's safety procedures.
