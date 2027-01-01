"""AIATCL 電子書（PDF＋EPUB）與重點卡（PDF＋圖片包）。
用法：python build.py <預覽圖輸出夾>
內容改 book.md（電子書）或下面的 CARDS（背面重點）與 ASK（正面題目、背面回答），重跑即覆寫 public/files/aiatcl/。
"""
import html
import re
import sys
import zipfile
from pathlib import Path

import markdown
from ebooklib import epub
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "public" / "files" / "aiatcl"
TITLE = "AIATCL AI 素養認證重點整理"
AUTHOR = "Realpha"
URL = "blog.getrealpha.com"

# (類別, 標題, [(左, 右)], 底部一句)
CARDS = [
    ("規則", "考試長這樣", [("題數", "50 題，全部複選"), ("時間", "60 分鐘，一題約 72 秒"), ("計分", "全對 2 分，部分對有部分分數"), ("及格", "80 分"), ("入場", "帶證件，遲到超過 10 分鐘就進不去")], "每個選項各判一次對錯"),
    ("名詞", "先問有沒有改到權重", [("提示工程", "改問法，不改權重"), ("RAG", "先翻文件再回答，不改權重"), ("微調", "拿資料再訓練，會改權重"), ("嵌入向量", "用數字找意思相近的段落")], "規定常更新，選 RAG"),
    ("名詞", "四個容易混的壞事", [("提示詞注入", "使用當下，壞指令混進內容"), ("資料投毒", "訓練或建庫時被下毒"), ("幻覺", "模型自己編錯"), ("深度偽造", "合成影音冒充真人")], "先問：有人攻擊嗎？在哪個時候？"),
    ("提示詞", "好提示詞的五樣東西", [("對象", "寫給誰看"), ("目的", "看完要做什麼"), ("背景", "情境與已知資料"), ("限制", "字數、語氣、禁忌"), ("格式", "表格、條列、欄位")], "修改時指出哪裡錯，附上正確資料"),
    ("法規", "基本法：七項原則", [("1", "永續發展與福祉"), ("2", "人類自主"), ("3", "隱私保護與資料治理"), ("4", "資安與安全"), ("5", "透明與可解釋"), ("6", "公平與不歧視"), ("7", "問責")], "人工智慧基本法第 4 條"),
    ("法規", "基本法：誰負責什麼", [("國科會", "中央主管機關"), ("行政院院長", "召集戰略特別委員會"), ("數位發展部", "風險分類框架"), ("各主管機關", "會商數發部認定高風險")], "2026 年 1 月 14 日公布，共 20 條"),
    ("法規", "行政院指引：記這五點", [("第二點", "最終判斷由承辦人做"), ("第三點", "機密文書禁用生成式 AI"), ("第四點", "保密資料與個資不能提供"), ("第五點", "不能當決策唯一依據"), ("第六點", "使用時適當揭露")], "全文十點，2023 年 10 月 3 日頒布"),
    ("資安", "十大風險 2026（1 到 5）", [("1", "提示詞注入"), ("2", "敏感資訊洩漏"), ("3", "過度代理（2025 年排第 6）"), ("4", "供應鏈"), ("5", "資料與模型投毒")], "OWASP 大型語言模型十大風險"),
    ("資安", "十大風險 2026（6 到 10）", [("6", "無上限消耗"), ("7", "錯誤資訊"), ("8", "隱藏脈絡外露"), ("9", "向量與嵌入弱點"), ("10", "不當輸出處理")], "講義寫 2025 的，順序要更新"),
    ("治理", "公平性怎麼查", [("分群", "各群體分開看錯誤率"), ("資料", "檢查代表性與標註"), ("修正", "調整資料、模型或加人工複核"), ("重測", "改完再測一次"), ("紀錄", "保存過程，方便追溯")], "整體準確率高，仍可能有人吃虧"),
    ("解題", "看到這些字，多看一眼", [("太滿", "只要、就足夠、完全、唯一"), ("前對後錯", "將句子切兩半各判一次"), ("少了人", "AI 做完直接採用"), ("推掉責任", "全由開發商負責")], "找得到一個反例，就排除"),
    ("考前", "最後一天", [("看", "重點卡與錯題"), ("做", "官方樣題再做一次"), ("帶", "身分證或護照"), ("排", "路程多抓 30 分鐘"), ("睡", "早點休息")], "祝你順利通過"),
]

