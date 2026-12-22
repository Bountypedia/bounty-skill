<p align="center">
  <img src="assets/banner.png" alt="Le skill Bounty: un terminale risponde a bounty OP05-119 con la carta esatta, i suoi prezzi TCGplayer e Cardmarket con le date, e l'annuncio più economico." width="100%">
</p>

<p align="center">
  <b>Sappi quanto vale una carta One Piece prima di pagarla.</b><br>
  Nove Agent Skills che trovano la carta esatta, il prezzo a cui si vende davvero e l'annuncio più economico, nella IA che usi già.
</p>

<p align="center">
  <img alt="Python 3.8 o più recente" src="https://img.shields.io/badge/python-3.8%2B-43E6B5?labelColor=16191F">
  <img alt="Solo libreria standard" src="https://img.shields.io/badge/dependencies-none-43E6B5?labelColor=16191F">
  <img alt="Nessuna chiave API" src="https://img.shields.io/badge/API%20key-none-43E6B5?labelColor=16191F">
  <img alt="Licenza MIT" src="https://img.shields.io/badge/licence-MIT-43E6B5?labelColor=16191F">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · Italiano
</p>

# Le skill Bounty

Un solo numero di carta può corrispondere a molte carte diverse. Nei file dei prezzi del 20 e 21 dicembre 2026, OP05-119 aveva 31 righe: 10 stampe su TCGplayer, con prezzi di mercato da 19.66 USD a 13,000.00 USD, e 21 su Cardmarket, con prezzi di tendenza da 2.31 EUR a 12,008.32 EUR. Quasi tutti gli strumenti mostrano un solo prezzo per il numero. Questo prima chiede quale carta hai in mano, poi dà ogni cifra con il suo mercato, il suo tipo e la sua data.

Funziona in Claude Code, Codex, GitHub Copilot, Gemini CLI, Antigravity, Cursor, OpenCode, Goose, Amp e negli altri agenti che leggono le skill, e nelle app Claude, Gemini e ChatGPT. Gratuito, MIT, senza registrazione, senza chiave API. Costruito sull'indice di carte di [Bountypedia](https://bountypedia.com): 13,822 carte, dai Set Carddass del 1999 ai booster più recenti. Non ufficiale, per il ONE PIECE CARD GAME.

La skill principale, `bounty`, fa tre cose: trova la carta esatta, il prezzo a cui quella carta si vende davvero e l'annuncio più economico. Le altre otto contano ciò che viene prima di pagare o vendere: il costo dal Giappone, le commissioni, il grado, il rischio, un prodotto sigillato, dove e come vendere, una carta Promo e un'intera collezione. Niente viene comprato o venduto senza il tuo sì.

In questo pacchetto non ci sono box break, razz, mystery box né classifiche del "miglior pacchetto da aprire".

> **Stato: anteprima del 22 dicembre 2026.** Nove skill. L'unico comando della skill principale (`bounty.py`) e il suo controllo degli aggiornamenti (`updates.py`) poggiano su sette strumenti, con 971 test offline. I comandi di installazione qui sotto seguono la documentazione di ciascun fornitore di dicembre 2026: se una è cambiata, apri una issue.

## Tre cose, una richiesta

Chiedi alla tua IA:

```
bounty OP05-119 alternate art, inglese, raw
```

<p align="center"><img src="assets/demo-it.png" alt="La risposta della skill: la carta OP05-119 confermata sulla sua pagina Bountypedia, 140.54 USD su TCGplayer e 155.89 EUR su Cardmarket con le loro date, l'annuncio più economico a 123.94 USD, i link alle ultime vendite e il passo successivo." width="100%"></p>

Chiedi in italiano, inglese, francese o spagnolo e le frasi della risposta arrivano nella tua lingua, con la pagina Bountypedia in quella lingua. La risposta esiste anche in [inglese](assets/demo-en.png), [francese](assets/demo-fr.png) e [spagnolo](assets/demo-es.png).

