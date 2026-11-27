"""Send Bluesky posts and their conversations to the configured local LLM."""

import requests
import json
import sqlite3
import config

DB_PATH = config.DB_PATH

_ctx_size_cache = None

def _get_ctx_size():
    global _ctx_size_cache
    if _ctx_size_cache is None:
        try:
            base = config.OLLAMA_URL.split("/v1")[0]
            r = requests.get(f"{base}/slots", timeout=5)
            slots = r.json()
            _ctx_size_cache = slots[0].get("n_ctx", 16896) if slots else 16896
        except Exception:
            _ctx_size_cache = 16896  # fallback
    return _ctx_size_cache

# The question to ask about each post (default, can be overridden)
QUESTION = """What are the key insights from this post, the poster's intention, and the following discussion? Summarize it in 5 sentences."""


def extract_post_context(api_data):
    """
    Reduce a saved Bluesky post/thread payload to context for summarization.
    """
    try:
        if isinstance(api_data, dict) and api_data.get("source") == "bluesky":
            post = api_data.get("post") or {}
            if not post.get("text"):
                return None
            return {
                "topic": api_data.get("topic"),
                "post": {
                    "text": post.get("text", "")[:12000],
                    "author": post.get("author"),
                    "created_at": post.get("created_at"),
                    "url": post.get("url"),
                },
                "engagement": {
                    "replies": post.get("reply_count", 0),
                    "likes": post.get("like_count", 0),
                    "reposts": post.get("repost_count", 0),
                    "quotes": post.get("quote_count", 0),
                },
                "replies": [
                    {
                        "author": reply.get("author"),
                        "text": reply.get("text", "")[:4000],
                        "created_at": reply.get("created_at"),
                    }
                    for reply in (api_data.get("comments") or [])[:12]
                    if isinstance(reply, dict) and reply.get("text")
                ],
            }

        # Retain legacy parsing for any manually processed historical Reddit rows.
        # Expecting [post_data, comments_data]
        if not (isinstance(api_data, list) and len(api_data) >= 2):
            return None
        post = api_data[0]['data']['children'][0]['data']
        comments = api_data[1]['data']['children']
        top_comments = [c['data'] for c in comments if c.get('kind') == 't1'][:10]
        reduced = {
            'title': post.get('title'),
            'author': post.get('author'),
            'selftext': post.get('selftext'),
            'score': post.get('score'),
            'num_comments': post.get('num_comments'),
            'comments': [
                {
                    'author': c.get('author'),
                    'body': c.get('body'),
                    'score': c.get('score')
                } for c in top_comments
            ]
        }
        return reduced
    except Exception as e:
        print(f"Error with API data: {e}")
        return None


def call_ollama(question, api_data):
    """
    Call Ollama with question and full JSON API data
    
    Args:
        question: The question to ask
        api_data: Full Reddit JSON API payload (complete, unfiltered)
    
    Returns:
        Response text from LLM, or None if failed
    """
    try:
        # Format JSON for LLM with question
        context_json = json.dumps(api_data, indent=2)
        full_prompt = f"Bluesky post and discussion data:\n\n{context_json}\n\nQUESTION: {question}"

        import db
        model_name = db.get_llm_model()
        response = requests.post(
            config.OLLAMA_URL,
            json={
                "model": model_name,
                "messages": [
                    {"role": "system", "content": "You are a helpful assistant. Respond briefly."},
                    {"role": "user", "content": full_prompt}
                ],
                "temperature": config.LLM_TEMPERATURE,
                "stream": False
            },
            timeout=config.LLM_TIMEOUT
        )
        response.raise_for_status()

        result = response.json()
        # Debug: print full response if extraction fails
        try:
            return result["choices"][0]["message"]["content"]
        except Exception as ex:
            print("[LLM DEBUG] Full API response:", flush=True)
            print(json.dumps(result, indent=2), flush=True)
            print(f"[LLM DEBUG] Extraction error: {ex}", flush=True)
            return None
    except Exception as e:
        print(f"Error calling Ollama: {e}")
        return None


def process_post(post_id, custom_question=None):
    """
    Process a specific post through LLM
    
    Args:
        post_id: Reddit post ID to process
        custom_question: Optional custom question (if None, uses default QUESTION)
    
    Returns:
        True - Successfully processed
        False - Error during processing
        "already_summarized" - Post already has summary
        "not_found" - Post doesn't exist in DB
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Fetch post from DB
        cursor.execute("""
            SELECT post_id, title, status, json_data
            FROM posts
            WHERE post_id = ? AND source = 'bluesky'
        """, (post_id,))
        
        row = cursor.fetchone()
        if not row:
            conn.close()
            return "not_found"
        
        post_id_db, title, status, json_data = row
        
        # Check if already summarized
        if status == "summarized":
            conn.close()
            return "already_summarized"
        
        # Extract context
        api_data = json.loads(json_data)
        context = extract_post_context(api_data)
        
        if not context:
            conn.close()
            return False
        
        # Use custom question if provided, otherwise use default
        question_to_use = custom_question if custom_question else QUESTION

        # Log the question being used
        print(f"  LLM QUESTION: {question_to_use}")

        # Call LLM
        print(f"  Calling LLM for: {title[:60]}...")
        summary = call_ollama(question_to_use, context)
        if not summary:
            # Do not update status if summary failed
            conn.close()
            return False
        # Update DB with local time for updated_at and set status to 'summarized'
        import datetime, time
        now_local = datetime.datetime.fromtimestamp(time.time()).isoformat(sep=' ', timespec='seconds')
        cursor.execute("""
            UPDATE posts 
            SET summary = ?, status = 'summarized', updated_at = ?
            WHERE post_id = ?
        """, (summary, now_local, post_id))
        conn.commit()
        conn.close()
        return True
        
    except Exception as e:
        print(f"Error processing post {post_id}: {e}")
        return False
