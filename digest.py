"""Print the five ranked Bluesky posts and summaries per configured topic."""

import sqlite3

import config
import db

conn = sqlite3.connect(config.DB_PATH)
cursor = conn.cursor()
print("=" * 80)
print("BLUESKY DIGEST — TOP 5 PER TOPIC")
print("=" * 80)

for topic in db.get_topics():
    print(f"\n=== {topic} ===\n")
    cursor.execute(
        """
        SELECT title, author, url, reply_count, like_count, repost_count, status, summary
        FROM posts
        WHERE source = 'bluesky' AND subreddit = ?
        ORDER BY rank_score DESC, created_utc DESC
        LIMIT 5
        """,
        (topic,),
    )
    posts = cursor.fetchall()
    if not posts:
        print("  No recent matching posts.\n")
        continue
    for rank, (title, author, url, replies, likes, reposts, status, summary) in enumerate(posts, 1):
        print(f"{rank}. {title}")
        print(f"   @{author or 'unknown'} | {replies or 0} replies | {likes or 0} likes | {reposts or 0} reposts")
        print(f"   {url}")
        print(f"   {summary or '(no summary yet)'}\n")

conn.close()
