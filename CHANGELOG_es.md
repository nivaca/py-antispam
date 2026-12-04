Cambios
=======

0.1.0 (aún sin publicar)
------------------------

La primera versión.

- Entrada a Microsoft 365 con OAuth 2.0, en el navegador (PKCE) o con un
  código de dispositivo; la autenticación de dos factores funciona como
  siempre. Solo se guarda un token de actualización, que solo su dueño
  puede leer.
- Reglas en `~/.config/py-antispam/rules.txt`: `from:`, `domain:`,
  `contains:` y `subject:`.
- `run` marca como leídos los mensajes de la Bandeja de entrada y de
  Correo no deseado que coinciden, y los lleva a Elementos eliminados,
  sin importar su fecha (`--days` lo limita); `--dry-run` solo los
  muestra. Cada mensaje movido queda en un registro.
- `senders`, `block`, `rules`, `log`, `status` y `logout`.
- `timer install` corre el programa cada tantos minutos con un
  temporizador de systemd del usuario, y avisa una vez en el escritorio
  cuando la sesión caduca.
- Solo la biblioteca estándar de Python; Python 3.14 o posterior.
