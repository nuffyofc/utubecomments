from flask import Flask, request, jsonify, render_template
import yt_dlp
import os
import json
import urllib.parse
import urllib.request
import urllib.error
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

# Basic in-memory cache: url -> list of comments
CACHE_YTDLP = {}
CACHE_API = {}

YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY")
YOUTUBE_API_FETCH_ALL_REPLIES = os.environ.get("YOUTUBE_API_FETCH_ALL_REPLIES") == "1"

BOT_CHECK_SUBSTRINGS = (
    "Sign in to confirm you’re not a bot",
    "Sign in to confirm you're not a bot",
)

def _extract_video_id(url: str) -> str | None:
    if not url:
        return None
    raw = url.strip()
    if len(raw) == 11 and "/" not in raw and "?" not in raw:
        return raw

    parsed = urllib.parse.urlparse(raw)
    host = (parsed.netloc or "").lower()
    path = parsed.path or ""

    if host.endswith("youtu.be"):
        vid = path.strip("/").split("/")[0]
        return vid or None

    if "youtube.com" in host:
        if path == "/watch":
            qs = urllib.parse.parse_qs(parsed.query or "")
            return (qs.get("v") or [None])[0]
        if path.startswith("/shorts/"):
            parts = path.split("/")
            return parts[2] if len(parts) > 2 else None
        if path.startswith("/embed/"):
            parts = path.split("/")
            return parts[2] if len(parts) > 2 else None

    return None

def _youtube_api_get_json(endpoint: str, params: dict) -> dict:
    qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = f"{endpoint}?{qs}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read().decode("utf-8", errors="replace")
    return json.loads(data)

def fetch_comments_youtube_api(url: str, max_comments: int = 200) -> list[dict]:
    if not YOUTUBE_API_KEY:
        raise RuntimeError("Missing YOUTUBE_API_KEY on the server.")

    video_id = _extract_video_id(url)
    if not video_id:
        raise ValueError("Unsupported YouTube URL format (could not extract video id).")

    endpoint = "https://www.googleapis.com/youtube/v3/commentThreads"
    items: list[dict] = []
    page_token = None

    while len(items) < max_comments:
        remaining = max_comments - len(items)
        max_results = 100 if remaining > 100 else remaining
        payload = _youtube_api_get_json(
            endpoint,
            {
                "key": YOUTUBE_API_KEY,
                "part": "snippet,replies",
                "videoId": video_id,
                "maxResults": str(max_results),
                "order": "relevance",
                "textFormat": "plainText",
                "pageToken": page_token,
            },
        )
        items.extend(payload.get("items") or [])
        page_token = payload.get("nextPageToken")
        if not page_token:
            break

    cleaned: list[dict] = []
    for it in items[:max_comments]:
        snippet = (it.get("snippet") or {})
        top_level_comment = (snippet.get("topLevelComment") or {})
        top_id = top_level_comment.get("id")
        top_snip = (top_level_comment.get("snippet") or {})
        top_text = top_snip.get("textOriginal") or ""
        top_author = top_snip.get("authorDisplayName") or ""

        replies_out: list[dict] = []
        replies = (it.get("replies") or {}).get("comments") or []
        for r in replies:
            r_snip = (r.get("snippet") or {})
            replies_out.append({
                "author": r_snip.get("authorDisplayName") or "",
                "text": r_snip.get("textOriginal") or "",
            })

        # Optional: fetch ALL replies (more quota + latency)
        if YOUTUBE_API_FETCH_ALL_REPLIES:
            total_reply_count = snippet.get("totalReplyCount") or 0
            if total_reply_count and len(replies_out) < int(total_reply_count):
                replies_out = _youtube_api_fetch_all_replies(top_id, replies_out)

        cleaned.append({"author": top_author, "text": top_text, "replies": replies_out})

    return cleaned

def _youtube_api_fetch_all_replies(parent_comment_id: str | None, existing: list[dict]) -> list[dict]:
    if not parent_comment_id:
        return existing
    endpoint = "https://www.googleapis.com/youtube/v3/comments"
    out = list(existing)
    page_token = None
    seen = {(c.get("author") or "", c.get("text") or "") for c in out}

    while True:
        payload = _youtube_api_get_json(
            endpoint,
            {
                "key": YOUTUBE_API_KEY,
                "part": "snippet",
                "parentId": parent_comment_id,
                "maxResults": "100",
                "textFormat": "plainText",
                "pageToken": page_token,
            },
        )
        for it in payload.get("items") or []:
            snip = (it.get("snippet") or {})
            author = snip.get("authorDisplayName") or ""
            text = snip.get("textOriginal") or ""
            key = (author, text)
            if text and key not in seen:
                out.append({"author": author, "text": text})
                seen.add(key)
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
    return out

