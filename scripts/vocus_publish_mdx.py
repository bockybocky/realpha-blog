# -*- coding: utf-8 -*-
"""把 blog 的 .zh-TW.mdx 直接轉成方格子文章並發佈（lexical JSON + vocus HTML）。

為什麼存在：先前每篇都把內文手抄成 Python 的 BLOCKS DSL（vocus_publish_ep68x.py 那批），
一篇抄一次、三篇抄三次，抄錯了兩邊內容就不一致。改成讀 mdx 當唯一來源。

用法：
    python vocus_publish_mdx.py prep  <slug> [<slug> ...]     # 傳封面 + 開草稿 → vocus_ids.json
    python vocus_publish_mdx.py draft <slug> [...]            # 上稿到草稿（不公開）
    python vocus_publish_mdx.py publish <slug> [...]          # 上稿並公開

slug ＝ blog 的檔名主幹（src/content/blog/<slug>.zh-TW.mdx）。
token 從 scratchpad 的 vocus_token.txt 讀（見 vocus-publish skill §token 取得）。
節點與 API 慣例沿用 vocus_publish_ep682_ep541.py。
"""
import json, math, os, re, struct, sys, uuid, datetime, textwrap
from html import escape
import urllib.request, urllib.error

ROOT = r'C:\Users\Charles\projects\realpha-blog'
# 2026-08-22 點狀修（合議庭裁決 S2）：預設改指 blog_auto（ids SoT，與每晚排程同源、figures 工具同目錄）。
# 代價：舊預設不設 env 會 401 硬撞牆＝意外保險絲；改後零設定就能對正式帳號開真草稿。
#    保險絲換成 SKILL.md 第 0 步「線上實搜這篇發過沒有」（DEC-0523），不是消失。
SP = os.environ.get('VOCUS_SP') or r'C:\Users\Charles\scripts\blog_auto'
TOK = open(os.path.join(SP, 'vocus_token.txt'), encoding='utf-8').read().strip()
IDS_PATH = os.path.join(SP, 'vocus_ids.json')
CATEGORY = {'_id': '5a978e00fd897800016874cc', 'title': '投資理財', 'score': 0}
BLOG = 'https://blog.getrealpha.com'

# 非投資文 slug（isInvestment 不勾；分類仍沿用沙龍預設）
NON_INVESTMENT = {'aiatcl-ai-literacy-cert-2026-12', 'new-year-c-drive-cleanup-2026-12', 'ai-system-auto-backup-2026-12', 'old-phone-homework-companion-2026-12', 'xiaodi-esp32-voice-assistant-2026-12', 'mcp-vs-cli-2026-12', 'costco-subscription-scam-email-2026-11', 'dayanjue-phone-dashboard-tailscale', 'duokan-mihon-kids-filter-2026-11', 'hackertube-zh-curated-youtube-2026-11', 'notebooklm-open-textbooks-2026-11', 'colab-gpu-runner-minimax-h3-2026-10', 'pour-over-coffee-simulation-2026-10', 'coffee-roaster-simulation-2026-10', 'opencode-confidential-model-choice-2026-10', 'espresso-machine-drawing-and-simulation-2026-10', 'mio-daily-ai-short-film', 'daijoubu-ai-short-film', 'xiaotian-2026-10-12-mac-studio-beyond-llm', 'sweetvox-room-measurement-2026-10', 'keep-learning-in-the-age-of-llms-2026-10', 'old-laptop-ai-server-2026-10', 'webcam-read-aloud-english-2026-10', 'opencode-go-vs-openrouter-deepseek-privacy-2026-10', 'vast-gpu-rental-notes-2026-10', 'free-llm-api-vs-omniroute-2026-10', 'huggingface-spaces-free-ai-app-2026-10', 'mla-c01-four-week-route', 'mla-c01-ai-tutor', 'herdr-complete-guide', 'herdr-codexbar-jianguo-quota-dispatch', 'xiaotian-2026-09-07-mac-ane-inference-1-8x', 'codexbar-quota-dispatch','lunchuizhe-2026-09-05-ten-dollars-one-request', 'lunchuizhe-2026-09-06-subscription-is-a-clock', 'caleb-2026-09-04-token-efficient-is-not-cost-efficient', 'tao-2026-08-28-six-math-essentials','local-ai-hardware-worth-it', 'herdr-agent-automation-vocus', 'lunchuizhe-2026-08-11-ai-content-factory', 'hardware-is-hard',
                  'lunchuizhe-2026-08-31-pick-your-model-and-agent', 'tao-2026-08-31-ai-math-drunk-genius', 'runpod-vs-local-gpu-2026-09', 'tao-2026-09-02-coin-game-human-ai-division', 'kelly-tsai-graph-engineering-2026-09', 'lunchuizhe-2026-08-23-no-best-agent-only-right-seat', 'my-creative-path-2026-09', 'fear-of-blowing-up-2026-09', 'xiaotian-2026-09-03-evox-swarm-social-rsi',
                  'dont-let-ai-say-no-problem', 'video-memory-without-the-cloud',
                  'aice-ai-engineering-cert-prep', 'aice-must-know-concepts', 'read-the-source-before-you-install',
                  'lunchuizhe-2026-09-17-mac-mini-ai-control-desk', 'xiaotian-2026-04-25-qwen-27b-20-to-184-tokens',
                  'the-stimulated-mind-cognitive-athlete'}

# 只發方格子、不上部落格的文（部落格端 draft: true），文末不放部落格回鏈，否則是死連結
NO_BLOGLINK = {'taiex-2026-10-15-pullback-past-5-percent'}

# 付費房間文：讀者已付費，文中與文末都不放「加入沙龍免費會員」與「點愛心」的邀請
NO_CTA = {'taiex-2026-10-15-pullback-past-5-percent'}

