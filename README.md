# swiftbar-plugins

A collection of custom macOS menu bar plugins for [SwiftBar](https://swiftbar.app/).

## Plugins

| Plugin | Description | Cadence |
| --- | --- | --- |
| [`antigravity-usage`](./antigravity-usage/) | 2-row Retina menu bar widget showing Antigravity 5-hour and weekly quotas for Gemini and Claude/GPT models. | `1m` |

## Prerequisites

Install shared runtime and dev dependencies with Homebrew:

```bash
brew bundle
```

## Quick Install

Clone the repository and symlink the desired plugin into your SwiftBar plugins directory (see each plugin's `README.md` for details).

## Development

Lint and check formatting with `ruff`:

```bash
ruff check .
```
