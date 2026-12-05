py-antispam
===========

py-antispam lleva a la papelera el correo no deseado, según reglas
propias. Trabaja sobre un buzón de Microsoft 365 (Outlook), por medio de
Microsoft Graph, o sobre cualquier buzón IMAP (Gmail, Fastmail, Proton
Mail Bridge, el servidor propio de una universidad...). Revisa la Bandeja
de entrada y la carpeta de correo no deseado, de modo que también alcanza
lo que el filtro de spam del servidor ya apartó.

- Cada mensaje se marca como leído antes de ir a la papelera, y cada
  acción queda en el historial con la regla que la causó; todo se puede
  deshacer.
- Las reglas también pueden proteger correo (`allow:`) o sacarlo del
  correo no deseado (`keep:`), y las condiciones se pueden combinar.
- Puede darse de baja de los remitentes bloqueados que ofrecen la baja de
  un clic, mostrar qué remitentes nunca se leen y cuánto actúa cada regla,
  y mandar al escritorio un resumen semanal.
- Un temporizador de systemd lo corre una vez al día (o con la frecuencia que se quiera).

Requisitos: Linux y Python 3.14 o posterior. No usa nada fuera de la
biblioteca estándar de Python. English: [README.md](README.md).

Los cambios de cada versión están en [CHANGELOG_es.md](CHANGELOG_es.md).
La página de manual (en inglés) es `docs/antispam.1` (`man docs/antispam.1`,
o `man antispam` con el RPM instalado).


¿Por qué no basta la lista de bloqueados de Outlook?
----------------------------------------------------

En Microsoft 365, «Remitentes bloqueados» solo lleva el mensaje a Correo
no deseado; nunca lo elimina. Y las reglas de la bandeja no se aplican al
correo que el filtro de spam ya mandó allí. Un remitente bloqueado sigue
llegando, a una carpeta o a la otra. py-antispam trabaja sobre el buzón
desde fuera, y ninguno de esos dos límites lo afecta.


Instalación
-----------

En Fedora (44, 45 y rawhide), desde Copr:

    sudo dnf copr enable nivaca/py-antispam
    sudo dnf install py-antispam

Copr construye cada versión con el mismo RPM de código, vuelve a correr
las pruebas y firma los paquetes con su propia clave; `dnf` los actualiza
junto con el resto del sistema.