# 標題 -> (正面題目, 電子書章節, 背面回答)。沒列在這裡的卡是提醒卡，只有一面。
ASK = {
    "先問有沒有改到權重": ("公司規定每季都改，要做一個問答助理，你選哪種做法？什麼情況才換別種？", "第二章", "規定常更新，選 RAG，換文件就好。想要固定的語氣或格式，先試提示工程，不夠才微調。"),
    "四個容易混的壞事": ("AI 答錯了，怎麼分辨是被人攻擊，還是它自己編錯？", "第六章", "先找有沒有壞指令或被下毒的資料，有就是攻擊。沒有人攻擊也會編錯，那是幻覺。"),
    "好提示詞的五樣東西": ("「幫我寫一份新品介紹」少了哪些東西？動手改寫一次。", "第三章", "少了這五樣。改寫範例在電子書第三章，拿你的版本去對。"),
    "基本法：七項原則": ("寫出基本法的七項原則。挑兩項，說說用在貸款審核會怎樣。", "第四章", "舉例：公平，要分群看有沒有偏差。問責，審錯時要有人負責。"),
    "基本法：誰負責什麼": ("產品算不算高風險，由誰認定？跟中央主管機關是同一個嗎？", "第四章", "由各目的事業主管機關會商數位發展部認定。中央主管機關是國科會，角色不同。"),
    "行政院指引：記這五點": ("模型裝在機關內部、沒有連外，承辦人可以用它寫機密文書嗎？為什麼？", "第五章", "不可以。內部隔離的模型可以依機密等級分級使用，但機密文書仍要承辦人親自撰寫。"),
    "十大風險 2026（1 到 5）": ("為了省事，給 AI 助理管理員帳號，會碰到哪項風險？寫兩個預防方法。", "第六章", "第 3 項，過度代理。只給需要的權限，刪資料或付款前由人確認，並記錄每個動作。"),
    "十大風險 2026（6 到 10）": ("AI 的輸出沒檢查，就交給別的程式執行，是哪項風險？跟「錯誤資訊」差在哪？", "第六章", "第 10 項，不當輸出處理，出事的是程式。錯誤資訊是內容錯了，有人相信並照著做。"),
    "公平性怎麼查": ("整體準確率達標，為什麼還不能上線？接下來做哪幾件事？", "第七章", "整體數字會蓋住特定群體的問題。照上面五步走，改完一定要重測。"),
    "看到這些字，多看一眼": ("「用了 RAG（先翻文件再回答），幻覺就完全消失」，這句哪裡可疑？舉一個反例。", "第二章", "「完全」說得太滿。反例：文件過期，或抓錯段落，答案照樣會錯。"),
}

FONT = "'Noto Sans TC','Microsoft JhengHei',sans-serif"
SERIF = "'Noto Serif TC','Noto Sans TC',serif"
INK, RED, PAPER, LINE = "#1d2b2a", "#a63d2f", "#faf6ec", "#d8cfba"

BOOK_CSS = f"""
@page {{ size: A5; margin: 14mm 14mm 15mm; }}
body {{ font-family:{FONT}; font-size:10pt; line-height:1.68; color:{INK}; margin:0; }}
h1 {{ font-family:{SERIF}; font-size:19pt; line-height:1.35; break-before:page; margin:0 0 7mm; padding-bottom:3mm; border-bottom:1.2pt solid {RED}; }}
h2 {{ font-family:{SERIF}; font-size:14pt; margin:8mm 0 3mm; break-before:page; }}
p, li {{ orphans:2; widows:2; }}
ul, ol {{ padding-left:1.4em; }}
table {{ width:100%; border-collapse:collapse; margin:4mm 0; font-size:9.2pt; line-height:1.55; }}
th {{ text-align:left; border-bottom:1pt solid {INK}; padding:1.6mm 2mm; white-space:nowrap; }}
td {{ border-bottom:.5pt solid {LINE}; padding:1.25mm 1.6mm; vertical-align:top; }}
td:first-child {{ min-width:3.2em; }}
tr, table {{ break-inside:avoid; }}
p:has(+ table) {{ break-after:avoid; }}
blockquote {{ margin:3mm 0; padding:3mm 4mm; background:{PAPER}; }}
blockquote p {{ margin:0; }}
a {{ color:{RED}; text-decoration:none; word-break:break-all; }}
.q {{ break-inside:avoid; margin-bottom:5mm; }}
.cover {{ height:172mm; display:flex; flex-direction:column; justify-content:space-between; }}
.cover b {{ font-family:{SERIF}; font-size:31pt; line-height:1.3; display:block; }}
.cover .sub {{ font-size:12.5pt; margin-top:6mm; }}
.cover .bar {{ width:22mm; height:2mm; background:{RED}; margin-bottom:9mm; }}
.toc a {{ color:{INK}; display:block; padding:1.9mm 0; border-bottom:.5pt solid {LINE}; }}
"""