# 方格子關鍵字用中文才有搜尋價值，frontmatter 的英文 tag 不直接沿用
TAGS = {
    'new-year-c-drive-cleanup-2026-12': ['AI', '年度回顧', '新年', '備份', '生活'],
    'aiatcl-ai-literacy-cert-2026-12': ['AI', '證照', '考試準備', '台灣人工智慧學校', '學習資源'],
    'ai-system-auto-backup-2026-12': ['AI', '備份', '資料安全', '自動化', '教學'],
    'old-phone-homework-companion-2026-12': ['HTC', '舊手機', '陪讀', 'Android', '教學'],
    'xiaodi-esp32-voice-assistant-2026-12': ['ESP32', '語音助理', '小智AI', '開源硬體', '教學'],
    'costco-subscription-scam-email-2026-11': ['詐騙', '釣魚信', '好市多', '網路安全', '檢舉'],
    'dayanjue-phone-dashboard-tailscale': ['Tailscale', 'Python', '手機', 'AI 代理', '資安'],
    'duokan-mihon-kids-filter-2026-11': ['電紙書', 'Mihon', '家長控制', '兒童', '開源'],
    'hackertube-zh-curated-youtube-2026-11': ['HackerTube', 'Hacker News', 'YouTube', 'Karpathy', '金屬材料學'],
    'notebooklm-open-textbooks-2026-11': ['NotebookLM', '開放教科書', 'OpenStax', '自學', 'AI 工具'],
    'colab-gpu-runner-minimax-h3-2026-10': ['Colab', 'GPU', 'MiniMax', 'AI影片', '開源'],
    'opencode-confidential-model-choice-2026-10': ['OpenCode', 'DeepSeek', '資料隱私', 'AI 工具', '零留存'],
    'taiex-2026-10-15-pullback-past-5-percent': ['台股', '加權指數', '回測', '籌碼', '外資期貨'],
    'pour-over-coffee-simulation-2026-10': ['手沖咖啡', '互動圖', '模擬', '做中學', '工具教學'],
    'coffee-roaster-simulation-2026-10': ['咖啡烘焙', '互動圖', '模擬', '做中學', '工具教學'],
    'espresso-machine-drawing-and-simulation-2026-10': ['濃縮咖啡', '互動圖', '模擬', '做中學', '工具教學'],
    'mio-daily-ai-short-film': ['AI影片', 'AI角色', 'Colab', '原創小電影', '幕後'],
    'xiaotian-2026-10-12-mac-studio-beyond-llm': ['AI工具', 'Mac Studio', '本地模型', '工作流'],
    'daijoubu-ai-short-film': ['AI角色', '原創小電影', '寫作', '幕後'],
    'keep-learning-in-the-age-of-llms-2026-10': ['AI 學習', '學習方法', '大型語言模型', '超牢記憶法', '自學'],
    'old-laptop-ai-server-2026-10': ['舊電腦', 'Linux', 'Omarchy', 'Claude Code', 'AI 工具'],
    'opencode-go-vs-openrouter-deepseek-privacy-2026-10': ['DeepSeek', 'OpenCode Go', 'OpenRouter', '資料隱私', 'AI 工具'],
    'vast-gpu-rental-notes-2026-10': ['GPU', '雲端租卡', 'vast', 'RunPod', 'AI 工具'],
    'free-llm-api-vs-omniroute-2026-10': ['Free LLM API', 'OmniRoute', 'AI 工具', '資料隱私', '工具教學'],
    'sweetvox-room-measurement-2026-10': ['甜嗓', '房間聲學', '等化器', '開源', '音響'],
    'huggingface-spaces-free-ai-app-2026-10': ['Hugging Face', 'AI 小程式', '顯示卡', '工具教學', 'vast'],
    'coming-storm-fear-needs-a-decision': ['讀書筆記', '地緣政治', '大戰將至', '台海', '歷史'],
    'herdr-complete-guide': ['herdr', 'AI agent', '終端機', '工具教學', '工作流'],
    'herdr-codexbar-jianguo-quota-dispatch': ['AI agent', '額度', 'CodexBar', '監國協議', '自動化'],
    'read-the-source-before-you-install': ['AI應用落地', '資安', '開源軟體', 'AI工具', '教學'],
    'xiaotian-2026-09-11-mavis-system-level-agent': ['AI助手', '馬維斯', '電腦設定', 'AI應用落地', '新手'],
    'lunchuizhe-2026-09-14-local-ai-gpu-new-vs-old': ['本地AI', '顯卡', 'BF16', 'AMD', '硬體選購'],
    'lunchuizhe-2026-09-17-mac-mini-ai-control-desk': ['本地AI', 'Mac mini', '顯卡', '硬體選購', 'AI agent'],
    'xiaotian-2026-04-25-qwen-27b-20-to-184-tokens': ['本地AI', 'Qwen', '量化', '推理加速', '瓶頸'],
    'snow-2026-09-02-earnings-call-fy27q2': ['讀法說會', 'Snowflake', '財報', '軟體股', '投資教育'],
    'the-stimulated-mind-cognitive-athlete': ['讀書筆記', '大腦健康', '專注力', '失智預防', '工作方法'],
    'uncommon-sense-how-many-monkeys': ['新書讀書會', '讀書筆記', '機率', '倖存者偏差', '投資心理'],
    'crisis-engineering-no-one-is-coming': ['讀書筆記', '危機管理', '複雜系統', '風控', '持股檢查'],
    'apple-first-50-years-toll-booth': ['讀書筆記', '蘋果', '商業模式', '庫藏股', '反壟斷'],
    'infinity-machine-who-pays-for-compute': ['讀書筆記', 'DeepMind', '資本支出', '自由現金流', 'AI供應鏈'],
    'codexbar-quota-dispatch': ['AI工具', 'AI agent', '訂閱', '額度', 'CodexBar'],
    'lunchuizhe-2026-09-05-ten-dollars-one-request': ['AI工具', 'token', '訂閱', '本地AI', 'AI agent'],
    'lunchuizhe-2026-09-06-subscription-is-a-clock': ['AI工具', '訂閱', '額度', '本地AI', 'AI agent'],
    'caleb-2026-09-04-token-efficient-is-not-cost-efficient': ['AI工具', '跑分', 'token', 'AI agent', '決策思考'],
    'tao-2026-08-28-six-math-essentials': ['陶哲軒', '數學', '機率', '風險管理', '決策思考'],
    'free-us-stock-data-dividend-trap': ['美股', '資料庫', '回測', '生存者偏差', '投資工具'],
    'local-ai-hardware-worth-it': ['本地AI', '硬體', 'NPU', '決策思考', 'AI工具'],
    'gooaye-ep683-cannot-see-the-mountain': ['股癌', '槓桿', '風險管理', '回測'],
    'gooaye-ep684-liquidity-carries-and-capsizes': ['股癌', '流動性', '風險管理'],
    'macromicro-ep209-the-half-eaten-peach': ['財經M平方', '資本支出', '自由現金流', '聯準會'],
    'serenity-x-reading-method': ['光通訊', '研究方法', '美股', '投資心得'],
    'herdr-agent-automation-vocus': ['AI', '終端機', '自動化', '工程方法', 'coding agent'],
    'lunchuizhe-2026-08-11-ai-content-factory': ['AI', '創作者經濟', 'YouTube', 'AI內容', '自媒體'],
    'lunchuizhe-2026-08-31-pick-your-model-and-agent': ['AI工具', 'AI agent', '本地AI', 'DeepSeek', '決策思考'],
    'lunchuizhe-2026-09-01-can-you-still-buy-it': ['記憶體', '蘋果', 'AI基礎建設', '供應鏈', '美股'],
    'xiaotian-2026-09-03-evox-swarm-social-rsi': ['AI agent', '蜂群', '多Agent', 'AI工具', '自我改進'],
    'tao-2026-08-31-ai-math-drunk-genius': ['陶哲軒', 'AI', '數學', '科學方法', '決策思考'],
    'tao-2026-09-02-coin-game-human-ai-division': ['陶哲軒', 'AI', '人機協作', '數學', 'AI工具'],
    'tao-2026-09-04-answers-without-understanding': ['陶哲軒', 'AI', '決策思考', '投資心法', '研究方法'],
    'kelly-tsai-graph-engineering-2026-09': ['AI agent', 'Graph Engineering', '多Agent', 'AI工具', 'LangGraph'],
    'lunchuizhe-2026-08-23-no-best-agent-only-right-seat': ['AI agent', 'Codex', 'DeepSeek', '本地AI', 'AI工具'],
    'my-creative-path-2026-09': ['我的創作之路', '寫作', '創作', '劉墉'],
    'fear-of-blowing-up-2026-09': ['內心的恐懼', '恐懼', '交易', '停損'],
    'runpod-vs-local-gpu-2026-09': ['RunPod', '雲端GPU', '本地AI', '語音辨識', 'Whisper'],
    'sk-hynix-hbm-moat': ['半導體', '記憶體', 'HBM', '護城河', '美股'],
    'central-bank-two-traps': ['央行', '總體經濟', '穩定幣', '通膨'],
    'hardware-is-hard': ['硬體', '供應鏈', '新創', '護城河'],
    'supply-chained-midyear-2026': ['AI', '半導體', '供應鏈', '通膨', '美股'],
    'video-memory-without-the-cloud': ['AI工具', '開源', '本地AI', '向量搜尋', '資料隱私'],
    'mla-c01-four-week-route': ['AWS', 'MLA-C01', 'AI證照', '學習方法', '考試準備'],
    'mla-c01-ai-tutor': ['AWS', 'MLA-C01', 'AI證照', 'AI學習', '學習方法'],
    'aice-ai-engineering-cert-prep': ['AI證照', '資策會', 'AICE', '學習方法', '考試準備'],
    'aice-must-know-concepts': ['AI證照', 'AICE', '機器學習', 'AI入門', '學習筆記'],
}

