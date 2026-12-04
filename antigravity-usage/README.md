# Antigravity Usage (`agy-quota.1m.py`)

A [SwiftBar](https://swiftbar.app/) plugin that displays Antigravity 5-hour and weekly model quota limits for **Gemini Models** and **Claude and GPT models** in a compact 2-row Retina menu bar widget.

## Features

- **2-row `@2x` Retina menu bar icon** with geometric vector glyphs and `5h% • weekly%` layout.
- **Template image rendering** that automatically adapts to macOS light and dark menu bars.
- **Dropdown quota breakdown** with `16×16` circular progress rings (green / amber / red thresholds) and relative `Resets in ...` countdowns.
- **Manual refresh** action (`Refresh Now`).

## Prerequisites

- [SwiftBar](https://swiftbar.app/)
- `agy` CLI installed and authenticated (`agy usage --json`)
- Python 3 (`/opt/homebrew/bin/python3`)
- `librsvg` (`rsvg-convert`) for SVG-to-PNG rendering

Install Python and `librsvg` from the repo root:

```bash
brew bundle
```

## Installation

1. Clone this repository:

   ```bash
   git clone https://github.com/h3ll3r/swiftbar-plugins.git
   cd swiftbar-plugins
   ```

2. Ensure the plugin is executable:

   ```bash
   chmod +x antigravity-usage/agy-quota.1m.py
   ```

3. Symlink the plugin into your SwiftBar plugins folder (keeping `assets/` alongside it):

   ```bash
   ln -sfn "$PWD/antigravity-usage/agy-quota.1m.py" "$(defaults read com.ameba.SwiftBar PluginDirectory)/agy-quota.1m.py"
   ```

4. Refresh SwiftBar:

   ```bash
   open -g "swiftbar://refreshplugin?name=agy-quota"
   ```

## Refresh Cadence

SwiftBar reads the refresh interval from the filename (`agy-quota.1m.py` = every 1 minute). Rename the symlink if you prefer a different cadence (e.g. `agy-quota.5m.py`).
