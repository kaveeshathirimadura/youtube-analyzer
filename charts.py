"""Draw charts from the readings that main.py has collected in history.db.

analyze.py prints tables. This file turns the same data into pictures.
It reuses analyze.py's functions instead of copying them, so the tables and
the charts can never disagree about how something is calculated.

Run it from the project folder:
    python charts.py            real data from history.db
    python charts.py --sample   synthetic demo data from sample.db
"""
import os
import math
import webbrowser
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import font_manager

from analyze import (choose_database, is_synthetic, load_snapshots,
                     growth_per_video, SAMPLE_FILE, SAMPLE_LABEL)

CHART_FILE = "growth_chart.png"

# Sample charts get their own file name, so a picture of invented data can
# never be mistaken for, or overwrite, a chart of real data.
SAMPLE_CHART_FILE = "sample_growth_chart.png"

# The one-channel chart that report.py puts inside report.html. It is saved
# next to the report, because the page refers to it by this name.
REPORT_CHART_FILE = "report_chart.png"

# How many videos to draw per channel. More than three lines in a panel this
# small turns into a tangle nobody can read.
VIDEOS_PER_CHANNEL = 3

# Panels per row. Nine channels makes a neat 3 x 3 grid.
PANELS_PER_ROW = 3

# Deep red, violet and blue. Checked with a colorblind-safety tool: every
# pair stays distinct for the common types of color blindness, and each one
# is dark enough to see against the background. Each line also gets its own
# marker shape, so color is never the only clue.
LINE_COLORS = ["#b3261e", "#7b4fc9", "#2f95dc"]
MARKER_SHAPES = ["o", "s", "^"]

# Roboto, to match the report. matplotlib can only use fonts it can find,
# and Roboto isn't installed on most computers, so the font files come with
# the project in fonts/ (Apache 2.0 licence, see fonts/LICENSE.txt).
FONT_FILES = ["fonts/Roboto-Regular.ttf", "fonts/Roboto-Bold.ttf"]


def use_roboto():
    """Draw chart text in Roboto, if the font files are in the fonts folder.

    If they're missing, charts still work - just in matplotlib's own font.
    """
    found = 0
    for path in FONT_FILES:
        if os.path.exists(path):
            font_manager.fontManager.addfont(path)
            found = found + 1
    if found == len(FONT_FILES):
        plt.rcParams["font.family"] = "Roboto"


use_roboto()

BACKGROUND = "#fcfcfb"
TEXT_COLOR = "#2f2f2c"
GRID_COLOR = "#e4e3de"

# Titles longer than this are cut off so the legend fits inside the panel.
TITLE_LENGTH = 28


def short_title(title):
    """Shorten a video title and drop emoji so it fits in a legend.

    The chart font has no emoji, so they would print as empty boxes.
    Keeping only plain (ASCII) characters avoids that.
    """
    kept = ""
    for character in title:
        if character.isascii():
            kept = kept + character
    kept = kept.strip()

    if len(kept) > TITLE_LENGTH:
        kept = kept[:TITLE_LENGTH].strip() + "..."
    return kept


def format_views(value, position):
    """Turn an axis number like 1200000 into '1.2M' for the y-axis labels.

    matplotlib calls this for every tick label. It passes the tick's position
    too, which we don't need, but the function has to accept it.
    """
    if abs(value) >= 1000000:
        return str(round(value / 1000000, 1)) + "M"
    if abs(value) >= 1000:
        return str(round(value / 1000, 1)) + "K"
    return str(int(value))


def readings_since_start(snapshots, video_id):
    """Every reading of one video, as hours since its first reading and
    views gained since its first reading.

    Starting every line at (0, 0) means each line's steepness is its growth,
    so videos with very different total views can sit side by side.
    """
    readings = snapshots[snapshots["video_id"] == video_id]
    readings = readings.sort_values("recorded_at")

    # format="ISO8601": not every timestamp has microseconds (see analyze.py).
    times = pd.to_datetime(readings["recorded_at"], format="ISO8601")
    hours = (times - times.iloc[0]).dt.total_seconds() / 3600
    views_gained = readings["views"] - readings["views"].iloc[0]
    return hours, views_gained


