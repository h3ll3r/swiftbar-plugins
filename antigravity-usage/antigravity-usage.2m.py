#!/opt/homebrew/bin/python3
# <xbar.title>AGY Quota</xbar.title>
# <xbar.version>v1.2</xbar.version>
# <xbar.desc>Displays Antigravity 5h and weekly quotas in a 2-row menu bar widget.</xbar.desc>
# <swiftbar.runInBash>false</swiftbar.runInBash>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideLastUpdated>false</swiftbar.hideLastUpdated>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>

"""SwiftBar plugin displaying Antigravity 5-hour and weekly model quotas."""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import base64
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import zlib

CACHE_VERSION = 1
MAX_MENUBAR_CACHE_ENTRIES = 64

GEMINI_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <path fill="black" d="M12 0 C13.2 7.2 16.8 10.8 24 12 C16.8 13.2 13.2 16.8 12 24 C10.8 16.8 7.2 13.2 0 12 C7.2 10.8 10.8 7.2 12 0 Z"/>
</svg>"""

CLAUDE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <g stroke="black" stroke-width="1.9" stroke-linecap="round">
    <line x1="12" y1="1.0" x2="12" y2="23.0"/>
    <line x1="1.0" y1="12" x2="23.0" y2="12"/>
    <line x1="6.5" y1="2.5" x2="17.5" y2="21.5"/>
    <line x1="17.5" y1="2.5" x2="6.5" y2="21.5"/>
    <line x1="2.5" y1="6.5" x2="21.5" y2="17.5"/>
    <line x1="21.5" y1="6.5" x2="2.5" y2="17.5"/>
  </g>
</svg>"""

# Binary lookup paths (SwiftBar runs with a minimal PATH)
AGY_BINARY_PATHS = (
    os.path.expanduser("~/.local/bin/agy"),
    "/opt/homebrew/bin/agy",
    "/usr/local/bin/agy",
)
RSVG_BINARY_PATHS = (
    "/opt/homebrew/bin/rsvg-convert",
    "/usr/local/bin/rsvg-convert",
)

# PNG / Retina metadata constants
RETINA_SCALE_FACTOR = 2
RETINA_PIXELS_PER_METER = 5669  # 144 DPI in pixels/meter
PNG_IHDR_END_OFFSET = 33  # 8-byte PNG signature + 25-byte IHDR chunk
PNG_PHYS_UNIT_METER = 1

# Progress ring thresholds and geometry (in points)
LOW_QUOTA_THRESHOLD_PCT = 15
MEDIUM_QUOTA_THRESHOLD_PCT = 40
RING_CANVAS_SIZE_PT = 16
RING_CENTER_PT = 8.0
RING_RADIUS_PT = 6.0
RING_STROKE_WIDTH_PT = 2.2
FULL_RING_THRESHOLD = 0.995

COLOR_GREEN = "#28a745"
COLOR_AMBER = "#ff9500"
COLOR_RED = "#ff3b30"


@dataclass(frozen=True)
class QuotaBucket:
    """Single quota window (e.g. 5h or weekly) for a model group."""

    remaining_fraction: float | None = None
    reset_time_iso: str | None = None

    @property
    def percentage_label(self) -> str:
        if self.remaining_fraction is None:
            return "--"
        return f"{round(self.remaining_fraction * 100)}%"


@dataclass(frozen=True)
class ModelGroupQuota:
    """5-hour and weekly quota pair for a model family."""

    title: str
    five_hour: QuotaBucket
    weekly: QuotaBucket


def is_dark_mode() -> bool:
    """Return True when SwiftBar reports macOS dark appearance."""
    appearance = os.environ.get("OS_APPEARANCE", "").lower()
    dark_flag = os.environ.get("SWIFTBAR_DARK_MODE", "").lower()
    return appearance == "dark" or dark_flag in ("1", "true")


def resolve_executable(candidate_paths: tuple[str, ...], command_name: str) -> str | None:
    """Find an executable from known locations, falling back to PATH."""
    for path in candidate_paths:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return shutil.which(command_name)


def inject_retina_dpi_chunk(png_bytes: bytes) -> bytes:
    """Insert a 144 DPI pHYs chunk after IHDR so macOS renders @2x PNGs at 1x points."""
    phys_payload = struct.pack(
        ">IIB",
        RETINA_PIXELS_PER_METER,
        RETINA_PIXELS_PER_METER,
        PNG_PHYS_UNIT_METER,
    )
    phys_crc = zlib.crc32(b"pHYs" + phys_payload) & 0xFFFFFFFF
    phys_chunk = (
        struct.pack(">I", len(phys_payload))
        + b"pHYs"
        + phys_payload
        + struct.pack(">I", phys_crc)
    )
    return (
        png_bytes[:PNG_IHDR_END_OFFSET]
        + phys_chunk
        + png_bytes[PNG_IHDR_END_OFFSET:]
    )