Con un codice nudo, `bounty OP05-119`, mostra prima le versioni e chiede quale sia la tua. Dove l'agente offre i comandi slash per le skill (Claude Code, Copilot, Antigravity, Cursor), funziona anche `/bounty OP05-119`. Installata come plugin di Claude Code, il nome porta con sé il plugin: `/bounty-skill:bounty OP05-119`.

La skill trasforma le tue parole nei flag di un solo comando, `bounty.py`, e mostra la sua risposta così com'è stampata. Un flag viene impostato solo per un fatto che hai dichiarato tu, un annuncio, una foto o l'etichetta di uno slab. Tutto il resto resta aperto e viene detto aperto.

1. **Trovare la carta.** Un codice, un nome, una foto o il titolo disordinato di un annuncio, in inglese o in giapponese. Elenca ogni versione del numero e dà la pagina Bountypedia di ciascuna, fino alle carte Carddass del 1999.
2. **Trovare il prezzo reale.** Prima quello che dicono i file dei prezzi giornalieri: TCGplayer per gli Stati Uniti, Cardmarket per l'Europa, ogni cifra con il suo tipo e la sua data. Poi le ultime vendite: la skill scrive la ricerca per la tua carta sui siti che mostrano i prezzi venduti. Sono gli annunci venduti di eBay e PriceCharting per ogni carta, TCGplayer per una carta inglese, e SNKRDUNK, Mercari e Yahoo! Auctions per una carta giapponese. Su eBay, Mercari e Yahoo! la ricerca porta la tua versione e il tuo grado; sugli altri siti porta il numero della carta e scegli tu la stampa nella pagina. I link li apri tu, riporti tre vendite con le loro date, e la skill dà la mediana con il numero di vendite e le loro date.
3. **Trovare l'annuncio più economico.** Il prezzo richiesto più basso nei file giornalieri, indicato come prezzo richiesto, e la differenza con il prezzo di mercato. Poi la stessa ricerca tra gli annunci in vendita adesso: Cardmarket ed eBay per ogni carta, più Mercari, Yahoo! Auctions, Yuyu-tei e Cardrush per una carta giapponese.

## Le nove

| skill | ruolo | cosa fa |
| --- | --- | --- |
| `bounty` | The Bounty | Le tre cose qui sopra: la carta esatta, il prezzo reale, l'annuncio più economico. Anche il prezzo di un prodotto sigillato. Dagli un annuncio e dice anche: compra, lascia stare, oppure offri questa cifra. |
| `bounty-japan` | Japan Desk | Prezzi al dettaglio e prezzi di acquisto dei negozi in Giappone, il costo arrivato a casa tua e le parole che servono per leggere un annuncio giapponese. |
| `bounty-net` | Fee Counter | Quanto ti resta dopo le commissioni su ogni marketplace, affiancati, e il prezzo che serve per andare in pari. |
| `bounty-grade` | Grading Desk | Farla gradare o venderla raw: il valore atteso completo, la quota di voti alti che serve perché la gradazione convenga, e per quanto tempo il tuo denaro resta bloccato. |
| `bounty-check` | Fake Spotter | Questa carta può esistere? Un punteggio di rischio per un annuncio con ogni segnale d'allarme spiegato, i controlli di una custodia gradata (uno slab), i controlli con la carta in mano e le domande da fare al venditore. |
| `bounty-sealed` | Sealed Desk | Una booster box, un case, una busta o un mazzo iniziale come prodotto a un prezzo: il prezzo al dettaglio accanto al prezzo di mercato negli Stati Uniti e in Europa, la fase del suo ciclo di uscita a partire da fatti datati, i costi di una box comprata all'estero, i segnali di risigillatura in un annuncio. Il verdetto riguarda il prezzo, mai ciò che può esserci dentro. |
| `bounty-sell` | Seller | Dove vendere una carta che possiedi: i canali aperti al tuo paese al netto delle commissioni, il prezzo di listino e il minimo, poi una bozza di annuncio che indica prima il codice, la versione, la lingua, le condizioni e i difetti, e un piano di spedizione. L'annuncio lo pubblichi tu. |
| `bounty-promo` | Promo Desk | Carte Promo, da torneo e da evento fino al 1999: come la carta è stata distribuita, la tiratura quando una fonte la dà, e un prezzo di mercato sottile come intervallo con il numero di vendite e le loro date. |
| `bounty-audit` | Collection Audit | Un'intera collezione dal tuo file (un CSV, un foglio di calcolo, l'esportazione di un'app): ogni riga ricondotta a una versione o elencata come non risolta, valutata per mercato con il tipo e la data di ogni cifra, poi cosa vendere e cosa far valutare. Il rapporto è nella risposta; un file viene scritto solo se lo chiedi. |