SUGGESTED_TAGS_PATH = os.path.join(SP, 'vocus_tags_suggested.json')
try:
    SUGGESTED_TAGS = json.load(open(SUGGESTED_TAGS_PATH, encoding='utf-8'))
except (OSError, ValueError):
    SUGGESTED_TAGS = {}

# 封面檔名不一定等於 slug（早期幾篇用短名），對不上時在這裡指名
COVERS = {
    'new-year-c-drive-cleanup-2026-12': 'new-year-c-drive-cleanup-2026-12.png',
    'aiatcl-ai-literacy-cert-2026-12': 'aiatcl-ai-literacy-cert-2026-12.png',
    'ai-system-auto-backup-2026-12': 'ai-system-auto-backup-2026-12.png',
    'old-phone-homework-companion-2026-12': 'old-phone-homework-companion-2026-12.png',
    'xiaodi-esp32-voice-assistant-2026-12': 'xiaodi-esp32-voice-assistant-2026-12.png',
    'mcp-vs-cli-2026-12': 'mcp-vs-cli-2026-12.png',
    'warsh-rate-hike-truth-2026-11': 'warsh-rate-hike-truth-2026-11.png',
    'costco-subscription-scam-email-2026-11': 'costco-subscription-scam-email-2026-11.png',
    'dayanjue-phone-dashboard-tailscale': 'dayanjue-phone-dashboard-tailscale.png',
    'duokan-mihon-kids-filter-2026-11': 'duokan-mihon-kids-filter-2026-11.png',
    'notebooklm-open-textbooks-2026-11': 'notebooklm-open-textbooks-2026-11.png',
    'hackertube-zh-curated-youtube-2026-11': 'hackertube-zh-curated-youtube-2026-11.png',
    'colab-gpu-runner-minimax-h3-2026-10': 'colab-gpu-runner-minimax-h3-2026-10.png',
    'opencode-confidential-model-choice-2026-10': 'opencode-confidential-model-choice-2026-10.png',
    'pour-over-coffee-simulation-2026-10': 'pour-over-coffee-simulation-2026-10.png',
    'coffee-roaster-simulation-2026-10': 'coffee-roaster-simulation-2026-10.png',
    'espresso-machine-drawing-and-simulation-2026-10': 'espresso-machine-drawing-and-simulation-2026-10.png',
    'mio-daily-ai-short-film': 'mio-daily-ai-short-film.png',
    'xiaotian-2026-10-12-mac-studio-beyond-llm': 'xiaotian-2026-10-12-mac-studio-beyond-llm.png',
    'daijoubu-ai-short-film': 'daijoubu-ai-short-film.png',
    'sweetvox-room-measurement-2026-10': 'sweetvox-room-measurement-2026-10.png',
    'burry-microsoft-lease-accounting-2026-10': 'burry-microsoft-lease-accounting-2026-10.png',
    'keep-learning-in-the-age-of-llms-2026-10': 'keep-learning-in-the-age-of-llms-2026-10.png',
    'old-laptop-ai-server-2026-10': 'old-laptop-ai-server-2026-10.png',
    'opencode-go-vs-openrouter-deepseek-privacy-2026-10': 'opencode-go-vs-openrouter-deepseek-privacy-2026-10.png',
    'vast-gpu-rental-notes-2026-10': 'vast-gpu-rental-notes-2026-10.png',
    'free-llm-api-vs-omniroute-2026-10': 'free-llm-api-vs-omniroute-2026-10.png',
    'huggingface-spaces-free-ai-app-2026-10': 'huggingface-spaces-free-ai-app-2026-10.png',
    'coming-storm-fear-needs-a-decision': 'coming-storm-fear-needs-a-decision.png',
    'the-stimulated-mind-cognitive-athlete': 'the-stimulated-mind-cognitive-athlete.png',
    'herdr-complete-guide': 'herdr-complete-guide.png',
    'herdr-codexbar-jianguo-quota-dispatch': 'herdr-codexbar-jianguo-quota-dispatch.png',
    'read-the-source-before-you-install': 'read-the-source-before-you-install.png',
    'xiaotian-2026-09-11-mavis-system-level-agent': 'xiaotian-2026-09-11-mavis-system-level-agent.png',
    'lunchuizhe-2026-09-14-local-ai-gpu-new-vs-old': 'lunchuizhe-2026-09-14-local-ai-gpu-new-vs-old.png',
    'lunchuizhe-2026-09-17-mac-mini-ai-control-desk': 'lunchuizhe-2026-09-17-mac-mini-ai-control-desk.png',
    'xiaotian-2026-04-25-qwen-27b-20-to-184-tokens': 'xiaotian-2026-04-25-qwen-27b-20-to-184-tokens.png',
    'snow-2026-09-02-earnings-call-fy27q2': 'snow-2026-09-02-earnings-call-fy27q2.png',
    'uncommon-sense-how-many-monkeys': 'uncommon-sense-how-many-monkeys.png',
    'crisis-engineering-no-one-is-coming': 'crisis-engineering-no-one-is-coming.png',
    'apple-first-50-years-toll-booth': 'apple-first-50-years-toll-booth.png',
    'infinity-machine-who-pays-for-compute': 'infinity-machine-who-pays-for-compute.png',
    'codexbar-quota-dispatch': 'codexbar-quota-dispatch-cover.png',
    'lunchuizhe-2026-09-05-ten-dollars-one-request': 'lunchuizhe-2026-09-05-ten-dollars-one-request-cover.png',
    'lunchuizhe-2026-09-06-subscription-is-a-clock': 'lunchuizhe-2026-09-06-subscription-is-a-clock.png',
    'caleb-2026-09-04-token-efficient-is-not-cost-efficient': 'caleb-2026-09-04-token-efficient-is-not-cost-efficient.png',
    'tao-2026-08-28-six-math-essentials': 'tao-2026-08-28-six-math-essentials.png',
    'local-ai-hardware-worth-it': 'local-ai-hardware-worth-it.png',
    'gooaye-ep683-cannot-see-the-mountain': 'gooaye-ep683-cover.png',
    'gooaye-ep684-liquidity-carries-and-capsizes': 'gooaye-ep684-cover.png',
    'herdr-agent-automation-vocus': 'herdr-agent-automation.png',
    # 2026-08-18：前後編兩篇共用同一張封面（後編的專屬封面當初沒產生成功，
    # mdx 指向的檔案是 404，已一併改指這張）
    'invsunday-2026-08-02-rehacq-interfm': 'invsunday-rehacq-takahashi-media-cover.png',
    'video-memory-without-the-cloud': 'video-memory-without-the-cloud.png',
    'mla-c01-four-week-route': 'mla-c01-four-week-route.png',
    'mla-c01-ai-tutor': 'mla-c01-ai-tutor.png',
    'aice-ai-engineering-cert-prep': 'aice-ai-engineering-cert-prep.png',
    'aice-must-know-concepts': 'aice-must-know-concepts.png',
    'free-us-stock-data-dividend-trap': 'free-us-stock-data-dividend-trap.png',
}


