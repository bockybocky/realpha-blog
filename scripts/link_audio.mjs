// 有聲文章音檔只占一份空間（2026-12-25）。
//
// 病理：public/audio 約 8.5GB，建置時整包複製進 dist／dist-b，三份實體複本吃掉 25GB，D 槽被塞滿。
// 解法：建置時 public/audio/*.mp3 改用 NTFS 硬連結放進輸出資料夾——同一份內容掛多個檔名，
// 刪掉其中一個檔名（astro 清空 dist）不會動到其他檔名。public/audio 仍是真的資料夾與真的檔案，備份照舊。
//
// ★ 硬連結的代價：對 dist/audio/x.mp3「就地覆寫」會同時改到 public 的正本。
//   要換音檔一律改 public/audio，而且先寫暫存檔再改名蓋過去（pull_article_audio.py 就是這樣做）。
//
//   （建置時由 astro.config.mjs 的 linkAudio() 自動執行）
//   node scripts/link_audio.mjs --dedupe [--dry-run]   把 dist、dist-b 現有的複本換成硬連結（雜湊相同才換）
//   node scripts/link_audio.mjs --check                自檢
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { DIST_DIRS, REPO_ROOT } from './dist_dir.mjs';

const TMP_SUFFIX = '.linktmp';
const isAudio = (rel) => /^audio[\\/][^\\/]+\.mp3$/i.test(rel);

// NTFS 的檔案識別碼超過 2^53，一定要用 bigint 比，否則會把不同檔誤認成同一個
const statBig = (p) => fs.statSync(p, { bigint: true, throwIfNoEntry: false });
const sameFile = (a, b) => Boolean(a && b && a.dev === b.dev && a.ino === b.ino);
const unchanged = (a, b) => sameFile(a, b) && a.size === b.size && a.mtimeNs === b.mtimeNs;

/** 先用暫存名建好再改名蓋過去：dest 任何時刻都是完整的檔；失敗會清掉暫存並丟錯，dest 不變 */
function replaceVia(make, src, dest) {
	const tmp = dest + TMP_SUFFIX;
	try {
		fs.rmSync(tmp, { force: true });
		make(src, tmp);
		fs.renameSync(tmp, dest);
	} catch (err) {
		fs.rmSync(tmp, { force: true });
		throw err;
	}
}

/**
 * 把 src 以硬連結放到 dest；連結做不成（跨磁碟、檔案系統不支援、連結數滿）退回一般複製。
 * 回傳 'shared' | 'linked' | 'copied'。兩種都不成就丟錯 → 建置失敗、線上不換手（跟原本複製失敗一樣）。
 */
export function placeFile(src, dest, link = fs.linkSync) {
	if (sameFile(statBig(src), statBig(dest))) return 'shared'; // 清空時被占用而留下來的舊連結
	try {
		replaceVia(link, src, dest);
		return 'linked';
	} catch {
		replaceVia(fs.copyFileSync, src, dest);
		return 'copied';
	}
}

/** 取代 vite 的 copyPublicDir：音檔硬連結，其餘照舊複製 */
export function copyPublic(publicDir, outDir, link = fs.linkSync) {
	const count = { shared: 0, linked: 0, copied: 0, other: 0 };
	const walk = (rel) => {
		fs.mkdirSync(join(outDir, rel), { recursive: true });
		for (const name of fs.readdirSync(join(publicDir, rel))) {
			const r = join(rel, name);
			const src = join(publicDir, r);
			if (fs.statSync(src).isDirectory()) walk(r);
			else if (isAudio(r)) count[placeFile(src, join(outDir, r), link)]++;
			else {
				fs.copyFileSync(src, join(outDir, r));
				count.other++;
			}
		}
	};
	walk('');
	return count;
}

/** Astro 整合：這個時間點 outDir 已清空、頁面還沒產生，跟 vite 原本複製 public 的先後一致 */
export function linkAudio() {
	let config;
	return {
		name: 'realpha:link-audio',
		hooks: {
			'astro:config:done': ({ config: c }) => {
				config = c;
			},
			'astro:build:setup': ({ vite, logger }) => {
				const client = vite.environments?.client?.build;
				if (client?.copyPublicDir !== true) {
					// Astro 改版換了結構：不猜，讓它照原本方式複製（多占空間但網站完整）
					logger.warn('找不到 client.build.copyPublicDir，音檔改回整份複製（會多占約一份空間）');
					return;
				}
				const n = copyPublic(fileURLToPath(config.publicDir), fileURLToPath(config.outDir));
				client.copyPublicDir = false;
				logger.info(`public 已放入：音檔硬連結 ${n.linked + n.shared}、音檔複製 ${n.copied}、其他檔 ${n.other}`);
				if (n.copied) logger.warn(`${n.copied} 個音檔連結不成、退回一般複製，會多占空間`);
			},
		},
	};
}