def render_svg_to_base64_png(svg_markup: str) -> str | None:
    """Rasterize SVG markup at @2x Retina scale and return base64-encoded PNG."""
    rsvg_path = resolve_executable(RSVG_BINARY_PATHS, "rsvg-convert")
    if not rsvg_path:
        return None
    raw_png = subprocess.check_output(
        [rsvg_path, "-z", str(RETINA_SCALE_FACTOR), "-f", "png"],
        input=svg_markup.encode("utf-8"),
        timeout=5,
    )
    retina_png = inject_retina_dpi_chunk(raw_png)
    return base64.b64encode(retina_png).decode("ascii")


def get_cache_file_path() -> Path:
    """Return the path to the on-disk base64 icon cache file."""
    data_dir = os.environ.get("SWIFTBAR_PLUGIN_DATA_PATH")
    base_dir = Path(data_dir) if data_dir else Path(tempfile.gettempdir()) / "antigravity-usage"
    return base_dir / "icon-cache.json"


def load_icon_cache() -> dict[str, dict[str, str]]:
    """Load the cached base64 icon dictionary from disk."""
    cache_path = get_cache_file_path()
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("v") == CACHE_VERSION:
            menubar = data.get("menubar")
            rings = data.get("rings")
            if isinstance(menubar, dict) and isinstance(rings, dict):
                return {"menubar": menubar, "rings": rings}
    except (OSError, json.JSONDecodeError):
        pass
    return {"menubar": {}, "rings": {}}


def save_icon_cache(cache: dict[str, dict[str, str]]) -> None:
    """Persist the base64 icon cache to disk."""
    cache_path = get_cache_file_path()
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"v": CACHE_VERSION, **cache}
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass


def render_menu_bar_icon(
    gemini: ModelGroupQuota,
    claude: ModelGroupQuota,
    cache: dict[str, dict[str, str]] | None = None,
) -> tuple[str | None, bool]:
    """Render the 2-row Retina template icon, using cached base64 when unchanged."""
    cache_key = (
        f"{gemini.five_hour.percentage_label}|{gemini.weekly.percentage_label}|"
        f"{claude.five_hour.percentage_label}|{claude.weekly.percentage_label}"
    )
    if cache is not None and cache_key in cache["menubar"]:
        return cache["menubar"][cache_key], False

    svg_markup = f"""<svg xmlns="http://www.w3.org/2000/svg" width="74" height="20">
  <svg x="0" y="0.5" width="9" height="9">
    {GEMINI_SVG}
  </svg>
  <svg x="0" y="10.5" width="9" height="9">
    {CLAUDE_SVG}
  </svg>
  <g font-family="SF Pro Text, Helvetica Neue, Arial, sans-serif"
     font-size="9.5" font-weight="600" fill="black">
    <text x="39" y="8.5" text-anchor="end">{gemini.five_hour.percentage_label}</text>
    <circle cx="43" cy="5.3" r="1.25" opacity="0.6"/>
    <text x="47" y="8.5" text-anchor="start">{gemini.weekly.percentage_label}</text>

    <text x="39" y="18.5" text-anchor="end">{claude.five_hour.percentage_label}</text>
    <circle cx="43" cy="15.3" r="1.25" opacity="0.6"/>
    <text x="47" y="18.5" text-anchor="start">{claude.weekly.percentage_label}</text>
  </g>
</svg>"""
    rendered = render_svg_to_base64_png(svg_markup)
    if rendered and cache is not None:
        if len(cache["menubar"]) >= MAX_MENUBAR_CACHE_ENTRIES:
            cache["menubar"].clear()
        cache["menubar"][cache_key] = rendered
        return rendered, True
    return rendered, False


def progress_ring_color(remaining_fraction: float) -> str:
    """Select ring color based on remaining quota percentage."""
    remaining_pct = remaining_fraction * 100
    if remaining_pct <= LOW_QUOTA_THRESHOLD_PCT:
        return COLOR_RED
    if remaining_pct <= MEDIUM_QUOTA_THRESHOLD_PCT:
        return COLOR_AMBER
    return COLOR_GREEN


