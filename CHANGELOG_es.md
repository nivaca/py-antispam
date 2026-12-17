Cambios
=======

Sin publicar
------------

- El depósito de Zenodo lleva el código de la etiqueta en un `.zip`
  (`py-antispam-VERSIÓN-source.zip`, hecho con `git archive`), con su
  firma, un `SHA256SUMS` firmado y la clave pública; antes era un
  `.tar.gz`, y llevaba al lado los paquetes de la versión, que ahora quedan
  solo en GitHub. `tools/zenodo.py` sigue aceptando un depósito con
  `.tar.gz`, como los borradores de antes.

0.2.4 (2026-12-09)
------------------

- La clave de firma tiene nivaca@fastmail.com como identidad principal,
  y conserva nicolasvaughan@proton.me como segunda, para que las
  etiquetas anteriores sigan verificándose. El guion de publicación
  (`tools/release.py`) pone la etiqueta con la dirección de fastmail como
  la de quien etiqueta, para que GitHub la muestre como verificada; los
  commits conservan la suya.
- El RPM de código ya no deja fuera ningún archivo. Faltaba
  `docs/DESCRIPCIÓN_es.md` en las fuentes que lleva (el ZIP y el `.tar.gz`
  de cada versión, hechos con `git archive`, siempre lo tuvieron): `git
  ls-files` escribe entre comillas los nombres que no son ASCII, y la
  compilación los tomaba por archivos que no existían. Ahora lee la lista
  con `-z`.

0.2.3 (2026-12-05)
------------------

- Una cuenta se puede apagar con `enabled = false`, arriba en
  `config.toml` para la cuenta principal o en su tabla `[accounts.NOMBRE]`
  para otra. Los comandos que pasan por todas las cuentas (y con ellos el
  temporizador y el resumen semanal) la saltan; `status` la nombra; `-a
  NOMBRE` todavía llega a ella, para probarla a mano. Sus contraseñas, su
  historial y su token se conservan, y `enabled = true` (o ninguna clave)
  la vuelve a encender.
- `antispam disable NOMBRE...` y `antispam enable NOMBRE...` escriben esa
  línea sin cambiar nada más de `config.toml` (los comentarios quedan); el
  archivo nuevo se vuelve a leer antes de reemplazar al viejo.

0.2.2 (2026-12-04)
------------------

- Los tokens van solo adonde deben. El de Microsoft se manda solo a
  `graph.microsoft.com` (se rechaza un enlace de página siguiente que
  apunte a otro sitio), y ninguna petición que lleve un token sigue una
  redirección: urllib copia el token adondequiera que apunte la
  redirección, aun a otro sitio. Lo mismo en `tools/zenodo.py`, que antes
  no revisaba más que el esquema.
- Cada cuenta IMAP tiene su propia variable para la contraseña,
  `ANTISPAM_IMAP_PASSWORD_NOMBRE` (`ANTISPAM_IMAP_PASSWORD_GMAIL`); la
  variable sin nombre, `ANTISPAM_IMAP_PASSWORD`, es solo de la cuenta
  principal. Antes, una cuenta sin `password_command` la tomaba, y podía
  así mandar al servidor la contraseña de otra cuenta.
- Se rechaza una clave `password` escrita en `config.toml` mientras otros
  usuarios puedan leer el archivo.
- El historial, los mensajes devueltos, el archivo del token y sus
  carpetas solo los puede leer su dueño (0600 y 0700), sea cual sea la
  umask; los de versiones anteriores se cierran al empezar el programa.
- `.gitignore` deja fuera del repositorio los ajustes, tokens e
  historiales locales, y pruebas nuevas fallan (y detienen así una
  versión) si entra en él una dirección real, una ruta de una casa, una
  contraseña escrita o algo con forma de token o de clave privada.

0.2.1 (2026-12-04)
------------------

- Los temporizadores pertenecen a la sesión del escritorio: empiezan al
  entrar y se detienen al salir, en lugar de empezar con el arranque.
  Antes, con la persistencia del usuario activada (lingering), una pasada
  podía caer en la pantalla de inicio de sesión, con el llavero cerrado, y
  fallar.
- `daily` toca a medianoche y se conserva, así que corre al primer inicio
  de sesión de cada día (o a medianoche, si la sesión sigue abierta);
  `weekly`, al primer inicio de sesión del lunes. Cada pasada espera un
  minuto a la red y al llavero. `timer install` reemplaza los
  temporizadores de antes.

0.2.0 (2026-12-04)
------------------

- Varias cuentas: `config.toml` puede añadir tablas `[accounts.NOMBRE]` a
  su cuenta principal, cada una un buzón de Microsoft 365 o IMAP, con las
  mismas claves. `-a NOMBRE` elige una; sin él, `run`, `status`,
  `senders`, `log`, `restore`, `unsubscribe` y `stats` pasan por todas, y
  `summary` las suma en un solo aviso. Una cuenta que falla no detiene las
  demás. El archivo de reglas es común; cada cuenta de más guarda su
  propio historial y su estado.
- `token_store = "keyring"` guarda el token de Microsoft 365 en el llavero
  del escritorio en lugar de `token.json`, que pasa allí solo.
- Una tabla `imap` vuelve IMAP una cuenta sin `backend = "imap"`.
- El README explica cómo crear las contraseñas de aplicación de Gmail y
  Fastmail, y por qué Microsoft 365 no puede usarse por IMAP.

0.1.0 (2026-12-04)
------------------

La primera versión.

- Dos clases de buzón: Microsoft 365, por medio de Microsoft Graph, y
  cualquier servidor IMAP (Gmail, Fastmail, Proton Mail Bridge...), con
  las mismas reglas y los mismos comandos.
- Entrada a Microsoft 365 con OAuth 2.0, en el navegador (PKCE) o con un
  código de dispositivo; la autenticación de dos factores funciona como
  siempre. Solo se guarda un token de actualización, que solo su dueño
  puede leer. La contraseña IMAP sale de un comando (el llavero del
  escritorio), nunca de las reglas.
- Reglas en `~/.config/py-antispam/rules.txt`: `from:`, `domain:`,
  `contains:`, `subject:`, `to:` y `header:`, unidas con `&`; `block` (la
  de siempre) manda el correo a la papelera, `allow:` lo protege y
  `keep:` lo saca del correo no deseado. `block`, `allow`, `keep` y
  `unblock` cambian el archivo desde la línea de comandos.
- `run` marca como leídos los mensajes que una regla bloquea y los lleva
  a la papelera, sin importar su fecha (`--days` lo limita); `--dry-run`
  solo los muestra.
- Un historial de cada acción, con el identificador de cada mensaje.
  `restore` deshace una pasada, lo que hizo una regla o lo que vino de un
  remitente, y las pasadas siguientes no tocan lo devuelto.
- `unsubscribe` usa la baja de un clic de los remitentes bloqueados que
  la ofrecen (RFC 8058), o abre o muestra su enlace.
- `senders` cuenta los mensajes de cada remitente y los no leídos
  (`--never-read` deja los que nunca se leen), `stats` cuánto actuó cada
  regla, y `summary` qué se hizo en los últimos días.
- `timer install` corre el programa una vez al día (o cada semana, cada
  hora, cada tantos minutos) con un temporizador de systemd del usuario, avisa una vez en el escritorio
  cuando la sesión caduca, y cada lunes muestra un resumen de la semana.
- Un RPM firmado para Fedora, un ZIP y un `.tar.gz`, con `SHA256SUMS` y
  una firma de cada uno; una página de manual.
- Solo la biblioteca estándar de Python; Python 3.14 o posterior.