# ---------- mdx → blocks ----------
def parse_frontmatter(text):
    if not text.startswith('---'):
        raise ValueError('mdx 缺 frontmatter')
    end = text.index('\n---', 3)
    fm, body = text[3:end], text[end + 4:]
    out, key, buf = {}, None, []
    for line in fm.splitlines():
        m = re.match(r'^([a-zA-Z]+):\s*(.*)$', line)
        if m:
            if key:
                out[key] = ' '.join(buf).strip()
            key, buf = m.group(1), [m.group(2)]
        elif key:
            buf.append(line.strip())
    if key:
        out[key] = ' '.join(buf).strip()
    for k, v in out.items():
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] == '"':
            v = v[1:-1]
        out[k] = v
    return out, body.lstrip('\n')


def mdx_to_blocks(body):
    """把 mdx 內文轉成 vocus_publish 的 blocks。粗體 **x** 原樣留給 parse_runs 處理。"""
    blocks, lines, i = [], body.split('\n'), 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1
            continue
        # Fenced code block：不要讓 ``` 及程式碼行落入一般段落。
        # 開頭允許最多三格縮排；結尾需使用相同的 fence 字元，且長度不短於開頭。
        m_fence = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', ln)
        if m_fence:
            fence, info = m_fence.group(1), m_fence.group(2).strip()
            language = info.split()[0] if info else ''
            code_lines = []
            i += 1
            while i < len(lines):
                close = re.match(r'^ {0,3}([`~]{3,})\s*$', lines[i].rstrip())
                if close and close.group(1)[0] == fence[0] and len(close.group(1)) >= len(fence):
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            blocks.append(('code', language, textwrap.dedent('\n'.join(code_lines))))
            continue
        # 圖片 ![alt](/covers/x.png) 或內文圖 ![alt](/figures/x.svg)
        if ln.startswith('!['):
            m_img = re.match(r'!\[.*?\]\((.*?)\)', ln)
            blocks.append(('img', m_img.group(1) if m_img else ''))
            i += 1
            continue
        # 酷澎商品圖 [![品名](圖)](分潤連結)：圖由酷澎提供給分潤夥伴，直接引用它的網址（2027-01-02）
        m_ad = re.match(r'\[!\[.*?\]\((https://ads-partners\.tw\.coupang\.com/[^)\s]+)\)\]\(https://coupa\.ng/\w+\)$', ln.strip())
        if m_ad:
            blocks.append(('img', m_ad.group(1)))
            i += 1
            continue
        # 影片 <video ... src="/videos/x.mp4">：方格子不能嵌，改成一行連到部落格影片檔（2026-10-12 大丈夫小電影）
        if ln.startswith('<video'):
            m_v = re.search(r'src="([^"]+)"', ln)
            if m_v:
                blocks.append(('p', f'▶ 看影片：[點這裡播放]({BLOG}{m_v.group(1)})'))
            i += 1
            continue
        if ln.startswith('---'):          # 分隔線：方格子不支援，丟掉
            i += 1
            continue
        # 引用區塊：連續 > 開頭
        if ln.startswith('>'):
            quote = []
            while i < len(lines) and lines[i].startswith('>'):
                quote.append(lines[i][1:].strip())
                i += 1
            joined = [q for q in quote if q]
            # 詩引：每行帶 <br/> 或以 —— 收尾
            if any('<br/>' in q or q.startswith('——') for q in joined):
                poem = [re.sub(r'<br/>$', '', q).strip().strip('*') for q in joined]
                blocks.append(('poem_lines', [p for p in poem if p]))
            else:
                blocks.append(('p_italic', ' '.join(joined).replace('**', '')))
            continue
        if ln.startswith('#'):
            blocks.append(('h3', ln.lstrip('#').strip()))
            i += 1
            continue
        # 表格：方格子不支援，原樣送出會變成一排「| | 租 | 買 |」（2026-09-01 Charles：「這一段是表格嗎？我都看不懂」）
        # → 每一列轉成一句「第一欄：欄名＝值；欄名＝值」，當清單送。分隔列（|---|）丟掉。
        if ln.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-{2,}:?', c or '--') for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                header, body_rows = rows[0], rows[1:]
                items = []
                for r in body_rows:
                    r = r + [''] * (len(header) - len(r))
                    lead = r[0]
                    rest = [f'{h}＝{v}' if h else v for h, v in zip(header[1:], r[1:]) if v]
                    items.append((f'{lead}：' if lead else '') + '；'.join(rest))
                blocks.append(('ul', items))
            continue
        if ln.startswith('- '):
            items = []
            while i < len(lines) and lines[i].startswith('- '):
                items.append(lines[i][2:].strip())
                i += 1
            blocks.append(('ul', items))
            continue
        # 一般段落（mdx 是空行分段，段內不折行）
        blocks.append(('p', ln.strip()))
        i += 1
    # 最後一段免責改成斜體
    if blocks and blocks[-1][0] == 'p' and blocks[-1][1].startswith('**免責聲明**'):
        blocks[-1] = ('p_italic', blocks[-1][1].replace('**', ''))
    return blocks


