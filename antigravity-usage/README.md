# Antigravity Usage (`antigravity-usage.2m.py`)

A [SwiftBar](https://swiftbar.app/) plugin showing Antigravity 5-hour and weekly quotas for **Gemini** and **Claude/GPT** models in a 2-row Retina menu bar widget.

## Prerequisites

- [SwiftBar](https://swiftbar.app/)
- `agy` CLI installed and authenticated (`agy usage --json`)
- Python 3 and `librsvg` (`brew bundle` or `brew install python librsvg`):

```bash
brew install python librsvg
```

## Install

Download the single plugin file into your SwiftBar plugins folder, make it executable, and refresh:

```bash
PLUGIN_DIR="$(defaults read com.ameba.SwiftBar PluginDirectory)"
curl -fsSL https://raw.githubusercontent.com/h3ll3r/swiftbar-plugins/main/antigravity-usage/antigravity-usage.2m.py -o "$PLUGIN_DIR/antigravity-usage.2m.py"
chmod +x "$PLUGIN_DIR/antigravity-usage.2m.py"
open -g "swiftbar://refreshplugin?name=antigravity-usage"
```
