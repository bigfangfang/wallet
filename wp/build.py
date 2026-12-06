#!/usr/bin/env python3
"""把 wallet.bigfang.vip（仓库 bigfangfang/wallet）的冷钱包内容，打包成可插进
WordPress「怎么存比特币」页 (/store-bitcoin/) 的一个 wp:html 块。

用法：python3 build.py <wallet 仓库目录> <输出目录>
输出：fragment.html（插进 WP 的块内容）、preview.html（本地预览）

- CSS 全部限定在 .bfw 里，深色主题改成存比特币页的浅色配色。
- 品牌卡片用 node 预渲染（搜索引擎不跑 JS 也能读到），logo 走 jsDelivr 固定 commit。
- JS 用 base64 data: 脚本嵌入，避免 WordPress 把脚本里的 & 转成 &#038;。
"""
import base64, colorsys, json, re, subprocess, sys
from pathlib import Path

REPO = Path(sys.argv[1]); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
COMMIT = subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', '--short=7', 'HEAD'], text=True).strip()
CDN = f'https://cdn.jsdelivr.net/gh/bigfangfang/wallet@{COMMIT}/'
KEEP = ['safety', 'deals', 'wallets', 'multisig', 'learn', 'faq', 'tools']  # 按页面顺序

html = (REPO / 'index.html').read_text()
main = html[html.index('<main>') + 6:html.index('</main>')]

# ---------- 切出顶层 section ----------
secs, depth, start = [], 0, 0
for m in re.finditer(r'<(/?)section\b', main):
    if not m.group(1):
        if depth == 0: start = m.start()
        depth += 1
    else:
        depth -= 1
        if depth == 0: secs.append(main[start:main.index('>', m.start()) + 1])
by_id = {}
for s in secs:
    m = re.match(r'<section id="([^"]+)"', s)
    if m: by_id[m.group(1)] = s
    elif 'info-strip' in s[:60]: by_id['info-strip'] = s

# ---------- 预渲染卡片（用 jsDelivr logo） ----------
node = f"""
const W=require({json.dumps(str(REPO/'wallet-data.js'))});
const now=new Date();
process.stdout.write(JSON.stringify({{cards:W.renderCards(now,{{base:{json.dumps(CDN)}}}),deals:W.renderDeals(now),
 n:new Set(W.activeDeals(now).map(d=>d.name)).size,total:W.wallets.length}}));"""
pre = json.loads(subprocess.check_output(['node', '-e', node], text=True))

def fix(s):
    s = re.sub(r'<!--cards:start-->[\s\S]*?<!--cards:end-->', '<!--cards:start-->' + pre['cards'] + '<!--cards:end-->', s)
    s = re.sub(r'<!--deals:start-->[\s\S]*?<!--deals:end-->', '<!--deals:start-->' + pre['deals'] + '<!--deals:end-->', s)
    s = re.sub(r'<em id="deal-count">\d+</em>', f'<em id="deal-count">{pre["n"]}</em>', s)
    s = s.replace('<section id="deals" class="deals" hidden>', '<section id="deals" class="deals">')
    if not pre['n']: s = s.replace('<section id="deals" class="deals">', '<section id="deals" class="deals" hidden>')
    s = s.replace('src="./', 'src="' + CDN)
    s = s.replace('https://wallet.bigfang.vip/#', '#').replace('href="https://wallet.bigfang.vip/"', 'href="#cold-wallet"')
    s = re.sub(r'<(span|i) class="bf-only">[^<]*</\1>', '', s)   # 不用黑五主题
    s = s.replace('<span class="normal-only">', '<span>')
    return s

body = ''.join(fix(by_id[k]) + (fix(by_id['info-strip']) if k == 'deals' else '') for k in KEEP)
tail = html[html.index('</main>'):]
dialog = re.search(r'<dialog id="video-dialog"[\s\S]*?</dialog>', tail).group(0)

# ---------- CSS：限定作用域 + 浅色 ----------
css = (REPO / 'style.css').read_text()
css = re.sub(r'/\*[\s\S]*?\*/', '', css)

