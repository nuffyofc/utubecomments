# YouTube Comments Fetcher

**Live Application:** [https://youtobecomments.vercel.app](https://youtobecomments.vercel.app)

A Python Flask web application that fetches and organizes comments (and replies) from YouTube videos. It features an intuitive web interface and an API endpoint for extracting comments.

## Features
- **Dual Extraction Methods:** 
  - **YouTube Data API:** Preferred extraction method (via `YOUTUBE_API_KEY`) to ensure reliable fetching without bot-check IP blocks.
  - **yt-dlp:** Fallback extraction method for getting comments directly.
- **Reply Threading:** Automatically groups replies under their parent comments.
- **Vercel Deployment Ready:** Optimized for serverless deployment on Vercel.

## Local Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/nuffyofc/utubecomments.git
   cd utubecomments
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. (Optional) Add your YouTube Data API Key by creating a `.env` file:
   ```
   YOUTUBE_API_KEY=your_api_key_here
   ```

4. Run the application:
   ```bash
   python app.py
   ```
   The application will be available at `http://127.0.0.1:5000`.

## Deployment

This application includes a `vercel.json` configuration, making it ready to be deployed to Vercel with a single command:
```bash
vercel --prod
```