CARD_CSS = f"""
@page {{ size:1080px 1350px; margin:0; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:{FONT}; color:{INK}; }}
.card {{ width:1080px; height:1350px; background:{PAPER}; padding:84px 84px 70px; display:flex; flex-direction:column; break-after:page; overflow:hidden; }}
.card:last-child {{ break-after:auto; }}
.top {{ display:flex; justify-content:space-between; font-size:32px; color:{RED}; font-weight:700; }}
h2 {{ font-family:{SERIF}; font-size:78px; line-height:1.25; margin:34px 0 40px; }}
.rows {{ flex:1; display:flex; flex-direction:column; justify-content:space-evenly; border-top:4px solid {INK}; border-bottom:4px solid {INK}; }}
.row {{ display:flex; gap:34px; align-items:baseline; font-size:44px; line-height:1.35; }}
.row b {{ color:{RED}; flex:0 0 var(--k); }}
.foot {{ font-size:38px; font-weight:700; margin-top:38px; }}
.foot.ans {{ font-size:40px; line-height:1.5; }}
.ref {{ font-size:32px; color:{RED}; margin-top:18px; }}
h2.q {{ font-size:68px; line-height:1.45; }}
.write {{ flex:1; display:flex; flex-direction:column; justify-content:space-evenly; }}
.write i {{ display:block; border-bottom:3px solid {LINE}; }}
.src {{ font-size:27px; margin-top:16px; opacity:.72; }}
"""


def page(css, body):
    return f"<!doctype html><html lang='zh-Hant'><meta charset='utf-8'><title>{TITLE}</title><style>{css}</style><body>{body}</body></html>"


def chapters():
    text = (HERE / "book.md").read_text(encoding="utf-8")
    parts = re.split(r"(?m)^# (.+)$", text)[1:]
    md = lambda s: markdown.markdown(s, extensions=["tables", "sane_lists"], output_format="xhtml")
    return [(t.strip(), md(b)) for t, b in zip(parts[::2], parts[1::2])]


