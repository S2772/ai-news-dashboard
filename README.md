# AI Daily Scanner

Multi-source AI news intelligence dashboard. Scrapes YouTube, TechCrunch, Twitter/X and other sources, translates to Chinese, tags content, and generates Xiaohongshu-style copywriting with AI-generated images.

## Features

- Real-time multi-source scraping via search APIs (Tavily, You.com, Exa, Serper)
- SSE streaming scrape logs with progress tracking
- Xiaohongshu (RedNote) copywriting generation with AI images
- Source management (add/edit/delete/toggle)
- Scheduled scraping tasks
- Dark-themed dashboard UI

## Quick Start

```bash
# Install dependencies
pip install flask flask-cors

# Set up search API keys (at least one required)
export TAVILY_API_KEY=your-key
export YOU_API_KEY=your-key
export EXA_API_KEY=your-key
export SERPER_API_KEY=your-key

# Start the server
python server.py
```

Open `http://localhost:8080` in your browser.

## Architecture

- `index.html` — Single-file frontend (vanilla JS, CSS variables, dark theme)
- `server.py` — Flask backend with search API integration and SSE streaming
- `img_*.png` — AI-generated images for Xiaohongshu posts

## Search Providers

| Provider | Best For | Env Var |
|----------|----------|---------|
| Tavily | Research, deep content | `TAVILY_API_KEY` |
| You.com | Real-time news + web | `YOU_API_KEY` |
| Exa | Semantic/neural search | `EXA_API_KEY` |
| Serper | Google results, broad | `SERPER_API_KEY` |

## License

MIT
