"""Collect fresh, highly engaged Bluesky posts for each configured topic."""

import concurrent.futures
import logging
import math
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

import config
import db

logging.basicConfig(level=logging.INFO, format="%(message)s")

API_BASE = "https://api.bsky.app/xrpc"
USER_AGENT = "BlueskyDigest/1.0 (public post search)"
MAX_CANDIDATES_PER_QUERY = 40
MAX_REPLIES_PER_POST = 12
THREAD_DEPTH = 2
FALLBACK_DAYS = 14


def topic_search_terms(topic):
    """Return topic-specific search terms, or a sensible generic fallback."""
    key = "".join(c for c in topic.casefold() if c.isalnum())
    configured = getattr(config, "TOPIC_SEARCH_TERMS", {})
    for configured_key, terms in configured.items():
        if "".join(c for c in configured_key.casefold() if c.isalnum()) == key:
            return list(dict.fromkeys(terms))
    terms = [topic.strip()]
    if " " in topic.strip():
        terms.append(f'"{topic.strip()}"')
    return list(dict.fromkeys(term for term in terms if term))


def post_search_text(post):
    """Collect searchable text, including link-card titles and image alt text."""
    record = post.get("record") or {}
    parts = [record.get("text", "")]
    embed = record.get("embed") or {}
    external = embed.get("external") or {}
    parts.extend((external.get("title", ""), external.get("description", "")))
    for image in embed.get("images", []):
        parts.append((image or {}).get("alt", ""))
    return " ".join(part for part in parts if part).strip()


def is_relevant(post, matched_term):
    """Drop common false positives from very short/acronym searches."""
    raw_text = post_search_text(post)
    text = raw_text.casefold()
    term = matched_term.strip().strip('"').casefold()
    audio_context = re.search(
        r"\b(?:digital audio player|portable (?:music|audio) player|"
        r"audio|music|player|mp3|walkman|audiophile|fiio|hiby|shanling|"
        r"astell|kern|echo mini|disc player|mage|melody)\b",
        text,
    )
    if term == "dap":
        # Exact uppercase acronym only; this avoids matching names such as
        # Sharon Jones & The Dap-Kings.
        return bool(re.search(r"(?<![\w#-])DAP(?![\w-])", raw_text) and audio_context)
    if term == "snowsky":
        return bool(re.search(r"\bsnowsky\b", text) and audio_context)
    return bool(text)


