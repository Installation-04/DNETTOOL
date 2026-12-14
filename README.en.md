<p align="center">
  <img src="docs/images/dnet-tool-banner-en.png" alt="DNET Tool — DeviceNet diagnostics, straight from the PLC" width="1200">
</p>

<h1 align="center">DNET Tool</h1>

<p align="center">
  <strong>DeviceNet diagnostics for Allen-Bradley Logix controllers.</strong><br>
  A real Windows application: fault counters, a 20-event journal with timestamps and plain-language troubleshooting leads, read straight from the PLC.
</p>

<p align="center">
  <a href="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml"><img src="https://github.com/Installation-04/DNETTOOL/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/Installation-04/DNETTOOL/releases"><img src="https://img.shields.io/github/v/release/Installation-04/DNETTOOL?include_prereleases&amp;label=version&amp;color=0f5d8c" alt="Latest version, including prereleases"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0f5d8c" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Windows-installer%20%2B%20portable-0f5d8c" alt="Windows installer and portable version">
  <img src="https://img.shields.io/badge/EtherNet%2FIP%20%7C%20DF1%20serial-0f5d8c" alt="EtherNet/IP and DF1 serial">
</p>

<p align="center"><strong>English</strong> · <a href="README.md" lang="fr">Français</a></p>

<p align="center">
  <a href="#install-dnet-tool"><strong>Install DNET Tool</strong></a> ·
  <a href="#the-application">The application</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="docs/STANDARD.md">PLC standard guide</a> ·
  <a href="https://github.com/Installation-04/DNETTOOL/releases">Downloads</a>
</p>

When a DeviceNet node drops out, the scanner display only shows a number. DNET Tool reads the scanner of a **1769-SDN/B** (CompactLogix, ControlLogix or a remote module) and turns it into a clear picture: which node, which error code, since when, how many times, and what to check first.

It has two parts: a small **PLC standard** (a user-defined type, a few tags and one Structured Text routine that logs faults) and a **Windows application** that reads those tags over EtherNet/IP or a serial cable. The standard is generated from a single source file, so the same logic goes into any client's project in minutes. Nothing is hard-coded to one site, slot or scanner name.

> [!NOTE]
> **Beta software.** The decoders, journal logic, exports, UI, updates and both protocols are covered by automated tests, but reading real module tags, the `DNET_Log` structure, the serial DF1 link and the Studio 5000 imports have **not yet been validated on a real controller**. Try it on a bench or with the client's agreement before relying on it. See the [limitations](docs/STANDARD.md#7-limites-connues).

## Install DNET Tool

**Windows (recommended): the installer**

