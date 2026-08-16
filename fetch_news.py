#!/usr/bin/env python3
"""
AI News Hub - AI资讯聚合站
自动从多个RSS源抓取AI领域资讯，生成美观的HTML页面。
"""

import feedparser
import ssl
import json
import os
import re
import hashlib
import socket
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============================================================
# 配置区：在这里添加/删除RSS源
# ============================================================
RSS_SOURCES = [
    # 英文源
    {"name": "TechCrunch", "url": "https://techcrunch.com/feed/", "lang": "en", "tag": "科技"},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml", "lang": "en", "tag": "科技"},
    {"name": "VentureBeat AI", "url": "https://venturebeat.com/category/ai/feed/", "lang": "en", "tag": "AI"},
    {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/", "lang": "en", "tag": "科技"},
    {"name": "Wired AI", "url": "https://www.wired.com/feed/tag/ai/latest/rss", "lang": "en", "tag": "AI"},
    {"name": "AI News", "url": "https://artificialintelligence-news.com/feed/", "lang": "en", "tag": "AI"},
    # 中文源（通过RSSHub公共实例）
    {"name": "机器之心", "url": "https://rsshub.app/jiqizhixin", "lang": "zh", "tag": "AI"},
    {"name": "36氪快讯", "url": "https://rsshub.app/36kr/newsflashes", "lang": "zh", "tag": "科技"},
    {"name": "爱范儿", "url": "https://rsshub.app/ifanr/news", "lang": "zh", "tag": "科技"},
    {"name": "AIBase", "url": "https://rsshub.app/aibase/news", "lang": "zh", "tag": "AI"},
    {"name": "量子位", "url": "https://rsshub.app/qbitai/news", "lang": "zh", "tag": "AI"},
]

# AI相关关键词（用于过滤非AI内容）
AI_KEYWORDS = [
    # 英文
    "ai", "artificial intelligence", "machine learning", "deep learning",
    "gpt", "chatgpt", "llm", "openai", "gemini", "claude", "midjourney",
    "neural network", "generative ai", "agi", "transformer", "diffusion",
    "copilot", "bard", "llama", "stable diffusion", "sora", "grok",
    "agent", "rag", "fine-tuning", "prompt", "multimodal",
    # 中文
    "AI", "人工智能", "机器学习", "深度学习", "大模型", "大语言模型",
    "智能体", "生成式", "文生图", "文生视频", "提示词", "微调",
    "智算", "算力", "AGI", "多模态", "向量数据库",
]

# 严重超时时间（秒）
FETCH_TIMEOUT = 15

# 输出目录
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def create_ssl_context():
    """创建不验证证书的SSL上下文（兼容性优先）"""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def clean_html(text):
    """去除HTML标签，保留纯文本"""
    if not text:
        return ""
    soup = BeautifulSoup(text, "html.parser")
    return soup.get_text(strip=True)


def truncate(text, length=200):
    """截断文本到指定长度"""
    if not text:
        return ""
    text = text.strip()
    if len(text) <= length:
        return text
    return text[:length].rsplit(" ", 1)[0] + "..."


def parse_date(entry):
    """从RSS条目中解析日期"""
    for field in ["published_parsed", "updated_parsed"]:
        if hasattr(entry, field) and getattr(entry, field):
            dt = getattr(entry, field)
            try:
                return datetime(*dt[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                continue
    # 尝试从字符串解析
    _parse_date_fn = getattr(feedparser, '_parse_date', None)
    for field in ["published", "updated"]:
        if hasattr(entry, field) and getattr(entry, field):
            try:
                if _parse_date_fn:
                    dt = _parse_date_fn(getattr(entry, field))
                else:
                    from email.utils import parsedate_to_datetime
                    dt = parsedate_to_datetime(getattr(entry, field))
                    if dt:
                        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                if dt:
                    return datetime(*dt[:6], tzinfo=timezone.utc)
            except Exception:
                continue
    return datetime.now(timezone.utc)


def is_ai_related(title, summary):
    """判断文章是否与AI相关"""
    text = (title + " " + summary).lower()
    return any(kw.lower() in text for kw in AI_KEYWORDS)


def extract_tags(title, summary):
    """从标题和摘要中提取标签"""
    text = (title + " " + summary).lower()
    tag_map = {
        "GPT": ["gpt", "chatgpt", "openai"],
        "Gemini": ["gemini", "google ai", "bard"],
        "Claude": ["claude", "anthropic"],
        "Llama": ["llama", "meta ai"],
        "文生图": ["midjourney", "stable diffusion", "dall-e", "文生图"],
        "文生视频": ["sora", "文生视频", "video generation"],
        "智能体": ["agent", "智能体", "autonomous"],
        "大模型": ["llm", "大模型", "大语言模型", "foundation model"],
        "开源": ["open source", "开源", "open weights"],
        "融资": ["funding", "raise", "融资", "估值", "billion"],
        "监管": ["regulation", "regulate", "监管", "法案", "ban"],
        "机器人": ["robot", "机器人", "humanoid"],
        "芯片": ["chip", "gpu", "nvidia", "芯片", "算力"],
    }
    tags = []
    for tag, keywords in tag_map.items():
        if any(kw in text for kw in keywords):
            tags.append(tag)
    return tags[:4]  # 最多4个标签


def download_rss(url, timeout=10):
    """用urllib下载RSS内容，带超时控制"""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; AINewsHub/1.0)"
    })
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read()


