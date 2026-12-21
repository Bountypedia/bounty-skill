# The listing draft

Reference notes of the bounty-sell skill. Read this file when the card is settled and in the user's hands, and the DRAFT part of the block has to be written. `SKILL.md` comes first: its step 9 and its `Never` list apply here.

The draft is a title, a description and a photo list, in the language of the venue. A venue that builds its listings from its own catalogue takes only the fields it asks for: the user copies what fits. What the user did not give stays a `<placeholder>`, and a line that does not apply is dropped (the graded line for a raw card).

## Title formula

Order: what a buyer types first, then what protects the user.

`<CODE> <Name> <Version words> <Rarity> <Set> <Language> <Condition or Grader + Grade> One Piece Card Game`

- The code exactly as printed. The name as the catalogue of the venue writes it.
- For a listing in Japanese, take the Japanese name that `cardid.py code` prints in brackets after the English name. Do not translate it yourself.
- Version words buyers search: Alternate Art, Parallel, Manga, SP, Treasure Rare, Reprint, Winner, Top 8, Serial 012/700, Promo. Use only the words that are true for this copy.
- Never put the version words of another printing in the title to catch searches. No "rare", "investment", "hot", "PSA 10?" or "possible 10".
- Cut from the right when the title limit of the venue is short. Code, name, version words and language stay.
- The language word is the language of the card, written in the language of the listing.

| Language of the listing | Example |
| --- | --- |
| English | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 English Near Mint One Piece Card Game` |
| French | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Anglais Near Mint One Piece Card Game` |
| Spanish | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Inglés Near Mint One Piece Card Game` |
| Italian | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Inglese Near Mint One Piece Card Game` |
| Japanese | `OP05-119 モンキー・D・ルフィ SEC パラレル OP-05 日本語版 美品 ワンピースカードゲーム` |

The first four examples are an English copy. The Japanese example is a Japanese copy: パラレル (parallel), 日本語版 (Japanese version) and 美品 (clean item, in the seller's words) are entries of the glossary of bounty-japan.

## Description templates

Defects come first, before any selling point. Use the condition scale of the venue and its own words.

English:

```
Card: <CODE> <Name>
Version: <rarity, art, stamp or serial number>. Set: <set>. Language of the card: <language>.
Condition: <grade on this venue's scale>.
Defects: <each defect and where it is>. / No defect seen under direct light, front and back.
Graded: <grader> <grade>, certificate <number>. You can check it on the grader's site.
Photos: this exact copy, front and back, no filter.
Shipping: <sleeve, toploader, method>, tracked, from <country>. Sent within <n> days of payment.
Returns: <policy>.
```

French:

```
Carte : <CODE> <Nom>
Version : <rareté, illustration, tampon ou numéro de série>. Série : <série>. Langue de la carte : <langue>.
État : <grade selon l'échelle du site>.
Défauts : <chaque défaut et son emplacement>. / Aucun défaut visible sous lumière directe, recto et verso.
Gradée : <société> <note>, certificat <numéro>, vérifiable sur le site de la société.
Photos : l'exemplaire vendu, recto et verso, sans filtre.
Envoi : <sleeve, toploader, mode d'envoi>, suivi, depuis <pays>. Expédiée sous <n> jours après paiement.
Retours : <conditions>.
```

Spanish:

```
Carta: <CODE> <Nombre>
Versión: <rareza, ilustración, sello o número de serie>. Colección: <colección>. Idioma de la carta: <idioma>.
Estado: <grado según la escala del sitio>.
Defectos: <cada defecto y dónde está>. / Ningún defecto visible con luz directa, anverso y reverso.
Gradeada: <empresa> <nota>, certificado <número>, se puede comprobar en la web de la empresa.
Fotos: el ejemplar en venta, anverso y reverso, sin filtros.
Envío: <funda, toploader, método>, con seguimiento, desde <país>. Se envía en <n> días tras el pago.
Devoluciones: <condiciones>.
```

Italian:

```
Carta: <CODE> <Nome>
Versione: <rarità, illustrazione, timbro o numero di serie>. Set: <set>. Lingua della carta: <lingua>.
Condizioni: <grado secondo la scala del sito>.
Difetti: <ogni difetto e dove si trova>. / Nessun difetto visibile sotto luce diretta, fronte e retro.
Gradata: <società> <voto>, certificato <numero>, verificabile sul sito della società.
Foto: l'esemplare in vendita, fronte e retro, senza filtri.
Spedizione: <bustina, toploader, metodo>, tracciata, da <paese>. Spedita entro <n> giorni dal pagamento.
Resi: <condizioni>.
```

Japanese:

```
カード：<CODE> <カード名>
バージョン：<レアリティ、パラレル・スタンプ・シリアル番号>　収録：<弾>　言語：<日本語版／英語版>
状態：<サイトの基準での状態>
傷・難点：<傷の内容と場所をすべて記載>／強い光の下で表裏を確認し、目立つ傷はありません。
鑑定品：<鑑定会社> <グレード>、証明番号 <番号>（鑑定会社のサイトで確認できます）
写真：出品する現物の表と裏です。加工はしていません。
発送：<スリーブ、トップローダー、発送方法>、追跡あり、<国>から発送。お支払い後 <n> 日以内に発送します。
返品：<条件>
```

Before a Japanese draft is posted, the user has a native speaker read it, or checks it against the help pages of the venue. The glossary of bounty-japan reads one word of a Japanese listing at a time. `<skill>` is the folder of `SKILL.md`:

```bash
python3 "<skill>/../bounty-japan/scripts/japan.py" terms --find 美品
```

## Photo list

- The front and the back of this exact copy, under direct light, with no filter.
- Each defect the description names.
- Never a stock picture for a single card.
