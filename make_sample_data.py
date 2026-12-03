"""Create sample.db: a clearly labelled SYNTHETIC dataset for demonstrations.

Nothing in sample.db comes from YouTube. Every channel, video and number is
invented by this script. That means it isn't YouTube API data, so it can be
used to demonstrate the features that are switched off for real data
(engagement, performance index, cross-channel comparisons) and it is safe to
publish.

sample.db uses exactly the same tables as history.db, so analyze.py and
charts.py read it with the same code. A dataset_info table inside the file
records that it is synthetic, and the analysis checks that label before
switching the advanced metrics on.

Run it from the project folder:
    python make_sample_data.py
"""
import os
import math
import random
import sqlite3
from datetime import datetime, timezone, timedelta

import main

SAMPLE_FILE = "sample.db"

# A fixed seed makes random give the same "random" numbers every run, so
# sample.db comes out identical each time. That is what makes it testable:
# the same input always gives the same answers.
RANDOM_SEED = 42

# Fixed dates (not "now") for the same reason: the output never changes.
FIRST_READING = datetime(2026, 11, 1, 2, 0, tzinfo=timezone.utc)

# When each reading happens, in hours after the first one. Real collection
# isn't perfectly regular, so neither is this: day 3 (hour 72) is missing
# like a laptop that was off, hour 101 is a run 5 hours late, and hour 122
# is an extra manual run 2 hours after the scheduled one.
READING_HOURS = [0, 24, 48, 96, 101, 120, 122, 144, 168, 192]

# Imperfections found in real data, kept small on purpose:
# - this channel is missing from one run, like a failed internet connection
FAILED_CHANNEL = "@samplechannelc"
FAILED_READING_HOUR = 120
# - roughly 1 video in this many has comments turned off, so its comment
#   count is always 0 (what the API reports when comments are disabled)
COMMENTS_OFF_ONE_IN = 15
# - this many videos per channel are uploaded during tracking, so they only
#   have readings from their upload onwards
NEW_UPLOADS_PER_CHANNEL = 2

# Real channels have years of older videos the tracker never sees, which
# shape their lifetime totals. Each sample channel gets this many older
# videos, averaging this share of a typical recent long video's views.
OLDER_VIDEOS = 250
OLDER_VIDEO_SHARE = 0.4

# Each invented channel: its subscribers, how many videos of each length,
# roughly how many views a video ends up with, and its engagement rate.
# Subscriber counts are sized to each channel's views: a typical video gets
# roughly 10-40% of the channel's subscriber count in views, as on real
# channels.
#
# The view numbers are chosen to show Simpson's paradox: inside EVERY channel
# the longer videos get more views, but Channel A is much bigger than the
# others (about 5 million subscribers, against 44-120 thousand) and posts
# mostly short videos, so when all channels are pooled together the short
# videos come out ahead.
CHANNELS = [
    {"handle": "@samplechannela", "name": "Sample Channel A",
     "subscribers": 5000000,
     "short_videos": 40, "short_views": 1000000,
     "long_videos": 10, "long_views": 1800000,
     "live_videos": 0, "engagement": 2.0},
    {"handle": "@samplechannelb", "name": "Sample Channel B",
     "subscribers": 90000,
     "short_videos": 6, "short_views": 4000,
     "long_videos": 24, "long_views": 30000,
     "live_videos": 0, "engagement": 4.5},
    {"handle": "@samplechannelc", "name": "Sample Channel C",
     "subscribers": 44000,
     "short_videos": 5, "short_views": 1600,
     "long_videos": 25, "long_views": 12000,
     "live_videos": 0, "engagement": 6.0},
    {"handle": "@samplechanneld", "name": "Sample Channel D",
     "subscribers": 120000,
     "short_videos": 8, "short_views": 8000,
     "long_videos": 22, "long_views": 40000,
     "live_videos": 0, "engagement": 3.0},
    {"handle": "@samplechannele", "name": "Sample Channel E",
     "subscribers": 56000,
     "short_videos": 14, "short_views": 6000,
     "long_videos": 16, "long_views": 18000,
     "live_videos": 0, "engagement": 5.0},
    {"handle": "@samplechannelf", "name": "Sample Channel F",
     "subscribers": 64000,
     "short_videos": 5, "short_views": 3000,
     "long_videos": 21, "long_views": 16000,
     "live_videos": 4, "engagement": 3.5},
]

def views_at(final_views, age_days, growth_days):
    """Views a video has at a given age, following a levelling-off curve.

    1 - e^(-age / growth_days) starts at 0 on upload day, reaches about 63%
    after growth_days days, and creeps towards 100% after that. Each video
    gets its own growth_days, so some level off fast and some keep growing.
    """
    if age_days <= 0:
        return 0
    share = 1 - math.exp(-age_days / growth_days)
    return int(final_views * share)


