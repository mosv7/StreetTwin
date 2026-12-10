const fs = require('node:fs');
const path = require('node:path');
const esbuild = require('esbuild');
const root = __dirname;
const source = fs.readFileSync(path.join(root, 'src/dashboard.html'), 'utf8');
const marker = '<!-- STREET_SCENE_BUNDLE -->';
if (!source.includes(marker)) throw Error('Scene insertion point missing');
const result = esbuild.buildSync({
  entryPoints: [path.join(root, 'src/neighborhood.js')], bundle: true,
  format: 'iife', minify: true, write: false, target: 'es2020',
  nodePaths: (process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean)
});
const script = result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
fs.writeFileSync(path.join(root, 'index.html'), source.replace(marker, () => '<script>' + script + '</script>'));