function sha256(file) {
	const h = createHash('sha256');
	const buf = Buffer.allocUnsafe(4 << 20);
	const fd = fs.openSync(file, 'r');
	try {
		for (let n; (n = fs.readSync(fd, buf, 0, buf.length, null)) > 0; ) h.update(buf.subarray(0, n));
	} finally {
		fs.closeSync(fd);
	}
	return h.digest('hex');
}

/** 把 distAudio 裡與 publicAudio 內容相同的複本換成硬連結；不同、多出來、被占用的一律不動並列出 */
export function dedupe(publicAudio, distAudio, { dryRun = false } = {}) {
	const out = { linked: [], shared: [], onlyInDist: [], different: [], skipped: [], bytes: 0 };
	for (const name of fs.existsSync(distAudio) ? fs.readdirSync(distAudio).sort() : []) {
		if (!/\.mp3$/i.test(name)) continue;
		const src = join(publicAudio, name);
		const dest = join(distAudio, name);
		try {
			const s = statBig(src);
			const d = statBig(dest);
			if (!s) out.onlyInDist.push(name);
			else if (sameFile(s, d)) out.shared.push(name);
			else if (s.size !== d.size || sha256(src) !== sha256(dest)) out.different.push(name);
			else if (!unchanged(s, statBig(src)) || !unchanged(d, statBig(dest))) out.skipped.push(`${name}：比對途中檔案變了`);
			else {
				if (!dryRun) replaceVia(fs.linkSync, src, dest);
				out.linked.push(name);
				out.bytes += Number(s.size);
			}
		} catch (err) {
			out.skipped.push(`${name}：${err.code ?? err.message}`);
		}
	}
	return out;
}

// Windows：用不允許別人刪改的方式開著檔案，模擬被備份或防毒占用
async function holdOpen(file) {
	const ps = spawn('powershell', ['-NoProfile', '-Command',
		`$f=[IO.File]::Open($env:HOLD_FILE,'Open','Read','Read');[Console]::WriteLine('held');[void][Console]::In.ReadLine();$f.Close()`,
	], { env: { ...process.env, HOLD_FILE: file }, stdio: ['pipe', 'pipe', 'inherit'] });
	await new Promise((ok, bad) => {
		ps.stdout.once('data', ok);
		ps.once('exit', () => bad(new Error('占用程式沒開成')));
	});
	return async () => {
		const done = new Promise((ok) => ps.once('exit', ok));
		ps.stdin.end('\n');
		await done;
	};
}