def render_progress_ring_icon(
    remaining_fraction: float | None,
    dark_mode: bool,
    cache: dict[str, dict[str, str]] | None = None,
) -> tuple[str | None, bool]:
    """Render a 16x16pt circular progress ring icon, using cached base64 when unchanged."""
    pct_key = "none" if remaining_fraction is None else str(max(0, min(100, round(remaining_fraction * 100))))
    cache_key = f"{pct_key}|{'dark' if dark_mode else 'light'}"
    if cache is not None and cache_key in cache["rings"]:
        return cache["rings"][cache_key], False

    track_color = "#8e8e93" if dark_mode else "#636366"
    circumference = 2 * math.pi * RING_RADIUS_PT
    progress_arc = ""

    if remaining_fraction is not None and remaining_fraction > 0:
        clamped = max(0.0, min(1.0, remaining_fraction))
        stroke_color = progress_ring_color(clamped)
        if clamped >= FULL_RING_THRESHOLD:
            progress_arc = (
                f'<circle cx="{RING_CENTER_PT}" cy="{RING_CENTER_PT}" r="{RING_RADIUS_PT}"'
                f' fill="none" stroke="{stroke_color}" stroke-width="{RING_STROKE_WIDTH_PT}"/>'
            )
        else:
            dash_length = circumference * clamped
            progress_arc = (
                f'<circle cx="{RING_CENTER_PT}" cy="{RING_CENTER_PT}" r="{RING_RADIUS_PT}"'
                f' fill="none" stroke="{stroke_color}"'
                f' stroke-width="{RING_STROKE_WIDTH_PT}" stroke-linecap="round"'
                f' stroke-dasharray="{dash_length:.2f} {circumference:.2f}"'
                f' transform="rotate(-90 {RING_CENTER_PT} {RING_CENTER_PT})"/>'
            )

    svg_markup = f"""<svg xmlns="http://www.w3.org/2000/svg"
     width="{RING_CANVAS_SIZE_PT}" height="{RING_CANVAS_SIZE_PT}">
  <circle cx="{RING_CENTER_PT}" cy="{RING_CENTER_PT}" r="{RING_RADIUS_PT}"
          fill="none" stroke="{track_color}" stroke-width="{RING_STROKE_WIDTH_PT}" opacity="0.7"/>
  {progress_arc}
</svg>"""
    rendered = render_svg_to_base64_png(svg_markup)
    if rendered and cache is not None:
        cache["rings"][cache_key] = rendered
        return rendered, True
    return rendered, False