SALON_URL = 'https://vocus.cc/salon/6a1e9e1a9da94e81ec5c81e6'
# 沙龍 CTA（2026-09-10 Charles 拍板）：只加在方格子這份稿的尾端，不進 .mdx 原稿
# ——原稿的結尾閘規定最後一節必須是「帶得走的一件事」，CTA 屬平台層。
# 同日追加：每篇照文章內容現寫一句幽默邀請（claude -p），寫失敗退回固定句，發文不因此卡住。
CTA_FALLBACK = '如果這篇對你有幫助，加入沙龍免費會員，新文章和每月的判讀帳本會第一時間通知你。'
CTA_LINK_BLOCK = ('p', f'👉 [加入沙龍免費會員]({SALON_URL})')
# 原文連結（2026-09-22 Charles 核可）：每篇連回部落格同一篇，告訴 Google 部落格是原文、並替部落格拉外部連結。
BLOGLINK_PREFIX = '📌 本文原文刊登於 Realpha 部落格：'


def blog_url(slug):
    return f'{BLOG}/blog/{slug}/'


def bloglink_text(slug):
    u = blog_url(slug)
    return f'{BLOGLINK_PREFIX}[{u}]({u})'


HEART_FALLBACK = '讀到這裡如果有收穫，點一下這篇文章下方的愛心，愛心數就會加一，也讓我知道這篇有幫上忙 💗'
SAVE_FALLBACK = '這篇不短，時間不夠的話，先加入沙龍收藏起來，下次接著慢慢看。'
LONG_BLOCKS = 30  # 內容塊數超過這個門檻算長文，前段多插一句「先訂閱收藏」

# 簽名檔（2026-09-10 Charles 兩次拍板：加佳句與行事曆→佳句改用大師名言「上網找比自己創好」）
# 名言皆為公認出處、附原作者；按 slug 固定輪替，同一篇永遠同一句。
SIGN_QUOTES = [
    '別人貪婪時恐懼，別人恐懼時貪婪。── 華倫・巴菲特',
    '潮水退了，才知道誰在裸泳。── 華倫・巴菲特',
    '市場短期是投票機，長期是體重計。── 班傑明・葛拉漢',
    '第一條規則：不要賠錢。第二條規則：別忘記第一條。── 華倫・巴菲特',
    '反過來想，永遠要反過來想。── 查理・蒙格',
    '投資人為了防備回檔而賠掉的錢，遠比回檔本身賠掉的多。── 彼得・林區',
    '成功的投資不是買到好東西，而是把東西買得好。── 霍華・馬克斯',
    '市場保持非理性的時間，可以比你保持不破產的時間更久。── 凱因斯',
]
SIGN_SCHEDULE = ('每週的節奏：週一 AI 落地應用｜週二・週四 讀財報與電話會議｜週三・週五 讀書｜'
                 '週六 AI 證照｜每月 判讀帳本（會員限定）｜每天的底色：投資世界觀')


def signature_blocks(slug):
    q = SIGN_QUOTES[sum(ord(c) for c in slug) % len(SIGN_QUOTES)]
    return [('p_italic', q), ('p', SIGN_SCHEDULE)]


def _line_ok(line):
    """守門：長度合理、沒有連結、沒混進英文句。"""
    import re as _re
    return 10 <= len(line) <= 90 and 'http' not in line and not _re.search(r'[A-Za-z]{12,}', line)


def cta_witty(title, abstract, body_head, timeout=180):
    """照這篇的內容寫兩句話：文中請點愛心＋結尾邀加入沙龍（一次生成省一半呼叫）。
    回 dict {'heart':…,'join':…}，缺哪句哪句是 None，呼叫端各自退固定句。"""
    import subprocess, tempfile, json as _json
    cli = os.path.expanduser(r'~\AppData\Roaming\npm\claude.cmd')
    prompt = (
        '你在替一篇已寫完的文章寫兩句話。共同要求：繁體中文、要幽默、'
        '而且哏要長在這篇文章的內容上（拿文中的比喻、例子或主題自嘲、開玩笑），不是通用口號；'
        '禁副詞（真的／其實／非常／完全…）、禁「你應該」講台句、不喊單、不承諾獲利、'
        '不要寫連結、不要寫「點這裡」。\n'
        '1. heart：放在文章約三分之二處，請讀者點一下「這篇文章下方的愛心」，並講明點了這篇的愛心數就會增加'
        '（2026-09-15 Charles：要說清楚點的是文章的愛心、點了愛心數會增加）；'
        '文中的 💗 只是裝飾不能按，不要寫成「看到這裡點一下」這種會讓人以為文字裡的圖示能點的說法；'
        '幽默可以留在前半句，後半句要白話講清楚動作與結果；'
        '前半句的哏只准拿文章主題或作者自己開玩笑，不准寫人名、公司名、數字或事件經過'
        '（2026-09-15 批次重寫時 AI 寫出「迪士尼把皮克斯賣掉」這種錯的事實）；30～60 字，句尾放一個 💗。\n'
        '2. join：放在文章結尾，邀請讀者加入沙龍免費會員，30～60 字，不用表情符號。\n'
        '3. save：放在文章前三分之一處，跟讀者說這篇很長、可以先加入沙龍收藏起來下次慢慢看，'
        '30～60 字，不用表情符號。\n'
        '只輸出一行 JSON：{"heart": "...", "join": "...", "save": "..."}，'
        '不要其他文字、不要程式碼圍欄。\n\n'
        f'文章標題：{title}\n文章摘要：{abstract}\n文章開頭：{body_head}\n')
    fd, tmp = tempfile.mkstemp(suffix='.txt', prefix='_cta_', dir=os.path.dirname(__file__))
    os.close(fd)
    out = {'heart': None, 'join': None, 'save': None}
    try:
        open(tmp, 'w', encoding='utf-8').write(prompt)
        with open(tmp, encoding='utf-8') as fh:
            # CTA_MODEL 環境變數可換模型（2026-09-15 批次重寫愛心句用 claude-sonnet-5）；平常發文不設＝Opus
            r = subprocess.run([cli, '-p', '--model', os.environ.get('CTA_MODEL', 'claude-opus-5'), '--effort', 'low'],
                               stdin=fh, capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=timeout)
        m = re.search(r'\{.*\}', r.stdout or '', re.S)
        if m:
            d = _json.loads(m.group(0))
            for key in out:
                # 半形逗號換全形（2026-09-15 批次重寫時 Sonnet 在中文句裡寫了半形逗號）
                line = str(d.get(key, '')).strip().strip('「」"').replace(',', '，')
                if line and _line_ok(line):
                    out[key] = line
    except Exception:
        pass
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return out


