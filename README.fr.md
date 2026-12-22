<p align="center">
  <img src="assets/banner.png" alt="The Bounty skills : un terminal répond à bounty OP05-119 avec la carte exacte, ses prix TCGplayer et Cardmarket avec leurs dates, et l'annonce la moins chère." width="100%">
</p>

<p align="center">
  <b>Sachez ce que vaut une carte One Piece avant de la payer.</b><br>
  Neuf Agent Skills qui trouvent la carte exacte, le prix auquel elle se vend vraiment et l'annonce la moins chère, dans l'IA que vous utilisez déjà.
</p>

<p align="center">
  <img alt="Python 3.8 ou plus récent" src="https://img.shields.io/badge/python-3.8%2B-43E6B5?labelColor=16191F">
  <img alt="Bibliothèque standard uniquement" src="https://img.shields.io/badge/dependencies-none-43E6B5?labelColor=16191F">
  <img alt="Aucune clé d'API" src="https://img.shields.io/badge/API%20key-none-43E6B5?labelColor=16191F">
  <img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-43E6B5?labelColor=16191F">
</p>

<p align="center">
  <a href="README.md">English</a> · Français · <a href="README.es.md">Español</a> · <a href="README.it.md">Italiano</a>
</p>

# The Bounty skills

Un même numéro de carte peut recouvrir plusieurs cartes différentes. Dans les fichiers de prix des 20 et 21 décembre 2026, OP05-119 comptait 31 lignes : 10 impressions sur TCGplayer, avec des prix du marché de 19.66 USD à 13,000.00 USD, et 21 sur Cardmarket, avec des prix de tendance de 2.31 EUR à 12,008.32 EUR. La plupart des outils affichent un seul prix pour le numéro. Celui-ci demande d'abord quelle carte vous tenez, puis donne chaque chiffre avec son marché, sa nature et sa date.

