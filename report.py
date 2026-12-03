"""Build report.html for one channel, from the database.

main.py collects data from YouTube and saves it. This file turns what is
saved into a page. Because it only reads the database, a report can be
rebuilt at any time - for a reading just collected, or for sample data -
without calling the YouTube API or using any quota.

Run it from the project folder:
    python report.py "@channel"                   real data from history.db
    python report.py --sample "@samplechannela"   sample data from sample.db
"""
import sys
import sqlite3
import webbrowser
import os
from datetime import datetime

import main
from analyze import load_snapshots, is_synthetic, growth_per_video, SAMPLE_FILE
from charts import draw_report_chart, REPORT_CHART_FILE
from settings import advanced_metrics_allowed, explain_advanced_metrics


def thumbnail_url(video_id, is_sample):
    """YouTube's thumbnail address for a video, or "" for sample videos.

    Every YouTube thumbnail lives at the same pattern of address, which is
    the address the API itself returns. Building it from the video ID means
    the database doesn't need to store it. Sample videos aren't on YouTube,
    so they get no picture (main.py draws a placeholder box instead).
    """
    if is_sample:
        return ""
    return "https://i.ytimg.com/vi/" + video_id + "/mqdefault.jpg"


def load_channel(handle, database_file):
    """The channel's row from the channels table, as a dictionary, or None."""
    connection = sqlite3.connect(database_file)
    row = connection.execute(
        "SELECT name, subscribers, video_count, total_views FROM channels WHERE handle = ?",
        (handle,),
    ).fetchone()
    connection.close()

    if row is None:
        return None

    name = row[0]
    subscribers = row[1]
    video_count = row[2]
    total_views = row[3]

    lifetime_average = 0
    if video_count > 0:
        lifetime_average = total_views / video_count

    return {
        "handle": handle,
        "name": name,
        "subscribers": subscribers,
        # When a channel hides its subscriber count, the API leaves it out
        # and main.py stores 0, so 0 is shown as "hidden".
        "subscribers_hidden": subscribers == 0,
        "video_count": video_count,
        "total_views": total_views,
        "lifetime_average_views": lifetime_average,
    }


def build_videos(channel_rows, latest_time, is_sample):
    """One dictionary per video in the newest reading, shaped like main.py's.

    channel_rows is every stored reading for one channel. The newest reading
    gives each video's current numbers; the reading before it gives momentum.
    """
    newest = channel_rows[channel_rows["recorded_at"] == latest_time]
    # Newest upload first, the same order the channel's playlist uses.
    newest = newest.sort_values("published_at", ascending=False)
    measured_at = datetime.fromisoformat(latest_time)

    videos = []
    # iterrows() gives each row's label (not needed here) and the row itself.
    for label, row in newest.iterrows():
        published = datetime.fromisoformat(row["published_at"])
        views = int(row["views"])

        # Earlier readings of this same video. & means "and" between two
        # True/False columns: same video AND recorded before the newest.
        same_video = channel_rows["video_id"] == row["video_id"]
        before_newest = channel_rows["recorded_at"] < latest_time
        earlier = channel_rows[same_video & before_newest]

        previous_views = None
        hours_between = 0
        if len(earlier) > 0:
            # iloc[-1] is the last row: after sorting oldest first, that is
            # the reading just before the newest one.
            previous = earlier.sort_values("recorded_at").iloc[-1]
            previous_views = int(previous["views"])
            gap = measured_at - datetime.fromisoformat(previous["recorded_at"])
            hours_between = gap.total_seconds() / 3600

        videos.append({
            "id": row["video_id"],
            "title": row["title"],
            "thumbnail": thumbnail_url(row["video_id"], is_sample),
            "published_at": published,
            "duration_seconds": int(row["duration_seconds"]),
            "is_live": row["is_live"] == 1,
            "views": views,
            "likes": int(row["likes"]),
            "comments": int(row["comments"]),
            "momentum": main.calculate_momentum(views, previous_views, hours_between),
            "velocity": main.calculate_velocity(views, published, measured_at),
        })
    return videos


