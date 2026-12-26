"""批次把部落格改過的文章重新同步到方格子（2026-12-26 Charles「方格子要同步」「其他的也同步」）。

只更新方格子上「目前已公開（status=2）」的文章；草稿（例如因重複被收回的）一律跳過，不會被公開。
重跑即續：做完的 slug 記在 --done 檔，下次跳過。

用法：
  python vocus_resync_batch.py --slugs <每行一個 slug 的檔> --done <進度檔>
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SP = os.environ.get('VOCUS_SP', 'C:/Users/Charles/scripts/blog_auto')


def status_of(aid, tok):
    r = urllib.request.Request(f'https://api.vocus.cc/api/article/{aid}',
                               headers={'Authorization': f'Bearer {tok}', 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(r, timeout=30) as resp:
        return json.loads(resp.read()).get('article', {}).get('status')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--slugs', required=True)
    ap.add_argument('--done', required=True)
    a = ap.parse_args()
    tok = open(os.path.join(SP, 'vocus_token.txt'), encoding='utf-8').read().strip()
    ids = json.load(open(os.path.join(SP, 'vocus_ids.json'), encoding='utf-8'))
    slugs = [s.strip() for s in open(a.slugs, encoding='utf-8') if s.strip()]
    done = set()
    if os.path.exists(a.done):
        # 失敗的不算做完，重跑會再試
        done = {l.split('\t')[0] for l in open(a.done, encoding='utf-8') if l.strip() and '\tfail' not in l}
    for i, slug in enumerate(slugs, 1):
        if slug in done:
            continue
        meta = ids.get(slug)
        if not meta:
            result = 'skip:沒有方格子編號'
        elif meta.get('no_sync'):
            # 對照表標「不同步」的（例如刻意寫成短版引流文），整篇覆蓋會毀掉它，一律不碰
            result = 'skip:對照表標不同步'
        else:
            try:
                st = status_of(meta['articleId'], tok)
            except Exception as e:  # 查不到狀態就不動它
                st = f'錯誤 {e}'
            if st != 2:
                result = f'skip:狀態={st}'
            else:
                p = subprocess.run([sys.executable, os.path.join(HERE, 'vocus_publish_mdx.py'), 'publish', slug],
                                   capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
                out = p.stdout + p.stderr
                ok = p.returncode == 0 and 'publish: 204' in out and '❌' not in out
                result = 'ok' if ok else 'fail:' + out.strip().splitlines()[-1][:120] if out.strip() else 'fail:無輸出'
            time.sleep(2)
        with open(a.done, 'a', encoding='utf-8') as f:
            f.write(f'{slug}\t{result}\n')
        print(f'[{i}/{len(slugs)}] {slug} {result}', flush=True)


if __name__ == '__main__':
    main()
