py-antispam
===========

py-antispam lleva a Elementos eliminados el correo no deseado de un buzón
de Microsoft 365 (Outlook), según reglas propias. Revisa la Bandeja de
entrada y la de Correo no deseado, de modo que también alcanza lo que el
filtro de spam del servidor ya apartó. Cada mensaje se marca como leído
antes de moverlo, y queda anotado en un registro con la regla que lo
atrapó. Un temporizador de systemd puede correrlo cada tantos minutos.

Requisitos: Linux y Python 3.14 o posterior. No usa nada fuera de la
biblioteca estándar de Python. English: [README.md](README.md).

Los cambios de cada versión están en [CHANGELOG_es.md](CHANGELOG_es.md).
La página de manual (en inglés) es `docs/antispam.1`
(`man docs/antispam.1`).


¿Por qué no basta la lista de bloqueados de Outlook?
----------------------------------------------------

En Microsoft 365, «Remitentes bloqueados» solo lleva el mensaje a Correo
no deseado; nunca lo elimina. Y las reglas de la bandeja no se aplican al
correo que el filtro de spam ya mandó allí. Un remitente bloqueado sigue
llegando, a una carpeta o a la otra. py-antispam trabaja sobre el buzón
desde fuera, por medio de Microsoft Graph (la misma interfaz que usa
Outlook en la web), y ninguno de esos dos límites lo afecta.


Instalación
-----------

No hay nada que compilar. Se baja el código y se corre desde su carpeta:

    git clone git@github.com:nivaca/py-antispam.git
    cd py-antispam
    python3 -m antispam --help

o se instala el comando `antispam` para el usuario:

    pip install --user .
    antispam --help

Los ejemplos usan `antispam`; desde la carpeta del código, en su lugar,
se escribe `python3 -m antispam`.


Primeros pasos
--------------

    antispam login --tenant example.edu   # entrar (abre el navegador)
    antispam senders                          # quién escribe más
    antispam block contains:casacultural   # añadir una regla
    antispam run --dry-run                    # qué se movería
    antispam run                              # moverlo
    antispam timer install                    # correr cada 10 minutos

`--tenant` es el dominio del correo de la organización (o su identificador
de inquilino). Queda guardado con la sesión: solo hace falta al entrar.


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

### logout

Olvida la sesión: borra el archivo del token. No cambia nada en el buzón
ni en la cuenta de Microsoft.

### status

Muestra las carpetas que se revisan, con su número de mensajes y de no
leídos, y cuántas reglas hay. Sirve también para comprobar que la sesión
sigue viva.

### run

    antispam run [--dry-run] [--days N] [--quiet] [--notify]

Revisa todos los mensajes de las carpetas (por omisión, Bandeja de entrada
y Correo no deseado), sin importar su fecha, y lleva a Elementos
eliminados los que coincidan con alguna regla, después de marcarlos como
leídos. Cada uno se muestra y se anota en el registro.

- `-n`, `--dry-run`: solo muestra lo que se movería; no se marca ni se
  mueve nada, y nada va al registro.
- `--days N`: solo el correo recibido en los últimos N días.
- `-q`, `--quiet`: no dice nada si no hay nada que mover.
- `--notify`: si la sesión caducó, muestra un aviso en el escritorio (una
  vez, hasta la próxima entrada o pasada que funcione). Lo usa el
  temporizador.

### senders

    antispam senders [--days N] [--top N] [--folder CARPETA]

Cuenta los mensajes de cada dirección remitente y muestra las que más
escriben (30 por omisión), como ayuda para escribir reglas. Los remitentes
que ya atrapa alguna regla aparecen marcados con ella. `--folder` (que se
puede repetir) elige las carpetas: `inbox`, `junkemail` o cualquier otro
nombre que Graph conozca.

### block

    antispam block REGLA [REGLA ...]

Añade reglas al archivo de reglas. Cada una se comprueba antes (una
expresión regular mal escrita se rechaza, y no se escribe nada); las
repetidas se omiten. La primera vez se crea el archivo, con una breve
explicación en comentarios.

### rules

Muestra dónde está el archivo de reglas y las reglas que tiene.

### log

    antispam log [-n N]

Muestra las últimas N líneas (20 por omisión) del registro de mensajes
movidos.

### timer

    antispam timer install [--every MINUTOS]
    antispam timer remove

