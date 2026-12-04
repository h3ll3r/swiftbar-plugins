#!/opt/homebrew/bin/python3
# <xbar.title>AGY Quota</xbar.title>
# <xbar.version>v1.2</xbar.version>
# <xbar.desc>Displays Antigravity 5h and weekly quotas in a 2-row menu bar widget.</xbar.desc>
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
import zlib

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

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


def load_svg_asset(filename: str) -> str:
    """Load an SVG asset from the plugin's assets directory."""
    return (ASSETS_DIR / filename).read_text(encoding="utf-8").strip()


def render_menu_bar_icon(
    gemini: ModelGroupQuota,
    claude: ModelGroupQuota,
) -> str | None:
    """Render the 2-row Retina template icon for the macOS menu bar."""
    gemini_svg = load_svg_asset("gemini.svg")
    claude_svg = load_svg_asset("claude.svg")
    svg_markup = f"""<svg xmlns="http://www.w3.org/2000/svg" width="74" height="20">
  <svg x="0" y="0.5" width="9" height="9">
    {gemini_svg}
  </svg>
  <svg x="0" y="10.5" width="9" height="9">
    {claude_svg}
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
    return render_svg_to_base64_png(svg_markup)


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
) -> str | None:
    """Render a 16x16pt circular progress ring icon for dropdown menu items."""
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
    return render_svg_to_base64_png(svg_markup)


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


def emit_menu_bar_item(gemini: ModelGroupQuota, claude: ModelGroupQuota) -> None:
    """Print the SwiftBar menu bar header line with Retina icon or text fallback."""
    icon_base64 = render_menu_bar_icon(gemini, claude)
    if icon_base64:
        print(f"| templateImage={icon_base64}")
        return

    print(
        f"G {gemini.five_hour.percentage_label}/{gemini.weekly.percentage_label} "
        f"C {claude.five_hour.percentage_label}/{claude.weekly.percentage_label} "
        "| font=Menlo size=11"
    )


def emit_quota_section(group: ModelGroupQuota, dark_mode: bool) -> None:
    """Print a model group's dropdown rows (header, limit rings, reset countdowns)."""
    title_color = "#f2f2f7" if dark_mode else "#1d1d1f"
    subtitle_color = "#d1d1d6" if dark_mode else "#2c2c2e"

    print(f"{group.title} | font=SFProText-Semibold size=13 color={title_color}")

    for label, bucket in (("Weekly limit", group.weekly), ("5h limit", group.five_hour)):
        ring_base64 = render_progress_ring_icon(bucket.remaining_fraction, dark_mode)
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


def main() -> None:
    """Fetch current model quotas and emit SwiftBar plugin output."""
    try:
        payload = fetch_usage_payload()
        gemini_quota, claude_quota = parse_model_quotas(payload)
    except Exception as error:
        placeholder = QuotaBucket()
        emit_menu_bar_item(
            ModelGroupQuota("Gemini Models", placeholder, placeholder),
            ModelGroupQuota("Claude and GPT models", placeholder, placeholder),
        )
        print("---")
        print(f"Error: {error} | color=#ff453a")
        print("---")
        print("Refresh Now | refresh=true")
        return

    emit_menu_bar_item(gemini_quota, claude_quota)
    print("---")

    dark_mode = is_dark_mode()
    emit_quota_section(gemini_quota, dark_mode)
    print("---")
    emit_quota_section(claude_quota, dark_mode)
    print("---")
    print("Refresh Now | refresh=true")


if __name__ == "__main__":
    main()