def insert_at_fraction(blocks, line, frac):
    """把一句話插進文章的 frac 位置：插在最靠近該位置的小節標題前；沒有小節就照位置插。"""
    target = int(len(blocks) * frac)
    h3s = [i for i, b in enumerate(blocks) if b[0] == 'h3']
    pos = min(h3s, key=lambda i: abs(i - target)) if h3s else target
    return blocks[:pos] + [('p', line)] + blocks[pos:]


def load_article(slug):
    path = os.path.join(ROOT, 'src', 'content', 'blog', slug + '.zh-TW.mdx')
    fm, body = parse_frontmatter(open(path, encoding='utf-8').read())
    abstract = fm.get('description', '')
    if len(abstract) > 150:
        abstract = abstract[:147].rstrip('，。、') + '…'
    witty = cta_witty(fm['title'], abstract, body[:800])
    blocks = mdx_to_blocks(body)
    # 三分之二處：點愛心；長文再於前三分之一處：先加入收藏、回頭慢慢看（帶連結）
    if slug not in NO_CTA:
        blocks = insert_at_fraction(blocks, witty['heart'] or HEART_FALLBACK, 2 / 3)
    if len(blocks) >= LONG_BLOCKS and slug not in NO_CTA:
        save = (witty['save'] or SAVE_FALLBACK) + f' 👉 [加入沙龍免費會員]({SALON_URL})'
        blocks = insert_at_fraction(blocks, save, 1 / 3)
    return {'title': fm['title'], 'abstract': abstract,
            'tags': TAGS.get(slug, SUGGESTED_TAGS.get(slug, ['投資', '心得'])),
            'blocks': (blocks + ([] if slug in NO_CTA else [('p', witty['join'] or CTA_FALLBACK), CTA_LINK_BLOCK])
                       + ([] if slug in NO_BLOGLINK else [('p', bloglink_text(slug))])
                       + signature_blocks(slug))}


# ---------- lexical / html 節點（沿用 ep682 那支） ----------
def parse_runs(text):
    parts = re.split(r'\*\*(.+?)\*\*', text)
    return [(seg, 1 if i % 2 else 0) for i, seg in enumerate(parts) if seg != '']


# 站內相對連結（/projects/、/blog/x/）也要收：方格子上沒有那些路徑，
# 不補成完整網址就會原樣印出 [文字](/路徑) 這串純文字。
LINK_RE = re.compile(r'\[([^\]]+)\]\((https?://[^)]+|/[^)]*)\)')


def split_links(text):
    """把 [文字](網址) 切出來 → [('t', 純文字, None) | ('a', 連結文字, 網址)]。"""
    out, pos = [], 0
    for m in LINK_RE.finditer(text):
        if m.start() > pos:
            out.append(('t', text[pos:m.start()], None))
        url = m.group(2)
        if url.startswith('/'):
            url = BLOG + url          # 相對路徑補成完整網址，方格子才連得回去
        out.append(('a', m.group(1), url))
        pos = m.end()
    if pos < len(text):
        out.append(('t', text[pos:], None))
    return out


def link_node(text, url):
    return {'children': [t_node(text)], 'direction': 'ltr', 'format': '', 'indent': 0,
            'type': 'link', 'version': 1, 'rel': None, 'target': None,
            'title': None, 'url': url}


def inline_nodes(text):
    """段落/清單項的 lexical children：支援 **粗體** 與 [文字](網址)。"""
    kids = []
    for kind, seg, url in split_links(text):
        if kind == 'a':
            kids.append(link_node(seg, url))
        else:
            kids.extend(t_node(s, f) for s, f in parse_runs(seg))
    return kids


def inline_html(text):
    """對應的 HTML：連結出 <a>，其餘沿用 runs_html 的粗體處理。"""
    out = []
    for kind, seg, url in split_links(text):
        if kind == 'a':
            esc = seg.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            out.append(f'<a href="{url}" target="_blank" rel="noopener">{esc}</a>')
        else:
            out.append(runs_html(seg))
    return ''.join(out)


def t_node(text, fmt=0):
    return {'detail': 0, 'format': fmt, 'mode': 'normal', 'style': '',
            'text': text, 'type': 'text', 'version': 1}


def para(children):
    return {'children': children, 'direction': 'ltr', 'format': '', 'indent': 0,
            'type': 'paragraph', 'version': 1, 'textFormat': 0, 'textStyle': ''}


def heading(text):
    return {'children': [t_node(text)], 'direction': 'ltr', 'format': '', 'indent': 0,
            'type': 'vocus-heading', 'version': 1, 'tag': 'h3'}


def image_node(url, w, h, position='center'):
    return {'type': 'image', 'version': 1, 'format': '', 'src': url, 'position': position,
            'width': w, 'height': h, 'source': None,
            'captionObj': {'root': {'children': [], 'direction': None, 'format': '',
                                    'indent': 0, 'type': 'root', 'version': 1}}}


def list_node(items):
    children = [{'children': inline_nodes(it),
                 'direction': 'ltr', 'format': '', 'indent': 0,
                 'type': 'listitem', 'version': 1, 'value': n + 1}
                for n, it in enumerate(items)]
    return {'children': children, 'direction': 'ltr', 'format': '', 'indent': 0,
            'type': 'list', 'version': 1, 'listType': 'bullet', 'start': 1, 'tag': 'ul'}


def code_node(code, language=''):
    """Lexical CodeNode；單一 text child 保留程式碼中的換行與空白。"""
    return {'children': [t_node(code)], 'direction': 'ltr', 'format': '', 'indent': 0,
            'type': 'code', 'version': 1, 'language': language or None}


def code_html(code, language=''):
    """方格子內容 HTML 的 fenced code 對應物。"""
    cls = f' class="language-{escape(language, quote=True)}"' if language else ''
    return f'<pre><code{cls}>{escape(code)}</code></pre>'


def runs_html(text):
    out = []
    for seg, fmt in parse_runs(text):
        esc = seg.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        out.append(f'<strong>{esc}</strong>' if fmt == 1 else esc)
    return ''.join(out)



# ---------- 內文圖（/figures/x.svg）→ 方格子圖床 ----------
# 為什麼要這段：build() 原本把 mdx 裡「每一個」圖片語法都畫成封面圖
# （早期每篇只有封面一張所以看不出來）。2026-08-18 起自動管線會插內文圖，
# 那個假設就壞了——當天那篇的 5 張內文圖全變成同一張封面圖。
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
FIG_PNG_DIR = r'C:\Users\Charles\scripts\blog_auto\figures\png'
FIG_CACHE = os.path.join(SP, 'vocus_fig_ids.json')


