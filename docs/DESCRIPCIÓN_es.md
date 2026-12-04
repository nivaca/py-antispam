# py-antispam 0.1.0: descripción

## Análisis

py-antispam manda a la papelera (Elementos eliminados) el correo no deseado de un buzón de Microsoft 365, según reglas que escribe su dueño. Revisa la Bandeja de entrada y la de Correo no deseado.

Nació de un problema concreto: un buzón universitario recibía cada semana correo promocional de remitentes bloqueados una y otra vez en Outlook. La lista de bloqueados de Microsoft 365 solo lleva los mensajes a Correo no deseado, nunca los elimina, y las reglas de la bandeja no se aplican a lo que el filtro de spam ya apartó. Los mensajes seguían llegando, a una bandeja o a la otra.

Los requisitos fueron pocos: actuar sobre las dos bandejas, sin pedir ni guardar la contraseña; reglas fáciles de escribir a mano; poder ver antes qué se movería y después qué se movió; y correr solo, cada tantos minutos.

## Diseño

El programa es un paquete de Python, `antispam`, con ocho módulos:

- `config`: las rutas (según XDG) y los ajustes opcionales de `config.toml`.
- `auth`: el inicio de sesión OAuth 2.0 y la caché del token.
- `graph`: un cliente mínimo de Microsoft Graph (listar mensajes, moverlos).
- `rules`: la lectura de las reglas y la decisión de si un mensaje coincide.
- `sweep`: una pasada por las bandejas, el registro y el recuento de remitentes.
- `timer`: el temporizador de systemd del usuario.
- `notify`: el aviso en el escritorio cuando la sesión caduca.
- `cli`: la línea de comandos.

Se eligió Graph y no IMAP: IMAP en Microsoft 365 también exige OAuth y muchas organizaciones lo desactivan, mientras que Graph es lo que usa el mismo Outlook en la web. Las reglas viven en un archivo de texto, `rules.txt`, una por línea, de cuatro tipos: dirección exacta, dominio con sus subdominios, texto contenido en la dirección o el nombre del remitente, y expresión regular sobre el asunto.

Los mensajes se marcan como leídos y van a Elementos eliminados, y no más allá: así un error se deshace desde Outlook, y la papelera no aparece con mensajes nuevos. Cada mensaje movido queda en `moved.log` con la regla que lo atrapó.

## Implementación

Está escrito en Python 3.14, solo con la biblioteca estándar. Tiene 17 archivos de Python y unas 1700 líneas.

### Inicio de sesión

Hay dos maneras de entrar. La primera abre el navegador con un código de autorización y PKCE; un pequeño servidor en localhost, en un puerto libre, recibe la respuesta y comprueba el parámetro `state`. La segunda da un código de dispositivo que se escribe en microsoft.com/devicelogin, para cuando la primera falla. Por omisión el programa entra como «Microsoft Graph Command Line Tools», la aplicación pública de Microsoft para guiones, y pide solo `Mail.ReadWrite` y `offline_access`. Se puede dar otro identificador de aplicación si la organización no permite ese consentimiento. El token de actualización se guarda en un archivo con permisos 0600, creado así desde el principio.

### Llamadas a Graph

Las peticiones se hacen con `urllib`. Se siguen las páginas de `@odata.nextLink`, se espera cuando Graph responde 429, 503 o 504 (respetando `Retry-After`) y, si el token de acceso caduca a mitad de camino, se renueva una vez y se repite la petición. Solo se piden los campos necesarios: remitente, asunto y fecha.

### Mensajes de cualquier edad

`run` y `senders` revisan todos los mensajes de las bandejas, sin importar su fecha; así una regla nueva alcanza también el correo viejo. `--days` (o `days` en `config.toml`) solo sirve para limitar una pasada. Para que revisar todo no cueste demasiado, cada petición pide mil mensajes, el máximo de Graph.

### Reglas

Una línea con solo una dirección vale como `from:`, y una con solo un dominio, como `domain:`. Cada regla se comprueba al añadirla con `antispam block`, de modo que una expresión regular mal escrita nunca llega al archivo; si el archivo tiene una línea errónea, el mensaje dice su número. Se miran tanto el campo From como el Sender del mensaje.

### Segundo factor y caducidad de la sesión

El segundo factor de autenticación no le pide nada al programa: la contraseña y el segundo factor se escriben en la página de Microsoft, y el programa solo recibe el token. La sesión se renueva sola en cada pasada, pero puede caducar (una organización puede exigir entrar de nuevo cada tantos días, o tras un cambio de contraseña). Entonces `run --notify`, que es lo que corre el temporizador, muestra un aviso en el escritorio con `notify-send` o, si falta, directamente por D-Bus. Una marca en la carpeta de estado evita repetirlo cada diez minutos; se borra al entrar de nuevo o cuando una pasada funciona. Si el aviso no pudo mostrarse, no queda marca y se intenta otra vez.

## Validación

Hay 57 pruebas en seis archivos, que `tools/test.py` corre en paralelo, cada archivo en un proceso propio. Cubren la lectura de reglas y sus coincidencias; una pasada contra un buzón falso (lo que se mueve, lo que se queda, el registro, la simulación); el cliente de Graph con una conexión falsa (páginas, esperas, renovación del token, mensajes de error); las dos maneras de entrar contra un Entra falso, la del navegador con un servidor real en localhost; el aviso de sesión caducada, que sale una sola vez; y la línea de comandos, incluido el temporizador.

## Plataforma

Corre en Linux con Python 3.14 o posterior. El temporizador usa systemd del usuario, sin permisos de administrador. El resto funcionaría en cualquier sistema con Python. Necesita internet para hablar con Microsoft, y una cuenta de Microsoft 365 cuya organización permita el consentimiento para leer y mover el propio correo.

## Ambiente

Fue desarrollado en Fedora Linux por Nicolas Vaughan (nicolasvaughan@proton.me), en diciembre de 2026. Se corre desde la carpeta del código con `python3 -m antispam`, o se instala con `pip install --user .` y se usa el comando `antispam`. Los ajustes están en `~/.config/py-antispam/` (`config.toml` y `rules.txt`); el token y el registro, en `~/.local/state/py-antispam/`. Se publica bajo la licencia GPL, versión 3 o posterior.
