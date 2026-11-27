"""Summarize the five highest-ranked Bluesky posts for each topic."""

import sqlite3
import sys
import time

import config
import db
import llm_processor

DB_PATH = config.DB_PATH

target_topic = None
if len(sys.argv) > 2 and sys.argv[1] in ("--topic", "--subreddit"):
    target_topic = sys.argv[2]

print("=" * 80)
print(f"BLUESKY SUMMARIZER — {target_topic}" if target_topic else "BLUESKY SUMMARIZER — TOP 5 PER TOPIC")
print("=" * 80)

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
topics = [target_topic] if target_topic else db.get_topics()
custom_question = db.get_llm_question()
print(f"Using LLM question: {custom_question[:90]}...\n")

total_processed = total_skipped = total_errors = 0

for topic in topics:
    print(f"{topic}:")
    cursor.execute(
        """
        SELECT post_id, title, status
        FROM posts
        WHERE subreddit = ? AND source = 'bluesky'
        ORDER BY rank_score DESC, created_utc DESC
        LIMIT 5
        """,
        (topic,),
    )
    posts = cursor.fetchall()
    if not posts:
        print("  No matching Bluesky posts found\n")
        db.update_progress(topic, "ready", 100, 0)
        continue

    already_done = sum(1 for _, _, status in posts if status == "summarized")
    needs_summary = len(posts) - already_done
    if not needs_summary:
        print(f"  All {len(posts)} selected posts already summarized\n")
        db.update_progress(topic, "ready", 100, len(posts))
        continue

    db.update_progress(topic, "summarizing", 0, needs_summary, current=0, total=needs_summary)
    processed = skipped = errors = work_index = 0

    for post_id, title, status in posts:
        short_title = title[:70] + ("..." if len(title) > 70 else "")
        if status == "summarized":
            print(f"  [skip] Already summarized: {short_title}")
            skipped += 1
            continue

        work_index += 1
        db.update_progress(topic, "summarizing", int(work_index / needs_summary * 100), needs_summary,
                           current=work_index, total=needs_summary)
        started = time.time()
        print(f"  [{work_index}/{needs_summary}] {short_title}")
        result = llm_processor.process_post(post_id, custom_question=custom_question)
        if result is True:
            print(f"       Summarized ({time.time() - started:.1f}s)")
            processed += 1
        elif result == "already_summarized":
            skipped += 1
        else:
            print("       Summary failed")
            errors += 1

    db.update_progress(topic, "ready", 100, len(posts), current=needs_summary, total=needs_summary)
    print(f"  Summary: {processed} completed, {skipped} unchanged, {errors} errors\n")
    total_processed += processed
    total_skipped += skipped
    total_errors += errors

conn.close()
print("=" * 80)
print(f"SUMMARIZATION COMPLETE — {total_processed} completed, {total_skipped} unchanged, {total_errors} errors")
print("=" * 80)