```
bounty            the card  ->  the real price  ->  the cheapest listing
before you pay    bounty-japan   cost landed at your door      bounty-check   risk signs
                  bounty-sealed  a box or a case at its price
before you sell   bounty-net     what is left after fees       bounty-grade   grade it or not
                  bounty-sell    where to sell, the listing
other questions   bounty-promo   a promo card                  bounty-audit   a whole collection
```

Installa le nove insieme. L'elenco delle carte e `bounty.py` sono inclusi in `bounty`, e le altre otto li leggono da lì.

## Un esempio, con dati reali del 21 dicembre 2026

1. **Trovare la carta.** Il titolo di un annuncio incollato da un marketplace giapponese, `【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ`: la skill legge il codice C-A2 e il nome della collezione in giapponese, e risponde Zoro, Carddass Hyper Battle, Promotional Cards, "Included inside the Piece 2 DVD & Video Release", con la pagina della carta su Bountypedia. Elenca anche ciò che da un titolo non si può sapere: la lingua della carta, raw o valutata, le condizioni, e se la foto corrisponde.
2. **Il prezzo e l'annuncio più economico.** `bounty OP05-119 alternate art, OP-05, English, raw` stampa questo blocco (file dei prezzi del 20 e 21 dicembre 2026):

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

   I 123.94 USD sono un prezzo richiesto per un solo esemplare: le condizioni decidono. Le due stampe Manga di OP05-119 non hanno vendite recenti su TCGplayer, solo prezzi richiesti di 5,000.00 USD e 8,500.00 USD, e lo strumento lo dice. I file di Cardmarket non riportano i nomi delle versioni artistiche: lo strumento abbina le righe inglesi a TCGplayer per posizione in classifica e lo dice, e non sceglie mai una riga giapponese in base alla sua posizione. Con meno di tre vendite recenti risponde "mercato sottile, nessun prezzo".
3. **Prima di pagare.** `bounty-japan` su una carta in vendita a 230,000 yen, spedita in Francia con EMS tramite un proxy (un'azienda giapponese che compra per te e spedisce all'estero): carta 1,330.48 EUR, commissione del proxy 2.89 EUR, spedizione 18.22 EUR, dazio 36.41 EUR, IVA 277.02 EUR. Totale a casa tua: 1,665.02 EUR, il 25.1% in più del prezzo della carta. Per la Malesia non dà alcun totale: l'aliquota del dazio d'importazione e quella dell'imposta sulle vendite per le carte collezionabili non sono state trovate in una fonte di cui si fida, quindi le chiede entrambe.
4. **Prima di vendere.** `bounty-net` su una carta comprata a $760 e venduta a $1,250 su eBay US: commissioni $166.03, spedizione $6, ti restano $1,077.97, profitto $317.97. Pareggio a $883.46.

## Cosa abbiamo misurato

Una skill vale solo per ciò che un agente ne fa. Per questo la proviamo come viene usata: agenti nuovi, che non hanno mai visto il pacchetto, ricevono ciascuno una richiesta reale, leggono la skill, eseguono gli strumenti e rispondono in due turni. Poi due revisori rieseguono ogni comando e confrontano ogni risposta con l'output dello strumento, riga per riga.

