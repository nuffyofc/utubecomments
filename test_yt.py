import yt_dlp
import json

url = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'
ydl_opts = {
    'getcomments': True,
    'skip_download': True,
    'quiet': True,
    'extract_flat': False,
    'extractor_args': {
        'youtube': {'max_comments': ['5', 'all', '5']}
    }
}
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(url, download=False)
    comments = info.get('comments', [])
    print(f"Total comments: {len(comments)}")
    for c in comments:
        pid = c.get('parent')
        print(f"ID: {c.get('id')} | Parent: {pid}")
