// Timestamp: 2026-12-03 | Version: 1.0.0 | Author & Credits: https://www.alawise.es/1-s

// OpenSSH walks the public SHA-256 digest, four low-bit-first moves per byte.
export function arte_huella(dat_clv) {
  const titulos = {ed25519:'ED25519 256', rsa3072:'RSA 3072', rsa4096:'RSA 4096'};
  const titulo = titulos[dat_clv.tip];
  if (!titulo || !/^SHA256:[A-Za-z0-9+/]{43}$/.test(dat_clv.fp)) throw new Error('Invalid public fingerprint');
  const digest = atob(dat_clv.fp.slice(7) + '=');
  const campo = Array.from({length:9}, () => new Uint8Array(17));
  const simbolos = ' .o+=*BOX@%&#/^SE';
  let x = 8, y = 4;
  for (const letra of digest) {
    let octeto = letra.charCodeAt(0);
    for (let paso = 0; paso < 4; paso++) {
      x = Math.max(0, Math.min(16, x + (octeto & 1 ? 1 : -1)));
      y = Math.max(0, Math.min(8, y + (octeto & 2 ? 1 : -1)));
      campo[y][x] = Math.min(14, campo[y][x] + 1);
      octeto >>>= 2;
    }
  }
  campo[4][8] = 15;
  campo[y][x] = 16;
  function borde(etiqueta) {
    const libres = 15 - etiqueta.length;
    return '+' + '-'.repeat(Math.floor(libres / 2)) + '[' + etiqueta + ']' + '-'.repeat(Math.ceil(libres / 2)) + '+';
  }
  const filas = campo.map(fila => '|' + Array.from(fila, v => simbolos[v]).join('') + '|');
  return [borde(titulo), ...filas, borde('SHA256')].join('\n') + '\n';
}

// The private key is exported by the same routine as the individual download.
// USTAR records carry Unix modes and work with tar without another dependency.
export function archivo_claves(dat_clv, txt_prv, fmt_clv) {
  const nombre = dat_clv.tip === 'ed25519' ? 'id_ed25519' : 'id_rsa';
  const entradas = [
    [nombre + (fmt_clv === 'pkcs8' ? '.pem' : ''), txt_prv, 0o600],
    [nombre + '.pub', dat_clv.ssh + '\n', 0o644],
    ['fingerprint.txt', dat_clv.fp + '\n' + arte_huella(dat_clv), 0o644]
  ];
  const enc = new TextEncoder();
  const partes = [];
  const oct = (val, len) => val.toString(8).padStart(len - 1, '0') + '\0';
  for (const [nom, txt, modo] of entradas) {
    const datos = enc.encode(txt);
    const cab = new Uint8Array(512);
    const pon = (pos, valor) => cab.set(enc.encode(valor), pos);
    pon(0, nom);
    pon(100, oct(modo, 8));
    pon(108, oct(0, 8));
    pon(116, oct(0, 8));
    pon(124, oct(datos.length, 12));
    pon(136, oct(Math.floor(Date.now() / 1000), 12));
    pon(148, '        ');
    pon(156, '0');
    pon(257, 'ustar\0');
    pon(263, '00');
    const suma = cab.reduce((a, b) => a + b, 0);
    pon(148, suma.toString(8).padStart(6, '0') + '\0 ');
    partes.push(cab, datos, new Uint8Array((512 - datos.length % 512) % 512));
  }
  return new Blob([...partes, new Uint8Array(1024)], {type:'application/x-tar'});
}