def figure_png(name):
    """圖只有 SVG，方格子上傳寫死 image/png，故先用 Edge 無介面截圖轉 PNG。冪等。"""
    png = os.path.join(FIG_PNG_DIR, name + '.png')
    svg = os.path.join(ROOT, 'public', 'figures', name + '.svg')
    if os.path.isfile(png):
        return png
    # 實拍照片（jpg/png）不是 SVG：直接轉成 PNG（上傳寫死 image/png）。2026-10-04 首例 read-aloud-desk-photo
    for ext in ('.jpg', '.jpeg', '.png'):
        photo = os.path.join(ROOT, 'public', 'figures', name + ext)
        if os.path.isfile(photo):
            from PIL import Image
            os.makedirs(FIG_PNG_DIR, exist_ok=True)
            Image.open(photo).convert('RGB').save(png, 'PNG')
            return png
    if not os.path.isfile(svg):
        raise FileNotFoundError('找不到內文圖 ' + svg)
    m = re.search(r'viewBox="0 0 (\d+) (\d+)"', open(svg, encoding='utf-8').read())
    if not m:
        raise ValueError('SVG 讀不到 viewBox：' + svg)
    W, H = int(m.group(1)) * 2, int(m.group(2)) * 2
    os.makedirs(FIG_PNG_DIR, exist_ok=True)
    # 2026-11-02：每張圖一個暫存檔。原本共用 _conv.html，兩條發文同時轉圖會互相覆寫，
    # hackertube 那篇一張圖被換成 notebooklm 篇的圖（尺寸剛好相同，尺寸檢查擋不到）。
    tmp = os.path.join(FIG_PNG_DIR, '_conv_%s_%d.html' % (name, os.getpid()))
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write('<!doctype html><meta charset="utf-8">'
                 '<style>html,body{margin:0;padding:0;background:#fff}'
                 'img{width:%dpx;display:block}</style><img src="%s">'
                 % (W, 'file:///' + svg.replace('\\', '/')))
    import subprocess
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                    '--window-size=%d,%d' % (W, H), '--screenshot=' + png,
                    'file:///' + tmp.replace('\\', '/')],
                   capture_output=True, timeout=180)
    try:
        os.remove(tmp)
    except OSError:
        pass
    if not os.path.isfile(png):
        raise RuntimeError('SVG 轉 PNG 失敗：' + name)
    pw, ph = png_size(png)
    if (pw, ph) != (W, H):
        os.remove(png)
        raise RuntimeError('轉出的 PNG 尺寸 %dx%d 不符預期 %dx%d：%s' % (pw, ph, W, H, name))
    return png


def resolve_image(src, meta):
    """封面圖用線上封面；內文圖上傳一次後記在 vocus_fig_ids.json 重用。
    任何一步失敗都不中止發文，退回封面圖並大聲印警告（比整篇不發好）。"""
    if src.startswith(AD_IMG_HOST):
        return src, 400, 400
    if not src or '/figures/' not in src:
        return meta['imgUrl'], meta['w'], meta['h']
    name = os.path.splitext(os.path.basename(src))[0]
    cache = json.load(open(FIG_CACHE, encoding='utf-8')) if os.path.isfile(FIG_CACHE) else {}
    if name in cache:
        c = cache[name]
        return c['url'], c['w'], c['h']
    try:
        url, w, h = upload_img(figure_png(name))
    except Exception as e:
        print('⚠️ 內文圖處理失敗，這張退回封面圖：%s（%s）' % (name, e))
        # 案底（2026-08-26 Charles 拍板）：頂替是合理設計，但發生時必須留紀錄。
        # 病理實證：Dylan Patel 篇第 3 張圖被封面頂替，零紀錄，靠 Charles 肉眼發現。
        # 案底寫入失敗也不准影響發文（fail-open，同 lane_ledger_hook 原則）。
        try:
            with open(os.path.join(SP, 'vocus_fig_fallback.jsonl'), 'a',
                      encoding='utf-8') as fh:
                fh.write(json.dumps({
                    'date': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                    'figure': name, 'articleId': meta.get('articleId', '?'),
                    'error': str(e)[:200]}, ensure_ascii=False) + '\n')
        except OSError:
            pass
        return meta['imgUrl'], meta['w'], meta['h']
    cache[name] = {'url': url, 'w': w, 'h': h}
    with open(FIG_CACHE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    return url, w, h


AD_IMG_HOST = 'https://ads-partners.tw.coupang.com/'


def is_ad_img(b):
    return b[0] == 'img' and len(b) > 1 and b[1].startswith(AD_IMG_HOST)


def ad_card(blocks):
    """商品圖排到「工商服務一下。」那段前面：方格子的 float 圖寬 300、字繞右邊，
    介紹段夠長，能填滿圖的高度，下一節標題才不會被擠到圖旁邊（2027-01-02）。"""
    out = []
    for b in blocks:
        if is_ad_img(b) and out and out[-1][0] == 'p' and out[-1][1].startswith('工商服務一下。'):
            out.insert(-1, b)
        else:
            out.append(b)
    return out


def build(art, meta):
    lex, html, plain = [], [], []
    for b in ad_card(art['blocks']):
        kind = b[0]
        if kind == 'img':
            url, w, h = resolve_image(b[1] if len(b) > 1 else '', meta)
            lex.append(image_node(url, w, h, 'float' if is_ad_img(b) else 'center'))
            html.append(f'<figure class="image"><img src="{url}" '
                        f'width="{w}" height="{h}"></figure>')
        elif kind == 'poem_lines':
            kids = []
            for n, line in enumerate(b[1]):
                if n:
                    kids.append({'type': 'linebreak', 'version': 1})
                kids.append(t_node(line, 2))
            lex.append(para(kids))
            html.append('<p>' + '<br>'.join(f'<em>{l}</em>' for l in b[1]) + '</p>')
            plain.extend(b[1])
        elif kind == 'p':
            lex.append(para(inline_nodes(b[1])))
            html.append('<p>' + inline_html(b[1]) + '</p>')
            plain.append(b[1].replace('**', ''))
        elif kind == 'p_italic':
            lex.append(para([t_node(s, 2) for s, _ in parse_runs(b[1])]))
            html.append('<p><em>' + runs_html(b[1]) + '</em></p>')
            plain.append(b[1].replace('**', ''))
        elif kind == 'h3':
            lex.append(heading(b[1]))
            html.append(f'<h3>{b[1]}</h3>')
            plain.append(b[1])
        elif kind == 'ul':
            lex.append(list_node(b[1]))
            html.append('<ul>' + ''.join(f'<li>{inline_html(i)}</li>' for i in b[1]) + '</ul>')
            plain.extend(i.replace('**', '') for i in b[1])
        elif kind == 'code':
            lex.append(code_node(b[2], b[1]))
            html.append(code_html(b[2], b[1]))
            plain.append(b[2])
        else:
            raise ValueError('未知 block: ' + kind)
    return lex, ''.join(html), len(''.join(plain))


# ---------- API ----------
def api(method, path, body):
    r = urllib.request.Request('https://api.vocus.cc' + path, method=method,
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers={'Authorization': f'Bearer {TOK}', 'Content-Type': 'application/json',
                 'User-Agent': 'Mozilla/5.0', 'Origin': 'https://vocus.cc',
                 'Referer': 'https://vocus.cc/'})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, resp.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', errors='replace')


def png_size(path):
    with open(path, 'rb') as f:
        head = f.read(24)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a png: ' + path)
    return struct.unpack('>II', head[16:24])


def upload_img(path):
    w, h = png_size(path)
    boundary = uuid.uuid4().hex
    body = b''
    for field, value in (('width', str(w)), ('height', str(h))):
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n').encode()
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="img"; '
             f'filename="{os.path.basename(path)}"\r\nContent-Type: image/png\r\n\r\n').encode()
    body += open(path, 'rb').read() + b'\r\n' + f'--{boundary}--\r\n'.encode()
    req = urllib.request.Request('https://api.vocus.cc/api/imgs', data=body, method='POST',
        headers={'Authorization': f'Bearer {TOK}',
                 'Content-Type': f'multipart/form-data; boundary={boundary}',
                 'User-Agent': 'Mozilla/5.0', 'Origin': 'https://vocus.cc',
                 'Referer': 'https://vocus.cc/'})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return 'https://images.vocus.cc/' + json.loads(resp.read())['relPath'], w, h


