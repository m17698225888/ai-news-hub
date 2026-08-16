# AI News Hub - AI资讯聚合站

每天自动抓取全球AI领域最新资讯，生成美观的网页，**完全免费、自动运行、无需服务器**。

## 它是怎么赚钱的

1. **流量变现**：网站每天自动更新AI资讯，吸引AI从业者/爱好者访问，流量起来后挂 Google AdSense 或联盟广告
2. **导流变现**：在页面中加入你的公众号/社群二维码，把流量导入私域变现
3. **付费订阅**：后续可增加邮件订阅功能，提供每日AI资讯摘要邮件（付费版加深度分析）

先跑起来、攒流量，变现是水到渠成的事。

## 5分钟部署指南（零基础也能做）

### 第1步：注册GitHub账号（已有跳过）

访问 https://github.com 注册，免费的。

### 第2步：上传项目

1. 点击 GitHub 首页的 `New repository` 按钮
2. 仓库名填 `ai-news-hub`，选 `Public`（公开），点 `Create repository`
3. 把本项目的所有文件上传到仓库（拖拽上传即可）

### 第3步：开启GitHub Pages

1. 进入仓库的 `Settings` → `Pages`
2. `Source` 选择 `GitHub Actions`
3. 保存

### 第4步：触发首次运行

1. 进入仓库的 `Actions` 标签页
2. 左侧选择 `Update AI News`
3. 点击 `Run workflow` → `Run workflow`
4. 等待约2分钟，运行完成后回到 `Settings` → `Pages` 就能看到你的网站地址了

**之后每天北京时间8点自动更新，完全不用管。**

## 项目结构

```
ai-news-hub/
├── fetch_news.py              # 核心脚本：抓取RSS + 生成HTML
├── requirements.txt           # Python依赖
├── .github/workflows/
│   └── update.yml             # GitHub Actions定时任务配置
├── output/                    # 生成的网页（自动产出）
│   ├── index.html             # 网站首页
│   └── data.json              # 结构化数据
└── README.md                  # 本文件
```

## 自定义配置

### 添加/删除RSS源

编辑 `fetch_news.py` 顶部的 `RSS_SOURCES` 列表：

```python
RSS_SOURCES = [
    {"name": "显示名称", "url": "RSS地址", "lang": "en或zh", "tag": "分类标签"},
    # 添加更多源...
]
```

常用RSS源：
- TechCrunch: `https://techcrunch.com/feed/`
- The Verge: `https://www.theverge.com/rss/index.xml`
- VentureBeat AI: `https://venturebeat.com/category/ai/feed/`
- 机器之心: `https://rsshub.app/jiqizhixin`
- 36氪快讯: `https://rsshub.app/36kr/newsflashes`
- 量子位: `https://rsshub.app/qbitai/news`

### 修改更新频率

编辑 `.github/workflows/update.yml` 中的 cron 表达式：

```yaml
cron: '0 0 * * *'    # 每天北京时间8:00（UTC 0:00）
cron: '0 */6 * * *'  # 每6小时更新一次
cron: '0 * * * *'    # 每小时更新一次
```

### 修改AI关键词过滤

编辑 `fetch_news.py` 中的 `AI_KEYWORDS` 列表，添加或删除关键词。

### 修改页面样式

页面HTML和CSS都在 `fetch_news.py` 的 `generate_html()` 函数中，修改CSS变量即可换色：

```python
--bg: #0d1117;       # 背景色
--accent: #58a6ff;   # 主题色
--purple: #bc8cff;   # 次要色
```

## 变现进阶

### 1. 挂广告（流量起来后）

在 `generate_html()` 函数的HTML模板中插入广告代码：

```html
<!-- Google AdSense -->
<ins class="adsbygoogle" style="display:block" ...></ins>
```

### 2. 导流私域

在侧边栏的"关于本站"卡片中加入你的二维码或公众号引导。

### 3. 邮件订阅

后续可在GitHub Actions中加入邮件发送步骤，每天自动把资讯摘要发给订阅者。

## 常见问题

**Q: GitHub Pages 免费吗？**
A: 完全免费，公开仓库无限流量。

**Q: 需要域名吗？**
A: 不需要。GitHub提供 `用户名.github.io/ai-news-hub` 的免费地址。有自己域名可以在Pages设置中绑定。

**Q: RSS源抓不到怎么办？**
A: 部分源可能临时不可用，脚本会自动跳过失败的源，不影响其他源的正常抓取。

**Q: 可以换成其他主题吗？**
A: 可以。把 `AI_KEYWORDS` 和 `RSS_SOURCES` 换成其他领域的关键词和源即可，比如加密货币、远程招聘、省钱优惠等。
