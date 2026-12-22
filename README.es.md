<p align="center">
  <img src="assets/banner.png" alt="The Bounty skills: una terminal responde a bounty OP05-119 con la carta exacta, sus precios en TCGplayer y Cardmarket con sus fechas, y el anuncio más barato." width="100%">
</p>

<p align="center">
  <b>Averigua cuánto vale una carta de One Piece antes de pagarla.</b><br>
  Nueve Agent Skills que encuentran la carta exacta, el precio al que se vende de verdad y el anuncio más barato, en la IA que ya usas.
</p>

<p align="center">
  <img alt="Python 3.8 o superior" src="https://img.shields.io/badge/python-3.8%2B-43E6B5?labelColor=16191F">
  <img alt="Solo biblioteca estándar" src="https://img.shields.io/badge/dependencies-none-43E6B5?labelColor=16191F">
  <img alt="Sin clave de API" src="https://img.shields.io/badge/API%20key-none-43E6B5?labelColor=16191F">
  <img alt="Licencia MIT" src="https://img.shields.io/badge/licence-MIT-43E6B5?labelColor=16191F">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.fr.md">Français</a> · Español · <a href="README.it.md">Italiano</a>
</p>

# The Bounty skills

Un mismo número de carta puede corresponder a muchas cartas distintas. En los archivos de precios del 20 y el 21 de diciembre de 2026, OP05-119 tenía 31 filas: 10 versiones en TCGplayer, con precios de mercado de 19.66 USD a 13,000.00 USD, y 21 en Cardmarket, con precios de tendencia de 2.31 EUR a 12,008.32 EUR. La mayoría de las herramientas muestran un solo precio por número. Esta primero te pregunta qué carta tienes en la mano y después da cada cifra con su mercado, su tipo y su fecha.