Cada versión en GitHub (https://github.com/nivaca/py-antispam/releases)
trae un RPM para Fedora, un ZIP y un `.tar.gz` del código, `SHA256SUMS`,
una firma (`.asc`) de cada uno y la clave pública que los firmó,
`RPM-GPG-KEY-py-antispam`. Para comprobar lo descargado e instalar el RPM:

    gpg --import RPM-GPG-KEY-py-antispam
    gpg --verify SHA256SUMS.asc SHA256SUMS
    sha256sum -c --ignore-missing SHA256SUMS
    sudo rpm --import RPM-GPG-KEY-py-antispam
    sudo dnf install ./py-antispam-0.1.0-1.fc45.noarch.rpm
    antispam --help

Cada versión queda también en Zenodo, con el código y los mismos archivos
firmados: [10.5281/zenodo.24837269](https://doi.org/10.5281/zenodo.24837269)
(este DOI lleva siempre a la versión más reciente).

Sin el RPM no hay nada que compilar: se desempaca el código (o se clona)
y se corre desde su carpeta,

    git clone git@github.com:nivaca/py-antispam.git
    cd py-antispam
    python3 -m antispam --help

o se instala el comando `antispam` para el usuario con
`pip install --user .`. Los ejemplos usan `antispam`; desde la carpeta del
código, en su lugar, se escribe `python3 -m antispam`.


Primeros pasos
--------------

    antispam login --tenant example.edu    # entrar (abre el navegador)
    antispam senders                       # quién escribe más
    antispam block contains:casacultural   # correo para la papelera
    antispam allow domain:example.edu      # correo que nunca se toca
    antispam run --dry-run                 # qué se haría
    antispam run                           # hacerlo
    antispam restore                       # deshacer la última pasada
    antispam timer install                 # correr una vez al día, al primer inicio de sesión

`--tenant` es el dominio del correo de la organización (o su identificador
de inquilino). Queda guardado con la sesión: solo hace falta al entrar.
Para un buzón IMAP, ver más abajo «Buzones IMAP».


Comandos
--------

### login

    antispam login [--tenant INQUILINO] [--client-id ID] [--device]

Entra al buzón. El navegador abre la página de inicio de sesión de
Microsoft; allí se escriben la contraseña y el segundo factor (la
autenticación de dos factores funciona como siempre), y el programa recibe
un token. Con `--device` muestra en cambio un código corto, que se escribe
en https://microsoft.com/devicelogin desde cualquier navegador, incluso el
del teléfono; sirve cuando el navegador no logra volver a este computador.

`--tenant` toma por omisión el `tenant` de `config.toml`, o
`organizations` (cualquier cuenta de trabajo o de universidad).
`--client-id` entra con otro identificador de aplicación (ver más abajo
«La entrada y la organización»). Al terminar, dice cuántos mensajes hay en
la Bandeja de entrada.

Con un buzón IMAP, `login` solo se conecta y muestra qué carpetas encontró
para la bandeja, el correo no deseado y la papelera.

### logout

Olvida la sesión: borra el token (de su archivo o del llavero). No cambia
nada en el buzón ni en la cuenta de Microsoft. (Con IMAP no hay nada que
olvidar.)

### status

Muestra las carpetas que se revisan, con su número de mensajes y de no
leídos, y cuántas reglas hay de cada tipo. Sirve también para comprobar
que la sesión sigue viva. Las cuentas apagadas se nombran en una última
línea, `disabled: ...`.

### enable, disable

    antispam disable NOMBRE...
    antispam enable NOMBRE...

Apagan cuentas de `config.toml` y las vuelven a encender (ver «Varias
cuentas»). Escriben `enabled = false` o `true` en la tabla de la cuenta,
o cambian la línea si ya está, y dejan el resto del archivo como estaba,
comentarios incluidos; para la cuenta principal, la línea va arriba. El
archivo nuevo se vuelve a leer antes de reemplazar al viejo, y sigue
siendo legible solo por su dueño.

### run

    antispam run [--dry-run] [--days N] [--quiet] [--notify]

Revisa todos los mensajes de las carpetas (por omisión, la Bandeja de
entrada y el correo no deseado), sin importar su fecha, y hace lo que
dicen las reglas: el mensaje que coincide con una regla de bloqueo se
marca como leído y va a la papelera; el que coincide en el correo no
deseado con una regla `keep:` vuelve a la Bandeja de entrada; el que
protege una regla `allow:`, o el que se devolvió antes, no se toca. Cada
uno se muestra y se anota en el historial.

- `-n`, `--dry-run`: solo muestra lo que se haría; no se marca ni se
  mueve nada, y nada va al historial.
- `--days N`: solo el correo recibido en los últimos N días.
- `-q`, `--quiet`: no dice nada si no hay nada que hacer.
- `--notify`: si la sesión caducó, muestra un aviso en el escritorio (una
  vez, hasta la próxima entrada o pasada que funcione). Lo usa el
  temporizador.

### senders

    antispam senders [--days N] [--top N] [--folder CARPETA] [--never-read]

Cuenta los mensajes de cada dirección remitente, y cuántos están sin leer,
y muestra los remitentes que más escriben (30 por omisión), como ayuda
para escribir reglas. Los que ya atrapa alguna regla aparecen marcados con
ella. `--never-read` deja solo los remitentes de los que nunca se leyó
nada: buenos candidatos para una regla. `--folder` (que se puede repetir)
elige las carpetas: `inbox`, `junkemail`, `deleteditems` o cualquier otro
nombre que el buzón conozca.

### block, allow, keep

    antispam block REGLA [REGLA ...]
    antispam allow REGLA [REGLA ...]
    antispam keep REGLA [REGLA ...]

Añaden reglas al archivo: `block` para el correo que va a la papelera,
`allow` para el que nunca se toca, `keep` para el que se saca del correo
no deseado. Cada una se comprueba antes (una expresión regular mal
escrita se rechaza, y no se escribe nada); las repetidas se omiten. La
primera vez se crea el archivo, con una breve explicación en comentarios.
Una regla con espacios (`a.com & subject:x`) va entre comillas.

### unblock

    antispam unblock REGLA [REGLA ...]

Quita reglas del archivo y conserva sus comentarios y las demás reglas.
Las reglas se comparan como reglas, no como texto: `antispam unblock b.com`
quita `domain:b.com`. Para quitar una regla `allow:` o `keep:`, se da con
su prefijo, como la muestra `antispam rules`.

### rules

Muestra dónde está el archivo de reglas y las reglas que tiene.

### log

    antispam log [-n N]

Muestra las últimas N acciones (20 por omisión): cuándo, cuál (`trash`,
`rescue`, `restore`, `unsubscribe`), de qué carpeta a cuál, el remitente,
la regla y el asunto.

### restore

    antispam restore [--rule REGLA] [--from TEXTO] [--days N] [--all] [--dry-run]

Devuelve mensajes de la papelera a la carpeta de donde salieron. Sin
opciones, los de la última pasada que mandó algo a la papelera; `--rule`
toma los de una regla, `--from` los de un remitente que contenga un texto,
`--days` los de los últimos N días y `--all` todo lo que alguna vez fue a
la papelera (las opciones se pueden combinar). Un mensaje devuelto queda
recordado, y las pasadas siguientes no lo tocan aunque una regla siga
coincidiendo. Lo que ya se vació de la papelera no puede volver, y aparece
como no encontrado.

### unsubscribe

    antispam unsubscribe [REMITENTE ...] [--dry-run] [--open] [--again] [--days N]

Da de baja de los remitentes que atrapa una regla de bloqueo (en la
bandeja, el correo no deseado o la papelera), con la cabecera
`List-Unsubscribe` del mensaje más reciente de cada uno. Si el remitente
ofrece la baja de un clic (RFC 8058), el programa hace él mismo esa
petición. Si solo ofrece un enlace, `--open` lo abre en el navegador; si
no, se muestra el enlace (o la dirección a la que escribir). Sin
REMITENTE, todos los bloqueados; con REMITENTE, solo aquellos cuya
dirección lo contenga. `--dry-run` solo muestra cómo se podría dar de
baja cada uno. Los ya dados de baja se omiten, salvo con `--again`.

Darse de baja le dice al remitente que la dirección se lee. Los
remitentes serios (boletines, instituciones) dejan de escribir; para el
spam de verdad, una regla de bloqueo es mejor respuesta.

### stats

    antispam stats [--days N]

Muestra, para cada regla, sobre cuántos mensajes actuó y cuándo lo hizo
por última vez, primero las más activas. Las que nunca actuaron aparecen
como «never»: quizá ya no hacen falta. Las que actuaron pero ya no están
en el archivo aparecen aparte.

### summary

    antispam summary [--days N] [--notify]

Dice qué se hizo en los últimos N días (7 por omisión): cuántos mensajes
fueron a la papelera, cuántos se rescataron, devolvieron o dieron de
baja, y las reglas que más mandaron a la papelera. Con `--notify` lo
muestra también como aviso en el escritorio, si se hizo algo. Lo usa el
temporizador semanal.

### timer

    antispam timer install [--every CUÁNDO] [--no-summary]
    antispam timer remove

`install` escribe temporizadores de systemd del usuario en
`~/.config/systemd/user/` y los pone en marcha: `py-antispam.timer` corre
`antispam run --quiet --notify` una vez al día, y
`py-antispam-summary.timer` corre `antispam summary --notify` cada lunes a
las 9:00.

Los temporizadores pertenecen a la sesión del escritorio: empiezan al
entrar y se detienen al salir, de modo que nada corre en la pantalla de
inicio de sesión, donde el llavero sigue cerrado y la entrada fallaría.
La pasada diaria toca a medianoche y se conserva (`Persistent`): la
medianoche perdida mientras no se estaba corre apenas se entra. En la
práctica, al primer inicio de sesión de cada día, o a medianoche si la
sesión sigue abierta. Cada pasada espera un minuto al empezar, para que la
red y el llavero estén listos. El resumen funciona igual los lunes.

`--every` cambia el primer temporizador: `weekly` (el primer inicio de
sesión del lunes), `hourly` o un número de minutos entre pasadas
(`--every 30`); instalarlo de nuevo reemplaza el horario. `--no-summary`
deja fuera el resumen. No hace falta ser administrador. El servicio corre la copia del
programa desde la que se instaló: si se mueve la carpeta del código, hay
que instalarlo de nuevo. `remove` detiene los temporizadores y borra sus
archivos.

Su salida va al registro del sistema:

    systemctl --user list-timers 'py-antispam*'
    journalctl --user -u py-antispam.service


Reglas
------

Las reglas están en `~/.config/py-antispam/rules.txt`, una por línea:

    [ACCIÓN:]TIPO:VALOR [& TIPO:VALOR ...]

La acción es `block` (la de siempre, que no se escribe), `allow` o
`keep`. Las condiciones son:

| Condición | Coincide con |
|-----------|--------------|
| `from:promo@example.com` | esa dirección exacta |
| `domain:example.com` | ese dominio y sus subdominios (`news.example.com`), pero no `notexample.com` |
| `contains:example` | ese texto en cualquier parte de la dirección o del nombre del remitente |
| `subject:EXPRESIÓN` | una expresión regular (la sintaxis de Python) en cualquier parte del asunto |
| `to:texto` | ese texto en la dirección o el nombre de un destinatario (To o Cc) |
| `header:Nombre=EXPRESIÓN` | una expresión regular en una cabecera, p. ej. `header:List-Id=casacultural` |
| `header:Nombre` | que la cabecera exista, p. ej. `header:List-Unsubscribe` |

Una dirección sola vale como `from:`, y un dominio solo (o `@dominio`),
como `domain:`. Las mayúsculas no importan. Se miran el From y el Sender
del mensaje. Las condiciones unidas con ` & ` tienen que cumplirse todas:

    domain:region.example.gov & subject:invitación

Cuando varias reglas coinciden con un mensaje, `allow` gana sobre `keep`,
y `keep` sobre `block`, sin importar su orden en el archivo. Así una regla
de bloqueo amplia convive con excepciones precisas:

    subject:oferta|descuento
    allow:domain:example.edu
    keep:domain:jstor.org

Las líneas vacías y las que empiezan con `#` no cuentan. El archivo se
puede editar a mano; una línea errónea detiene el programa, que dice su
número, y no se hace nada hasta corregirla.

Algunos consejos:

- Conviene ver primero la dirección real (`antispam senders`). La Casa
  Cultural, por ejemplo, escribe desde `CasaCultural@region.example.gov`:
  la regla `contains:casacultural` la atrapa, mientras que
  `domain:region.example.gov` atraparía también todo lo demás que mande la
  gobernación.
- `contains:` sirve para los remitentes que usan un servicio de envíos
  masivos, cuya dirección cambia pero cuyo nombre no; `header:List-Id=...`
  atrapa una lista de correo desde cualquier dirección.
- `to:` atrapa el correo enviado a una lista de la que se es parte
  (`to:todos-profesores`) y no a uno mismo.
- Las reglas nuevas se prueban con `antispam run --dry-run` antes de que
  el temporizador las aplique.
- Las reglas `subject:` se vuelven demasiado amplias con facilidad:
  `subject:oferta` también atrapa «Ofertas de cursos de la Facultad».
  Conviene acompañarlas de reglas `allow:` o de otra condición.
- Las reglas `header:` hacen que cada pasada pida las cabeceras de todos
  los mensajes, algo más de trabajo para el servidor; se usan donde los
  otros tipos no sirvan.


Ajustes
-------

`~/.config/py-antispam/config.toml` es opcional:

    # name = "trabajo"                  # el nombre de la cuenta (por omisión, main)
    tenant = "example.edu"              # la organización (Microsoft 365)
    # token_store = "keyring"           # el token de la sesión en el llavero
    folders = ["inbox", "junkemail"]    # carpetas que se revisan
    # days = 30                         # solo los últimos 30 días (por omisión, todo)
    # client_id = "..."                 # otro identificador de aplicación
    # rules = "~/otro/rules.txt"        # otro archivo de reglas
    # backend = "imap"                  # un buzón IMAP (ver abajo)

Las claves desconocidas se ignoran. `XDG_CONFIG_HOME` y `XDG_STATE_HOME`
cambian las carpetas, como de costumbre.

Con `token_store = "keyring"`, el token de Microsoft 365 se guarda en el
llavero del escritorio (mediante `secret-tool`, servicio
`py-antispam-token`, cuenta el nombre de la cuenta) en lugar de
`token.json`; un `token.json` de antes pasa allí solo la primera vez, y se
borra.


Varias cuentas
--------------

`config.toml` describe una cuenta con sus claves de primer nivel (la
principal) y puede añadir otras, cada una en una tabla `[accounts.NOMBRE]`
con las mismas claves. Una tabla `imap` dentro de ella la vuelve una
cuenta IMAP:

    name = "trabajo"                    # Microsoft 365, la cuenta principal
    tenant = "example.edu"
    token_store = "keyring"

    [accounts.gmail.imap]
    host = "imap.gmail.com"
    user = "yo@gmail.com"
    password_command = "secret-tool lookup service py-antispam account gmail"

    [accounts.fastmail]
    days = 90                           # cualquier clave del primer nivel
    [accounts.fastmail.imap]
    host = "imap.fastmail.com"
    user = "yo@fastmail.com"
    password_command = "secret-tool lookup service py-antispam account fastmail"

Cada comando acepta `-a NOMBRE` (`--account`, después del nombre del
comando, y repetible) para actuar solo sobre esa cuenta. Sin él, `run`,
`status`, `senders`, `log`, `restore`, `unsubscribe` y `stats` pasan por
todas las cuentas, cada una bajo una línea `== NOMBRE` (con `--quiet`,
una cuenta que no hizo nada no dice nada); `summary` las suma todas en un
solo aviso; `login`, `logout`, los comandos de reglas y `timer` toman la
cuenta principal. Así el temporizador limpia todos los buzones, y una
cuenta que falla (una contraseña rechazada, un servidor caído) se informa
sin detener las demás.

Las cuentas comparten el archivo de reglas, porque los mismos remitentes
suelen escribir a todas las direcciones; `rules = "..."` en una cuenta le
da un archivo propio. Cada cuenta de más guarda su historial, sus mensajes
devueltos y su token en `~/.local/state/py-antispam/accounts/NOMBRE/`; la
principal los guarda donde siempre.

Una cuenta se apaga con `antispam disable NOMBRE`, que escribe
`enabled = false` en su tabla (para la cuenta principal, arriba en el
archivo); la línea también se puede escribir a mano:

    [accounts.gmail]
    enabled = false

Los comandos que pasan por todas las cuentas la saltan, y también el
temporizador y el resumen semanal; `status` termina con una línea
`disabled: gmail`. `-a gmail` todavía llega a ella, para probarla a mano.
Nada de ella se pierde: su contraseña sigue en el llavero y su historial
en su carpeta, y `antispam enable NOMBRE` (o `enabled = true`, o ninguna
línea) la vuelve a encender.


Buzones IMAP
------------

Con `backend = "imap"`, py-antispam trabaja sobre cualquier servidor IMAP
en lugar de Microsoft 365. Las reglas, el historial, `restore`,
`unsubscribe` y los temporizadores funcionan igual. La tabla `[imap]` de
`config.toml` dice dónde y cómo:

    backend = "imap"

    [imap]
    host = "imap.fastmail.com"
    user = "yo@fastmail.com"
    # port = 993                         # el de siempre
    # security = "ssl"                   # o "starttls"
    # cafile = "~/bridge.pem"            # un certificado en el que confiar
    password_command = "secret-tool lookup service py-antispam account fastmail"

    # [imap.folders]                     # solo si no se encuentran solas
    # junkemail = "Spam"
    # deleteditems = "Trash"

La contraseña no se escribe en el archivo: `password_command` es un
comando que la imprime (aquí, desde el llavero del escritorio; se guarda
una vez con `secret-tool store --label="py-antispam fastmail" service
py-antispam account fastmail`, que la pide sin mostrarla).
También sirve una variable de entorno: `ANTISPAM_IMAP_PASSWORD_NOMBRE`
para la cuenta NOMBRE (`ANTISPAM_IMAP_PASSWORD_GMAIL`), y la sin nombre,
`ANTISPAM_IMAP_PASSWORD`, solo para la cuenta principal, de modo que
ninguna cuenta reciba nunca la contraseña de otra. Una clave `password`
se acepta solo mientras nadie más pueda leer el archivo (`chmod 600`); si
no, el programa la rechaza.

El correo no deseado y la papelera se buscan por el uso que les da el
servidor (RFC 6154) o, si no lo dice, por sus nombres de costumbre (Junk,
Spam, Trash, Deleted Items, `[Gmail]/Spam`...); `antispam login` muestra
lo que encontró, y `[imap.folders]` puede nombrarlas. No se admiten
nombres de carpeta con letras fuera de ASCII.

Para algunos proveedores:

- **Gmail**: `host = "imap.gmail.com"`. Gmail rechaza por IMAP la
  contraseña de la cuenta: hay que activar la verificación en dos pasos,
  crear una contraseña de aplicación en
  https://myaccount.google.com/apppasswords (16 letras, en grupos de
  cuatro; los espacios no importan) y guardar esa. Las carpetas se
  encuentran solas, en el idioma de la cuenta (`[Gmail]/Spam`,
  `[Gmail]/Trash` o `[Gmail]/Papelera`...).
- **Fastmail**: `host = "imap.fastmail.com"`, con una contraseña de
  aplicación (Settings, Privacy & Security, Manage app passwords and
  access) con acceso a Mail (IMAP/POP/SMTP); la contraseña principal se
  rechaza.
- **Microsoft 365**: no por IMAP. Microsoft desactivó la entrada con
  contraseña por IMAP, contraseñas de aplicación incluidas; se usa la
  cuenta de Graph (la de siempre), que entra por el navegador.
- **Proton Mail**: por medio de Proton Mail Bridge, que corre en el
  computador: `host = "127.0.0.1"`, `port = 1143`,
  `security = "starttls"`, el usuario y la contraseña que muestra Bridge,
  y `cafile` = el certificado exportado desde Bridge (Settings, Export TLS
  certificates).

De cada mensaje se leen solo las cabeceras, nunca el cuerpo. Los mensajes
se mueven con el comando MOVE del servidor donde lo hay; si no, se copian
y luego se borran de donde estaban.


Archivos
--------

| Archivo | Qué es |
|---------|--------|
| `~/.config/py-antispam/config.toml` | los ajustes (opcional) |
| `~/.config/py-antispam/rules.txt` | las reglas |
| `~/.local/state/py-antispam/token.json` | la sesión de Microsoft 365 (solo el dueño puede leerla), salvo que esté en el llavero |
| `~/.local/state/py-antispam/accounts/NOMBRE/` | los mismos archivos de cada cuenta de más |
| `~/.local/state/py-antispam/history.jsonl` | cada acción: cuándo, cuál, de qué carpeta a cuál, el identificador del mensaje, el remitente, la regla y el asunto |
| `~/.local/state/py-antispam/spared.json` | los mensajes devueltos, que las pasadas no tocan |
| `~/.local/state/py-antispam/expired-notified` | marca de que ya se avisó que la sesión caducó |
| `~/.local/state/py-antispam/moved.log.old` | el registro de texto de las primeras compilaciones de prueba, ya convertido al historial |
| `~/.config/systemd/user/py-antispam*.{service,timer}` | los temporizadores, si están instalados |


La entrada y la organización
----------------------------

El programa nunca ve la contraseña de Microsoft ni el segundo factor:
ambos se escriben en la página de Microsoft. Solo guarda un token de
actualización, en un archivo que solo el dueño puede leer, y pide un
único permiso: leer y cambiar el propio correo (`Mail.ReadWrite`). No
puede enviar correo ni ver el de nadie más.

Por omisión entra como «Microsoft Graph Command Line Tools», una
aplicación pública de Microsoft para guiones. Algunas organizaciones no
dejan que sus usuarios le den su consentimiento; entonces la página dice
que un administrador debe aprobarla. Hay dos salidas: pedir la aprobación
a la oficina de sistemas, o registrar una aplicación propia en Microsoft
Entra (si la organización lo permite), como cliente público, con la URI de
redirección `http://localhost` y el permiso delegado `Mail.ReadWrite`, y
dar su identificador con `--client-id` o `client_id`.

La sesión se renueva sola en cada pasada. Termina si la organización
exige entrar de nuevo cada tantos días, si cambia la contraseña o tras 90
días sin uso. Entonces `run` dice «the session expired», el temporizador
muestra una vez un aviso en el escritorio, y `antispam login` abre una
sesión nueva.


Problemas frecuentes
--------------------

- **«not signed in»**: falta `antispam login`.
- **«Se necesita la aprobación del administrador» en la página de
  entrada**: ver la sección anterior.
- **Un mensaje sobre un dispositivo administrado o que cumpla las
  directivas**: la organización solo deja entrar desde sus propios
  computadores, y el programa no puede hacer nada.
- **El navegador no vuelve después de entrar**: `antispam login --device`.
- **«Graph error 429»**: Microsoft pide ir más despacio; el programa
  espera y lo intenta de nuevo por su cuenta, hasta cinco veces, antes de
  rendirse.
- **«no junkemail folder found»** (IMAP): se nombra la carpeta en
  `[imap.folders]`.
- **«the folder changed since»** (IMAP): el servidor renumeró la carpeta;
  `restore` busca entonces el mensaje por su Message-ID.
- **Se movió un mensaje por error**: `antispam restore` (o
  `antispam restore --from REMITENTE`), y `antispam log` dice qué regla lo
  atrapó; una regla `allow:` evita que se repita.


Privacidad
----------

Todo corre en el propio computador. El programa solo habla con el
servidor de correo (para Microsoft 365, `login.microsoftonline.com` y
`graph.microsoft.com`), pide de cada mensaje solo el remitente, los
destinatarios, el asunto, la fecha, si está leído y su Message-ID (y sus
cabeceras cuando una regla o `unsubscribe` las necesitan), nunca el
cuerpo, y no guarda más que el token, el historial y la lista de mensajes
devueltos. `unsubscribe` es la única excepción: se comunica con el
servidor del remitente, y solo cuando se le pide.

Lo que guarda solo lo puede leer su dueño: sus carpetas tienen permisos
0700 y sus archivos 0600, sea cual sea la umask (los de versiones
anteriores a la 0.2.2 se cierran al empezar). El token de Microsoft se
manda solo a `graph.microsoft.com` y al servicio de entrada, y ninguna
petición que lleve un token o una contraseña sigue una redirección, así
que ninguno de los dos puede acabar en otro sitio. Las conexiones IMAP
usan siempre TLS, con el certificado del servidor comprobado.


Compilación y versiones
-----------------------

    python3 tools/test.py           # las pruebas, cada archivo en un proceso propio
    python3 tools/build_rpm.py      # el RPM, firmado y comprobado, en build/rpm/
    python3 tools/release.py        # RPM, ZIP y .tar.gz, todo firmado y comprobado
    python3 tools/release.py --publish

Las pruebas usan un buzón falso, una conexión IMAP falsa y un servicio de
entrada falso, y nunca tocan la red. `tools/build_rpm.py` y
`tools/release.py` firman con la clave del proyecto y comprueban cada
firma solo con la clave pública que se publica, antes de cualquier otra
cosa. Luego `--publish` publica, siempre en este orden: primero la
compilación en Copr (si falla, no se publica nada más), después la
etiqueta firmada y la versión en GitHub, y al final el depósito en Zenodo
(`--no-zenodo` lo deja fuera). El docstring al comienzo de
`tools/release.py` enumera cada paso.


Licencia
--------

GNU General Public License, versión 3 o posterior (ver `LICENSE`).
Nicolas Vaughan, nicolasvaughan@proton.me.