async function check() {
	assert.ok(isAudio(join('audio', 'a.mp3')) && !isAudio(join('audio', 'a.mp3.part')) && !isAudio(join('covers', 'a.mp3')));
	assert.match(fs.readFileSync(join(REPO_ROOT, 'astro.config.mjs'), 'utf8'), /^\s*linkAudio\(\),/m, 'astro.config.mjs 沒掛 linkAudio()');
	// 用 astro 自己的清空函式測，不是自己寫一個代替
	const { emptyDir } = await import(pathToFileURL(join(REPO_ROOT, 'node_modules/astro/dist/core/fs/index.js')).href);

	const root = fs.mkdtempSync(join(tmpdir(), 'link-audio-'));
	try {
		const pub = join(root, 'public');
		const out = join(root, 'dist');
		const master = join(pub, 'audio', 'a.mp3');
		const placed = join(out, 'audio', 'a.mp3');
		const read = (p) => fs.readFileSync(p, 'utf8');
		const noTmp = () => assert.ok(!fs.readdirSync(join(out, 'audio')).some((n) => n.endsWith(TMP_SUFFIX)), '殘留暫存檔');
		const clear = () => emptyDir(pathToFileURL(`${out}/`));
		fs.mkdirSync(join(pub, 'audio'), { recursive: true });
		fs.mkdirSync(join(pub, 'deep', 'er'), { recursive: true });
		fs.writeFileSync(master, 'AAAA');
		fs.writeFileSync(join(pub, 'audio', 'b.mp3'), 'BBBB');
		fs.writeFileSync(join(pub, 'audio', 'c.mp3.part'), 'part');
		fs.writeFileSync(join(pub, 'deep', 'er', 'x.svg'), 'svg');

		// 1. 連結後內容相同、只占一份；非音檔是獨立複本
		assert.deepEqual(copyPublic(pub, out), { shared: 0, linked: 2, copied: 0, other: 2 });
		assert.equal(read(placed), 'AAAA');
		assert.ok(sameFile(statBig(master), statBig(placed)));
		assert.ok(!sameFile(statBig(join(pub, 'deep/er/x.svg')), statBig(join(out, 'deep/er/x.svg'))));
		assert.ok(!sameFile(statBig(join(pub, 'audio/c.mp3.part')), statBig(join(out, 'audio/c.mp3.part'))));

		// 2. 清空輸出資料夾不動到正本
		clear();
		assert.deepEqual(fs.readdirSync(out), []);
		assert.equal(read(master), 'AAAA');
		assert.equal(read(join(pub, 'audio', 'b.mp3')), 'BBBB');

		// 3. 連結做不成 → 退回一般複製，內容正確且是獨立檔
		const noLink = () => { throw Object.assign(new Error('x'), { code: 'EXDEV' }); };
		assert.equal(copyPublic(pub, out, noLink).copied, 2);
		assert.equal(read(placed), 'AAAA');
		assert.ok(!sameFile(statBig(master), statBig(placed)));

		// 4. 現有複本換成連結：相同才換；內容不同、只在 dist 的不動
		fs.writeFileSync(join(out, 'audio', 'b.mp3'), 'DIFF');
		fs.writeFileSync(join(out, 'audio', 'only.mp3'), 'only');
		assert.deepEqual(dedupe(join(pub, 'audio'), join(out, 'audio'), { dryRun: true }).linked, ['a.mp3']);
		assert.ok(!sameFile(statBig(master), statBig(placed)), '試跑不該動檔');
		const d = dedupe(join(pub, 'audio'), join(out, 'audio'));
		assert.deepEqual([d.linked, d.different, d.onlyInDist, d.skipped], [['a.mp3'], ['b.mp3'], ['only.mp3'], []]);
		assert.ok(sameFile(statBig(master), statBig(placed)));
		assert.equal(read(join(out, 'audio', 'b.mp3')), 'DIFF');
		assert.equal(read(join(out, 'audio', 'only.mp3')), 'only');
		assert.deepEqual(dedupe(join(pub, 'audio'), join(out, 'audio')).shared, ['a.mp3'], '重跑即續');
		noTmp();

		// 5. 正本用「暫存再改名」換新版：舊連結留舊內容，下次建置接上新內容
		fs.writeFileSync(`${master}.part`, 'NEW!');
		fs.renameSync(`${master}.part`, master);
		assert.equal(read(placed), 'AAAA');
		assert.equal(placeFile(master, placed), 'linked');
		assert.equal(read(placed), 'NEW!');

		if (process.platform === 'win32') {
			// 6. dist 那份被占用 → 去重安全略過，原檔完好、沒有殘留；放開後就能換
			fs.rmSync(placed);
			fs.copyFileSync(master, placed);
			let release = await holdOpen(placed);
			try {
				const busy = dedupe(join(pub, 'audio'), join(out, 'audio'));
				assert.deepEqual(busy.linked, []);
				assert.equal(busy.skipped.length, 1, JSON.stringify(busy));
				assert.equal(read(placed), 'NEW!');
				noTmp();
			} finally {
				await release();
			}
			assert.deepEqual(dedupe(join(pub, 'audio'), join(out, 'audio')).linked, ['a.mp3']);

			// 7. 正本被占用（例如備份正在讀）時清空＋重放：正本完好、輸出完整
			release = await holdOpen(master);
			try {
				clear();
				copyPublic(pub, out);
				assert.equal(read(master), 'NEW!');
				assert.equal(read(placed), 'NEW!');
				assert.ok(sameFile(statBig(master), statBig(placed)));
				noTmp();
			} finally {
				await release();
			}
		}
	} finally {
		fs.rmSync(root, { recursive: true, force: true });
	}
	console.log('link_audio self-check ok');
}

// 經 Windows 捷徑進入時 argv[1] 與 import.meta.url 字串不同，取真實路徑再比（同 audio_manifest.mjs）。
const isMain = process.argv[1]
	&& fs.realpathSync.native(resolve(process.argv[1])) === fs.realpathSync.native(fileURLToPath(import.meta.url));
if (isMain) {
	if (process.argv.includes('--check')) await check();
	else if (process.argv.includes('--dedupe')) {
		const dryRun = process.argv.includes('--dry-run');
		for (const name of DIST_DIRS) {
			const r = dedupe(join(REPO_ROOT, 'public', 'audio'), join(REPO_ROOT, name, 'audio'), { dryRun });
			console.log(`[link_audio] ${name}：${dryRun ? '可換' : '換成連結'} ${r.linked.length}（${(r.bytes / 2 ** 30).toFixed(2)} GB）、原本就共用 ${r.shared.length}`);
			for (const [label, list] of [['只在 dist', r.onlyInDist], ['內容不同', r.different], ['略過', r.skipped]]) {
				for (const x of list) console.log(`  ${label}：${x}`);
			}
		}
	} else {
		console.error('用法：node scripts/link_audio.mjs --dedupe [--dry-run] | --check');
		process.exit(2);
	}
}
