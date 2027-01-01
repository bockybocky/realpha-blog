// 分潤連結（酷澎 coupa.ng）一律標成付費連結：rel="sponsored nofollow noopener"，並開新分頁。
// 搜尋引擎規定付費連結要標 sponsored；在建置時統一加，稿子裡不用每條手寫。
// 自檢：node scripts/test_rehype_sponsored_links.mjs
const HOSTS = new Set(['coupa.ng']);

export function isSponsored(href) {
	try {
		return HOSTS.has(new URL(String(href)).hostname);
	} catch {
		return false; // 站內相對路徑
	}
}

export default function rehypeSponsoredLinks() {
	return (tree) => {
		(function walk(node) {
			if (node?.type === 'element' && node.tagName === 'a' && isSponsored(node.properties?.href)) {
				node.properties.rel = ['sponsored', 'nofollow', 'noopener'];
				node.properties.target = '_blank';
			}
			if (Array.isArray(node?.children)) node.children.forEach(walk);
		})(tree);
	};
}