1. Download `DNET_Tool_Setup_v….exe` from [Releases](https://github.com/Installation-04/DNETTOOL/releases) and check it against `SHA256SUMS.txt`.
2. Run it. The programs are **unsigned**: if SmartScreen warns you, choose *More info → Run anyway*.
3. The wizard (in French) lets you install **for yourself only** (no administrator rights) or **for all users**, and add a desktop icon.
4. DNET Tool is installed **permanently**: Start menu shortcuts, an entry in *Apps & features* (clean uninstall), and a `Standard automate` folder with the Studio 5000 files and the documentation.
5. On first launch, open **File ▸ New site…**, enter the client name, the PLC address and the node names, then **Connection ▸ Connect** (`F5`). The app **remembers every site automatically**: no file to edit or copy.

To try it without a controller: `DNET_Tool.exe --demo`.

**No installation:** `DNET_Tool_Portable_v….zip` — unzip it anywhere (a USB stick works) and run `DNET_Tool.exe`.

**Easy support.** The app keeps a technical log (connection, errors, updates, counter resets) in your data folder. **Help ▸ Copy support info** puts the version, Windows, the technical configuration and the last log lines on the clipboard, with no client name or notes, ready to paste in an email or an issue.

**Built-in updates.** **Help ▸ Check for updates…** reads the latest release published on GitHub, shows what's new, downloads the installer, **verifies its SHA-256 checksum**, then closes the app, installs and relaunches it. Your sites, settings and histories are kept. A quiet check also runs at startup, once a day (switchable in **Options**).

**Uninstall:** *Apps & features → DNET Tool* (or the Start menu shortcut). The wizard asks whether to also delete your sites and histories; by default they are kept.

**From source** (Python 3.11+, with `tkinter`)

```sh
git clone https://github.com/Installation-04/DNETTOOL.git
cd DNETTOOL/app
pip install -r requirements.txt
python run_dnet_diag.py --demo
```

To install the **PLC standard** in a client's project, use the `Standard automate` folder of the installation (or `DNET-Standard-automate.zip` from the release, or `python plc/make_l5x.py`) and follow the [step-by-step guide](docs/STANDARD.md) (in French) or the PDF guide `Instructions_installation_automate.pdf` in the package. The routine comes in **ST or ladder**, your choice.

<details>
<summary>Command-line options</summary>

<br>

```sh
DNET_Tool.exe --demo                                  # simulated data, no controller needed
DNET_Tool.exe --connect                               # connect on startup to the last site used
DNET_Tool.exe --ip 192.168.1.10                       # override the PLC address
DNET_Tool.exe --serial COM3 --baud 19200              # serial DF1 instead of EtherNet/IP
DNET_Tool.exe --theme sombre                          # dark theme (light by default)
DNET_Tool.exe --config acme.json                      # advanced: start from an exported settings file
```

</details>

## The application

DNET Tool behaves like a classic Windows application: menu bar, toolbar, site panel on the left, tabs, status bar, and standard buttons and dialog boxes (in French).

| Menu | What's in it |
| --- | --- |
| **Fichier** (File) | New site or folder, import / export a site's settings, CSV exports (journal, counters, statistics, session, history, or **everything at once into a folder**), PDF report, back up all sites / restore, quit |
| **Édition** (Edit) | Copy the summary, add an intervention note, save a visit, rename / move / delete, search a site, **Site settings…** |
| **Affichage** (View) | Site panel, dark theme, tab selection (`Ctrl+1` to `Ctrl+9`), clear the session |
| **Connexion** (Connection) | Connect / Disconnect (`F5`), reset the counters, connection settings |
| **Options** | **My company (logo and contact details for PDF reports)**, sound alert, **taskbar flashing**, keep the PC awake, allow the counters reset, **updates at startup**, prereleases |
| **Aide** (Help) | PLC standard installation guide, release notes, report a problem, **Check for updates…**, **Copy support info**, logs folder, **About** |

## What you can do

| For your service call | In DNET Tool |
| --- | --- |
| **See the state at a glance** | A banner: green *DeviceNet OK*, red *DEVICENET FAULT*, plus the scanner state (Run, Idle, Faulted, Disabled) and the node count in fault. |
| **Find the failing node** | Node grid with name, equipment, MAC ID, error code in plain French, fault counter and the duration of the active fault. Click a node for the probable cause and recommended actions. |
| **Know when it happened** | Journal of the last 20 faults, newest first, with appearance time, disappearance time and duration, computed from the **PLC clock**. Filter by node. |
| **Get fix suggestions** | A **Diagnostic** tab: many nodes down at once points to the 24 V supply, the trunk cable or the terminations rather than to as many failed devices; code 72 vs 78 tells a recent outage from a node that never came up; repeated faults suggest an intermittent connector. They are leads, not conclusions. |
| **See the whole network** | An 8×8 **map** of all 64 addresses colored by state; click a cell for the details. |
| **Monitor overnight** | Leave the laptop connected: the **Session** log is saved per site, a node that **drops three times in an hour** is flagged as intermittent, and Windows is kept from going to sleep (switchable). |
| **Organize clients and sites** | **Folders and sub-folders**, search, move / rename / delete. Each site keeps its settings, **node names and descriptions**, **notes** and its own history. Everything is remembered automatically. |
| **Keep a history** | Dated intervention notes with **attached photos and files**, and saved **visits** (a snapshot of the network and counters); the Statistics tab shows the change since your last visit and a **fault histogram** per day or per hour. |
| **Back up and restore** | A copy of everything is made **automatically every day** (14 kept); **Back up all sites…** and **Restore…** move it to another PC without overwriting anything. |
| **Trust the times** | If the PLC clock was never set (times like 1998-01-01), the tool says so instead of showing a 29-year fault, and warns when it differs from your laptop's. |
| **Understand the scanner** | Every `StatusRegister` bit explained; `DnetPowerDetect` is shown as read, marked *to be validated*. |
| **Look up any code** | Searchable dictionary of the DeviceNet status codes 65–99 with cause and action; unknown codes point to the 1769-UM009 manual. |
| **Write the report** | CSV of the journal, counters, statistics, session and history (or **all in one go**, opens in Excel), PDF report, and **Copy summary** for your intervention report. |
| **Reset the counters** | Available by default and always confirmed on screen. It is the only thing the tool ever writes (`DNET_ResetCmd`); it can be switched off per site to keep the tool strictly read-only. |
| **Work anywhere** | EtherNet/IP (CompactLogix: IP only; ControlLogix: IP and slot) or serial DF1 over RS-232 / a USB-serial adapter. Reads run in the background with automatic reconnection. |

If the standard is not installed in the controller, the tool says so clearly and still shows the scanner state instead of failing. If the installed standard is newer than the tool supports, it warns you.

## Screenshots

Rendered on Linux with the "clam" theme, close to the Windows look (on Windows the application uses the native controls).

### A classic Windows application

![Main window: site panel, tabs, node grid, status bar](docs/images/noeuds.png)

![File menu open](docs/images/menu-fichier.png)

### Built-in updates

Help ▸ Check for updates…: release notes, download and install.

![Updates dialog with a new version](docs/images/mises-a-jour.png)

![Help menu](docs/images/menu-aide.png)

![About dialog](docs/images/a-propos.png)

### The whole network at a glance

All 64 DeviceNet addresses. Here a network outage takes down nodes 12 to 19 at the same time (simulated data).

![Network map with nodes 12 to 19 in fault](docs/images/reseau.png)

### Fix suggestions

When many nodes drop together, the tool points to a common cause and lists what to check, in order.

![Diagnostic tab with suggested leads](docs/images/diagnostic.png)

### Probable cause and what to do

Click a node to see the cause and recommended actions, the node's own history, and to give it a name and a description.

![Node details](docs/images/detail-noeud.png)

### Journal, session and history

![Fault journal](docs/images/journal.png)

![Session: what changed while connected](docs/images/session.png)

![Site history: notes and visits](docs/images/historique.png)

### Site settings

A tabbed property sheet (General, Connection, Nodes, Options), remembered automatically for each site.

![Site settings, Connection tab](docs/images/reglages-connexion.png)

![Site settings, Nodes tab](docs/images/reglages-noeuds.png)

### Statistics, scanner, codes and dark theme

![Statistics per node](docs/images/statistiques.png)

![Scanner tab](docs/images/scanner.png)

![Code dictionary](docs/images/codes.png)

![Dark theme](docs/images/noeuds-sombre.png)

## How it works

```
Scanner 1769-SDN/B ──► PLC routine DNET_STATUS ──► tags DNET_Count / DNET_Log / …
                                                         │
                         EtherNet/IP  (pycomm3)  ◄───────┤
                         serial DF1   (RS-232)   ◄───────┘
                                   │
                                   ▼
                         DNET Tool (Windows)  ──►  screen · CSV · PDF · clipboard
```

The routine detects the rising and falling edge of each node's failure bit, counts the faults and writes them into a circular journal of 20 events. The tool only reads those tags and the scanner's module tags (`Local:1:I.Status…`).

## Choose how you connect

| Access | How to use it |
| --- | --- |
| **EtherNet/IP** | Default. Enter the controller's IP address (toolbar or **Site settings…**). For a quick service call, a direct Ethernet cable and a fixed IP on your laptop is enough. |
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

The interface and the detailed guides are in French; this page is also [available in French](README.md).

- **Install and configure:** [PLC standard guide](docs/STANDARD.md). Optional settings files to import or export: [EtherNet/IP example](config/exemple_client.json), [serial example](config/exemple_serie.json).
- **Develop and contribute:** [contribution guide](CONTRIBUTING.md); run the tests with `python -m pytest -q` (on Linux without a display: `xvfb-run -a python -m pytest -q`); the installer is built with `build.bat` (Windows).
- **Follow the project:** [changelog](CHANGELOG.md), [releases](https://github.com/Installation-04/DNETTOOL/releases), [issue tracker](https://github.com/Installation-04/DNETTOOL/issues) and [security policy](SECURITY.md).

Field feedback is the most useful contribution right now: a screenshot or the exact message from a real controller helps more than anything.

## License

DNET Tool is released under the [MIT license](LICENSE). It is a diagnostic aid and does not replace the controller's own documentation or your plant's safety procedures.
