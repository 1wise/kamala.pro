// Timestamp: 2026-12-03 | Version: 3.0.1 | Author & Credits: https://www.alawise.es/1-s
import { build } from 'esbuild';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile, rename } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const raiz = fileURLToPath(new URL('../', import.meta.url));
const lee = ruta => readFile(join(raiz,ruta),'utf8');
const juego = JSON.parse(execFileSync('python3',[join(raiz,'scripts/chance_portable_data.py')],{encoding:'utf8',maxBuffer:48*1024*1024}));
const modulos = ['src/portable/chance-page.mjs','src/chance.mjs','src/tarot-viewer.js',
  'src/recovered-2.4.0/public/yijing-reference.mjs','src/i18n/runtime.js'];
const salida = await build({
  stdin:{contents:modulos.map(ruta=>'import '+JSON.stringify('./'+ruta)).join(';\n'),resolveDir:raiz},
  bundle:true,minify:true,write:false,platform:'browser',format:'iife',target:'es2022',legalComments:'none'
});
const script = salida.outputFiles[0].text.replace(/<\/script/gi,'<\\/script');
const hojas = await Promise.all(['dist/style.css','src/v2.css','dist/yijing-readings.css','src/portable/chance.css'].map(lee));
const estilos = hojas.join('\n');
const hash = texto => "'sha256-"+createHash('sha256').update(texto).digest('base64')+"'";
const politica = "default-src 'none'; script-src "+hash(script)+"; style-src "+hash(estilos)+"; style-src-attr 'unsafe-inline'; img-src data: blob:; connect-src 'self' https://www.kamala.pro/api/entropy.php; object-src 'none'; base-uri 'none'; form-action 'none'";
// The hosted dictionaries cover the entire site. Only ship phrases used by the games.
const src_juegos = await Promise.all([...modulos,'src/chance-core.mjs','src/dice-core.mjs','src/entropy-core.mjs','src/recovered-2.4.0/public/yijing-readings.mjs'].map(lee));
const sel_srv = await lee('src/portable/sampler.html');
const titulos = 'Chance games • Choose a game • Artwork and licenses • Choose a camera for each game. Each draw shows which camera supplied the sample.';
const texto_ui = [titulos,sel_srv,...juego.juegos,...src_juegos].join('\n').replaceAll('&amp;','&').replace(/\s+/g,' ');
const dic_juego = catalogo => Object.fromEntries(Object.entries(catalogo).filter(([frase])=>texto_ui.includes(frase)));
const es = dic_juego(JSON.parse(await lee('dist/i18n/es.json')));
const calo = dic_juego(JSON.parse(await lee('dist/i18n/calo.json')));
const json = datos => JSON.stringify(datos).replaceAll('<','\\u003c');
const esc = texto => texto.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const emblema = await lee('src/brand-star.svg');
const pagina = await lee('dist/apps/runes/index.html');
const banderas = pagina.match(/<span class="language-menu"[^>]*>([\s\S]*?)<\/span>/)?.[1];
if (!banderas || !banderas.includes('data-locale="calo"')) throw new Error('Build the current site languages before the portable games.');
const links = banderas.replace(/ href="[^"]*"/g,'').replace(/ aria-current="[^"]*"/g,'')
  .replace(/data-locale="(en|es|calo)"/g,'data-portable-lang="$1" href="?lang=$1"');
const aviso = await lee('src/recovered-2.4.0/public/yijing-sources/SOURCES.md');
const licencia = await lee('src/recovered-2.4.0/public/yijing-sources/LICENSE-DATA.txt');
const lic_code = await lee('LICENSE');
const render = arte => `<!doctype html>
<!-- Timestamp: 2026-12-03 | Version: 3.0.1 | Author & Credits: https://www.alawise.es/1-s -->
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${politica}"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chance games · Kamala</title><style>${estilos}</style></head>
<body data-portable-chance><main class="portable-shell"><header class="portable-top"><div class="portable-brand">${emblema} Kamala</div>
<nav class="portable-flags" aria-label="Language / Idioma" data-no-translate>${links}</nav></header>
<h1>Chance games</h1><p class="portable-intro">Choose a camera for each game. Each draw shows which camera supplied the sample.</p>
${sel_srv}
<nav class="portable-nav" data-game-nav aria-label="Choose a game"><a href="#dice">Dice</a><a href="#coins">Coins</a><a href="#cards">Cards</a><a href="#runes">Runes</a><a href="#yijing">I Ching</a></nav>
${juego.juegos.join('\n')}
<details class="portable-notices"><summary>Artwork and licenses</summary><p>Kamala · 1wise / OpenMind</p><pre data-no-translate>${esc(aviso+'\n'+licencia+'\n\n'+lic_code)}</pre></details></main>
<script type="application/json" data-portable-art>${json(arte)}</script><script type="application/json" data-portable-locales>${json({es,calo})}</script>
<script>${script}</script></body></html>\n`;
// The server update already contains the originals, so its installer can embed them
// without distributing duplicate image bytes inside the overlay archive.
const marcas = Object.fromEntries(Object.keys(juego.arte).map(ruta=>[ruta,'@@KAMALA_IMAGE:'+ruta+'@@']));
await mkdir(join(raiz,'releases'),{recursive:true});
await writeFile(join(raiz,'releases/chance-games-template.html'),render(marcas));
const html = render(juego.arte);
const destino = join(raiz,'dist/assets/chance-games.html');
await writeFile(destino+'.tmp',html);
await rename(destino+'.tmp',destino);
console.log('Portable Chance Games: five games, '+Object.keys(juego.arte).length+' embedded images, '+(Buffer.byteLength(html)/1048576).toFixed(1)+' MiB');