def fetch_search_posts(query, sort, since):
    params = {
        "q": query,
        "sort": sort,
        "since": since.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "limit": MAX_CANDIDATES_PER_QUERY,
    }
    response = requests.get(
        f"{API_BASE}/app.bsky.feed.searchPosts",
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    posts = data.get("posts")
    if not isinstance(posts, list):
        raise RuntimeError("Bluesky search returned an invalid posts list")
    return posts


def _flatten_replies(thread, maximum=MAX_REPLIES_PER_POST):
    replies = []

    def visit(node, depth=0):
        if not isinstance(node, dict) or len(replies) >= maximum:
            return
        post = node.get("post") or {}
        record = post.get("record") or {}
        if depth and record.get("text"):
            author = post.get("author") or {}
            replies.append({
                "author": author.get("handle") or author.get("displayName") or "unknown",
                "text": record.get("text", "")[:4000],
                "created_at": record.get("createdAt"),
                "like_count": post.get("likeCount", 0),
            })
        for child in node.get("replies") or []:
            visit(child, depth + 1)
            if len(replies) >= maximum:
                break

    visit(thread)
    return replies


def fetch_thread(post_uri):
    params = {"uri": post_uri, "depth": THREAD_DEPTH, "parentHeight": 0}
    response = requests.get(
        f"{API_BASE}/app.bsky.feed.getPostThread",
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    root = data.get("thread") or {}
    if root.get("$type", "").endswith("notFoundPost"):
        raise RuntimeError("Bluesky post disappeared before its thread was fetched")
    return _flatten_replies(root)


def _parse_created_at(post):
    value = (post.get("record") or {}).get("createdAt")
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _engagement_score(post, created_at, now):
    """Prefer lively discussion while discounting older posts."""
    replies = int(post.get("replyCount") or 0)
    quotes = int(post.get("quoteCount") or 0)
    reposts = int(post.get("repostCount") or 0)
    likes = int(post.get("likeCount") or 0)
    hours_old = max(0.0, (now - created_at).total_seconds() / 3600)
    activity = 1 + replies * 4 + quotes * 3 + reposts * 2 + likes
    return round(math.log1p(activity) * math.exp(-hours_old / 120), 6)


def fetch_topic_posts(topic, post_limit=None):
    """Search across authors, rank the topic's posts, and attach replies."""
    now = datetime.now(timezone.utc)
    recent_days = db.get_purge_days()
    candidate_since = now - timedelta(days=max(FALLBACK_DAYS, recent_days))
    collected = {}
    terms = topic_search_terms(topic)
    failures = []

    # Fetch both Bluesky's top and latest views. Ranking below combines their
    # candidates using the returned reply/quote/repost/like counts and age.
    for term in terms:
        for sort in ("top", "latest"):
            try:
                for post in fetch_search_posts(term, sort, candidate_since):
                    uri = post.get("uri")
                    created_at = _parse_created_at(post)
                    record = post.get("record") or {}
                    if (
                        not uri
                        or not created_at
                        or created_at < candidate_since
                        or record.get("reply")
                        or not is_relevant(post, term)
                    ):
                        continue
                    previous = collected.get(uri)
                    score = _engagement_score(post, created_at, now)
                    if previous is None or score > previous["rank_score"]:
                        collected[uri] = {
                            "post": post,
                            "created_at": created_at,
                            "rank_score": score,
                            "matched_term": term,
                        }
            except requests.RequestException as exc:
                failures.append(f"{term} ({sort}): {exc}")
            time.sleep(0.25)

    if not collected:
        detail = "; ".join(failures[:3])
        raise RuntimeError("Bluesky search returned no usable posts" + (f": {detail}" if detail else ""))

    recent_cutoff = now - timedelta(days=recent_days)
    recent = [item for item in collected.values() if item["created_at"] >= recent_cutoff]
    candidates = recent if len(recent) >= min(post_limit or config.POSTS_PER_TOPIC, 5) else list(collected.values())
    candidates.sort(key=lambda item: (item["rank_score"], item["created_at"]), reverse=True)
    selected = candidates[:post_limit or config.POSTS_PER_TOPIC]

    def attach_replies(item):
        post = item["post"]
        try:
            replies = fetch_thread(post["uri"])
        except requests.RequestException as exc:
            logging.warning("Could not fetch replies for %s: %s", post["uri"], exc)
            replies = []
        except RuntimeError as exc:
            logging.warning("Could not fetch replies for %s: %s", post["uri"], exc)
            replies = []

        record = post.get("record") or {}
        author = post.get("author") or {}
        text = post_search_text(post)
        external = (record.get("embed") or {}).get("external") or {}
        title = external.get("title") or text.splitlines()[0][:180] or "Bluesky post"
        rkey = post["uri"].rsplit("/", 1)[-1]
        handle = author.get("handle") or author.get("did")
        url = f"https://bsky.app/profile/{handle}/post/{rkey}"
        created_at = item["created_at"]
        age_days = max(0, (now - created_at).total_seconds()) / 86400
        post_data = {
            "id": post["uri"],
            "subreddit": topic,
            "title": title,
            "author": handle,
            "score": int(post.get("likeCount") or 0),
            "upvote_ratio": None,
            "num_comments": int(post.get("replyCount") or 0),
            "url": url,
            "created_utc": created_at.timestamp(),
            "reply_count": int(post.get("replyCount") or 0),
            "like_count": int(post.get("likeCount") or 0),
            "repost_count": int(post.get("repostCount") or 0),
            "quote_count": int(post.get("quoteCount") or 0),
            "rank_score": item["rank_score"],
            "age_days": age_days,
            "source": "bluesky",
        }
        payload = {
            "source": "bluesky",
            "topic": topic,
            "post": {
                "uri": post["uri"],
                "text": text[:12000],
                "author": handle,
                "display_name": author.get("displayName"),
                "created_at": created_at.isoformat(),
                "url": url,
                "reply_count": int(post.get("replyCount") or 0),
                "like_count": int(post.get("likeCount") or 0),
                "repost_count": int(post.get("repostCount") or 0),
                "quote_count": int(post.get("quoteCount") or 0),
            },
            "comments": replies,
            "rank_score": item["rank_score"],
            "matched_search": item["matched_term"],
        }
        db_post_id = f"bluesky:{topic}:{post['uri']}"
        return db_post_id, post_data, payload

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attach_replies, selected))
    return results


def main():
    db.init_db()
    db.init_progress()

    if len(sys.argv) > 2 and sys.argv[1] in ("--topic", "--subreddit"):
        topics = [sys.argv[2]]
    else:
        topics = db.get_topics()

    print("=" * 80)
    print("BLUESKY TOPIC COLLECTOR")
    print("=" * 80)
    print(f"Topics: {', '.join(topics)}")
    print(f"Posts/topic: {config.POSTS_PER_TOPIC}")
    print()

    failures = []
    for topic in topics:
        print("=" * 80)
        print(topic)
        print("=" * 80)
        db.update_progress(topic, "collecting", 0, 0, subphase="search")
        try:
            results = fetch_topic_posts(topic)
            if not results:
                raise RuntimeError("No matching posts found; keeping previous digest")
            db.replace_bluesky_posts(topic, results)
            db.update_progress(topic, "ready", 100, len(results))
            for index, (_, post_data, _) in enumerate(results, 1):
                print(
                    f"  [{index}/{len(results)}] {post_data['title']} "
                    f"(replies {post_data['reply_count']}, likes {post_data['like_count']}, "
                    f"reposts {post_data['repost_count']})"
                )
            print(f"\\nStored {len(results)} ranked posts for {topic}\\n")
        except Exception as exc:
            failures.append(topic)
            print(f"ERROR collecting {topic}: {exc}")
            print("Existing Bluesky posts were not replaced.\\n")
        time.sleep(config.DELAY_SECONDS)

    print("=" * 80)
    print(f"BLUESKY COLLECTION COMPLETE — {db.get_post_count(source='bluesky')} posts stored")
    if failures:
        print("Failed topics:", ", ".join(failures))
        sys.exit(1)
    print("=" * 80)


if __name__ == "__main__":
    main()