def main(preview):
    OUT.mkdir(parents=True, exist_ok=True)
    preview.mkdir(parents=True, exist_ok=True)
    chs = chapters()

    cover = (f"<div class='cover'><div><div class='bar'></div><b>AIATCL<br/>AI 素養認證<br/>重點整理</b>"
             f"<div class='sub'>規則、名詞、法規、資安，加上 10 題練習</div></div>"
             f"<div>{AUTHOR}　個人備考筆記<br/>2026 年 12 月版　{URL}</div></div>")
    toc = "<h1>目錄</h1><div class='toc'>" + "".join(f"<a href='#c{i}'>{html.escape(t)}</a>" for i, (t, _) in enumerate(chs)) + "</div>"
    body = "".join(f"<h1 id='c{i}'>{html.escape(t)}</h1>{b}" for i, (t, b) in enumerate(chs))
    # 題目與它的選項綁在一起，避免跨頁拆開
    body = re.sub(r"(<p><strong>第 \d+ 題　.*?</p>\s*<ul>.*?</ul>)", r"<div class='q'>\1</div>", body, flags=re.S)

    assert set(ASK) <= {c[1] for c in CARDS}, "ASK 的標題對不上 CARDS"
    reminders, quiz = [], []  # 提醒卡先放一張紙的兩面，題目卡再正反相鄰，雙面列印才對得上
    for cat, title, rows, foot in CARDS:
        k = max(len(a) for a, _ in rows)
        width = 70 if k <= 2 and rows[0][0].isdigit() else k * 46 + 6
        r = "".join(f"<div class='row'><b>{html.escape(a)}</b><span>{html.escape(b)}</span></div>" for a, b in rows)
        src = f"<div class='src'>AIATCL 個人備考筆記　2026 年 12 月版　{URL}</div></section>"
        head = lambda right: f"<section class='card' style='--k:{width}px'><div class='top'><span>{cat}</span><span>{right}</span></div>"
        if title not in ASK:
            reminders.append((f"00-reminder-{len(reminders) + 1}", head("提醒") + f"<h2>{html.escape(title)}</h2><div class='rows'>{r}</div><div class='foot'>{html.escape(foot)}</div>" + src))
            continue
        q, ch, ans = ASK[title]
        n = len(quiz) // 2 + 1
        quiz.append((f"{n:02d}-a-question", head(f"{n} / {len(ASK)}　正面") + f"<h2 class='q'>{html.escape(q)}</h2><div class='write'><i></i><i></i><i></i><i></i></div><div class='foot'>先憑記憶寫，再翻背面</div>" + src))
        quiz.append((f"{n:02d}-b-answer", head(f"{n} / {len(ASK)}　背面") + f"<h2>{html.escape(title)}</h2><div class='rows'>{r}</div><div class='foot ans'>{html.escape(ans)}</div><div class='ref'>寫不出來，回電子書{ch}</div>" + src))
    assert len(reminders) == 2 and len(quiz) == 2 * len(ASK)
    cards = reminders + quiz

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(page(BOOK_CSS, cover + toc + body))
        pg.evaluate("document.fonts.ready")
        pg.pdf(path=str(OUT / "aiatcl-ebook.pdf"), prefer_css_page_size=True, print_background=True,
               display_header_footer=True, header_template="<span></span>",
               footer_template="<div style='width:100%;text-align:center;font-size:8px;color:#777'><span class='pageNumber'></span></div>")
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        pg.set_content(page(CARD_CSS, "".join(c for _, c in cards)))
        pg.evaluate("document.fonts.ready")
        bad = pg.evaluate("[...document.querySelectorAll('.card')].map((c,i)=>[i+1,c.scrollHeight>c.clientHeight||c.scrollWidth>c.clientWidth||(c.querySelector('.rows')?[...c.querySelectorAll('.row')].reduce((s,r)=>s+r.offsetHeight,0)>c.querySelector('.rows').clientHeight-40:c.querySelector('.write').clientHeight<320)]).filter(x=>x[1])")
        assert not bad, f"重點卡文字溢出：{bad}"
        pg.pdf(path=str(OUT / "aiatcl-cards.pdf"), prefer_css_page_size=True, print_background=True)
        with zipfile.ZipFile(OUT / "aiatcl-cards-images.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for (name, _), el in zip(cards, pg.query_selector_all(".card"), strict=True):
                f = preview / f"aiatcl-card-{name}.png"
                el.screenshot(path=str(f))
                z.write(f, f.name)  # 檔名用英數，Windows 解壓縮才不會變空
        b.close()

    bk = epub.EpubBook()
    bk.set_identifier("realpha-aiatcl-2026-12")
    bk.set_title(TITLE)
    bk.set_language("zh-Hant")
    bk.add_author(AUTHOR)
    css = epub.EpubItem(uid="css", file_name="s.css", media_type="text/css",
                        content="body{line-height:1.7}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #bbb;padding:.35em;text-align:left;vertical-align:top}blockquote{margin:1em 0;padding-left:1em}")
    bk.add_item(css)
    items = []
    for i, (t, b_) in enumerate(chs):
        c = epub.EpubHtml(title=t, file_name=f"c{i}.xhtml", lang="zh-Hant")
        c.content = f"<h1>{html.escape(t)}</h1>{b_}"
        c.add_item(css)
        bk.add_item(c)
        items.append(c)
    bk.toc = items
    bk.add_item(epub.EpubNcx())
    bk.add_item(epub.EpubNav())
    bk.spine = ["nav"] + items
    epub.write_epub(str(OUT / "aiatcl-ebook.epub"), bk)
    for f in sorted(OUT.iterdir()):
        print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