def format_reset_countdown(reset_time_iso: str | None) -> str | None:
    """Format a UTC ISO-8601 timestamp into a relative 'Resets in ...' string."""
    if not reset_time_iso or reset_time_iso.startswith("1970-01-01"):
        return None
    try:
        reset_at = datetime.fromisoformat(reset_time_iso.replace("Z", "+00:00"))
    except ValueError:
        return None

    remaining_seconds = (reset_at - datetime.now(timezone.utc)).total_seconds()
    if remaining_seconds <= 0:
        return None

    total_minutes = int(remaining_seconds // 60)
    days, rem_minutes = divmod(total_minutes, 60 * 24)
    hours, minutes = divmod(rem_minutes, 60)

    if days > 0:
        return f"Resets in {days}d {hours}h" if hours > 0 else f"Resets in {days}d"
    if hours > 0:
        return f"Resets in {hours}h {minutes}m" if minutes > 0 else f"Resets in {hours}h"
    return f"Resets in {max(1, minutes)}m"


def fetch_usage_payload() -> dict:
    """Invoke `agy usage --json` and return the parsed JSON response."""
    agy_path = resolve_executable(AGY_BINARY_PATHS, "agy")
    if not agy_path:
        raise RuntimeError("agy CLI not found")

    result = subprocess.run(
        [agy_path, "usage", "--json"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        output = result.stderr or result.stdout or f"exit code {result.returncode}"
        last_line = output.strip().splitlines()[-1]
        raise RuntimeError(last_line)
    return json.loads(result.stdout)


def parse_bucket(raw_bucket: dict) -> QuotaBucket:
    """Convert a raw JSON bucket dictionary into a QuotaBucket."""
    fraction = raw_bucket.get("remaining_fraction")
    return QuotaBucket(
        remaining_fraction=float(fraction) if fraction is not None else None,
        reset_time_iso=raw_bucket.get("reset_time"),
    )


def parse_model_quotas(payload: dict) -> tuple[ModelGroupQuota, ModelGroupQuota]:
    """Extract Gemini and Claude/GPT quota groups from the CLI payload."""
    gemini_buckets: dict[str, QuotaBucket] = {}
    claude_buckets: dict[str, QuotaBucket] = {}

    groups = payload.get("command", {}).get("data", {}).get("groups", [])
    for group in groups:
        group_name = group.get("name", "").lower()
        if "gemini" in group_name:
            target = gemini_buckets
        elif "claude" in group_name or "gpt" in group_name:
            target = claude_buckets
        else:
            continue

        for raw_bucket in group.get("buckets", []):
            window = raw_bucket.get("window")
            if window in ("5h", "weekly"):
                target[window] = parse_bucket(raw_bucket)

    empty_bucket = QuotaBucket()
    gemini_quota = ModelGroupQuota(
        title="Gemini Models",
        five_hour=gemini_buckets.get("5h", empty_bucket),
        weekly=gemini_buckets.get("weekly", empty_bucket),
    )
    claude_quota = ModelGroupQuota(
        title="Claude and GPT models",
        five_hour=claude_buckets.get("5h", empty_bucket),
        weekly=claude_buckets.get("weekly", empty_bucket),
    )
    return gemini_quota, claude_quota


def emit_menu_bar_item(
    gemini: ModelGroupQuota,
    claude: ModelGroupQuota,
    cache: dict[str, dict[str, str]] | None = None,
) -> bool:
    """Print the SwiftBar menu bar header line and return whether cache was updated."""
    icon_base64, cache_updated = render_menu_bar_icon(gemini, claude, cache)
    if icon_base64:
        print(f"| templateImage={icon_base64}")
        return cache_updated

    print(
        f"G {gemini.five_hour.percentage_label}/{gemini.weekly.percentage_label} "
        f"C {claude.five_hour.percentage_label}/{claude.weekly.percentage_label} "
        "| font=Menlo size=11"
    )
    return cache_updated


def emit_quota_section(
    group: ModelGroupQuota,
    dark_mode: bool,
    cache: dict[str, dict[str, str]] | None = None,
) -> bool:
    """Print a model group's dropdown rows and return whether cache was updated."""
    title_color = "#f2f2f7" if dark_mode else "#1d1d1f"
    subtitle_color = "#d1d1d6" if dark_mode else "#2c2c2e"
    cache_dirty = False

    print(f"{group.title} | font=SFProText-Semibold size=13 color={title_color}")

    for label, bucket in (("Weekly limit", group.weekly), ("5h limit", group.five_hour)):
        ring_base64, updated = render_progress_ring_icon(bucket.remaining_fraction, dark_mode, cache)
        cache_dirty = cache_dirty or updated
        row_text = f"{label} — {bucket.percentage_label} left"
        # Omit font=/color=/size= on rows with image= to avoid SwiftBar's
        # attributedTitle + image hover bug on modern macOS.
        if ring_base64:
            print(f"{row_text} | image={ring_base64}")
        else:
            print(row_text)

        reset_text = format_reset_countdown(bucket.reset_time_iso)
        if reset_text:
            print(f"      {reset_text} | size=11 color={subtitle_color}")

    return cache_dirty


def main() -> None:
    """Fetch current model quotas and emit SwiftBar plugin output."""
    cache = load_icon_cache()
    cache_dirty = False

    try:
        payload = fetch_usage_payload()
        gemini_quota, claude_quota = parse_model_quotas(payload)
    except Exception as error:
        placeholder = QuotaBucket()
        cache_dirty |= emit_menu_bar_item(
            ModelGroupQuota("Gemini Models", placeholder, placeholder),
            ModelGroupQuota("Claude and GPT models", placeholder, placeholder),
            cache,
        )
        if cache_dirty:
            save_icon_cache(cache)
        print("---")
        print(f"Error: {error} | color=#ff453a")
        print("---")
        print("Refresh Now | refresh=true")
        return

    cache_dirty |= emit_menu_bar_item(gemini_quota, claude_quota, cache)
    print("---")

    dark_mode = is_dark_mode()
    cache_dirty |= emit_quota_section(gemini_quota, dark_mode, cache)
    print("---")
    cache_dirty |= emit_quota_section(claude_quota, dark_mode, cache)
    print("---")
    print("Refresh Now | refresh=true")

    if cache_dirty:
        save_icon_cache(cache)


if __name__ == "__main__":
    main()