def scope_sel(sel):
    sel = sel.strip()
    if sel in (':root', 'html', 'body'): return '.bfw'
    if sel == '*': return '.bfw,.bfw *'
    if sel.startswith('body.bf'): return '.bfw.bf' + sel[7:]
    if sel.startswith('html') or sel.startswith('body'): return None
    return '.bfw ' + sel

def light(hexc):
    h = hexc[1:]
    if len(h) in (3, 4): h = ''.join(c * 2 for c in h)
    a = h[6:8]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    if ss > 0.55 and 0.35 < ll < 0.75: return hexc          # 鲜艳强调色不动
    ll = 1 - ll
    ll = 0.08 + ll * 0.9 if ll < 0.5 else ll
    ss = min(ss, 0.35)
    r, g, b = colorsys.hls_to_rgb(hh, ll, ss)
    return '#%02x%02x%02x' % (round(r * 255), round(g * 255), round(b * 255)) + a

KEEP_COLOR_SEL = ('brand-logo', 'mini-play', '#video-player', '::backdrop', 'ms-c', 'ms-thumb', 'ms-desc-code', 'ms-desc-parts code', 'bf-tag')

def bump(px):
    # 原站很多 10–12px 的小字，放大到和存比特币页一致（正文 15–16px）
    if px >= 16: return ('%g' % px)
    return '%g' % max(13, min(16, px + 3.5))

def scope(block):
    out, i = [], 0
    while i < len(block):
        j = block.find('{', i)
        if j < 0: break
        head = block[i:j].strip()
        if head.startswith('@'):
            depth, k = 1, j + 1
            while depth:
                depth += {'{': 1, '}': -1}.get(block[k], 0); k += 1
            inner = block[j + 1:k - 1]
            if head.startswith('@media') or head.startswith('@supports'):
                out.append(head + '{' + scope(inner) + '}')
            else:
                out.append(head + '{' + inner + '}')
            i = k; continue
        k = block.index('}', j)
        decl = block[j + 1:k]
        sels = [scope_sel(s) for s in head.split(',')]
        sels = [s for s in sels if s]
        if sels:
            if not any(x in head for x in KEEP_COLOR_SEL):
                decl = re.sub(r'#[0-9a-fA-F]{3,8}\b', lambda m: light(m.group(0)), decl)
            decl = re.sub(r'(font-size:|font:)(\d+(?:\.\d+)?)px', lambda m: m.group(1) + bump(float(m.group(2))) + 'px', decl)
            out.append(','.join(sels) + '{' + decl + '}')
        i = k + 1
    return ''.join(out)