`install` escribe un temporizador de systemd del usuario
(`py-antispam.timer` y `py-antispam.service` en `~/.config/systemd/user/`)
que corre `antispam run --quiet --notify` cada 10 minutos, o cada MINUTOS,
y lo pone en marcha. No hace falta ser administrador; corre mientras la
sesión del escritorio esté abierta. El servicio corre la copia del
programa desde la que se instaló: si se mueve la carpeta, hay que
instalarlo de nuevo. `remove` detiene el temporizador y borra los dos
archivos.

Su salida va al registro del sistema:

    systemctl --user list-timers py-antispam.timer
    journalctl --user -u py-antispam.service


Reglas
------

Las reglas están en `~/.config/py-antispam/rules.txt`, una por línea, con
la forma `TIPO:VALOR`. Un mensaje se mueve si alguna regla coincide.

| Regla | Coincide con |
|-------|--------------|
| `from:promo@example.com` | esa dirección exacta |
| `domain:example.com` | ese dominio y sus subdominios (`news.example.com`), pero no `notexample.com` |
| `contains:example` | ese texto en cualquier parte de la dirección o del nombre del remitente |
| `subject:EXPRESIÓN` | una expresión regular (la sintaxis de Python) en cualquier parte del asunto |

Una dirección sola vale como `from:`, y un dominio solo (o `@dominio`),
como `domain:`. Las mayúsculas no importan. Las líneas vacías y las que
empiezan con `#` no cuentan. Se miran el From y el Sender del mensaje.

Algunos consejos:

- Conviene ver primero la dirección real (`antispam senders`). La Casa Cultural, por ejemplo, escribe desde `CasaCultural@region.example.gov`:
  la regla `contains:casacultural` la atrapa, mientras que
  `domain:region.example.gov` atraparía también todo lo demás que mande la
  gobernación.
- `contains:` sirve para los remitentes que usan un servicio de envíos
  masivos, cuya dirección cambia pero cuyo nombre no.
- Las reglas nuevas se prueban con `antispam run --dry-run` antes de que
  el temporizador las aplique.
- Las reglas `subject:` se vuelven demasiado amplias con facilidad:
  `subject:oferta` también atrapa «Ofertas de cursos de la Facultad».

El archivo se puede editar a mano. Una línea errónea detiene el programa,
que dice su número, y no se mueve nada hasta corregirla.


Ajustes
-------

`~/.config/py-antispam/config.toml` es opcional:

    tenant = "example.edu"          # la organización
    folders = ["inbox", "junkemail"]    # carpetas que se revisan
    # days = 30                         # solo los últimos 30 días (por omisión, todo)
    # client_id = "..."                 # otro identificador de aplicación
    # rules = "~/otro/rules.txt"        # otro archivo de reglas

Las claves desconocidas se ignoran. `XDG_CONFIG_HOME` y `XDG_STATE_HOME`
cambian las carpetas, como de costumbre.


Archivos
--------

| Archivo | Qué es |
|---------|--------|
| `~/.config/py-antispam/config.toml` | los ajustes (opcional) |
| `~/.config/py-antispam/rules.txt` | las reglas |
| `~/.local/state/py-antispam/token.json` | la sesión (solo el dueño puede leerla) |
| `~/.local/state/py-antispam/moved.log` | cada mensaje movido: cuándo, de quién, la regla, el asunto |
| `~/.local/state/py-antispam/expired-notified` | marca de que ya se avisó que la sesión caducó |
| `~/.config/systemd/user/py-antispam.{service,timer}` | el temporizador, si está instalado |


La entrada y la organización
----------------------------

El programa nunca ve la contraseña ni el segundo factor: ambos se
escriben en la página de Microsoft. Solo guarda un token de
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
- **Se movió un mensaje por error**: está en Elementos eliminados; se
  devuelve desde Outlook, y `antispam log` dice qué regla lo atrapó.


Privacidad
----------

Todo corre en el propio computador. El programa solo habla con Microsoft
(`login.microsoftonline.com` y `graph.microsoft.com`), pide de cada
mensaje solo el remitente, el asunto, la fecha y si está leído (nunca el
cuerpo), y no guarda más que el token y el registro.


Pruebas
-------

    python3 tools/test.py

corre cada archivo de pruebas en un proceso propio, todos a la vez. Usan
un buzón falso y un servicio de entrada falso, y nunca tocan la red.


Licencia
--------

GNU General Public License, versión 3 o posterior (ver `LICENSE`).
Nicolas Vaughan, nicolasvaughan@proton.me.