def fetch_single_source(source):
    """从单个RSS源抓取资讯"""
    articles = []
    try:
        # 先用urllib下载（带超时），再用feedparser解析
        raw = download_rss(source["url"], timeout=FETCH_TIMEOUT)
        feed = feedparser.parse(raw)
        if feed.bozo and not feed.entries:
            print(f"  [WARN] {source['name']}: 解析异常")
            return articles

        for entry in feed.entries[:30]:  # 每个源最多取30条
            title = clean_html(entry.get("title", ""))
            if not title:
                continue

            summary = clean_html(entry.get("summary", entry.get("description", "")))
            link = entry.get("link", "")
            date = parse_date(entry)

            # AI相关性过滤
            if not is_ai_related(title, summary):
                continue

            tags = extract_tags(title, summary)
            source_tag = source.get("tag", "")

            articles.append({
                "title": title,
                "summary": truncate(summary, 200),
                "link": link,
                "source": source["name"],
                "source_tag": source_tag,
                "date": date.isoformat(),
                "date_display": date.strftime("%m-%d %H:%M"),
                "timestamp": date.timestamp(),
                "tags": tags,
                "lang": source.get("lang", "en"),
            })

        print(f"  [OK] {source['name']}: {len(articles)} AI articles")
    except socket.timeout:
        print(f"  [TIMEOUT] {source['name']}: 超时({FETCH_TIMEOUT}s)")
    except Exception as e:
        print(f"  [FAIL] {source['name']}: {e}")
    return articles


def deduplicate(articles):
    """去重：基于标题的MD5哈希"""
    seen = set()
    unique = []
    for a in articles:
        # 标准化标题用于去重
        normalized = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]", "", a["title"].lower())
        h = hashlib.md5(normalized.encode()).hexdigest()
        if h not in seen:
            seen.add(h)
            unique.append(a)
    return unique


