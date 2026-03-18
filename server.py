#!/usr/bin/env python3
"""AI Daily Scanner - Backend API Server
Real scraping via search APIs (Tavily, You.com, Exa, Serper)
Serves both the static frontend and API endpoints on port 8080.
"""

import json
import subprocess
import os
import sys
import re
import threading
import time
import uuid
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS

app = Flask(__name__, static_folder='.')
CORS(app)

SEARCH_SCRIPT = os.path.join(os.path.dirname(__file__), '..', '.claude', 'skills', 'multi-search', 'scripts', 'search.py')

# In-memory store for scrape jobs
scrape_jobs = {}

# ──────────────────────────────────────────────
# Static file serving
# ──────────────────────────────────────────────
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('.', path)

# ──────────────────────────────────────────────
# Search API wrapper
# ──────────────────────────────────────────────
def run_search(provider, query, num=5, extra_args=None):
    """Run search.py and return parsed JSON results."""
    cmd = [sys.executable, SEARCH_SCRIPT, '-p', provider, '-q', query, '-n', str(num)]
    if extra_args:
        cmd.extend(extra_args)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                                cwd=os.path.dirname(SEARCH_SCRIPT))
        if result.returncode != 0:
            return {'error': result.stderr.strip(), 'results': []}
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return {'error': 'Search timed out', 'results': []}
    except json.JSONDecodeError:
        return {'error': 'Invalid JSON response', 'results': []}
    except Exception as e:
        return {'error': str(e), 'results': []}


# ──────────────────────────────────────────────
# API: Quick single-source search
# ──────────────────────────────────────────────
@app.route('/api/search', methods=['POST'])
def api_search():
    data = request.json or {}
    provider = data.get('provider', 'tavily')
    query = data.get('query', 'AI news')
    num = data.get('num', 5)
    extra = data.get('extra_args', [])
    results = run_search(provider, query, num, extra)
    return jsonify(results)


# ──────────────────────────────────────────────
# API: Full scrape job (SSE streaming logs)
# ──────────────────────────────────────────────
@app.route('/api/scrape', methods=['POST'])
def api_scrape():
    """Start a scrape job. Returns a job_id for SSE log streaming."""
    data = request.json or {}
    sources = data.get('sources', [
        {'type': 'youtube', 'query': 'AI news 2026', 'provider': 'you', 'num': 5},
        {'type': 'techcrunch', 'query': 'TechCrunch artificial intelligence', 'provider': 'tavily', 'num': 10, 'extra_args': ['--include-domains', 'techcrunch.com']},
        {'type': 'twitter', 'query': 'AI GPT Claude OpenAI Anthropic site:x.com', 'provider': 'exa', 'num': 5},
        {'type': 'web', 'query': 'AI news today 2026', 'provider': 'tavily', 'num': 5},
    ])
    job_id = str(uuid.uuid4())[:8]
    scrape_jobs[job_id] = {
        'status': 'running',
        'logs': [],
        'results': {},
        'sources': sources,
        'started': datetime.now().isoformat(),
    }
    # Run scrape in background thread
    t = threading.Thread(target=_run_scrape_job, args=(job_id,), daemon=True)
    t.start()
    return jsonify({'job_id': job_id})


def _log(job_id, icon, msg, cls='info'):
    ts = datetime.now().strftime('%H:%M:%S')
    entry = {'time': ts, 'icon': icon, 'msg': msg, 'cls': cls}
    if job_id in scrape_jobs:
        scrape_jobs[job_id]['logs'].append(entry)


def _run_scrape_job(job_id):
    job = scrape_jobs[job_id]
    sources = job['sources']
    all_results = []

    _log(job_id, '🚀', '抓取任务启动', 'info')
    _log(job_id, '🔗', f'正在连接 {len(sources)} 个信息源...', 'info')
    time.sleep(0.3)

    for src in sources:
        src_type = src.get('type', 'web')
        provider = src.get('provider', 'tavily')
        query = src.get('query', 'AI news')
        num = src.get('num', 5)
        extra = src.get('extra_args', [])
        label = src_type.upper()

        _log(job_id, '📡', f'[{label}] 搜索: {query[:50]}... (via {provider})', 'info')

        result = run_search(provider, query, num, extra)

        if result.get('error'):
            _log(job_id, '⚠️', f'[{label}] 警告: {result["error"][:80]}', 'warn')
            # Fallback to tavily if primary fails
            if provider != 'tavily':
                _log(job_id, '🔄', f'[{label}] 回退到 Tavily...', 'info')
                result = run_search('tavily', query, num)

        items = result.get('results', [])
        if items:
            _log(job_id, '✅', f'[{label}] 获取成功 — {len(items)} 条结果', 'ok')
        else:
            _log(job_id, '❌', f'[{label}] 未获取到结果', 'err')

        # Tag results with source type
        for item in items:
            item['_source'] = src_type
        all_results.extend(items)

    _log(job_id, '🤖', f'数据处理完成 — 共 {len(all_results)} 条结果', 'ok')
    _log(job_id, '🎉', f'全部抓取任务完成！', 'ok')

    job['results'] = {
        'items': all_results,
        'total': len(all_results),
        'timestamp': datetime.now().isoformat(),
    }
    job['status'] = 'done'


# ──────────────────────────────────────────────
# API: SSE stream for scrape job logs
# ──────────────────────────────────────────────
@app.route('/api/scrape/<job_id>/stream')
def api_scrape_stream(job_id):
    if job_id not in scrape_jobs:
        return jsonify({'error': 'Job not found'}), 404

    def generate():
        sent = 0
        while True:
            job = scrape_jobs.get(job_id)
            if not job:
                break
            logs = job['logs']
            while sent < len(logs):
                entry = logs[sent]
                yield f"data: {json.dumps(entry, ensure_ascii=False)}\n\n"
                sent += 1
            if job['status'] == 'done':
                yield f"data: {json.dumps({'_done': True, 'total': job['results'].get('total', 0)}, ensure_ascii=False)}\n\n"
                break
            time.sleep(0.3)

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


# ──────────────────────────────────────────────
# API: Get scrape job results
# ──────────────────────────────────────────────
@app.route('/api/scrape/<job_id>/results')
def api_scrape_results(job_id):
    if job_id not in scrape_jobs:
        return jsonify({'error': 'Job not found'}), 404
    job = scrape_jobs[job_id]
    return jsonify({
        'status': job['status'],
        'results': job.get('results', {}),
        'logs': job['logs'],
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    print(f"AI Daily Scanner backend running on http://localhost:{port}")
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
