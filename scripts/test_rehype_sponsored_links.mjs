import assert from 'node:assert/strict';
import plugin from '../src/lib/rehype-sponsored-links.mjs';
const a = (href) => ({ type: 'element', tagName: 'a', properties: { href }, children: [] });
const run = (href) => {
	const link = a(href);
	plugin()({ type: 'root', children: [{ type: 'element', tagName: 'p', properties: {}, children: [link] }] });
	return link.properties;
};
assert.deepEqual(run('https://coupa.ng/abc').rel, ['sponsored', 'nofollow', 'noopener']);
assert.equal(run('https://coupa.ng/abc').target, '_blank');
for (const other of ['/blog/x/', 'https://github.com/a', 'https://coupa.ng.evil.com/a', 'https://x.com/?u=coupa.ng', undefined])
	assert.equal(run(other).rel, undefined, String(other));
console.log('rehype-sponsored-links 自檢通過');