def fetch_all_news():
    """从所有RSS源并行抓取资讯"""
    print("=" * 60)
    print(f"AI News Hub - 开始抓取 ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
    print("=" * 60)

    all_articles = []
    # 多线程并行抓取，每个源最多等 FETCH_TIMEOUT 秒
    with ThreadPoolExecutor(max_workers=len(RSS_SOURCES)) as executor:
        future_to_source = {
            executor.submit(fetch_single_source, source): source
            for source in RSS_SOURCES
        }
        for future in as_completed(future_to_source, timeout=FETCH_TIMEOUT + 5):
            try:
                articles = future.result(timeout=FETCH_TIMEOUT + 5)
                all_articles.extend(articles)
            except Exception as e:
                source = future_to_source[future]
                print(f"  [FAIL] {source['name']}: {e}")

    print(f"\n  原始文章数: {len(all_articles)}")
    all_articles = deduplicate(all_articles)
    print(f"  去重后文章数: {len(all_articles)}")

    # 按时间排序（最新在前）
    all_articles.sort(key=lambda x: x["timestamp"], reverse=True)

    # 限制最多100条
    all_articles = all_articles[:100]
    print(f"  最终文章数: {len(all_articles)}")
    print("=" * 60)

    return all_articles


def generate_html(articles):
    """生成美观的HTML页面"""

    # 统计信息
    source_stats = {}
    tag_stats = {}
    for a in articles:
        source_stats[a["source"]] = source_stats.get(a["source"], 0) + 1
        for t in a["tags"]:
            tag_stats[t] = tag_stats.get(t, 0) + 1

    # 热门标签（按出现次数排序）
    popular_tags = sorted(tag_stats.items(), key=lambda x: -x[1])[:12]

    # 来源统计
    source_list = sorted(source_stats.items(), key=lambda x: -x[1])

    update_time = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 生成文章卡片HTML
    cards_html = ""
    for i, a in enumerate(articles):
        tags_html = "".join(f'<span class="tag">{t}</span>' for t in a["tags"])
        source_badge_class = "source-zh" if a["lang"] == "zh" else "source-en"
        cards_html += f"""
        <article class="news-card" data-tags="{','.join(a['tags'])}" data-source="{a['source']}" data-title="{a['title'].lower()}">
            <div class="card-header">
                <span class="source-badge {source_badge_class}">{a['source']}</span>
                <span class="date">{a['date_display']}</span>
            </div>
            <h3 class="card-title"><a href="{a['link']}" target="_blank" rel="noopener">{a['title']}</a></h3>
            <p class="card-summary">{a['summary']}</p>
            <div class="card-tags">{tags_html}</div>
        </article>"""

    # 生成标签筛选按钮
    tags_filter_html = '<button class="tag-filter active" data-tag="all">全部</button>'
    for tag, count in popular_tags:
        tags_filter_html += f'<button class="tag-filter" data-tag="{tag}">{tag} <span class="count">{count}</span></button>'

    # 生成来源统计
    sources_html = ""
    for name, count in source_list:
        sources_html += f'<div class="source-item"><span>{name}</span><span class="source-count">{count}</span></div>'

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI News Hub - AI资讯聚合</title>
    <meta name="description" content="每日自动聚合全球AI领域最新资讯">
    <meta name="keywords" content="AI,人工智能,资讯,聚合,机器学习,大模型">
    <style>
        :root {{
            --bg: #0d1117;
            --bg-card: #161b22;
            --bg-hover: #1c2128;
            --border: #30363d;
            --text: #e6edf3;
            --text-muted: #8b949e;
            --accent: #58a6ff;
            --accent-hover: #79c0ff;
            --green: #3fb950;
            --orange: #d29922;
            --red: #f85149;
            --purple: #bc8cff;
            --radius: 12px;
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.6;
        }}
        /* 导航栏 */
        .navbar {{
            position: sticky;
            top: 0;
            z-index: 100;
            background: rgba(13, 17, 23, 0.95);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid var(--border);
            padding: 14px 24px;
        }}
        .navbar-inner {{
            max-width: 1200px;
            margin: 0 auto;
            display: flex;
            align-items: center;
            gap: 16px;
            flex-wrap: wrap;
        }}
        .logo {{
            font-size: 22px;
            font-weight: 800;
            background: linear-gradient(135deg, var(--accent), var(--purple));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            white-space: nowrap;
        }}
        .logo span {{ font-size: 13px; font-weight: 400; color: var(--text-muted); }}
        .search-box {{
            flex: 1;
            min-width: 200px;
            max-width: 400px;
            position: relative;
        }}
        .search-box input {{
            width: 100%;
            padding: 8px 14px 8px 36px;
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 8px;
            color: var(--text);
            font-size: 14px;
            outline: none;
            transition: border-color 0.2s;
        }}
        .search-box input:focus {{ border-color: var(--accent); }}
        .search-box::before {{
            content: '';
            position: absolute;
            left: 12px;
            top: 50%;
            transform: translateY(-50%);
            width: 14px;
            height: 14px;
            background: var(--text-muted);
            -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2'%3E%3Ccircle cx='11' cy='11' r='8'/%3E%3Cpath d='m21 21-4.35-4.35'/%3E%3C/svg%3E") no-repeat;
            mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2'%3E%3Ccircle cx='11' cy='11' r='8'/%3E%3Cpath d='m21 21-4.35-4.35'/%3E%3C/svg%3E") no-repeat;
        }}
        .update-time {{
            font-size: 12px;
            color: var(--text-muted);
            white-space: nowrap;
        }}
        .update-time::before {{
            content: '';
            display: inline-block;
            width: 8px;
            height: 8px;
            background: var(--green);
            border-radius: 50%;
            margin-right: 6px;
            animation: pulse 2s infinite;
        }}
        @keyframes pulse {{
            0%, 100% {{ opacity: 1; }}
            50% {{ opacity: 0.4; }}
        }}
        /* 主布局 */
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px 24px;
            display: grid;
            grid-template-columns: 1fr 280px;
            gap: 24px;
        }}
        /* 标签筛选 */
        .tag-bar {{
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            margin-bottom: 20px;
        }}
        .tag-filter {{
            padding: 6px 14px;
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 20px;
            color: var(--text-muted);
            font-size: 13px;
            cursor: pointer;
            transition: all 0.2s;
        }}
        .tag-filter:hover {{ border-color: var(--accent); color: var(--text); }}
        .tag-filter.active {{
            background: var(--accent);
            color: #fff;
            border-color: var(--accent);
        }}
        .tag-filter .count {{ opacity: 0.6; font-size: 11px; }}
        /* 资讯卡片 */
        .news-grid {{
            display: flex;
            flex-direction: column;
            gap: 16px;
        }}
        .news-card {{
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: var(--radius);
            padding: 18px 20px;
            transition: all 0.2s;
        }}
        .news-card:hover {{
            background: var(--bg-hover);
            border-color: var(--accent);
            transform: translateY(-1px);
        }}
        .card-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }}
        .source-badge {{
            font-size: 12px;
            font-weight: 600;
            padding: 2px 10px;
            border-radius: 4px;
        }}
        .source-en {{ background: rgba(88, 166, 255, 0.15); color: var(--accent); }}
        .source-zh {{ background: rgba(188, 140, 255, 0.15); color: var(--purple); }}
        .date {{ font-size: 12px; color: var(--text-muted); }}
        .card-title {{
            font-size: 16px;
            font-weight: 600;
            margin-bottom: 8px;
            line-height: 1.4;
        }}
        .card-title a {{
            color: var(--text);
            text-decoration: none;
        }}
        .card-title a:hover {{ color: var(--accent-hover); }}
        .card-summary {{
            font-size: 14px;
            color: var(--text-muted);
            margin-bottom: 10px;
        }}
        .card-tags {{ display: flex; gap: 6px; flex-wrap: wrap; }}
        .tag {{
            font-size: 11px;
            padding: 2px 8px;
            background: rgba(110, 118, 129, 0.2);
            border-radius: 4px;
            color: var(--text-muted);
        }}
        /* 侧边栏 */
        .sidebar {{
            display: flex;
            flex-direction: column;
            gap: 20px;
        }}
        .sidebar-card {{
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: var(--radius);
            padding: 18px;
        }}
        .sidebar-card h4 {{
            font-size: 14px;
            color: var(--text-muted);
            margin-bottom: 14px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .source-item {{
            display: flex;
            justify-content: space-between;
            padding: 6px 0;
            font-size: 13px;
            border-bottom: 1px solid var(--border);
        }}
        .source-item:last-child {{ border-bottom: none; }}
        .source-count {{
            color: var(--green);
            font-weight: 600;
        }}
        .stat-number {{
            font-size: 32px;
            font-weight: 800;
            color: var(--accent);
        }}
        .stat-label {{ font-size: 13px; color: var(--text-muted); }}
        /* 空状态 */
        .empty {{
            text-align: center;
            padding: 60px 20px;
            color: var(--text-muted);
        }}
        /* 页脚 */
        footer {{
            text-align: center;
            padding: 30px 20px;
            color: var(--text-muted);
            font-size: 13px;
            border-top: 1px solid var(--border);
            margin-top: 40px;
        }}
        footer a {{ color: var(--accent); text-decoration: none; }}
        /* 响应式 */
        @media (max-width: 900px) {{
            .container {{
                grid-template-columns: 1fr;
            }}
            .sidebar {{ order: -1; }}
        }}
        @media (max-width: 600px) {{
            .navbar-inner {{ gap: 8px; }}
            .search-box {{ max-width: 100%; }}
            .container {{ padding: 16px; }}
            .news-card {{ padding: 14px; }}
            .card-title {{ font-size: 15px; }}
        }}
    </style>
</head>
<body>
    <nav class="navbar">
        <div class="navbar-inner">
            <div class="logo">AI News Hub <span>AI资讯聚合</span></div>
            <div class="search-box">
                <input type="text" id="search" placeholder="搜索资讯..." oninput="filterNews()">
            </div>
            <div class="update-time">更新于 {update_time}</div>
        </div>
    </nav>

    <div class="container">
        <main>
            <div class="tag-bar">{tags_filter_html}</div>
            <div class="news-grid" id="newsGrid">
                {cards_html}
            </div>
            <div class="empty" id="emptyState" style="display:none;">
                <p>没有找到匹配的资讯</p>
            </div>
        </main>
        <aside class="sidebar">
            <div class="sidebar-card">
                <h4>今日数据</h4>
                <div class="stat-number">{len(articles)}</div>
                <div class="stat-label">AI资讯条目</div>
                <div style="margin-top:12px;">
                    <div class="stat-number" style="font-size:24px;">{len(source_list)}</div>
                    <div class="stat-label">内容来源</div>
                </div>
            </div>
            <div class="sidebar-card">
                <h4>来源分布</h4>
                {sources_html}
            </div>
            <div class="sidebar-card">
                <h4>关于本站</h4>
                <p style="font-size:13px;color:var(--text-muted);line-height:1.6;">
                    本站每日自动聚合全球AI领域最新资讯，数据来自多个公开RSS源，由程序自动抓取、过滤和排序。
                </p>
                <p style="font-size:12px;color:var(--text-muted);margin-top:8px;">
                    搭建你自己的聚合站请参考项目文档。
                </p>
            </div>
        </aside>
    </div>

    <footer>
        <p>AI News Hub &copy; 2026 | 自动聚合 · 每日更新</p>
        <p style="margin-top:6px;">内容版权归原作者所有，本站仅做信息聚合</p>
    </footer>

    <script>
        let activeTag = 'all';
        let searchTerm = '';

        function filterNews() {{
            searchTerm = document.getElementById('search').value.toLowerCase();
            applyFilters();
        }}

        function applyFilters() {{
            const cards = document.querySelectorAll('.news-card');
            let visible = 0;
            cards.forEach(card => {{
                const tags = card.dataset.tags || '';
                const title = card.dataset.title || '';
                const tagMatch = activeTag === 'all' || tags.includes(activeTag);
                const searchMatch = !searchTerm || title.includes(searchTerm);
                if (tagMatch && searchMatch) {{
                    card.style.display = '';
                    visible++;
                }} else {{
                    card.style.display = 'none';
                }}
            }});
            document.getElementById('emptyState').style.display = visible === 0 ? 'block' : 'none';
        }}

        document.querySelectorAll('.tag-filter').forEach(btn => {{
            btn.addEventListener('click', () => {{
                document.querySelectorAll('.tag-filter').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                activeTag = btn.dataset.tag;
                applyFilters();
            }});
        }});
    </script>
</body>
</html>"""

    return html


def main():
    """主函数"""
    # 抓取所有资讯
    articles = fetch_all_news()

    if not articles:
        print("\n[WARN] 未抓取到任何文章，生成空页面")
        articles = []

    # 生成HTML
    html = generate_html(articles)

    # 确保输出目录存在
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 写入HTML文件
    output_path = os.path.join(OUTPUT_DIR, "index.html")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n[DONE] 页面已生成: {output_path}")
    print(f"  文章数: {len(articles)}")
    print(f"  更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # 同时保存JSON数据（方便调试和后续使用）
    json_path = os.path.join(OUTPUT_DIR, "data.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "update_time": datetime.now().isoformat(),
            "article_count": len(articles),
            "articles": articles,
        }, f, ensure_ascii=False, indent=2)
    print(f"  数据文件: {json_path}")


if __name__ == "__main__":
    main()