def new_article():
    req = urllib.request.Request('https://api.vocus.cc/api/articles', method='POST',
        data=json.dumps({'draftType': 'pad', 'title': ''}).encode(),
        headers={'Authorization': f'Bearer {TOK}', 'Content-Type': 'application/json',
                 'User-Agent': 'Mozilla/5.0', 'Origin': 'https://vocus.cc',
                 'Referer': 'https://vocus.cc/'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())['_id']


def load_ids():
    return json.load(open(IDS_PATH, encoding='utf-8')) if os.path.isfile(IDS_PATH) else {}


def save_ids(ids):
    with open(IDS_PATH, 'w', encoding='utf-8') as f:
        json.dump(ids, f, ensure_ascii=False, indent=2)


def cmd_prep(slugs, reuse=None):
    ids = load_ids()
    for slug in slugs:
        if slug in ids:
            print(f'{slug}: 已有 {ids[slug]["articleId"]}，跳過（冪等）')
            continue
        cover = os.path.join(ROOT, 'public', 'covers', COVERS.get(slug, slug + '-cover.png'))
        if not os.path.isfile(cover):
            raise SystemExit(f'❌ 找不到封面 {cover}')
        url, w, h = upload_img(cover)
        aid = (reuse or {}).pop(slug, None) or new_article()
        ids[slug] = {'articleId': aid, 'imgUrl': url, 'w': w, 'h': h}
        print(f'{slug}: article={aid} img={url} {w}x{h}')
        save_ids(ids)


def cmd_push(slugs, publish):
    ids = load_ids()
    for slug in slugs:
        art, meta = load_article(slug), ids[slug]
        aid = meta['articleId']
        lex, content_html, words = build(art, meta)
        lexical_obj = json.dumps({'root': {'children': lex, 'direction': 'ltr', 'format': '',
                                           'indent': 0, 'type': 'root', 'version': 1}},
                                 ensure_ascii=False)
        now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')

        st, body = api('PATCH', f'/api/articles/{aid}/draft', {
            'title': art['title'], 'lexicalObj': lexical_obj, 'articleId': aid,
            'obj': '', 'draftType': 'pad', 'commandLogs': '[]', 'createdAt': now})
        print(f'[{slug}] draft PATCH: {st} {body[:60]}')

        st, body = api('PATCH', f'/api/articles/{aid}', {
            'title': art['title'], 'content': content_html, 'contentConvertedAt': now,
            'catalog': '[]', 'showCatalog': True, 'wordsCount': words,
            'readingTime': max(1, math.ceil(words / 600)), 'abstract': art['abstract'],
            'thumbnailUrl': meta['imgUrl'], 'noThumbnailImage': False,
            'ogImageType': 'thumbnail', 'coverSource': 'upload',
            'tags': [{'title': t} for t in art['tags']], 'newCategory': CATEGORY,
            'isInvestment': slug not in NON_INVESTMENT,
            'setInvestment': slug not in NON_INVESTMENT, 'adult': False,
            'lexicalObj': lexical_obj})
        print(f'[{slug}] metadata PATCH: {st} {body[:60]}')

        r = urllib.request.Request(f'https://api.vocus.cc/api/article/{aid}',
            headers={'Authorization': f'Bearer {TOK}', 'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(r, timeout=30) as resp:
            a = json.loads(resp.read()).get('article', {})
        print(f"[{slug}] readback: status={a.get('status')} 塊數={len(art['blocks'])} "
              f"字數={a.get('wordsCount')} inv={a.get('isInvestment')} "
              f"thumb={'OK' if 'static/og_img' not in str(a.get('thumbnailUrl')) else '預設圖!'}")

        # 對圖（2026-08-26 加）：mdx 引用的每張內文圖，讀回的本體裡必須出現
        # 它在快取裡的圖床網址。頂替發生時這裡會當場點名，不再靠肉眼。
        fig_names = sorted(set(re.findall(r'/figures/([\w-]+)\.\w+',
                                          json.dumps(art['blocks']))))
        if fig_names:
            fcache = (json.load(open(FIG_CACHE, encoding='utf-8'))
                      if os.path.isfile(FIG_CACHE) else {})
            body_str = str(a.get('content', ''))
            bad = [n for n in fig_names
                   if fcache.get(n, {}).get('url', '\x00') not in body_str]
            if bad:
                print(f'[{slug}] ❌ 對圖：{len(fig_names)} 張內文圖有 {len(bad)} 張'
                      f'沒對上（被頂替或沒上傳）：{", ".join(bad)}')
            else:
                print(f'[{slug}] 對圖：{len(fig_names)} 張內文圖全數對上 ✅')

        if publish:
            st, body = api('PATCH', f'/api/articles/{aid}/status/2', {'status': 2, 'showCatalog': True})
            print(f'[{slug}] publish: {st} {body[:40] if body else "(204)"}')
            print(f'[{slug}] url: https://vocus.cc/article/{aid}')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    mode, slugs = sys.argv[1], sys.argv[2:]
    if mode == 'prep':
        cmd_prep(slugs)
    elif mode in ('draft', 'publish'):
        cmd_push(slugs, mode == 'publish')
    else:
        raise SystemExit('mode 只能是 prep / draft / publish')