def build_chart(channel_rows, is_sample):
    """Draw this channel's growth chart. Returns its details, or None.

    Growth needs at least two readings of a video, an hour or more apart.
    Until a channel has that, there is nothing to draw, so the report shows
    a short note instead of an empty chart.
    """
    growth = growth_per_video(channel_rows)
    if len(growth) == 0:
        return None

    title = "Views gained since tracking started - fastest 3 videos"
    if is_sample:
        # In the picture itself, so the label travels with the image.
        title = "SYNTHETIC DATA, NOT FROM YOUTUBE\n" + title
    draw_report_chart(channel_rows, growth, title, REPORT_CHART_FILE)

    return {
        "file": REPORT_CHART_FILE,
        "first_reading": datetime.fromisoformat(channel_rows["recorded_at"].min()),
        "latest_reading": datetime.fromisoformat(channel_rows["recorded_at"].max()),
    }


def build_report(handle, database_file):
    """Build report.html for one channel. Returns the file name, or None."""
    snapshots = load_snapshots(database_file)
    if snapshots is None:
        return None

    # Same rules as analyze.py: real data follows settings.py's two-key rule,
    # and only a file that proves it is synthetic counts as sample data.
    is_sample = is_synthetic(database_file)
    if database_file == SAMPLE_FILE and not is_sample:
        print(SAMPLE_FILE + " isn't labelled as synthetic data, so no sample report was made.")
        print("Recreate it with:  python make_sample_data.py")
        return None
    advanced = advanced_metrics_allowed() or is_sample

    channel_rows = snapshots[snapshots["channel_handle"] == handle]
    if len(channel_rows) == 0:
        print("No readings for " + handle + " in " + database_file + ".")
        if is_sample:
            print("The sample channels are @samplechannela to @samplechannelf.")
        else:
            print('Collect one first with:  python main.py "' + handle + '"')
        return None

    channel = load_channel(handle, database_file)
    if channel is None:
        print("No channel details for " + handle + " in " + database_file + ".")
        print('Collect it again with:  python main.py "' + handle + '"')
        return None

    # The newest reading of this channel. ISO dates sort in time order as
    # text, so the largest one is the most recent.
    latest_time = channel_rows["recorded_at"].max()
    videos = build_videos(channel_rows, latest_time, is_sample)

    average_views = main.calculate_average_views(videos)
    for video in videos:
        # None means "not calculated", and the report leaves them out.
        video["engagement"] = None
        video["index"] = None
        if advanced:
            video["engagement"] = main.calculate_engagement(
                video["views"], video["likes"], video["comments"]
            )
            video["index"] = main.calculate_performance_index(video["views"], average_views)

    summary = {
        "average_views": average_views,
        "cadence": main.calculate_upload_cadence(videos),
        "average_engagement": None,
        "trend": None,
        "collected_at": datetime.fromisoformat(latest_time),
        "is_sample": is_sample,
        "chart": build_chart(channel_rows, is_sample),
    }
    if advanced:
        summary["average_engagement"] = main.calculate_average_engagement(videos)
        summary["trend"] = main.calculate_trend(average_views, channel["lifetime_average_views"])

    return main.generate_html_report(channel, videos, summary, advanced)


def print_usage():
    print("Usage:")
    print('  python report.py "@channel"                   report from history.db')
    print('  python report.py --sample "@samplechannela"   report from sample.db')


def run():
    args = sys.argv[1:]

    database_file = main.DATABASE_FILE
    if "--sample" in args:
        database_file = SAMPLE_FILE
        args.remove("--sample")

    if len(args) == 0:
        print_usage()
        return

    handle = main.clean_handle(args[0])
    if handle is None:
        print("That doesn't look like a YouTube handle. Try something like @channel.")
        return

    problem = explain_advanced_metrics()
    if problem is not None and database_file != SAMPLE_FILE:
        print("NOTE: " + problem)
        print("")

    report_path = build_report(handle, database_file)
    if report_path is None:
        return

    print("Report created: " + report_path)
    webbrowser.open("file://" + os.path.abspath(report_path))


if __name__ == "__main__":
    run()