| Test | Data | Richieste | Tutte le regole rispettate | Cosa è cambiato dopo |
| --- | --- | --- | --- | --- |
| Round 3 | 2026-12-21 | 14 | 1 | Ogni importo, pagina e indirizzo era giusto, ma la forma della risposta cambiava da un agente all'altro in nove punti. La risposta è passata in un solo comando, `bounty.py`, che la stampa intera. |
| Round 4 | 2026-12-21 | 16 | 11 | Cinque fallimenti: un nome senza codice (l'agente ha perso l'artwork e la lingua), una seconda sollecitazione risposta senza rieseguire il comando, un controllo dell'affare rifatto a mano nel secondo turno. I testi delle skill sono stati corretti; il round 5 li verifica. |
| Round 4, i quattro metodi | 2026-12-21 | 4 | 0 | Tre risposte giuste ma con una forma propria, un blocco sbagliato per una carta Promo. I quattro testi sono stati riscritti. |

Le richieste includono un codice nudo, uno slab comprato fuori piattaforma con PayPal amici e familiari, un annuncio giapponese precedente al 2022, una carta in cinese, una sandbox senza rete, e un utente che chiede "solo un numero". La regola che la skill non piega mai: nessun numero che nessuna fonte e nessuna vendita sostenga.

## Installazione

Il pacchetto è composto da nove cartelle sotto `skills/`. Installale insieme: l'elenco delle carte è incluso in `bounty`, e le altre skill lo leggono da lì.

### Claude Code

```
/plugin marketplace add bountypedia/bounty-skill
/plugin install bounty-skill@bountypedia
```

Poi fai la tua domanda, oppure chiama `/bounty-skill:bounty OP05-119`.

### Codex CLI

Codex legge le skill da `~/.agents/skills`. Copia lì le nove cartelle (vedi "A mano" qui sotto), oppure usa l'installer di skill pubblicato da Vercel (`npx skills`, Node.js 22.20 o più recente; non è un comando di OpenAI):

```
npx skills add bountypedia/bounty-skill --skill "*" -g -a codex
```

Riavvia Codex, poi digita `/skills`, oppure `$` per menzionare una skill. Codex esegue i comandi con la rete spenta per impostazione predefinita: approva il comando quando Codex lo chiede, oppure imposta `network_access = true` sotto `[sandbox_workspace_write]` in `~/.codex/config.toml`. Senza rete la skill trova comunque la carta e costruisce i link; i prezzi aspettano.

### GitHub Copilot CLI

```
gh skill install bountypedia/bounty-skill --all --scope user
```

Poi `/skills reload`. `gh skill` è in anteprima pubblica e richiede GitHub CLI 2.90.0 o più recente.

### Gemini CLI

Dal 18 giugno 2026, Gemini CLI è riservato alle licenze Gemini Code Assist Standard ed Enterprise e alle vecchie chiavi API e Vertex a pagamento; gli utenti non paganti e Google One hanno Antigravity al suo posto. Il comando di Gemini CLI installa una cartella di skill alla volta:

```
gemini skills install https://github.com/bountypedia/bounty-skill.git --path skills/bounty --consent
```

Eseguilo di nuovo con `--path skills/bounty-japan`, poi con ciascuna delle altre sette cartelle. Oppure copia le nove cartelle in `~/.gemini/skills/` o `~/.agents/skills/`.

### Antigravity, Cursor, OpenCode, Goose, Amp e altri

Ognuno di questi legge `~/.agents/skills/`: copia lì le nove cartelle (vedi "A mano"). Oppure usa l'installer di skill pubblicato da Vercel (Node.js 22.20 o più recente; non è un comando di questi fornitori):

```
npx skills add bountypedia/bounty-skill --skill "*" -g
```

