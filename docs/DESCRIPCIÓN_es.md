# py-antispam 0.1.0: descripción

## Análisis

py-antispam lleva a la papelera el correo no deseado, según reglas que escribe su dueño. Trabaja sobre un buzón de Microsoft 365 o sobre cualquier buzón IMAP, y revisa la bandeja de entrada y la carpeta de correo no deseado.

Nació de un problema concreto: un buzón universitario recibía cada semana correo promocional de remitentes bloqueados una y otra vez en Outlook. La lista de bloqueados de Microsoft 365 solo lleva los mensajes a Correo no deseado, nunca los elimina, y las reglas de la bandeja no se aplican a lo que el filtro de spam ya apartó. Los mensajes seguían llegando, a una carpeta o a la otra.

Los primeros requisitos fueron pocos: actuar sobre las dos carpetas, sin pedir ni guardar la contraseña; reglas fáciles de escribir a mano; poder ver antes qué se movería y después qué se movió; correr solo, una vez al día; marcar como leído lo que va a la papelera, y revisar el correo de cualquier fecha. El uso trajo otros: excepciones a una regla amplia, rescatar lo que el filtro aparta por error, deshacer lo hecho, darse de baja de los remitentes, saber qué reglas sirven y llevar lo mismo a buzones que no son de Microsoft.

## Diseño

El programa es un paquete de Python, `antispam`, con doce módulos:

- `config`: las rutas (según XDG) y los ajustes opcionales de `config.toml`.
- `auth`: el inicio de sesión OAuth 2.0 en Microsoft y la caché del token.
- `graph`: un cliente mínimo de Microsoft Graph.
- `imap`: un buzón IMAP con la misma cara que el cliente de Graph.
- `errors`: el error común de los dos buzones.
- `rules`: la lectura de las reglas y la decisión sobre cada mensaje.
- `sweep`: una pasada por las carpetas, deshacer, los recuentos y el resumen.
- `history`: el historial de acciones y la lista de mensajes perdonados.
- `unsubscribe`: la baja de los remitentes bloqueados.
- `notify`: los avisos en el escritorio.
- `timer`: los temporizadores de systemd del usuario.
- `cli`: la línea de comandos.

La decisión principal fue separar el buzón de todo lo demás. Los dos buzones tienen los mismos métodos (listar, leer cabeceras, marcar como leído, mover, buscar por Message-ID) y los mensajes salen siempre con la forma de los de Graph; las carpetas se llaman igual en ambos (`inbox`, `junkemail`, `deleteditems`). Así las reglas, la pasada, el historial y la baja no saben con qué servidor hablan.

Cada regla tiene una acción y una o más condiciones unidas con `&`. Las acciones son `block` (a la papelera), `allow` (nunca se toca) y `keep` (sale del correo no deseado); si varias coinciden, gana `allow`, luego `keep` y luego `block`, sin importar el orden del archivo. Las condiciones miran la dirección, el dominio, el nombre, el asunto, los destinatarios o una cabecera.

Los mensajes van a la papelera y no más allá. Cada acción queda en un historial de líneas JSON con el identificador del mensaje y su Message-ID, y desde allí se deshace.

## Implementación

Está escrito en Python 3.14, solo con la biblioteca estándar. Tiene 30 archivos de Python y unas 5700 líneas, con pruebas y herramientas.

### Inicio de sesión

Hay dos maneras de entrar a Microsoft 365: el navegador, con un código de autorización y PKCE y un pequeño servidor en localhost que recibe la respuesta, y un código de dispositivo. El programa entra como «Microsoft Graph Command Line Tools» y pide solo `Mail.ReadWrite` y `offline_access`. El token de actualización se guarda con permisos 0600; si caduca, el temporizador avisa una sola vez en el escritorio. En IMAP la contraseña sale de un comando, por lo general el llavero del escritorio.

### Graph

