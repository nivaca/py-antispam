Cambios
=======

0.2.1 (aún sin publicar)
------------------------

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