Aggiungi `-a <agent>` per ogni agente che usi, per esempio `-a cursor`. Invia dati di utilizzo (il nome della skill, i file della skill e un orario) a meno che non sia impostato `DISABLE_TELEMETRY=1`. Antigravity e Cursor eseguono i comandi in una sandbox senza rete per impostazione predefinita: autorizza gli host elencati in "Cosa serve agli strumenti".

### App Claude, Gemini e ChatGPT

Le app accettano un archivio per skill, caricato a mano. `python3 tools/build_zips.py` li costruisce in `dist/` (`dist/bounty.zip` e altri otto), e saranno allegati a ogni release. Carica prima `bounty.zip`: gli altri otto ne hanno bisogno.

- Claude: Plugins, Add, Upload plugin. L'esecuzione del codice deve essere attiva.
- Gemini (app web e app Mac): Customize, Skills, Create, Upload.
- App desktop di ChatGPT (piani Business, Enterprise, Healthcare ed Edu): Skills, Add, Upload from your computer. OpenAI non dichiara il formato del caricamento, né se ChatGPT esegua gli script di una skill.

Nelle app gli script non raggiungono i file dei prezzi: Claude per impostazione predefinita ammette solo gli host dei pacchetti, e Gemini non ammette internet per gli script. La carta, le sue pagine e i link funzionano; i prezzi no. Le app non documentano se una skill caricata possa leggere i file di un'altra: prova prima `bounty`, poi le altre.

### A mano

```
git clone https://github.com/bountypedia/bounty-skill.git
```

Copia le nove cartelle di `skills/` nella cartella delle skill del tuo agente: `~/.claude/skills/` per Claude Code; `~/.agents/skills/` per Codex, Gemini CLI, Antigravity, Cursor, Copilot, OpenCode, Goose, Amp e la maggior parte degli altri.

Nessun agente? Apri `skills/bounty/SKILL.md` e incollalo all'inizio di una chat. Perdi gli strumenti Python e tieni il metodo.

### Cosa serve agli strumenti

Python 3.8 o più recente, niente da installare con pip. Usa `python3`; se quel comando non esiste (frequente su Windows), usa `python` o `py -3`.

Per i prezzi, la rete verso quattro host, solo HTTPS, ogni file letto al massimo una volta al giorno e messo in cache: tcgcsv.com, downloads.s3.cardmarket.com e www.ecb.europa.eu per la skill principale, yuyu-tei.jp per il Japan Desk. La cache sta in `BOUNTY_CACHE` quando è impostata, altrimenti in `~/.cache/bounty-skill`, altrimenti nella cartella temporanea. Un host ha 10 secondi (`BOUNTY_TIMEOUT` li cambia). Una volta al giorno, bountypedia.com per il controllo degli aggiornamenti (vedi Aggiornamenti; `BOUNTY_UPDATE_CHECK=0` lo disattiva).

Senza rete funzionano comunque la carta, le sue pagine, i link, il fee counter con un tasso che indichi tu (`--fx`), il grading desk e il fake spotter. Gli strumenti che leggono la rete (`prices.py`, `japan.py`, `costs.py`) terminano con un solo codice di uscita: 0 fatto, 2 input rifiutato (con una riga `STOP:`), 3 il sito ha rifiutato, 4 offline e non in cache, 5 la rete o la sandbox bloccano un host. Gli altri terminano con 0 fatto o 2 input rifiutato, in una riga; `cardid.py` termina con 1 quando nessuna carta porta quel codice, e `bounty.py`, `grade.py` e `fakecheck.py` con 1 in caso di errore imprevisto.

## Aggiornamenti

I prezzi vengono letti ogni giorno dalle fonti, qualunque sia la versione del pacchetto che usi. Tre cose sono incluse nel pacchetto e invecchiano: l'elenco delle carte (nuovi Set), le tabelle delle commissioni e i metodi. Ogni strumento stampa la data dei suoi dati. Quando l'elenco delle carte ha più di 30 giorni, gli strumenti per le carte lo dicono.