Il fonctionne dans Claude Code, Codex, GitHub Copilot, Gemini CLI, Antigravity, Cursor, OpenCode, Goose, Amp et les autres agents qui lisent les skills, et dans les applications Claude, Gemini et ChatGPT. Gratuit, MIT, sans inscription, sans clé d'API. Construit sur l'index de cartes de [Bountypedia](https://bountypedia.com) : 13 822 cartes, des séries Carddass de 1999 aux boosters les plus récents. Non officiel, pour le ONE PIECE CARD GAME.

Le skill principal, `bounty`, fait trois choses : il trouve la carte exacte, le prix auquel cette carte se vend vraiment, et l'annonce la moins chère. Les huit autres comptent ce qui vient avant de payer ou de vendre : le coût depuis le Japon, les frais, le grade, le risque, un produit scellé, où et comment vendre, une carte promo et une collection entière. Rien ne s'achète ni ne se vend sans votre oui.

Ce pack ne contient ni box breaks, ni razzes, ni boîtes mystère, ni listes du « meilleur pack à ouvrir ».

> **Statut : aperçu du 22 décembre 2026.** Neuf skills. La commande unique du skill principal (`bounty.py`) et sa vérification de mise à jour (`updates.py`) s'appuient sur sept outils, avec 971 tests hors ligne. Les commandes d'installation ci-dessous suivent la documentation de chaque éditeur de décembre 2026 : si l'une a changé, ouvrez une issue.

## Trois choses, une seule demande

Demandez à votre IA :

```
bounty OP05-119 alternate art, anglaise, raw
```

<p align="center"><img src="assets/demo-fr.png" alt="La réponse du skill : la carte OP05-119 confirmée sur sa page Bountypedia, 140.54 USD sur TCGplayer et 155.89 EUR sur Cardmarket avec leurs dates, l'annonce la moins chère à 123.94 USD, les liens vers les dernières ventes, et l'étape suivante." width="100%"></p>

La réponse vient aussi en anglais, en espagnol et en italien, avec la page Bountypedia dans la même langue : [en anglais](assets/demo-en.png), [en espagnol](assets/demo-es.png), [en italien](assets/demo-it.png).

Avec un code seul, `bounty OP05-119`, il montre d'abord les versions et demande laquelle est la vôtre. Là où l'agent propose des commandes slash pour les skills (Claude Code, Copilot, Antigravity, Cursor), `/bounty OP05-119` fonctionne aussi. Installé comme plugin Claude Code, le nom porte celui du plugin : `/bounty-skill:bounty OP05-119`.

Le skill transforme vos mots en options d'une seule commande, `bounty.py`, et montre sa réponse telle qu'elle est imprimée. Une option n'est posée que pour un fait que vous, une annonce, une photo ou une étiquette de slab avez énoncé. Tout le reste reste ouvert, et il est dit ouvert.

1. **Trouver la carte.** Un code, un nom, une photo ou un titre d'annonce brouillon, en anglais ou en japonais. Il liste chaque version du numéro et donne la page Bountypedia de chacune, jusqu'aux cartes Carddass de 1999.
2. **Trouver le vrai prix.** D'abord ce que disent les fichiers de prix quotidiens : TCGplayer pour les États-Unis, Cardmarket pour l'Europe, chaque chiffre avec sa nature et sa date. Ensuite les dernières ventes : le skill écrit la recherche de votre carte sur les sites qui montrent les prix vendus. Ce sont les ventes terminées d'eBay et PriceCharting pour toutes les cartes, TCGplayer pour une carte anglaise, et SNKRDUNK, Mercari et Yahoo! Auctions pour une carte japonaise. Sur eBay, Mercari et Yahoo!, la recherche porte votre version et votre grade ; sur les autres sites, elle porte le numéro de la carte et vous choisissez l'impression sur la page. Vous ouvrez les liens vous-même, vous rapportez trois ventes avec leurs dates, et il donne la médiane avec le nombre de ventes et leurs dates.
3. **Trouver l'annonce la moins chère.** Le prix demandé le plus bas dans les fichiers quotidiens, présenté comme un prix demandé, et l'écart avec le prix du marché. Ensuite la même recherche parmi les annonces en vente maintenant : Cardmarket et eBay pour toutes les cartes, plus Mercari, Yahoo! Auctions, Yuyu-tei et Cardrush pour une carte japonaise.

## Les neuf

| skill | rôle | ce qu'il fait |
| --- | --- | --- |
| `bounty` | The Bounty | Les trois choses ci-dessus : la carte exacte, le vrai prix, l'annonce la moins chère. Aussi le prix d'un produit scellé. Donnez-lui une annonce et il dit aussi : acheter, passer, ou proposer tel montant. |
| `bounty-japan` | Bureau Japon | Prix de vente et prix de rachat en boutique au Japon, le coût rendu à votre porte, et les mots nécessaires pour lire une annonce japonaise. |
| `bounty-net` | Compteur de frais | Ce qu'il vous reste après frais sur chaque place de marché, côte à côte, et le prix qu'il faut pour être à l'équilibre. |
| `bounty-grade` | Bureau du grading | La faire grader ou la vendre raw : la valeur espérée complète, la part de grades élevés qu'il faut pour que le grading paie, et combien de temps votre argent est bloqué. |
| `bounty-check` | Détecteur de faux | Cette carte peut-elle exister ? Un score de risque pour une annonce avec chaque signal d'alerte expliqué, les contrôles d'un boîtier gradé (un slab), les contrôles carte en main, et les questions à poser au vendeur. |
| `bounty-sealed` | Bureau du scellé | Un booster box, un case, un pack ou un starter deck comme produit à un prix : le prix de vente en boutique à côté du prix du marché aux États-Unis et en Europe, l'étape de son cycle de sortie d'après des faits datés, les coûts d'un box acheté à l'étranger, les signes de rescellage d'une annonce. Le verdict porte sur le prix, jamais sur ce qu'il peut y avoir dedans. |
| `bounty-sell` | Vendeur | Où vendre une carte que vous avez : les places ouvertes à votre pays, nettes de frais, le prix affiché et le prix plancher, puis un brouillon d'annonce qui énonce d'abord le code, la version, la langue, l'état et les défauts, et un plan d'expédition. Vous la publiez vous-même. |
| `bounty-promo` | Bureau des promos | Cartes promo, de tournoi et d'événement jusqu'en 1999 : comment la carte a été distribuée, le tirage quand une source le donne, et un prix de marché étroit sous forme de fourchette avec le nombre de ventes et leurs dates. |
| `bounty-audit` | Audit de collection | Une collection entière à partir de votre propre fichier (un CSV, un tableur, un export d'application) : chaque ligne ramenée à une version ou listée comme non tranchée, valorisée par marché avec la nature et la date de chaque chiffre, puis ce qu'il faut vendre et ce qu'il faut grader. Le rapport est dans la réponse ; un fichier n'est écrit que sur votre demande. |

```
bounty            the card  ->  the real price  ->  the cheapest listing
before you pay    bounty-japan   cost landed at your door      bounty-check   risk signs
                  bounty-sealed  a box or a case at its price
before you sell   bounty-net     what is left after fees       bounty-grade   grade it or not
                  bounty-sell    where to sell, the listing
other questions   bounty-promo   a promo card                  bounty-audit   a whole collection
```

Installez les neuf ensemble. La liste de cartes et `bounty.py` sont livrés dans `bounty`, et les huit autres les y lisent.

## Un exemple, avec de vraies données du 21 décembre 2026

1. **Trouver la carte.** Un titre d'annonce collé depuis une place de marché japonaise, `【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ` : le skill lit le code C-A2 et le nom de la collection en japonais, et répond Zoro, Carddass Hyper Battle, Promotional Cards, « Included inside the Piece 2 DVD & Video Release », avec la page de la carte sur Bountypedia. Il liste aussi ce qu'il ne peut pas savoir d'après un titre : la langue de la carte, raw ou gradée, l'état, et si la photo correspond.
2. **Le prix et l'annonce la moins chère.** `bounty OP05-119 alternate art, OP-05, English, raw` imprime ce bloc (fichiers de prix des 20 et 21 décembre 2026) :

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

   Les 123.94 USD sont un prix demandé pour un exemplaire : l'état décide. Les deux impressions Manga de OP05-119 n'ont aucune vente récente sur TCGplayer, seulement des prix demandés de 5,000.00 USD et 8,500.00 USD, et l'outil le dit. Les fichiers Cardmarket ne portent pas de noms d'art : l'outil apparie les lignes anglaises avec TCGplayer par rang et le dit, et il ne choisit jamais une ligne japonaise d'après son rang. Avec moins de trois ventes récentes, il répond « marché étroit, pas de prix ».
3. **Avant de payer.** `bounty-japan` sur une carte annoncée à 230,000 yen, expédiée en France par EMS via un proxy (une société japonaise qui achète pour vous et expédie à l'étranger) : carte 1,330.48 EUR, frais du proxy 2.89 EUR, expédition 18.22 EUR, droits de douane 36.41 EUR, TVA 277.02 EUR. Total à votre porte : 1,665.02 EUR, soit 25.1% de plus que le prix de la carte. Pour la Malaisie, il ne donne aucun total : le taux des droits d'importation et celui de la taxe de vente pour les cartes à collectionner n'ont pas été trouvés dans une source de confiance, alors il demande les deux.
4. **Avant de vendre.** `bounty-net` sur une carte achetée $760 et vendue $1,250 sur eBay US : frais $166.03, expédition $6, vous gardez $1,077.97, bénéfice $317.97. Seuil de rentabilité à $883.46.

## Ce que nous avons mesuré

Un skill ne vaut que ce qu'un agent en fait. Nous le testons donc comme il est utilisé : des agents neufs, qui n'ont jamais vu le pack, reçoivent chacun une vraie demande, lisent le skill, lancent les outils et répondent en deux tours. Ensuite deux correcteurs relancent chaque commande et comparent chaque réponse à la sortie de l'outil, ligne par ligne.

| Test | Date | Demandes | Toutes les règles respectées | Ce qui a changé ensuite |
| --- | --- | --- | --- | --- |
| Tour 3 | 2026-12-21 | 14 | 1 | Chaque montant, chaque page et chaque adresse étaient justes, mais la forme de la réponse changeait d'un agent à l'autre à neuf endroits. La réponse a été déplacée dans une seule commande, `bounty.py`, qui l'imprime en entier. |
| Tour 4 | 2026-12-21 | 16 | 11 | Cinq échecs : un nom sans code (l'agent a laissé tomber l'art et la langue), une seconde relance traitée sans relancer la commande, une vérification d'affaire refaite à la main au second tour. Les textes du skill ont été corrigés ; le tour 5 les contrôle. |
| Tour 4, les quatre méthodes | 2026-12-21 | 4 | 0 | Trois réponses justes mais mises en forme à leur façon, un mauvais bloc pour une carte promo. Les quatre textes ont été réécrits. |

Les demandes comprennent un code seul, un slab acheté hors plateforme par PayPal entre proches, une annonce japonaise d'avant 2022, une carte en chinois, un bac à sable sans réseau, et un utilisateur qui demande « juste un chiffre ». La règle que le skill ne plie jamais : aucun chiffre que ni une source ni une vente ne soutient.

## Installation

Le pack est composé de neuf dossiers sous `skills/`. Installez-les ensemble : la liste de cartes est livrée dans `bounty`, et les autres skills la lisent depuis là.

### Claude Code

```
/plugin marketplace add bountypedia/bounty-skill
/plugin install bounty-skill@bountypedia
```

Posez ensuite votre question, ou appelez `/bounty-skill:bounty OP05-119`.

### Codex CLI

Codex lit les skills dans `~/.agents/skills`. Copiez-y les neuf dossiers (voir « À la main » plus bas), ou utilisez l'installeur de skills publié par Vercel (`npx skills`, Node.js 22.20 ou plus récent ; ce n'est pas une commande d'OpenAI) :

```
npx skills add bountypedia/bounty-skill --skill "*" -g -a codex
```

Redémarrez Codex, puis tapez `/skills`, ou `$` pour mentionner un skill. Codex lance les commandes avec le réseau coupé par défaut : approuvez la commande quand Codex le demande, ou mettez `network_access = true` sous `[sandbox_workspace_write]` dans `~/.codex/config.toml`. Sans réseau, le skill trouve quand même la carte et construit les liens ; les prix attendent.

### GitHub Copilot CLI

```
gh skill install bountypedia/bounty-skill --all --scope user
```

Puis `/skills reload`. `gh skill` est en préversion publique et demande GitHub CLI 2.90.0 ou plus récent.

### Gemini CLI

Depuis le 18 juin 2026, Gemini CLI est réservé aux licences Gemini Code Assist Standard et Enterprise et aux anciennes clés d'API et Vertex payantes ; les utilisateurs gratuits et Google One ont Antigravity à la place. La commande propre à Gemini CLI prend un seul dossier de skill à la fois :

```
gemini skills install https://github.com/bountypedia/bounty-skill.git --path skills/bounty --consent
```

Relancez-la avec `--path skills/bounty-japan`, puis pour chacun des sept autres dossiers. Ou copiez les neuf dossiers dans `~/.gemini/skills/` ou `~/.agents/skills/`.

### Antigravity, Cursor, OpenCode, Goose, Amp et autres

Chacun lit `~/.agents/skills/` : copiez-y les neuf dossiers (voir « À la main »). Ou utilisez l'installeur de skills publié par Vercel (Node.js 22.20 ou plus récent ; ce n'est pas une commande de ces éditeurs) :

```
npx skills add bountypedia/bounty-skill --skill "*" -g
```

Ajoutez `-a <agent>` pour chaque agent que vous utilisez, par exemple `-a cursor`. Il envoie des données d'usage (le nom du skill, les fichiers du skill et une heure) sauf si `DISABLE_TELEMETRY=1` est défini. Antigravity et Cursor lancent les commandes dans un bac à sable sans réseau par défaut : autorisez les hôtes listés sous « Ce dont les outils ont besoin ».

### Applications Claude, Gemini et ChatGPT

Les applications prennent une archive par skill, envoyée à la main. `python3 tools/build_zips.py` les construit dans `dist/` (`dist/bounty.zip` et huit autres), et elles seront jointes à chaque version publiée. Envoyez `bounty.zip` en premier : les huit autres en ont besoin.

- Claude : Plugins, Add, Upload plugin. L'exécution de code doit être activée.
- Gemini (application web et application Mac) : Customize, Skills, Create, Upload.
- Application de bureau ChatGPT (forfaits Business, Enterprise, Healthcare et Edu) : Skills, Add, Upload from your computer. OpenAI n'indique pas le format d'envoi, ni si ChatGPT exécute les scripts d'un skill.

Dans les applications, les scripts ne peuvent pas atteindre les fichiers de prix : Claude n'autorise par défaut que les hôtes de paquets, et Gemini n'autorise aucun accès internet aux scripts. La carte, ses pages et les liens fonctionnent ; les prix, non. Les applications ne documentent pas si un skill envoyé peut lire les fichiers d'un autre : essayez `bounty` d'abord, puis les autres.

### À la main

```
git clone https://github.com/bountypedia/bounty-skill.git
```

Copiez les neuf dossiers de `skills/` dans le dossier de skills de votre agent : `~/.claude/skills/` pour Claude Code ; `~/.agents/skills/` pour Codex, Gemini CLI, Antigravity, Cursor, Copilot, OpenCode, Goose, Amp et la plupart des autres.

Aucun agent du tout ? Ouvrez `skills/bounty/SKILL.md` et collez-le en haut d'une conversation. Vous perdez les outils Python et gardez la méthode.

### Ce dont les outils ont besoin

Python 3.8 ou plus récent, rien à installer avec pip. Utilisez `python3` ; si cette commande n'existe pas (fréquent sous Windows), utilisez `python` ou `py -3`.

Pour les prix, le réseau vers quatre hôtes, en HTTPS uniquement, chaque fichier lu au plus une fois par jour et mis en cache : tcgcsv.com, downloads.s3.cardmarket.com et www.ecb.europa.eu pour le skill principal, yuyu-tei.jp pour le Bureau Japon. Le cache est dans `BOUNTY_CACHE` quand cette variable est définie, sinon dans `~/.cache/bounty-skill`, sinon dans le dossier temporaire. Chaque hôte dispose de 10 secondes (`BOUNTY_TIMEOUT` les change). Une fois par jour, bountypedia.com pour la vérification de mise à jour (voir Mises à jour ; `BOUNTY_UPDATE_CHECK=0` la désactive).

Sans réseau, la carte, ses pages, les liens, le compteur de frais avec un taux que vous donnez (`--fx`), le bureau du grading et le détecteur de faux fonctionnent encore. Les outils qui lisent le réseau (`prices.py`, `japan.py`, `costs.py`) finissent par un seul code de sortie : 0 fait, 2 entrée refusée (avec une ligne `STOP:`), 3 le site a refusé, 4 hors ligne et absent du cache, 5 le réseau ou le bac à sable bloque un hôte. Les autres finissent par 0 fait ou 2 entrée refusée, en une ligne ; `cardid.py` finit par 1 quand aucune carte ne porte le code, et `bounty.py`, `grade.py` et `fakecheck.py` par 1 sur un échec inattendu.

## Mises à jour

Les prix sont lus frais dans les sources chaque jour, quelle que soit la version du pack que vous utilisez. Trois choses sont livrées dans le pack et vieillissent : la liste de cartes (nouveaux sets), les tables de frais et les méthodes. Chaque outil imprime la date de ses données. Quand la liste de cartes a plus de 30 jours, les outils de cartes le disent.

**La vérification de mise à jour.** `bounty.py` demande une fois par jour si une version plus récente du pack existe. Exactement :

- Un seul GET HTTPS vers `https://bountypedia.com/skill/version.json`, au plus une fois par jour (jour UTC). Délai de 3 secondes, aucune nouvelle tentative, une redirection suivie seulement vers HTTPS sur le même hôte, au plus 2,048 octets lus.
- Le seul en-tête posé par l'outil est `User-Agent: bounty-skill/2026.12.22 (+https://bountypedia.com)`. Aucune chaîne de requête, aucun identifiant, aucune carte, aucun cookie.
- Il ne lit que le champ `version` de la réponse, et seulement quand il est fait de chiffres et de points. Tous les autres octets sont jetés.
- Le jour de la dernière vérification est gardé dans `update-check.json`, dans le dossier `price` du cache. Quand ce fichier ne peut pas être écrit, rien n'est envoyé.
- Quand une version plus récente existe, le bloc de `bounty.py` se termine par une ligne `UPDATE` en mots fixes, au plus une fois par jour.
- Elle ne se lance pas avec `--offline`, et aucun autre outil ne la lance. Le chercheur de cartes et le constructeur de liens n'ouvrent aucune connexion.
- Pour la désactiver : définissez `BOUNTY_UPDATE_CHECK=0` (`off`, `no` et `false` marchent aussi). `python3 skills/bounty/scripts/updates.py` montre la version de votre copie, la dernière vérification et ce que la vérification envoie ; ajoutez `--check` pour vérifier maintenant.

Rien ne s'installe tout seul. La façon de mettre à jour dépend de la façon dont vous avez installé :

- **Plugin Claude Code** : `claude plugin update bounty-skill@bountypedia`, ou Update marketplace dans `/plugin` ; puis `/reload-plugins` ou une nouvelle session. La mise à jour automatique est désactivée par défaut pour les marketplaces tierces comme celle-ci ; vous pouvez l'activer pour `bountypedia` dans `/plugin`, onglet Marketplaces. Le manifeste n'épingle aucune version, donc chaque commit du dépôt est une mise à jour.
- **npx skills** : `npx skills update`.
- **gh skill** : `gh skill update --all`. Un skill épinglé est ignoré.
- **gemini skills install** : pas de commande de mise à jour ; relancez les neuf installations.
- **git clone** : `git pull`, puis recopiez les neuf dossiers.
- **Applications, ou collé à la main** : téléchargez les archives de nouveau et envoyez chacune de nouveau.

[CHANGELOG.md](CHANGELOG.md) liste ce qui a changé, par date.

## Comment nous connaissons le prix

Chaque chiffre que les outils impriment porte quatre choses : le marché, la nature du chiffre, la devise et la date.

- **Cartes et versions** : l'index de cartes de Bountypedia, livré dans le skill `bounty`. Des faits seulement : code, nom, set, rareté, version, et comment une promo a été distribuée. Aucune illustration de carte.
- **États-Unis, cartes anglaises et produits scellés** : [tcgcsv.com](https://tcgcsv.com), un site public qui republie chaque jour les données de prix de TCGplayer. Le « market price » est la moyenne des ventes récentes de TCGplayer. Il peut être vide sur les cartes à faible volume, et l'outil le dit.
- **Europe, cartes anglaises et japonaises** : les fichiers publics quotidiens du guide de prix de Cardmarket. Les outils utilisent la tendance et les moyennes sur 7 et 30 jours. Un « low » est un seul prix demandé, et il est présenté comme tel.
- **Japon** : les pages des boutiques Yuyu-tei. Ce sont des prix de vente en boutique et des prix de rachat de la boutique, présentés comme tels. Ce ne sont pas des prix vendus.
- **Devise** : le taux de référence du jour de la Banque centrale européenne.
- **Cartes gradées, annonces vendues, places de marché japonaises** : aucune source gratuite ne permet à un outil de les lire, et eBay, Mercari et Yahoo! Auctions interdisent la lecture automatisée. Le skill n'ouvre donc jamais ces pages. Il construit la recherche exacte, vous l'ouvrez dans votre propre navigateur et vous rapportez trois ventes ou plus avec leurs dates. Le skill donne la médiane, et vous dit quels chiffres viennent de vous.

Les outils récupèrent les données une fois par jour, mettent en cache sur votre disque, s'identifient, et s'arrêtent quand un site dit non. Le constructeur de liens et le chercheur de cartes n'ouvrent aucune connexion, donc ils fonctionnent aussi là où un agent n'a pas de réseau.

## Ce qu'il ne fera pas

- **Acheter, enchérir, publier ou vendre.** Il prépare la décision. Vous agissez. Sur eBay, le skill vous donne la recherche et votre prix maximum ; il n'ouvre pas les pages et ne les pilote pas.
- **Lancer des bots.** Aucune astuce contre les CAPTCHA, aucune astuce de file d'attente, un seul compte, les limites de la boutique.
- **Vendre de la chance.** Pas de breaks, pas de razzes, pas de produits mystère, pas de chasse aux pulls.
- **Prêter.** Pas de crédit, pas de paiement en plusieurs fois, pas de prêt sur une collection.
- **Certifier une carte.** Un contrôle propre veut dire qu'aucun signe de risque n'a été trouvé dans ce que vous avez donné. Seule une société de grading note une carte.
- **Promettre un profit.** Il montre le calcul et les hypothèses. Les cartes baissent comme elles montent. Entre le 2 janvier et le 5 décembre 2026, la carte One Piece médiane a perdu 19.9% de son prix du marché TCGplayer (mesuré par nerdsnack.com sur 1,521 cartes), et 35% de ces cartes ont monté.

**Un lien de parrainage, signalé.** Quand vous demandez au skill Japon un coût rendu à votre porte via Buyee, il imprime sous l'estimation le lien de parrainage Buyee de Bountypedia : un nouveau membre reçoit un coupon de 1,000 JPY sur l'expédition internationale, et Bountypedia reçoit un coupon Buyee après le premier achat de ce membre. Il ne change aucun frais et aucun classement, et `--no-referral` le masque. C'est le seul lien de parrainage du pack.

Lisez [PRINCIPLES.md](PRINCIPLES.md) et [DISCLAIMER.md](DISCLAIMER.md).

## Tests

Depuis la racine du pack :

```
python3 -B -m unittest discover -s tests -v
```

Les tests tournent hors ligne, sur de petits échantillons découpés dans de vraies réponses. Chaque nouvelle règle vient avec le test qui échouerait sans elle.

## Contribuer

Une mauvaise carte, un mauvais prix ou un lien mort est le signalement le plus utile : ouvrez une issue avec la commande, ce qu'elle a imprimé et ce que vous attendiez. Les changements de code respectent les règles de [CONTRIBUTING.md](CONTRIBUTING.md) : bibliothèque standard uniquement, Python 3.8, aucun réseau dans les tests, et chaque chiffre avec son marché, sa nature et sa date.

## Crédits

La structure de ce pack (un SKILL.md et des outils Python en bibliothèque standard par skill, un oui humain avant toute transaction) suit [The Card skill](https://github.com/Jakeschincariol/card-skill) de Jake Schincariol, MIT. Voir [CREDITS.md](CREDITS.md) pour les sources de données.

ONE PIECE et le ONE PIECE CARD GAME sont la propriété d'Eiichiro Oda / Shueisha, Toei Animation et Bandai. Ce projet est fait par des fans et n'est ni affilié à eux ni approuvé par eux, ni par TCGplayer, Cardmarket, Yuyu-tei, PSA ou tout autre service cité ici.

MIT. Réalisé par [Bountypedia](https://bountypedia.com).

La version anglaise ([README.md](README.md)) fait foi.
