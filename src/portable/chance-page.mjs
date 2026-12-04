// Timestamp: 2026-12-03 | Version: 3.0.1 | Author & Credits: https://www.alawise.es/1-s
const url_pag = new URL(location.href);
const idioma = url_pag.searchParams.get('lang') ?? navigator.language?.split('-')[0];
const loc_act = ['es','calo'].includes(idioma) ? idioma : 'en';
document.body.dataset.siteLocale = loc_act;
document.documentElement.lang = loc_act === 'calo' ? 'git-ES' : loc_act;
if (loc_act !== 'en') document.title = 'Juegos de azar · Kamala';

function ver_juego() {
  const juegos = [...document.querySelectorAll('[data-chance-app]')];
  const activo = juegos.find(juego => '#' + juego.id === location.hash) || juegos[0];
  for (const juego of juegos) juego.hidden = juego !== activo;
  for (const tab of document.querySelectorAll('[data-game-nav] a')) {
    if (tab.hash === '#' + activo.id) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
  for (const enlace of document.querySelectorAll('[data-portable-lang]')) {
    enlace.href = '?lang=' + enlace.dataset.portableLang + '#' + activo.id;
    if (enlace.dataset.portableLang === loc_act) enlace.setAttribute('aria-current', 'true');
  }
}
ver_juego();
window.addEventListener('hashchange', ver_juego);