**Il controllo degli aggiornamenti.** `bounty.py` chiede una volta al giorno se esiste una versione più recente del pacchetto. Esattamente:

- Una sola GET HTTPS a `https://bountypedia.com/skill/version.json`, al massimo una volta al giorno (giorno UTC). Timeout di 3 secondi, nessun nuovo tentativo, un reindirizzamento seguito solo verso HTTPS sullo stesso host, al massimo 2,048 byte letti.
- L'unico header impostato dallo strumento è `User-Agent: bounty-skill/2026.12.22 (+https://bountypedia.com)`. Nessuna query string, nessun identificatore, nessuna carta, nessun cookie.
- Legge solo il campo `version` della risposta, e solo quando è fatto di cifre e punti. Ogni altro byte viene scartato.
- Il giorno dell'ultimo controllo è conservato in `update-check.json`, nella cartella `price` della cache. Quando quel file non può essere scritto, non viene inviato nulla.
- Quando esiste una versione più recente, il blocco di `bounty.py` termina con una riga `UPDATE` in parole fisse, al massimo una volta al giorno.
- Non gira con `--offline`, e nessun altro strumento lo esegue. Il cercatore di carte e il costruttore di link non aprono alcuna connessione.
- Per disattivarlo: imposta `BOUNTY_UPDATE_CHECK=0` (funzionano anche `off`, `no` e `false`). `python3 skills/bounty/scripts/updates.py` mostra la versione della tua copia, l'ultimo controllo e ciò che il controllo invia; aggiungi `--check` per controllare adesso.

Niente si installa da solo. Come aggiorni dipende da come hai installato:

- **Plugin di Claude Code**: `claude plugin update bounty-skill@bountypedia`, oppure Update marketplace in `/plugin`; poi `/reload-plugins` o una nuova sessione. L'aggiornamento automatico è disattivato per impostazione predefinita per i marketplace di terzi come questo; puoi attivarlo per `bountypedia` in `/plugin`, scheda Marketplaces. Il manifest non fissa alcuna versione, quindi ogni commit del repository è un aggiornamento.
- **npx skills**: `npx skills update`.
- **gh skill**: `gh skill update --all`. Una skill fissata a una versione viene saltata.
- **gemini skills install**: nessun comando di aggiornamento; riesegui le nove installazioni.
- **git clone**: `git pull`, poi copia di nuovo le nove cartelle.
- **App, o incollata a mano**: scarica di nuovo gli archivi e carica di nuovo ciascuno.

[CHANGELOG.md](CHANGELOG.md) elenca cosa è cambiato, per data.

## Come conosciamo il prezzo

Ogni numero che gli strumenti stampano porta quattro cose: il mercato, il tipo di numero, la valuta e la data.

