import { mkdirSync, copyFileSync, rmSync } from 'node:fs';

rmSync('dist', { recursive: true, force: true });
mkdirSync('dist/fonts', { recursive: true });
for (const file of ['index.html', 'app.js', 'style.css', 'model.js', 'computer.svg']) {
  copyFileSync(file, 'dist/' + file);
}
for (const font of ['lora', 'manrope']) {
  const path = 'node_modules/@fontsource-variable/' + font;
  copyFileSync(path + '/LICENSE', 'dist/fonts/' + font + '-LICENSE.txt');
  for (const script of ['latin', 'cyrillic']) {
    for (const style of font === 'lora' ? ['normal', 'italic'] : ['normal']) {
      const name = [font, script, 'wght', style].join('-') + '.woff2';
      copyFileSync(path + '/files/' + name, 'dist/fonts/' + name);
    }
  }
}
