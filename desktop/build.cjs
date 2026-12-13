const fs = require('node:fs');
const esbuild = require('esbuild');

esbuild.buildSync({
  entryPoints: ['main.jsx'],
  bundle: true,
  minify: true,
  charset: 'utf8',
  outdir: 'dist',
});
fs.copyFileSync('index.html', 'dist/index.html');