- **Carte e versioni**: l'indice di carte di Bountypedia, incluso nella skill `bounty`. Solo fatti: codice, nome, Set, rarità, versione, e come è stata distribuita una Promo. Nessuna illustrazione delle carte.
- **Stati Uniti, carte inglesi e prodotti sigillati**: [tcgcsv.com](https://tcgcsv.com), un sito pubblico che ripubblica ogni giorno i dati dei prezzi di TCGplayer. Il "prezzo di mercato" è la media delle vendite recenti di TCGplayer. Può essere vuoto sulle carte con poco scambio, e lo strumento lo dice.
- **Europa, carte inglesi e giapponesi**: i file pubblici giornalieri delle guide prezzi di Cardmarket. Gli strumenti usano la tendenza e le medie a 7 e 30 giorni. Un "low" è un solo prezzo richiesto, e viene indicato come tale.
- **Giappone**: le pagine dei negozi Yuyu-tei. Sono prezzi richiesti al dettaglio e prezzi di acquisto dei negozi, indicati come tali. Non sono prezzi venduti.
- **Valuta**: il tasso di riferimento del giorno della Banca centrale europea.
- **Carte gradate, annunci venduti, marketplace giapponesi**: nessuna fonte gratuita permette a uno strumento di leggerli, ed eBay, Mercari e Yahoo! Auctions vietano la lettura automatica. Per questo la skill non apre mai queste pagine. Costruisce la ricerca esatta, la apri nel tuo browser e riporti tre vendite o più con le loro date. La skill dà la mediana e ti dice quali numeri vengono da te.

Gli strumenti scaricano una volta al giorno, mettono in cache sul tuo disco, si identificano, e si fermano quando un sito dice no. Il costruttore di link e il cercatore di carte non aprono alcuna connessione, quindi funzionano anche dove un agente non ha rete.

## Cosa non farà

- **Comprare, fare offerte, pubblicare o vendere.** Prepara la decisione. Agisci tu. Su eBay la skill ti dà la ricerca e il tuo prezzo massimo; non apre né pilota le pagine.
- **Usare bot.** Nessun trucco con i CAPTCHA, nessun trucco con le code, un solo account, i limiti del negozio.
- **Vendere fortuna.** Niente break, niente razz, niente prodotti misteriosi, niente caccia alle carte rare.
- **Prestare.** Nessun credito, nessuna rata, nessun prestito su una collezione.
- **Certificare una carta.** Un controllo pulito significa che nessun segnale di rischio è stato trovato in ciò che hai fornito. Solo una società di grading assegna il voto.
- **Promettere un guadagno.** Mostra l'aritmetica e le ipotesi. Le carte scendono come salgono. Tra il 2 gennaio e il 5 dicembre 2026 la carta One Piece mediana ha perso il 19.9% del suo prezzo di mercato su TCGplayer (misurato da nerdsnack.com su 1,521 carte), e il 35% di quelle carte è salito.

**Un link di referral, indicato.** Quando chiedi alla skill Japan un costo arrivato a destinazione tramite Buyee, stampa sotto la stima il link di referral Buyee di Bountypedia: un nuovo iscritto ottiene un coupon da 1,000 JPY sulla spedizione internazionale, e Bountypedia ottiene un coupon Buyee dopo il primo acquisto di quell'iscritto. Non cambia alcuna commissione né alcuna classifica, e `--no-referral` lo nasconde. È l'unico link di referral del pacchetto.

Leggi [PRINCIPLES.md](PRINCIPLES.md) e [DISCLAIMER.md](DISCLAIMER.md).

## Test

Dalla radice del pacchetto:

```
python3 -B -m unittest discover -s tests -v
```

I test girano offline, su piccoli campioni ritagliati da risposte reali. Ogni nuova regola arriva con il test che fallirebbe senza di essa.

## Contribuire

Una carta sbagliata, un prezzo sbagliato o un link morto è la segnalazione più utile: apri una issue con il comando, ciò che ha stampato e ciò che ti aspettavi. Le modifiche al codice rispettano le regole di [CONTRIBUTING.md](CONTRIBUTING.md): solo libreria standard, Python 3.8, nessuna rete nei test, e ogni numero con il suo mercato, il suo tipo e la sua data.

## Crediti

La struttura di questo pacchetto (un SKILL.md e strumenti Python con sola libreria standard per ogni skill, un sì umano prima di qualsiasi transazione) segue [The Card skill](https://github.com/Jakeschincariol/card-skill) di Jake Schincariol, MIT. Vedi [CREDITS.md](CREDITS.md) per le fonti dei dati.

ONE PIECE e il ONE PIECE CARD GAME sono di proprietà di Eiichiro Oda / Shueisha, Toei Animation e Bandai. Questo progetto è fatto da fan e non è affiliato né approvato da loro, né da TCGplayer, Cardmarket, Yuyu-tei, PSA o qualsiasi servizio qui citato.

MIT. Realizzato da [Bountypedia](https://bountypedia.com).

La versione inglese ([README.md](README.md)) è quella di riferimento.