def make_videos(channel):
    """Invent the videos for one channel. Returns a list of dictionaries."""
    videos = []
    kinds = []
    for count in range(channel["short_videos"]):
        kinds.append("short")
    for count in range(channel["long_videos"]):
        kinds.append("long")
    for count in range(channel["live_videos"]):
        kinds.append("live")

    number = 1
    for kind in kinds:
        if kind == "short":
            duration = random.randint(20, 175)
            typical_views = channel["short_views"]
        elif kind == "long":
            duration = random.randint(300, 1800)
            typical_views = channel["long_views"]
        else:
            duration = random.randint(3600, 10800)
            typical_views = channel["long_views"]

        # Each video lands somewhere between half and double the typical
        # number, so the channel has spread like a real one.
        final_views = int(typical_views * random.uniform(0.5, 2.0))

        # Most videos were uploaded in the 60 days before tracking began. The
        # last few are uploaded during tracking, in its first 6 days.
        if number > len(kinds) - NEW_UPLOADS_PER_CHANNEL:
            published = FIRST_READING + timedelta(days=random.uniform(1, 6))
        else:
            published = FIRST_READING - timedelta(days=random.uniform(1, 60))

        # Some videos level off within 2 days, others keep growing for 20.
        growth_days = random.uniform(2, 20)

        # Engagement varies a little around the channel's rate.
        engagement = channel["engagement"] * random.uniform(0.8, 1.2)

        # randint(1, 15) == 1 happens about once in 15 videos.
        comments_off = random.randint(1, COMMENTS_OFF_ONE_IN) == 1

        videos.append({
            "id": channel["handle"][1:] + "-video-" + str(number),
            # Short titles fit in chart legends; each chart panel already
            # names the channel.
            "title": "Sample video " + str(number),
            "published_at": published,
            "duration_seconds": duration,
            "is_live": kind == "live",
            "final_views": final_views,
            "growth_days": growth_days,
            "engagement": engagement,
            "comments_off": comments_off,
        })
        number = number + 1
    return videos


def write_sample_database():
    """Build sample.db from scratch. Returns how many readings were written,
    or None if it refused to run."""
    # The real database must never be deleted or overwritten by this script.
    if SAMPLE_FILE == main.DATABASE_FILE:
        print("SAMPLE_FILE is set to the real database (" + main.DATABASE_FILE + ").")
        print("Set it back to sample.db - this script must never touch real data.")
        return None

    if os.path.exists(SAMPLE_FILE):
        # Rebuilding means starting from an empty file, so old sample data
        # can't mix with new. This only ever touches sample.db.
        os.remove(SAMPLE_FILE)

    # main.py's setup_database() creates the tables in whatever file
    # main.DATABASE_FILE names. Pointing it at sample.db means sample.db gets
    # exactly the same tables as history.db, from the same code.
    main.DATABASE_FILE = SAMPLE_FILE
    main.setup_database()

    random.seed(RANDOM_SEED)

    connection = sqlite3.connect(SAMPLE_FILE)
    cursor = connection.cursor()

    # The label the analysis checks before treating this file as synthetic.
    cursor.execute("CREATE TABLE dataset_info (key TEXT PRIMARY KEY, value TEXT)")
    cursor.execute("INSERT INTO dataset_info VALUES (?, ?)", ("source", "synthetic"))
    cursor.execute("INSERT INTO dataset_info VALUES (?, ?)",
                   ("note", "Invented by make_sample_data.py. Not from YouTube."))

    rows_written = 0
    for channel in CHANNELS:
        videos = make_videos(channel)

        last_reading = FIRST_READING + timedelta(hours=READING_HOURS[-1])
        total_views = 0
        for video in videos:
            age = (last_reading - video["published_at"]).total_seconds() / 86400
            total_views = total_views + views_at(video["final_views"], age, video["growth_days"])

        # Lifetime totals include the older videos, not just the tracked ones.
        older_views = OLDER_VIDEOS * int(channel["long_views"] * OLDER_VIDEO_SHARE)
        cursor.execute("""
            INSERT INTO channels
                (handle, name, subscribers, video_count, total_views, last_checked)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (channel["handle"], channel["name"], channel["subscribers"], len(videos) + OLDER_VIDEOS,
              total_views + older_views, last_reading.isoformat()))

        for hour in READING_HOURS:
            # One channel's collection fails on one run, so it has a gap.
            if channel["handle"] == FAILED_CHANNEL and hour == FAILED_READING_HOUR:
                continue

            recorded = FIRST_READING + timedelta(hours=hour)
            for video in videos:
                # A video can't be recorded before it was uploaded.
                if video["published_at"] > recorded:
                    continue

                age = (recorded - video["published_at"]).total_seconds() / 86400
                views = views_at(video["final_views"], age, video["growth_days"])
                likes = int(views * video["engagement"] / 100 * 0.9)
                comments = int(views * video["engagement"] / 100 * 0.1)
                if video["comments_off"]:
                    comments = 0

                cursor.execute("""
                    INSERT INTO snapshots
                        (video_id, channel_handle, title, published_at,
                         duration_seconds, is_short, is_live,
                         views, likes, comments, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (video["id"], channel["handle"], video["title"],
                      video["published_at"].isoformat(), video["duration_seconds"],
                      None, int(video["is_live"]), views, likes, comments,
                      recorded.isoformat()))
                rows_written = rows_written + 1

    connection.commit()
    connection.close()
    return rows_written


if __name__ == "__main__":
    written = write_sample_database()
    if written is not None:
        print("Created " + SAMPLE_FILE + " with " + str(written) + " readings.")
        print("SYNTHETIC DATA, NOT FROM YOUTUBE. Every record is invented by this script.")
        print("Try:  python analyze.py --sample   or   python charts.py --sample")