def fetch_comments(url, max_comments=200):
    ydl_opts = {
        'getcomments': True,
        'skip_download': True,
        'quiet': True,
        'extract_flat': False,
        'extractor_args': {
            'youtube': {
                'max_comments': [f'{max_comments}', 'all', '10'], 
                'comment_sort': ['top'],
                'player_client': ['web', 'mweb', 'ios', 'tv'], 
            }
        },
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return info.get('comments', [])

@app.route('/')
def index():
    # Cache-bust static assets (favicon/background) when files change.
    version = 0
    try:
        base = os.path.join(app.root_path, "static")
        favicon = os.path.join(base, "favicon.ico")
        bg = os.path.join(base, "img", "bgimage.png")
        version = int(max(os.path.getmtime(favicon), os.path.getmtime(bg)))
    except Exception:
        version = 0
    return render_template('index.html', asset_version=version)

@app.route('/api/fetch', methods=['POST'])
def api_fetch():
    data = request.json
    url = data.get('url')

    if not url:
        return jsonify({'error': 'No URL provided'}), 400

    try:
        # Prefer the official YouTube Data API (reliable on Vercel shared IPs).
        if YOUTUBE_API_KEY:
            if url in CACHE_API:
                return jsonify({'comments': CACHE_API[url], 'source': 'youtube_api'})
            cleaned = fetch_comments_youtube_api(url, max_comments=200)
            CACHE_API[url] = cleaned
            return jsonify({'comments': cleaned, 'source': 'youtube_api'})

        # Fallback to yt-dlp (may trigger bot-check on some hosts/IPs).
        if url in CACHE_YTDLP:
            flat_comments = CACHE_YTDLP[url]
        else:
            flat_comments = fetch_comments(url, max_comments=200)
            if not flat_comments:
                flat_comments = []
            CACHE_YTDLP[url] = flat_comments

        # Group replies by parent
        comments_by_id = {}
        root_comments = []

        for c in flat_comments:
            c_dict = {
                'id': c.get('id'),
                'parent': c.get('parent'),
                'author': c.get('author') or '',
                'text': c.get('text', ''),
                'timestamp': c.get('timestamp', 0),
                'replies': []
            }
            comments_by_id[c_dict['id']] = c_dict

        for c_dict in comments_by_id.values():
            if c_dict['parent'] == 'root':
                root_comments.append(c_dict)
            else:
                parent_id = c_dict['parent']
                if parent_id in comments_by_id:
                    comments_by_id[parent_id]['replies'].append(c_dict)

        # Sorting based on timestamp (newest first by default)
        reverse_sort = True
        
        def get_ts(c):
            ts = c.get('timestamp')
            return ts if ts is not None else 0

        sorted_comments = sorted(root_comments, key=get_ts, reverse=reverse_sort)
        
        cleaned = []
        for c in sorted_comments:
            formatted_replies = [{'author': r.get('author', ''), 'text': r.get('text', '')} for r in c['replies']]

            cleaned.append({
                'author': c.get('author', ''),
                'text': c['text'],
                'replies': formatted_replies
            })
            
        return jsonify({'comments': cleaned, 'source': 'yt_dlp'})

    except Exception as e:
        msg = str(e) if e else "Unknown error"
        if any(s in msg for s in BOT_CHECK_SUBSTRINGS):
            hint = (
                "YouTube is challenging this server IP with a bot-check. "
                "On Vercel this is common on shared egress IPs. "
                f"Fix: set the server env var YOUTUBE_API_KEY (recommended). "
                f"(Currently configured: {'yes' if bool(YOUTUBE_API_KEY) else 'no'}.)"
            )
            return jsonify({'error': f"{msg}\n\n{hint}"}), 502
        import traceback
        traceback.print_exc()
        return jsonify({'error': msg}), 500

@app.route('/api/status')
def api_status():
    return jsonify({
        'youtube_api_key_configured': bool(YOUTUBE_API_KEY),
        'youtube_api_fetch_all_replies': bool(YOUTUBE_API_FETCH_ALL_REPLIES),
    })

if __name__ == '__main__':
    app.run(debug=True, port=5000)
