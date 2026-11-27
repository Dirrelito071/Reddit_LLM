"""
Run full pipeline: per-topic sequential processing
For each topic: collect → summarize → next
Then: digest display all at end
"""

import subprocess
import sys
import config
import time

print("=" * 80)
print("BLUESKY DIGEST PIPELINE - SEQUENTIAL PER-TOPIC PROCESSING")
print("=" * 80)
print(f"Topics: {', '.join(config.TOPICS)}")
print()

total_start = time.time()

# Process each subreddit sequentially
for subreddit in config.TOPICS:
    print("\n" + "=" * 80)
    print(f"TOPIC: {subreddit}")
    print("=" * 80 + "\n")
    
    sr_start = time.time()
    
    # COLLECT
    print(f"[1/2] Collecting Bluesky posts for {subreddit}...")
    print("-" * 80)
    try:
        result = subprocess.run([sys.executable, "main.py", "--topic", subreddit], check=True)
        if result.returncode != 0:
            print(f"\n✗ Error collecting for {subreddit}")
            sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"\n✗ Error collecting for {subreddit}: {e}")
        sys.exit(1)
    except FileNotFoundError:
        print(f"\n✗ main.py not found")
        sys.exit(1)
    
    collect_time = time.time() - sr_start
    
    # SUMMARIZE
    print(f"\n[2/2] Summarizing top 5 posts for {subreddit}...")
    print("-" * 80)
    try:
        result = subprocess.run([sys.executable, "summarize.py", "--topic", subreddit], check=True)
        if result.returncode != 0:
            print(f"\n✗ Error summarizing {subreddit}")
            sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"\n✗ Error summarizing {subreddit}: {e}")
        sys.exit(1)
    except FileNotFoundError:
        print(f"\n✗ summarize.py not found")
        sys.exit(1)
    
    sr_total = time.time() - sr_start
    summarize_time = sr_total - collect_time
    
    print(f"\n✓ {subreddit} complete (collected: {collect_time:.1f}s, summarized: {summarize_time:.1f}s)")

# DIGEST - after all subreddits
print("\n" + "=" * 80)
print("FINAL STEP: Displaying digest")
print("=" * 80 + "\n")

try:
    result = subprocess.run([sys.executable, "digest.py"], check=True)
    if result.returncode != 0:
        print(f"\n✗ Error displaying digest")
        sys.exit(1)
except subprocess.CalledProcessError as e:
    print(f"\n✗ Error displaying digest: {e}")
    sys.exit(1)
except FileNotFoundError:
    print(f"\n✗ digest.py not found")
    sys.exit(1)

total_time = time.time() - total_start
print("\n" + "=" * 80)
print("✓ PIPELINE COMPLETE")
print(f"Total time: {total_time:.1f}s ({total_time/60:.1f}m)")
print("=" * 80)