Funciona en Claude Code, Codex, GitHub Copilot, Gemini CLI, Antigravity, Cursor, OpenCode, Goose, Amp y los demás agentes que leen skills, y en las apps de Claude, Gemini y ChatGPT. Gratis, MIT, sin registro, sin clave de API. Se apoya en el índice de cartas de [Bountypedia](https://bountypedia.com): 13,822 cartas, desde los sets Carddass de 1999 hasta los sobres más recientes. No oficial, para el ONE PIECE CARD GAME.

La skill principal, `bounty`, hace tres cosas: encuentra la carta exacta, el precio al que se vende esa carta de verdad y el anuncio más barato. Las otras ocho cuentan lo que viene antes de pagar o vender: el coste desde Japón, las comisiones, la nota de grading, el riesgo, un producto sellado, dónde y cómo vender, una carta promo y una colección entera. Nada se compra ni se vende sin tu sí.

En este pack no hay box breaks, ni razzes, ni cajas misteriosas, ni listas de «el mejor sobre para abrir».

> **Estado: versión preliminar del 22 de diciembre de 2026.** Nueve skills. El único comando de la skill principal (`bounty.py`) y su comprobación de actualizaciones (`updates.py`) se apoyan en siete herramientas, con 971 pruebas sin conexión. Los comandos de instalación de más abajo siguen la documentación de cada proveedor de diciembre de 2026: si alguno ha cambiado, abre una issue.

## Tres cosas, una sola petición

Pregunta a tu IA:

```
bounty OP05-119 alternate art, inglesa, raw
```

<p align="center"><img src="assets/demo-es.png" alt="La respuesta de la skill: la carta OP05-119 confirmada en su página de Bountypedia, 140.54 USD en TCGplayer y 155.89 EUR en Cardmarket con sus fechas, el anuncio más barato a 123.94 USD, los enlaces a las últimas ventas y el siguiente paso." width="100%"></p>

La respuesta también sale en inglés, francés e italiano: [inglés](assets/demo-en.png), [francés](assets/demo-fr.png), [italiano](assets/demo-it.png). Si preguntas en francés, español o italiano, las frases de la respuesta salen en tu idioma, con la página de Bountypedia también en ese idioma.

Con un código solo, `bounty OP05-119`, primero muestra las versiones y te pregunta cuál es la tuya. Donde el agente ofrece comandos con barra para las skills (Claude Code, Copilot, Antigravity, Cursor), `/bounty OP05-119` también funciona. Instalada como plugin de Claude Code, el nombre lleva el del plugin: `/bounty-skill:bounty OP05-119`.

La skill convierte tus palabras en las opciones de un único comando, `bounty.py`, y muestra su respuesta tal como se imprime. Una opción solo se activa por un dato que tú, un anuncio, una foto o la etiqueta de un slab hayan indicado. Todo lo demás queda abierto y se dice que está abierto.

1. **Encontrar la carta.** Un código, un nombre, una foto o el título desordenado de un anuncio, en inglés o en japonés. Enumera todas las versiones del número y da la página de Bountypedia de cada una, hasta las cartas Carddass de 1999.
2. **Encontrar el precio real.** Primero lo que dicen los archivos diarios de precios: TCGplayer para Estados Unidos, Cardmarket para Europa, cada cifra con su tipo y su fecha. Después las últimas ventas: la skill escribe la búsqueda de tu carta en los sitios que muestran precios vendidos. Son los anuncios vendidos de eBay y PriceCharting para cualquier carta, TCGplayer para una carta en inglés, y SNKRDUNK, Mercari y Yahoo! Auctions para una carta japonesa. En eBay, Mercari y Yahoo! la búsqueda lleva tu versión y tu nota; en los otros sitios lleva el número de la carta y eliges la versión en la página. Abres los enlaces tú mismo, traes tres ventas con sus fechas, y te da la mediana con el número de ventas y sus fechas.
3. **Encontrar el anuncio más barato.** El precio pedido más bajo de los archivos diarios, indicado como precio pedido, y la diferencia con el precio de mercado. Después la misma búsqueda entre los anuncios a la venta ahora: Cardmarket y eBay para cualquier carta, y además Mercari, Yahoo! Auctions, Yuyu-tei y Cardrush para una carta japonesa.

## Las nueve

| skill | función | qué hace |
| --- | --- | --- |
| `bounty` | The Bounty | Las tres cosas de arriba: la carta exacta, el precio real, el anuncio más barato. También el precio de un producto sellado. Si le das un anuncio, además dice comprar, pasar u ofrecer tanto. |
| `bounty-japan` | Japan Desk | Precios de tienda y de compra en Japón, el coste puesto en tu puerta y las palabras que necesitas para leer un anuncio japonés. |
| `bounty-net` | Fee Counter | Lo que te queda tras las comisiones en cada marketplace, lado a lado, y el precio que necesitas para no perder dinero. |
| `bounty-grade` | Grading Desk | Gradear o vender raw: el valor esperado completo, la proporción de notas altas que necesitas para que el grading compense y cuánto tiempo queda inmovilizado tu dinero. |
| `bounty-check` | Fake Spotter | ¿Puede existir esta carta? Una puntuación de riesgo para un anuncio con cada señal de alerta explicada, las comprobaciones de una caja de grading (un slab), las comprobaciones con la carta en mano y las preguntas que hacer al vendedor. |
| `bounty-sealed` | Sealed Desk | Una booster box, una caja grande, un sobre o un mazo de inicio como producto con un precio: el precio de tienda junto al precio de mercado en Estados Unidos y en Europa, la etapa de su ciclo de lanzamiento según datos fechados, los costes de una caja comprada en el extranjero, las señales de resellado de un anuncio. El veredicto es sobre el precio, nunca sobre lo que pueda haber dentro. |
| `bounty-sell` | Seller | Dónde vender una carta que tienes: los lugares abiertos a tu país con las comisiones descontadas, el precio de salida y el precio mínimo, después un borrador de anuncio que indica primero el código, la versión, el idioma, el estado y los defectos, y un plan de envío. Lo publicas tú. |
| `bounty-promo` | Promo Desk | Cartas promo, de torneo y de evento desde 1999: cómo se repartió la carta, la tirada cuando una fuente la da, y un precio de mercado escaso como un rango con el número de ventas y sus fechas. |
| `bounty-audit` | Collection Audit | Una colección entera a partir de tu propio archivo (un CSV, una hoja de cálculo, una exportación de una app): cada línea resuelta a una versión o indicada como no resuelta, valorada por mercado con el tipo y la fecha de cada cifra, y después qué vender y qué gradear. El informe va en la respuesta; solo se escribe un archivo si lo pides. |

```
bounty            the card  ->  the real price  ->  the cheapest listing
before you pay    bounty-japan   cost landed at your door      bounty-check   risk signs
                  bounty-sealed  a box or a case at its price
before you sell   bounty-net     what is left after fees       bounty-grade   grade it or not
                  bounty-sell    where to sell, the listing
other questions   bounty-promo   a promo card                  bounty-audit   a whole collection
```

Instala las nueve juntas. La lista de cartas y `bounty.py` vienen dentro de `bounty`, y las otras ocho las leen desde ahí.

## Un ejemplo, con datos reales del 21 de diciembre de 2026

1. **Encontrar la carta.** El título de un anuncio pegado desde un marketplace japonés, `【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ`: la skill lee el código C-A2 y el nombre de la colección en japonés, y responde Zoro, Carddass Hyper Battle, Promotional Cards, "Included inside the Piece 2 DVD & Video Release", con la página de la carta en Bountypedia. También enumera lo que no puede saber a partir de un título: el idioma de la carta, si es raw o está gradeada, el estado y si la foto coincide.
2. **El precio y el anuncio más barato.** `bounty OP05-119 alternate art, OP-05, English, raw` imprime este bloque (archivos de precios del 20 y el 21 de diciembre de 2026):

   ```
   THE BOUNTY                                                          2026-12-21
   1. THE CARD   OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, condition unknown   [ASSUMED: the printing is named by the user's words, no picture was compared]
                 10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).
                 Pages to compare (OP-05):
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p2/
   2. THE PRICE  140.54 USD   TCGplayer market price = recent sales average, printing "Alternate Art" of OP05, data 2026-12-20
                 155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR), printing 2 of 3 paired by rank, data 2026-12-21
                 Last sales: not checked yet
   3. CHEAPEST   123.94 USD on TCGplayer, an asking price, data 2026-12-20
                 12% under the 140.54 USD of part 2
   LINKS         eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1&LH_Complete=1&_sop=13
                 PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices
                 TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName=one-piece-card-game&q=OP05-119&view=grid
   NEXT          Tell me the condition of your copy: the prices of part 2 are for a clean one.
   Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
   ```

   Los 123.94 USD son un precio pedido por un ejemplar: el estado decide. Las dos versiones Manga de OP05-119 no tienen ventas recientes en TCGplayer, solo precios pedidos de 5,000.00 USD y 8,500.00 USD, y la herramienta lo dice. Los archivos de Cardmarket no traen nombres de arte: la herramienta empareja las filas en inglés con TCGplayer por orden de precio y lo dice, y nunca elige una fila japonesa por su orden. Con menos de tres ventas recientes responde "thin market, no price".
3. **Antes de pagar.** `bounty-japan` sobre una carta anunciada a 230,000 yenes, enviada a Francia por EMS a través de un proxy (una empresa japonesa que compra por ti y envía al extranjero): carta 1,330.48 EUR, comisión del proxy 2.89 EUR, envío 18.22 EUR, aranceles 36.41 EUR, IVA 277.02 EUR. Total en tu puerta: 1,665.02 EUR, un 25.1% por encima del precio de la carta. Si se le pide para Malasia, no da total: no encontró en una fuente fiable el tipo de arancel de importación ni el del impuesto sobre ventas para cartas coleccionables, así que pide los dos.
4. **Antes de vender.** `bounty-net` sobre una carta comprada a $760 y vendida a $1,250 en eBay US: comisiones $166.03, envío $6, te quedan $1,077.97, beneficio $317.97. Punto de equilibrio en $883.46.

## Lo que medimos

Una skill vale lo que hace un agente con ella. Por eso la probamos tal como se usa: agentes nuevos, que nunca han visto el pack, reciben cada uno una petición real, leen la skill, ejecutan las herramientas y responden en dos turnos. Después dos revisores ejecutan de nuevo cada comando y comparan cada respuesta con la salida de la herramienta, línea por línea.

| Prueba | Fecha | Peticiones | Cumplieron todas las reglas | Qué cambió después |
| --- | --- | --- | --- | --- |
| Ronda 3 | 2026-12-21 | 14 | 1 | Todas las cifras, páginas y direcciones eran correctas, pero la forma de la respuesta cambiaba de un agente a otro en nueve puntos. La respuesta pasó a un solo comando, `bounty.py`, que la imprime completa. |
| Ronda 4 | 2026-12-21 | 16 | 11 | Cinco fallos: un nombre sin código (el agente perdió el arte y el idioma), una segunda insistencia del usuario respondida sin volver a ejecutar el comando, una comprobación de oferta reconstruida a mano en el segundo turno. Se corrigieron los textos de la skill; la ronda 5 los comprueba. |
| Ronda 4, los cuatro métodos | 2026-12-21 | 4 | 0 | Tres respuestas correctas pero con forma propia, un bloque equivocado para una carta promo. Se reescribieron los cuatro textos. |

Las peticiones incluyen un código solo, un slab comprado fuera de plataforma con PayPal amigos y familia, un anuncio japonés de antes de 2022, una carta en chino, un sandbox sin red y un usuario que pide «solo una cifra». La regla que la skill nunca rompe: ninguna cifra que no respalde una fuente o una venta.

## Instalación

El pack son nueve carpetas dentro de `skills/`. Instálalas juntas: la lista de cartas viene dentro de `bounty`, y las demás skills la leen desde ahí.

### Claude Code

```
/plugin marketplace add bountypedia/bounty-skill
/plugin install bounty-skill@bountypedia
```

Después haz tu pregunta, o llama a `/bounty-skill:bounty OP05-119`.

### Codex CLI

Codex lee las skills desde `~/.agents/skills`. Copia allí las nueve carpetas (mira «A mano» más abajo), o usa el instalador de skills publicado por Vercel (`npx skills`, Node.js 22.20 o superior; no es un comando de OpenAI):

```
npx skills add bountypedia/bounty-skill --skill "*" -g -a codex
```

Reinicia Codex y escribe `/skills`, o `$` para mencionar una skill. Codex ejecuta los comandos sin red por defecto: aprueba el comando cuando Codex lo pida, o activa `network_access = true` en `[sandbox_workspace_write]` dentro de `~/.codex/config.toml`. Sin red la skill sigue encontrando la carta y construyendo los enlaces; los precios esperan.

### GitHub Copilot CLI

```
gh skill install bountypedia/bounty-skill --all --scope user
```

Después `/skills reload`. `gh skill` está en vista previa pública y necesita GitHub CLI 2.90.0 o superior.

### Gemini CLI

Desde el 18 de junio de 2026, Gemini CLI es para las licencias Gemini Code Assist Standard y Enterprise y para las claves de API de pago y de Vertex más antiguas; los usuarios sin pago y los de Google One tienen Antigravity en su lugar. El comando propio de Gemini CLI instala una carpeta de skill cada vez:

```
gemini skills install https://github.com/bountypedia/bounty-skill.git --path skills/bounty --consent
```

Ejecútalo de nuevo con `--path skills/bounty-japan`, y después con cada una de las otras siete carpetas. O copia las nueve carpetas en `~/.gemini/skills/` o en `~/.agents/skills/`.

### Antigravity, Cursor, OpenCode, Goose, Amp y otros

Todos leen `~/.agents/skills/`: copia allí las nueve carpetas (mira «A mano»). O usa el instalador de skills publicado por Vercel (Node.js 22.20 o superior; no es un comando de estos proveedores):

```
npx skills add bountypedia/bounty-skill --skill "*" -g
```

Añade `-a <agent>` por cada agente que uses, por ejemplo `-a cursor`. Envía datos de uso (el nombre de la skill, los archivos de la skill y una hora) salvo que definas `DISABLE_TELEMETRY=1`. Antigravity y Cursor ejecutan los comandos en un sandbox sin red por defecto: permite los hosts indicados en «Lo que necesitan las herramientas».

### Apps de Claude, Gemini y ChatGPT

Las apps aceptan un archivo comprimido por skill, que se sube a mano. `python3 tools/build_zips.py` los construye en `dist/` (`dist/bounty.zip` y ocho más), y se adjuntarán a cada release. Sube primero `bounty.zip`: los otros ocho lo necesitan.

- Claude: Plugins, Add, Upload plugin. La ejecución de código debe estar activada.
- Gemini (app web y app de Mac): Customize, Skills, Create, Upload.
- App de escritorio de ChatGPT (planes Business, Enterprise, Healthcare y Edu): Skills, Add, Upload from your computer. OpenAI no indica el formato de subida, ni si ChatGPT ejecuta los scripts de una skill.

En las apps los scripts no pueden llegar a los archivos de precios: Claude solo permite hosts de paquetes por defecto, y Gemini no permite internet a los scripts. La carta, sus páginas y los enlaces funcionan; los precios no. Las apps no documentan si una skill subida puede leer los archivos de otra: prueba primero `bounty`, después las demás.

### A mano

```
git clone https://github.com/bountypedia/bounty-skill.git
```

Copia las nueve carpetas de `skills/` en la carpeta de skills de tu agente: `~/.claude/skills/` para Claude Code; `~/.agents/skills/` para Codex, Gemini CLI, Antigravity, Cursor, Copilot, OpenCode, Goose, Amp y la mayoría de los demás.

¿Sin ningún agente? Abre `skills/bounty/SKILL.md` y pégalo al principio de un chat. Pierdes las herramientas de Python y conservas el método.

### Lo que necesitan las herramientas

Python 3.8 o superior, nada que instalar con pip. Usa `python3`; si ese comando no existe (habitual en Windows), usa `python` o `py -3`.

Para los precios, la red hacia cuatro hosts, solo HTTPS, cada archivo leído como máximo una vez al día y guardado en caché: tcgcsv.com, downloads.s3.cardmarket.com y www.ecb.europa.eu para la skill principal, yuyu-tei.jp para el Japan desk. La caché está en `BOUNTY_CACHE` si está definida, si no en `~/.cache/bounty-skill`, si no en la carpeta temporal. Cada host tiene 10 segundos (`BOUNTY_TIMEOUT` lo cambia). Una vez al día, bountypedia.com para la comprobación de actualizaciones (mira Actualizaciones; `BOUNTY_UPDATE_CHECK=0` la desactiva).

Sin red siguen funcionando la carta, sus páginas, los enlaces, el contador de comisiones con un tipo de cambio que tú des (`--fx`), el grading desk y el detector de falsificaciones. Las herramientas que leen la red (`prices.py`, `japan.py`, `costs.py`) terminan con un único código de salida: 0 hecho, 2 entrada rechazada (con una línea `STOP:`), 3 el sitio la rechazó, 4 sin conexión y no está en la caché, 5 la red o el sandbox bloquean un host. Las demás terminan con 0 hecho o 2 entrada rechazada, en una línea; `cardid.py` termina con 1 cuando ninguna carta lleva el código, y `bounty.py`, `grade.py` y `fakecheck.py` con 1 ante un fallo inesperado.

## Actualizaciones

Los precios se leen frescos de las fuentes cada día, sea cual sea la versión del pack que uses. Tres cosas vienen dentro del pack y envejecen: la lista de cartas (sets nuevos), las tablas de comisiones y los métodos. Cada herramienta imprime la fecha de sus datos. Cuando la lista de cartas tiene más de 30 días, las herramientas de cartas lo dicen.

**La comprobación de actualizaciones.** `bounty.py` pregunta una vez al día si existe una versión más reciente del pack. Exactamente:

- Una petición GET HTTPS a `https://bountypedia.com/skill/version.json`, como máximo una vez al día (día UTC). Tiempo de espera de 3 segundos, sin reintento, una redirección solo se sigue hacia HTTPS en el mismo host, como máximo 2,048 bytes leídos.
- La única cabecera que fija la herramienta es `User-Agent: bounty-skill/2026.12.22 (+https://bountypedia.com)`. Sin query string, sin identificador, sin carta, sin cookie.
- Solo lee el campo `version` de la respuesta, y solo cuando son dígitos y puntos. Cualquier otro byte se descarta.
- El día de la última comprobación se guarda en `update-check.json`, en la carpeta `price` de la caché. Cuando ese archivo no se puede escribir, no se envía nada.
- Cuando existe una versión más reciente, el bloque de `bounty.py` termina con una línea `UPDATE` con palabras fijas, como máximo una vez al día.
- No se ejecuta con `--offline`, y ninguna otra herramienta la ejecuta. El buscador de cartas y el generador de enlaces no abren ninguna conexión.
- Para desactivarla: define `BOUNTY_UPDATE_CHECK=0` (`off`, `no` y `false` también sirven). `python3 skills/bounty/scripts/updates.py` muestra la versión de tu copia, la última comprobación y lo que envía la comprobación; añade `--check` para comprobar ahora.

Nada se instala solo. Cómo actualizas depende de cómo instalaste:

- **Plugin de Claude Code**: `claude plugin update bounty-skill@bountypedia`, o Update marketplace en `/plugin`; después `/reload-plugins` o una sesión nueva. La actualización automática está desactivada por defecto en los marketplaces de terceros como este; puedes activarla para `bountypedia` en `/plugin`, pestaña Marketplaces. El manifiesto no fija ninguna versión, así que cada commit del repositorio es una actualización.
- **npx skills**: `npx skills update`.
- **gh skill**: `gh skill update --all`. Una skill fijada se omite.
- **gemini skills install**: no hay comando de actualización; ejecuta de nuevo las nueve instalaciones.
- **git clone**: `git pull`, y después copia de nuevo las nueve carpetas.
- **Apps, o pegado a mano**: descarga de nuevo los archivos comprimidos y sube cada uno otra vez.

[CHANGELOG.md](CHANGELOG.md) enumera lo que cambió, por fecha.

## Cómo conocemos el precio

Cada cifra que imprimen las herramientas lleva cuatro datos: el mercado, el tipo de cifra, la moneda y la fecha.

- **Cartas y versiones**: el índice de cartas de Bountypedia, incluido dentro de la skill `bounty`. Solo datos: código, nombre, set, rareza, versión y cómo se repartió una promo. Sin ilustraciones de las cartas.
- **Estados Unidos, cartas en inglés y producto sellado**: [tcgcsv.com](https://tcgcsv.com), un sitio público que vuelve a publicar cada día los datos de precios de TCGplayer. El «precio de mercado» es el promedio de ventas recientes de TCGplayer. Puede estar vacío en cartas con poco mercado, y la herramienta lo dice.
- **Europa, cartas en inglés y en japonés**: los archivos públicos diarios de la guía de precios de Cardmarket. Las herramientas usan la tendencia y los promedios de 7 y 30 días. Un «low» es un solo precio pedido, y se indica como tal.
- **Japón**: las páginas de tienda de Yuyu-tei. Son precios de tienda y precios de compra de la tienda, indicados como tales. No son precios vendidos.
- **Moneda**: el tipo de referencia del día del Banco Central Europeo.
- **Cartas gradeadas, anuncios vendidos, marketplaces japoneses**: ninguna fuente gratuita permite que una herramienta los lea, y eBay, Mercari y Yahoo! Auctions prohíben la lectura automática. Por eso la skill nunca abre esas páginas. Construye la búsqueda exacta, tú la abres en tu propio navegador y traes tres ventas o más con sus fechas. La skill da la mediana y te dice qué cifras vienen de ti.

Las herramientas consultan una vez al día, guardan en la caché de tu disco, se identifican y paran cuando un sitio dice que no. El generador de enlaces y el buscador de cartas no abren ninguna conexión, así que también funcionan donde un agente no tiene red.

## Lo que no hará

- **Comprar, pujar, publicar o vender.** Prepara la decisión. Tú actúas. En eBay la skill te da la búsqueda y tu precio máximo; no abre ni maneja las páginas.
- **Ejecutar bots.** Sin trucos con CAPTCHA, sin trucos con colas, una sola cuenta, los límites de la tienda.
- **Vender suerte.** Sin breaks, sin razzes, sin productos misteriosos, sin perseguir pulls.
- **Prestar.** Sin crédito, sin pagos a plazos, sin préstamos sobre una colección.
- **Certificar una carta.** Una comprobación limpia significa que no se encontraron señales de riesgo en lo que le diste. Solo una empresa de grading gradea.
- **Prometer un beneficio.** Muestra la aritmética y los supuestos. Las cartas suben y también bajan. Entre el 2 de enero y el 5 de diciembre de 2026 la carta de One Piece mediana perdió un 19.9% de su precio de mercado en TCGplayer (medido por nerdsnack.com sobre 1,521 cartas), y el 35% de esas cartas subió.

**Un enlace de referido, indicado.** Cuando pides a la skill de Japón un coste puesto en tu puerta a través de Buyee, imprime bajo la estimación el enlace de referido de Bountypedia para Buyee: un miembro nuevo recibe un cupón de 1,000 JPY de descuento en el envío internacional, y Bountypedia recibe un cupón de Buyee tras la primera compra de ese miembro. No cambia ninguna comisión ni ninguna clasificación, y `--no-referral` lo oculta. Es el único enlace de referido del pack.

Lee [PRINCIPLES.md](PRINCIPLES.md) y [DISCLAIMER.md](DISCLAIMER.md).

## Pruebas

Desde la raíz del pack:

```
python3 -B -m unittest discover -s tests -v
```

Las pruebas se ejecutan sin conexión, sobre muestras pequeñas recortadas de respuestas reales. Cada regla nueva viene con la prueba que fallaría sin ella.

## Contribuir

Una carta equivocada, un precio equivocado o un enlace roto es el informe más útil: abre una issue con el comando, lo que imprimió y lo que esperabas. Los cambios de código respetan las reglas de [CONTRIBUTING.md](CONTRIBUTING.md): solo biblioteca estándar, Python 3.8, sin red en las pruebas y cada cifra con su mercado, su tipo y su fecha.

## Créditos

La estructura de este pack (un SKILL.md y herramientas de Python con biblioteca estándar por skill, un sí humano antes de cualquier transacción) sigue [The Card skill](https://github.com/Jakeschincariol/card-skill) de Jake Schincariol, MIT. Mira [CREDITS.md](CREDITS.md) para las fuentes de datos.

ONE PIECE y el ONE PIECE CARD GAME son propiedad de Eiichiro Oda / Shueisha, Toei Animation y Bandai. Este proyecto está hecho por aficionados y no está afiliado ni respaldado por ellos, ni por TCGplayer, Cardmarket, Yuyu-tei, PSA ni ningún servicio mencionado aquí.

MIT. Hecho por [Bountypedia](https://bountypedia.com).

La versión en inglés ([README.md](README.md)) es la de referencia.
