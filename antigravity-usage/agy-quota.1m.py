#!/opt/homebrew/bin/python3
# <xbar.title>AGY Quota</xbar.title>
# <xbar.version>v1.2</xbar.version>
# <xbar.desc>Displays Antigravity 5-hour and weekly model quota limits in a compact 2-row menu bar widget.</xbar.desc>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideLastUpdated>false</swiftbar.hideLastUpdated>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>

"""SwiftBar plugin displaying Antigravity 5-hour and weekly model quotas."""

from dataclasses import dataclass
from datetime import datetime, timezone
import base64
import json
import math
import os
import shutil
import struct
import subprocess
import zlib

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

GEMINI_SVG_PATH = (
    "M32.447 0c.68 0 1.273.465 1.439 1.125a38.904 38.904 0 001.999 5.905"
    "c2.152 5 5.105 9.376 8.854 13.125 3.751 3.75 8.126 6.703 13.125 8.855"
    "a38.98 38.98 0 005.906 1.999c.66.166 1.124.758 1.124 1.438 0 .68-.464 1.273-1.125 1.439"
    "a38.902 38.902 0 00-5.905 1.999c-5 2.152-9.375 5.105-13.125 8.854"
    "-3.749 3.751-6.702 8.126-8.854 13.125a38.973 38.973 0 00-2 5.906"
    " 1.485 1.485 0 01-1.438 1.124c-.68 0-1.272-.464-1.438-1.125"
    "a38.913 38.913 0 00-2-5.905c-2.151-5-5.103-9.375-8.854-13.125"
    "-3.75-3.749-8.125-6.702-13.125-8.854a38.973 38.973 0 00-5.905-2"
    "A1.485 1.485 0 010 32.448c0-.68.465-1.272 1.125-1.438a38.903 38.903 0 005.905-2"
    "c5-2.151 9.376-5.104 13.125-8.854 3.75-3.749 6.703-8.125 8.855-13.125"
    "a38.972 38.972 0 001.999-5.905A1.485 1.485 0 0132.447 0z"
)

CLAUDE_SVG_PATH = (
    "m19.6 66.5 19.7-11 .3-1-.3-.5h-1l-3.3-.2-11.2-.3L14 53l-9.5-.5-2.4-.5L0 49"
    "l.2-1.5 2-1.3 2.9.2 6.3.5 9.5.6 6.9.4L38 49.1h1.6l.2-.7-.5-.4-.4-.4L29 41"
    "l-10.6-7-5.6-4.1-3-2-1.5-2-.6-4.2 2.7-3 3.7.3.9.2 3.7 2.9 8 6.1L37 36"
    "l1.5 1.2.6-.4.1-.3-.7-1.1L33 25l-6-10.4-2.7-4.3-.7-2.6c-.3-1-.4-2-.4-3"
    "l3-4.2L28 0l4.2.6L33.8 2l2.6 6 4.1 9.3L47 29.9l2 3.8 1 3.4.3 1h.7v-.5"
    "l.5-7.2 1-8.7 1-11.2.3-3.2 1.6-3.8 3-2L61 2.6l2 2.9-.3 1.8-1.1 7.7L59 27.1"
    "l-1.5 8.2h.9l1-1.1 4.1-5.4 6.9-8.6 3-3.5L77 13l2.3-1.8h4.3l3.1 4.7-1.4 4.9"
    "-4.4 5.6-3.7 4.7-5.3 7.1-3.2 5.7.3.4h.7l12-2.6 6.4-1.1 7.6-1.3 3.5 1.6.4 1.6"
    "-1.4 3.4-8.2 2-9.6 2-14.3 3.3-.2.1.2.3 6.4.6 2.8.2h6.8l12.6 1 3.3 2 1.9 2.7"
    "-.3 2-5.1 2.6-6.8-1.6-16-3.8-5.4-1.3h-.8v.4l4.6 4.5 8.3 7.5L89 80.1l.5 2.4"
    "-1.3 2-1.4-.2-9.2-7-3.6-3-8-6.8h-.5v.7l1.8 2.7 9.8 14.7.5 4.5-.7 1.4-2.6 1"
    "-2.7-.6-5.8-8-6-9-4.7-8.2-.5.4-2.9 30.2-1.3 1.5-3 1.2-2.5-2-1.4-3 1.4-6.2"
    " 1.6-8 1.3-6.4 1.2-7.9.7-2.6v-.2H49L43 72l-9 12.3-7.2 7.6-1.7.7-3-1.5.3-2.8"
    "L24 86l10-12.8 6-7.9 4-4.6-.1-.5h-.3L17.2 77.4l-4.7.6-2-2 .2-3 1-1 8-5.5Z"
)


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


def render_menu_bar_icon(
    gemini: ModelGroupQuota,
    claude: ModelGroupQuota,
) -> str | None:
    """Render the 2-row Retina template icon for the macOS menu bar."""
    svg_markup = f"""<svg xmlns="http://www.w3.org/2000/svg" width="74" height="20">
  <svg x="0" y="0.5" width="9" height="9" viewBox="0 0 65 65">
    <path fill="black" d="{GEMINI_SVG_PATH}"/>
  </svg>
  <svg x="0" y="10.5" width="9" height="9" viewBox="0 0 100 100">
    <path fill="black" d="{CLAUDE_SVG_PATH}"/>
  </svg>
  <g font-family="SF Pro Text, Helvetica Neue, Arial, sans-serif" font-size="9.5" font-weight="600" fill="black">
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

    svg_markup = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{RING_CANVAS_SIZE_PT}" height="{RING_CANVAS_SIZE_PT}">
  <circle cx="{RING_CENTER_PT}" cy="{RING_CENTER_PT}" r="{RING_RADIUS_PT}" fill="none" stroke="{track_color}" stroke-width="{RING_STROKE_WIDTH_PT}" opacity="0.7"/>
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