Las peticiones siguen las páginas de `@odata.nextLink`, esperan cuando Graph responde 429, 503 o 504, y renuevan el token una vez si caduca a mitad de camino. Todas piden identificadores inmutables (`Prefer: IdType="ImmutableId"`), que no cambian al mover el mensaje: sin ellos no habría cómo devolverlo. Las cabeceras se piden solo si una regla las usa.

### IMAP

La papelera y el correo no deseado se buscan por su uso especial (RFC 6154) o por sus nombres de costumbre. El identificador de un mensaje es la UIDVALIDITY de su carpeta, su UID y la carpeta. Se mueve con MOVE si el servidor lo tiene, o se copia y se borra; el UID nuevo sale de COPYUID cuando el servidor lo da, y si no, el mensaje se busca después por su Message-ID. Solo se leen las cabeceras, con `BODY.PEEK`, para no marcar nada como leído.

### Deshacer y la baja

`restore` devuelve los mensajes a su carpeta y los anota como perdonados, para que la pasada siguiente no los vuelva a mover. `unsubscribe` lee `List-Unsubscribe` en el mensaje más reciente de cada remitente bloqueado y, si hay `List-Unsubscribe-Post`, hace la petición de un clic (RFC 8058), solo por HTTPS.

## Validación

Hay 135 pruebas en diez archivos, que `tools/test.py` corre en paralelo, cada archivo en un proceso propio. Cubren la lectura de las reglas, sus acciones y condiciones; una pasada contra un buzón falso (lo que va a la papelera, lo que se rescata, lo que se deja, la marca de leído, el historial, la simulación); deshacer, por pasada, regla o remitente, por identificador o por Message-ID; los recuentos y el resumen; el cliente de Graph con una conexión falsa; la clase IMAP con una conexión falsa que responde como `imaplib`, incluida una pasada completa y su deshacer; la baja de un clic; las dos maneras de entrar contra un Entra falso; los avisos; la línea de comandos y los temporizadores; que coincidan las versiones, los registros de cambios y el paquete; y el depósito para Zenodo, contra un Zenodo falso.

Además, cada cambio que lee el buzón se probó con `--dry-run` sobre un buzón real de Microsoft 365 antes de moverse nada. La clase IMAP solo se ha probado, por ahora, contra la conexión falsa.

## Plataforma

Corre en Linux con Python 3.14 o posterior. Los temporizadores usan systemd del usuario, sin permisos de administrador, y los avisos usan `notify-send` o, si falta, D-Bus. Lo demás funcionaría en cualquier sistema con Python. Necesita internet para hablar con el servidor de correo, y, para Microsoft 365, una cuenta cuya organización permita el consentimiento para leer y mover el propio correo. Se publica como RPM para Fedora, ZIP y `.tar.gz`, todos firmados.

## Ambiente

Fue desarrollado en Fedora Linux por Nicolas Vaughan (nicolasvaughan@proton.me), en diciembre de 2026. El código está en https://github.com/nivaca/py-antispam, y las versiones en su página de versiones, con un RPM, un ZIP, un `.tar.gz`, `SHA256SUMS` y la firma de cada archivo. En Fedora se instala desde Copr (`sudo dnf copr enable nivaca/py-antispam` y `sudo dnf install py-antispam`; el proyecto compila para Fedora 44, 45 y rawhide, y vuelve a correr las pruebas en cada una) o con el RPM de la versión; también se corre desde la carpeta del código con `python3 -m antispam`. Los ajustes y las reglas están en `~/.config/py-antispam/` (`config.toml` y `rules.txt`); el token, el historial y la lista de mensajes perdonados, en `~/.local/state/py-antispam/`. `tools/build_rpm.py` construye el RPM y `tools/release.py` hace y publica cada versión: primero en Copr; si allí compila, en GitHub, y al final en Zenodo (`tools/zenodo.py`), donde cada versión queda con un DOI (el de todas: 10.5281/zenodo.24837269). Se publica bajo la licencia GPL, versión 3 o posterior.