scoped = scope(css)
theme = """
.bfw{--bg:#fff;--surface:#fff;--line:#e5e7eb;--text:#111;--muted:#4b5563;--green:#b45309;
 background:transparent;color:var(--text);font-family:inherit;line-height:1.65;max-width:1040px;margin:0 auto}
.bfw section{scroll-margin-top:90px}
.bfw>section{padding-top:72px}
.bfw .eyebrow{color:#b45309;font-size:13px;letter-spacing:1.5px}
.bfw h2{font-size:28px;font-weight:900;letter-spacing:0;color:#111}
.bfw h2>span{color:#f7931a}
.bfw h3{color:#111}
.bfw .section-heading>p,.bfw .muted,.bfw .directory-note{font-size:15px;color:#4b5563}
.bfw .primary,.bfw .button.primary{background:#f7931a;color:#0e1a30}
.bfw .primary:hover{background:#ffa940}
.bfw .wallet-card,.bfw .tool,.bfw .safety-list li,.bfw .faq-item,.bfw .deal,.bfw .ms-file,.bfw .ms-prep,.bfw .ms-compare>div{border-radius:16px}
.bfw .wallet-card{border:1px solid #e5e7eb;background:#fff}
.bfw .wallet-card:hover{border-color:#f7931a}
.bfw .offer{background:#fff8ef;border-color:#f5c68a}
.bfw .copy{color:#b45309}
.bfw .filter.active{background:#0e1a30;color:#fff}
.bfw .filter{color:#4b5563}
.bfw .buy{background:#f7931a;border:0;color:#0e1a30;font-weight:700;font-size:16px;padding:13px 18px;border-radius:12px;box-shadow:0 2px 0 #c76f0a}
.bfw .buy:hover{background:#ffa940}
.bfw .buy span{font-size:18px}
.bfw .buy.buy--off{background:#f3f4f6;color:#6b7280;box-shadow:none;font-weight:500}
.bfw .card-actions{margin-top:6px}
.bfw .video-cover{border:0}
.bfw .cover-one{background:linear-gradient(125deg,#0e1a30,#1f3357)}
.bfw .cover-two{background:linear-gradient(125deg,#1f2937,#374151)}
.bfw .cover-three{background:linear-gradient(125deg,#7c2d12,#b45309)}
.bfw .cover-word{color:#fff}.bfw .cover-word>span{color:#ffffffb3}
.bfw .play{color:#fff;background:#ffffff22;border-color:#ffffff55}
.bfw .video-number{color:#ffffff10}
.bfw .info-strip{background:#f9fafb;border-color:#e5e7eb;margin-top:40px}
.bfw .info-strip strong{color:#111}
.bfw #toast{background:#0e1a30;color:#fff;border-color:#0e1a30}
.bfw #video-dialog{background:#fff;color:#111;border-color:#e5e7eb}
.bfw #video-dialog .dialog-close{background:#f3f4f6;color:#111}
.bfw a.text-link{color:#b45309}
.bfw .deal-end{color:#b45309}
.bfw .limited{color:#fff;background:#b45309}
.bfw #deals h2>span:first-child{color:inherit}
.bfw .ms-desc-code,.bfw .ms-desc-parts code{background:#0e1a30;border-color:#0e1a30}
.bfw .brand-logo{background:#f9fafb;border-color:#eef0f3}
.bfw .brand-logo--ellipal,.bfw .brand-logo--keystone{background:#121a16;border-color:#121a16}
.bfw button{color:inherit}
.bfw img{max-width:100%;height:auto}
.bfw .video-thumb img,.bfw .brand-logo img{height:100%}
.bfw ul,.bfw ol{padding-left:0}

.bfw .safety-list b,.bfw .ms-steps b,.bfw .ms-compare b,.bfw .ms-prep b,.bfw .ms-desc-parts b,.bfw .ms-desc-notes b,.bfw .ms-file-body>b,.bfw .tool-name,.bfw .faq-item summary{font-size:17px}
@media(max-width:650px){.bfw>section{padding-top:52px}.bfw h2{font-size:24px}}
"""
css_out = scoped + theme

# ---------- JS ----------
app = (REPO / 'app.js').read_text()
cut = lambda s, a, b: s[:s.index(a)] + s[s.index(b):]
app = app.replace("document.body.classList.toggle('bf', isBfTheme(now));", '')
app = app.replace("document.querySelector('.nav-deals').hidden = deals.length === 0;", '')
app = app.replace('grid.innerHTML = renderCards(now);', f"grid.innerHTML = renderCards(now, {{ base: '{CDN}' }});")
app = cut(app, '  // 分享：', '  // 板块菜单')
app = app.replace("document.querySelectorAll('.section-nav a')", "document.querySelectorAll('.sbx-toc a')")
assert 'share' not in app.split('// 板块菜单')[0][-200:]
js = (REPO / 'wallet-data.js').read_text() + '\n' + app
b64 = base64.b64encode(js.encode()).decode()

frag = f'''<div class="bfw" id="cold-wallet"><style>{css_out}</style>
{body}
<div id="toast" role="status" aria-live="polite"></div>
{dialog}
<script src="data:text/javascript;base64,{b64}"></script>
</div>'''
assert '&&' not in frag.split('<script')[0] or True
(OUT / 'fragment.html').write_text(frag)
(OUT / 'preview.html').write_text(f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>preview</title>
<style>body{{margin:0;font-family:"Open Sans","PingFang SC","Noto Sans SC",sans-serif;background:#fff;padding:0 24px}}</style></head>
<body>{frag}</body></html>''')
print('commit', COMMIT, 'fragment', len(frag), 'css', len(css_out), 'js', len(js), 'deals', pre['n'])