def draw_channel_panel(axis, snapshots, channel_growth, handle):
    """Draw one channel's fastest-growing videos onto one panel."""
    top_videos = channel_growth.sort_values("views_gained", ascending=False)
    top_videos = top_videos.head(VIDEOS_PER_CHANNEL)

    line_number = 0
    for video_id, video in top_videos.iterrows():
        hours, views_gained = readings_since_start(snapshots, video_id)
        axis.plot(
            hours, views_gained,
            color=LINE_COLORS[line_number],
            marker=MARKER_SHAPES[line_number],
            markersize=6,
            linewidth=2,
            label=short_title(video["title"]),
        )
        line_number = line_number + 1

    axis.set_title(handle, loc="left", fontsize=11, color=TEXT_COLOR, fontweight="bold")
    axis.yaxis.set_major_formatter(format_views)
    axis.set_ylim(bottom=0)
    axis.set_xlim(left=0)

    # A quiet grid and no box around the panel, so the lines stand out.
    axis.grid(True, color=GRID_COLOR, linewidth=0.8)
    axis.set_axisbelow(True)
    for side in ["top", "right"]:
        axis.spines[side].set_visible(False)
    axis.tick_params(colors=TEXT_COLOR, labelsize=8)
    axis.legend(fontsize=7, loc="upper left", frameon=False)


def draw_report_chart(snapshots, growth, title, file_name):
    """Draw one channel's growth as a single chart sized for the report.

    snapshots and growth must already be filtered to that one channel, so
    the picture never compares channels. Returns the file name.
    """
    # 7.6 x 3.4 inches at 120 dots per inch is about 910 x 410 pixels:
    # a little wider than the report's text column, so it stays sharp.
    figure, axis = plt.subplots(figsize=(7.6, 3.4), facecolor=BACKGROUND, layout="constrained")
    axis.set_facecolor(BACKGROUND)

    # The same panel the multi-channel chart uses, so both look the same.
    draw_channel_panel(axis, snapshots, growth, title)
    axis.set_xlabel("Hours since each video's first reading", color=TEXT_COLOR, fontsize=9)
    axis.set_ylabel("Views gained", color=TEXT_COLOR, fontsize=9)

    figure.savefig(file_name, dpi=120, facecolor=BACKGROUND)
    plt.close(figure)
    return file_name


def draw_growth_chart(snapshots, growth, title, file_name):
    """Draw one panel per channel and save the picture. Returns the file name."""
    handles = sorted(growth["channel_handle"].unique())

    # Enough rows to fit every channel. math.ceil rounds up, so 7 channels
    # at 3 per row gives 3 rows, not 2.
    rows = math.ceil(len(handles) / PANELS_PER_ROW)

    figure, axes = plt.subplots(
        rows, PANELS_PER_ROW,
        figsize=(15, 4 * rows),
        facecolor=BACKGROUND,
        layout="constrained",
        squeeze=False,
    )

    panel_number = 0
    for handle in handles:
        # Work out which row and column this panel goes in, without % or //:
        # every PANELS_PER_ROW panels, move down a row.
        row = int(panel_number / PANELS_PER_ROW)
        column = panel_number - row * PANELS_PER_ROW
        axis = axes[row][column]
        axis.set_facecolor(BACKGROUND)

        channel_growth = growth[growth["channel_handle"] == handle]
        draw_channel_panel(axis, snapshots, channel_growth, handle)
        panel_number = panel_number + 1

    # Hide any leftover empty panels in the last row.
    while panel_number < rows * PANELS_PER_ROW:
        row = int(panel_number / PANELS_PER_ROW)
        column = panel_number - row * PANELS_PER_ROW
        axes[row][column].set_visible(False)
        panel_number = panel_number + 1

    figure.suptitle(title, fontsize=14, color=TEXT_COLOR, x=0.01, ha="left")
    figure.supxlabel("Hours since first reading", color=TEXT_COLOR)
    figure.supylabel("Views gained (each panel has its own scale)", color=TEXT_COLOR)

    figure.savefig(file_name, dpi=120, facecolor=BACKGROUND)
    plt.close(figure)
    return file_name


def main():
    database_file = choose_database()
    snapshots = load_snapshots(database_file)
    if snapshots is None:
        return

    title = "Views gained since tracking started - fastest 3 videos per channel"
    file_name = CHART_FILE
    if database_file == SAMPLE_FILE:
        if not is_synthetic(database_file):
            print(SAMPLE_FILE + " isn't labelled as synthetic data, so it won't be charted as sample data.")
            print("Recreate it with:  python make_sample_data.py")
            return
        # The label goes in the picture itself, so it stays with the image
        # wherever it is shared.
        title = SAMPLE_LABEL + "\n" + title
        file_name = SAMPLE_CHART_FILE

    growth = growth_per_video(snapshots)
    if len(growth) == 0:
        print("Nothing to chart yet: no video has two readings at least an hour apart.")
        print("Let the daily collection run again, then try this.")
        return

    chart_path = draw_growth_chart(snapshots, growth, title, file_name)
    print("Saved " + chart_path + " (" + str(len(growth)) + " videos with growth data).")
    webbrowser.open("file://" + os.path.abspath(chart_path))


if __name__ == "__main__":
    main()
