#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bounty.py: the one command of the bounty skill.

It prints the whole reply block: the card and its pages, the price of one printing in each
region, the cheapest listing, the links to open and the next step. The agent passes what the
user said as flags and prints the output as it is.

Commands
  bounty.py card <code> [flags]          the block for one card
  bounty.py <code> [flags]               the same
  bounty.py name "<words>" [--set S]     the block when the user has no code yet
  bounty.py sealed <set> [--product "<words>"] [--lang en|jp] [--country C]
  Common flags: --reply en|fr|es|it (the language of the sentences of the block, en by default),
  --offline (read the price cache only), --json, --help.

It reads the card list with cardid.py, the prices with prices.py (tcgcsv.com,
downloads.s3.cardmarket.com and www.ecb.europa.eu, at most once a day, through the same cache)
and builds the links with links.py. It never opens a marketplace page.

Exit codes: 0 a block was printed, also when a source could not be read (its lines say
"no data"); 2 a usage error, in one line; 1 an unexpected problem, in one line.

Standard library only. Python 3.8+. Unofficial fan-made tool. Not financial advice.
"""

import sys

# The sibling scripts are imported below: no __pycache__ folder may appear inside the skill.
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import datetime as dt  # noqa: E402
import inspect  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
from collections import OrderedDict  # noqa: E402
from decimal import Decimal, ROUND_HALF_UP  # noqa: E402
from pathlib import Path  # noqa: E402
from urllib.parse import urlparse  # noqa: E402

HERE = Path(__file__).resolve().parent
if not sys.path or sys.path[0] != str(HERE):
    sys.path.insert(0, str(HERE))

import cardid  # noqa: E402
import links  # noqa: E402
import prices  # noqa: E402

TOOL = "bounty.py"
VERSION = "0.1"
COL = 14  # the text of the block starts at this column
HEADER_WIDTH = 78
OLD_AFTER_DAYS = 7
TCG_HOST = "tcgcsv.com"
CM_HOST = "downloads.s3.cardmarket.com"

# --------------------------------------------------------------------------
# fixed words of the block
# --------------------------------------------------------------------------
# One table: every fixed sentence of the block in the four languages of the site (bountypedia.com),
# with the same placeholders in each. French says "vous", Spanish and Italian say "tu", as the site.
# What never goes through this table: the labels of the block (THE BOUNTY, 1. THE CARD, 2. THE PRICE,
# 3. CHEAPEST, LINKS, NEXT, UPDATE), the bracket words confirmed, ASSUMED and not settled, the
# amounts, the currency codes, the dates, the codes, the names the price files and the card list
# give (cards, sets, products, printings), the site names and the addresses.
REPLY_LANGS = ("en", "fr", "es", "it")

TEXT = {
    # ---- no data ---------------------------------------------------------
    "no_network": {
        "en": "no data: no network in this sandbox. Allow tcgcsv.com, downloads.s3.cardmarket.com and "
              "www.ecb.europa.eu, then run again.",
        "fr": "pas de données : pas de réseau dans ce bac à sable. Autorisez tcgcsv.com, "
              "downloads.s3.cardmarket.com et www.ecb.europa.eu, puis relancez.",
        "es": "sin datos: no hay red en este entorno aislado. Permite tcgcsv.com, downloads.s3.cardmarket.com "
              "y www.ecb.europa.eu y vuelve a ejecutarlo.",
        "it": "nessun dato: nessuna rete in questo ambiente isolato. Consenti tcgcsv.com, "
              "downloads.s3.cardmarket.com e www.ecb.europa.eu, poi rilancia.",
    },
    "no_data": {
        "en": "no data: {reason}",
        "fr": "pas de données : {reason}",
        "es": "sin datos: {reason}",
        "it": "nessun dato: {reason}",
    },
    "market_no_data": {
        "en": "{market}: no data: {reason}",
        "fr": "{market} : pas de données : {reason}",
        "es": "{market}: sin datos: {reason}",
        "it": "{market}: nessun dato: {reason}",
    },
    "graded_no_data": {
        "en": "no data: the price files hold raw cards only",
        "fr": "pas de données : les fichiers de prix ne couvrent que les cartes non gradées",
        "es": "sin datos: los archivos de precios solo tienen cartas sin gradear",
        "it": "nessun dato: i file dei prezzi coprono solo le carte non gradate",
    },
    "other_no_data": {
        "en": "no data: the price files hold English and Japanese cards only",
        "fr": "pas de données : les fichiers de prix ne couvrent que les cartes en anglais et en japonais",
        "es": "sin datos: los archivos de precios solo tienen cartas en inglés y en japonés",
        "it": "nessun dato: i file dei prezzi coprono solo le carte in inglese e in giapponese",
    },
    "vintage_no_data": {
        "en": "no data: the price files cover the modern game only",
        "fr": "pas de données : les fichiers de prix ne couvrent que le jeu moderne",
        "es": "sin datos: los archivos de precios solo cubren el juego moderno",
        "it": "nessun dato: i file dei prezzi coprono solo il gioco moderno",
    },
    "jp_no_set": {
        "en": "not settled: the rows of a Japanese card are shown once its set is known",
        "fr": "non tranché : les lignes d'une carte japonaise s'affichent une fois son set connu",
        "es": "sin decidir: las líneas de una carta japonesa se muestran cuando se conoce su set",
        "it": "non deciso: le righe di una carta giapponese compaiono quando il suo set è noto",
    },
    "jp_no_art": {
        "en": "not settled: the rows of a Japanese card are shown once its art is named",
        "fr": "non tranché : les lignes d'une carte japonaise s'affichent une fois son illustration nommée",
        "es": "sin decidir: las líneas de una carta japonesa se muestran cuando se nombra su ilustración",
        "it": "non deciso: le righe di una carta giapponese compaiono quando la sua illustrazione è indicata",
    },
    "not_paired": {
        "en": "no data: no Cardmarket row is paired with this printing",
        "fr": "pas de données : aucune ligne Cardmarket n'est associée à cette impression",
        "es": "sin datos: ninguna línea de Cardmarket está emparejada con esta impresión",
        "it": "nessun dato: nessuna riga di Cardmarket è abbinata a questa stampa",
    },
    "not_paired_fx": {
        "en": "no data: no Cardmarket row is paired with this printing (no FX rate to check the pairing)",
        "fr": "pas de données : aucune ligne Cardmarket n'est associée à cette impression (pas de taux de "
              "change pour vérifier l'association)",
        "es": "sin datos: ninguna línea de Cardmarket está emparejada con esta impresión (no hay tipo de "
              "cambio para comprobar el emparejamiento)",
        "it": "nessun dato: nessuna riga di Cardmarket è abbinata a questa stampa (nessun tasso di cambio per "
              "verificare l'abbinamento)",
    },
    "not_paired_with": {
        "en": "no data: no Cardmarket row is paired with {label}",
        "fr": "pas de données : aucune ligne Cardmarket n'est associée à la {label}",
        "es": "sin datos: ninguna línea de Cardmarket está emparejada con la {label}",
        "it": "nessun dato: nessuna riga di Cardmarket è abbinata alla {label}",
    },
    "host_unreachable": {
        "en": "{host} could not be reached. Allow it, then run again",
        "fr": "{host} n'a pas pu être joint. Autorisez-le, puis relancez",
        "es": "no se pudo conectar con {host}. Permítelo y vuelve a ejecutarlo",
        "it": "{host} non è raggiungibile. Consentilo, poi rilancia",
    },
    "host_not_cached": {
        "en": "{host} is not in the cache, run once without --offline",
        "fr": "{host} n'est pas dans le cache, lancez une fois sans --offline",
        "es": "{host} no está en la caché, ejecuta una vez sin --offline",
        "it": "{host} non è nella cache, esegui una volta senza --offline",
    },
    "tcg_no_printing": {
        "en": "no TCGplayer printing of {code} in the groups read",
        "fr": "aucune impression TCGplayer de {code} dans les groupes lus",
        "es": "ninguna impresión de TCGplayer de {code} en los grupos leídos",
        "it": "nessuna stampa TCGplayer di {code} nei gruppi letti",
    },
    "cm_no_row": {
        "en": "no Cardmarket row of {code}",
        "fr": "aucune ligne Cardmarket de {code}",
        "es": "ninguna línea de Cardmarket de {code}",
        "it": "nessuna riga di Cardmarket di {code}",
    },
    "jp_no_row": {
        "en": "no Cardmarket row of a Japanese printing of {code}",
        "fr": "aucune ligne Cardmarket d'une impression japonaise de {code}",
        "es": "ninguna línea de Cardmarket de una impresión japonesa de {code}",
        "it": "nessuna riga di Cardmarket di una stampa giapponese di {code}",
    },
    "jp_no_row_in": {
        "en": "no Cardmarket row of a Japanese printing of {code} in {set}",
        "fr": "aucune ligne Cardmarket d'une impression japonaise de {code} dans {set}",
        "es": "ninguna línea de Cardmarket de una impresión japonesa de {code} en {set}",
        "it": "nessuna riga di Cardmarket di una stampa giapponese di {code} in {set}",
    },
    "ladder_promo": {
        "en": "a promo group among these printings has no set, so no Cardmarket row can be tied to them",
        "fr": "un groupe promo parmi ces impressions n'a pas de set, donc aucune ligne Cardmarket ne peut "
              "leur être liée",
        "es": "un grupo promo entre estas impresiones no tiene set, así que ninguna línea de Cardmarket se "
              "puede vincular a ellas",
        "it": "un gruppo promo tra queste stampe non ha un set, quindi nessuna riga di Cardmarket può essere "
              "collegata a loro",
    },
    "ladder_no_printing": {
        "en": "no printing of {code} in the files read",
        "fr": "aucune impression de {code} dans les fichiers lus",
        "es": "ninguna impresión de {code} en los archivos leídos",
        "it": "nessuna stampa di {code} nei file letti",
    },
    "ladder_no_price": {
        "en": "none of the {count} printings has a price",
        "fr": "aucune des {count} impressions n'a de prix",
        "es": "ninguna de las {count} impresiones tiene precio",
        "it": "nessuna delle {count} stampe ha un prezzo",
    },
    "files_unreadable": {
        "en": "the files could not be read",
        "fr": "les fichiers n'ont pas pu être lus",
        "es": "no se pudieron leer los archivos",
        "it": "non è stato possibile leggere i file",
    },
    # ---- part 1 ----------------------------------------------------------
    "why_user": {
        "en": "the printing is named by the user's words, no picture was compared",
        "fr": "l'impression est nommée d'après vos mots, aucune image n'a été comparée",
        "es": "la impresión se nombra con tus palabras, no se comparó ninguna imagen",
        "it": "la stampa è indicata dalle tue parole, nessuna immagine è stata confrontata",
    },
    "why_listing": {
        "en": "the printing is named by the listing's words, no picture was compared",
        "fr": "l'impression est nommée d'après les mots de l'annonce, aucune image n'a été comparée",
        "es": "la impresión se nombra con las palabras del anuncio, no se comparó ninguna imagen",
        "it": "la stampa è indicata dalle parole dell'annuncio, nessuna immagine è stata confrontata",
    },
    "why_slab": {
        "en": "the printing is named by the slab label, no picture was compared",
        "fr": "l'impression est nommée d'après l'étiquette du slab, aucune image n'a été comparée",
        "es": "la impresión se nombra con la etiqueta del slab, no se comparó ninguna imagen",
        "it": "la stampa è indicata dall'etichetta dello slab, nessuna immagine è stata confrontata",
    },
    "why_photo": {
        "en": "the art was read on a photo, no page was compared",
        "fr": "l'illustration a été lue sur une photo, aucune page n'a été comparée",
        "es": "la ilustración se leyó en una foto, no se comparó ninguna página",
        "it": "l'illustrazione è stata letta su una foto, nessuna pagina è stata confrontata",
    },
    "why_one": {
        "en": "this code has one version and one printing",
        "fr": "ce code n'a qu'une version et qu'une impression",
        "es": "este código tiene una sola versión y una sola impresión",
        "it": "questo codice ha una sola versione e una sola stampa",
    },
    "why_sealed": {
        "en": "set, product and language named by the user",
        "fr": "set, produit et langue nommés par vous",
        "es": "set, producto e idioma nombrados por ti",
        "it": "set, prodotto e lingua indicati da te",
    },
    "lang_en": {"en": "English", "fr": "en anglais", "es": "en inglés", "it": "in inglese"},
    "lang_jp": {"en": "Japanese", "fr": "en japonais", "es": "en japonés", "it": "in giapponese"},
    "lang_chinese": {"en": "Chinese", "fr": "en chinois", "es": "en chino", "it": "in cinese"},
    "lang_korean": {"en": "Korean", "fr": "en coréen", "es": "en coreano", "it": "in coreano"},
    "lang_french": {"en": "French", "fr": "en français", "es": "en francés", "it": "in francese"},
    "lang_thai": {"en": "Thai", "fr": "en thaï", "es": "en tailandés", "it": "in thailandese"},
    "lang_other": {"en": "another language", "fr": "dans une autre langue", "es": "en otro idioma",
                   "it": "in un'altra lingua"},
    "lang_simplified_chinese": {"en": "Simplified Chinese", "fr": "en chinois simplifié",
                                "es": "en chino simplificado", "it": "in cinese semplificato"},
    "lang_traditional_chinese": {"en": "Traditional Chinese", "fr": "en chinois traditionnel",
                                 "es": "en chino tradicional", "it": "in cinese tradizionale"},
    "word_raw": {"en": "raw", "fr": "non gradée", "es": "sin gradear", "it": "non gradata"},
    "word_raw_assumed": {"en": "raw (assumed)", "fr": "non gradée (hypothèse)", "es": "sin gradear (supuesto)",
                         "it": "non gradata (ipotesi)"},
    "condition_unknown": {"en": "condition unknown", "fr": "état inconnu", "es": "estado desconocido",
                          "it": "condizione sconosciuta"},
    "names_many": {
        "en": "({count} different cards carry this code)",
        "fr": "({count} cartes différentes portent ce code)",
        "es": "({count} cartas distintas llevan este código)",
        "it": "({count} carte diverse portano questo codice)",
    },
    "name_missing": {
        "en": "(name not in the card list)",
        "fr": "(nom absent de la liste des cartes)",
        "es": "(nombre ausente de la lista de cartas)",
        "it": "(nome assente dall'elenco delle carte)",
    },
    "page_fact": {"en": "page {slug}", "fr": "page {slug}", "es": "página {slug}", "it": "pagina {slug}"},
    "you_said": {
        "en": "You said: {facts}.",
        "fr": "Vous avez dit : {facts}.",
        "es": "Dijiste: {facts}.",
        "it": "Hai detto: {facts}.",
    },
    "note_no_set_tcg": {
        "en": 'No TCGplayer printing carries the set "{set}".',
        "fr": 'Aucune impression TCGplayer ne porte le set "{set}".',
        "es": 'Ninguna impresión de TCGplayer lleva el set "{set}".',
        "it": 'Nessuna stampa TCGplayer porta il set "{set}".',
    },
    "note_longer": {
        "en": 'No TCGplayer printing is named "{art}" alone: the candidates are the printings whose name holds '
              'these words and more.',
        "fr": 'Aucune impression TCGplayer ne s\'appelle "{art}" tout court : les candidates sont les impressions '
              'dont le nom contient ces mots et d\'autres.',
        "es": 'Ninguna impresión de TCGplayer se llama solo "{art}": las candidatas son las impresiones cuyo '
              'nombre contiene estas palabras y otras más.',
        "it": 'Nessuna stampa TCGplayer si chiama solo "{art}": le candidate sono le stampe il cui nome contiene '
              'queste parole e altre ancora.',
    },
    "note_no_words": {
        "en": 'No TCGplayer printing carries the words "{art}".',
        "fr": 'Aucune impression TCGplayer ne porte les mots "{art}".',
        "es": 'Ninguna impresión de TCGplayer lleva las palabras "{art}".',
        "it": 'Nessuna stampa TCGplayer porta le parole "{art}".',
    },
    "note_no_set_jp": {
        "en": 'No Cardmarket Japanese printing carries the set "{set}". The Japanese printings of {code} are '
              'in: {sets}.',
        "fr": 'Aucune impression japonaise Cardmarket ne porte le set "{set}". Les impressions japonaises de '
              '{code} sont dans : {sets}.',
        "es": 'Ninguna impresión japonesa de Cardmarket lleva el set "{set}". Las impresiones japonesas de '
              '{code} están en: {sets}.',
        "it": 'Nessuna stampa giapponese di Cardmarket porta il set "{set}". Le stampe giapponesi di {code} '
              'sono in: {sets}.',
    },
    "promo_expansion": {"en": "a promo expansion", "fr": "une extension promo", "es": "una expansión promo",
                        "it": "un'espansione promo"},
    "list_unreadable": {
        "en": "The card list could not be read: {problem}.",
        "fr": "La liste des cartes n'a pas pu être lue : {problem}.",
        "es": "No se pudo leer la lista de cartas: {problem}.",
        "it": "Non è stato possibile leggere l'elenco delle carte: {problem}.",
    },
    "code_not_listed": {
        "en": "This code is not in the card list.",
        "fr": "Ce code n'est pas dans la liste des cartes.",
        "es": "Este código no está en la lista de cartas.",
        "it": "Questo codice non è nell'elenco delle carte.",
    },
    "versions_one": {
        "en": "{count} version of this code in the card list.",
        "fr": "{count} version de ce code dans la liste des cartes.",
        "es": "{count} versión de este código en la lista de cartas.",
        "it": "{count} versione di questo codice nell'elenco delle carte.",
    },
    "versions_many": {
        "en": "{count} versions of this code in the card list.",
        "fr": "{count} versions de ce code dans la liste des cartes.",
        "es": "{count} versiones de este código en la lista de cartas.",
        "it": "{count} versioni di questo codice nell'elenco delle carte.",
    },
    "lookalikes_no_data": {
        "en": "Look-alikes: no data.",
        "fr": "À ne pas confondre : pas de données.",
        "es": "No confundir con: sin datos.",
        "it": "Da non confondere: nessun dato.",
    },
    "lookalike_graded": {
        "en": "Look-alike: the {variant} of {group}.",
        "fr": "À ne pas confondre : la version {variant} de {group}.",
        "es": "No confundir con: la versión {variant} de {group}.",
        "it": "Da non confondere: la versione {variant} di {group}.",
    },
    "lookalike_low": {
        "en": "Look-alike: the {variant} of {group} (no recent sales on TCGplayer, lowest asking price {amount}, "
              "{data}).",
        "fr": "À ne pas confondre : la version {variant} de {group} (aucune vente récente sur TCGplayer, prix "
              "demandé le plus bas {amount}, {data}).",
        "es": "No confundir con: la versión {variant} de {group} (sin ventas recientes en TCGplayer, precio "
              "pedido más bajo {amount}, {data}).",
        "it": "Da non confondere: la versione {variant} di {group} (nessuna vendita recente su TCGplayer, prezzo "
              "richiesto più basso {amount}, {data}).",
    },
    "lookalike_none": {
        "en": "Look-alike: the {variant} of {group} (no recent sales on TCGplayer, {data}).",
        "fr": "À ne pas confondre : la version {variant} de {group} (aucune vente récente sur TCGplayer, {data}).",
        "es": "No confundir con: la versión {variant} de {group} (sin ventas recientes en TCGplayer, {data}).",
        "it": "Da non confondere: la versione {variant} di {group} (nessuna vendita recente su TCGplayer, {data}).",
    },
    "lookalike_market": {
        "en": "Look-alike: the {variant} of {group} ({amount}, TCGplayer market price, {data}).",
        "fr": "À ne pas confondre : la version {variant} de {group} ({amount}, prix du marché TCGplayer, {data}).",
        "es": "No confundir con: la versión {variant} de {group} ({amount}, precio de mercado de TCGplayer, "
              "{data}).",
        "it": "Da non confondere: la versione {variant} di {group} ({amount}, prezzo di mercato TCGplayer, "
              "{data}).",
    },
    "pages_to_compare": {
        "en": "Pages to compare ({set}):",
        "fr": "Pages à comparer ({set}) :",
        "es": "Páginas para comparar ({set}):",
        "it": "Pagine da confrontare ({set}):",
    },
    "page_line": {"en": "Page: {url}", "fr": "Page : {url}", "es": "Página: {url}", "it": "Pagina: {url}"},
    # ---- part 2 ----------------------------------------------------------
    "data_of": {"en": "data {day}", "fr": "données du {day}", "es": "datos del {day}", "it": "dati del {day}"},
    "data_unknown": {"en": "data unknown", "fr": "date des données inconnue", "es": "fecha de los datos desconocida",
                     "it": "data dei dati sconosciuta"},
    "data_span": {
        "en": "data {first} to {last}",
        "fr": "données du {first} au {last}",
        "es": "datos del {first} al {last}",
        "it": "dati dal {first} al {last}",
    },
    "old_data": {"en": ", old data", "fr": ", données anciennes", "es": ", datos antiguos", "it": ", dati vecchi"},
    "for_reference": {"en": ", for reference", "fr": ", pour information", "es": ", como referencia",
                      "it": ", come riferimento"},
    "tcg_no_sales": {
        "en": "no recent sales   TCGplayer market price, {name}, {data}",
        "fr": "aucune vente récente   prix du marché TCGplayer, {name}, {data}",
        "es": "sin ventas recientes   precio de mercado de TCGplayer, {name}, {data}",
        "it": "nessuna vendita recente   prezzo di mercato TCGplayer, {name}, {data}",
    },
    "tcg_market": {
        "en": "{amount}   TCGplayer market price = recent sales average, {name}, {data}",
        "fr": "{amount}   prix du marché TCGplayer = moyenne des ventes récentes, {name}, {data}",
        "es": "{amount}   precio de mercado de TCGplayer = media de las ventas recientes, {name}, {data}",
        "it": "{amount}   prezzo di mercato TCGplayer = media delle vendite recenti, {name}, {data}",
    },
    "cm_no_sales": {
        "en": "no recent sales   Cardmarket trend, {name}, {data}",
        "fr": "aucune vente récente   tendance Cardmarket, {name}, {data}",
        "es": "sin ventas recientes   tendencia de Cardmarket, {name}, {data}",
        "it": "nessuna vendita recente   tendenza Cardmarket, {name}, {data}",
    },
    "cm_trend": {
        "en": "{amount}   Cardmarket trend ({avg7}, {avg30}), {name}, {data}",
        "fr": "{amount}   tendance Cardmarket ({avg7}, {avg30}), {name}, {data}",
        "es": "{amount}   tendencia de Cardmarket ({avg7}, {avg30}), {name}, {data}",
        "it": "{amount}   tendenza Cardmarket ({avg7}, {avg30}), {name}, {data}",
    },
    "cm_trend_plain": {
        "en": "{amount}   Cardmarket trend, {name}, {data}",
        "fr": "{amount}   tendance Cardmarket, {name}, {data}",
        "es": "{amount}   tendencia de Cardmarket, {name}, {data}",
        "it": "{amount}   tendenza Cardmarket, {name}, {data}",
    },
    "avg": {"en": "{field} {amount}", "fr": "{field} {amount}", "es": "{field} {amount}", "it": "{field} {amount}"},
    "avg_none": {"en": "no {field}", "fr": "pas d'{field}", "es": "sin {field}", "it": "nessun {field}"},
    "label_printing": {
        "en": 'printing "{variant}" of {group}',
        "fr": 'impression "{variant}" de {group}',
        "es": 'impresión "{variant}" de {group}',
        "it": 'stampa "{variant}" di {group}',
    },
    "label_candidate": {
        "en": 'candidate "{variant}" of {group}',
        "fr": 'candidate "{variant}" de {group}',
        "es": 'candidata "{variant}" de {group}',
        "it": 'candidata "{variant}" di {group}',
    },
    "label_en_candidate": {
        "en": 'English candidate "{variant}" of {group}',
        "fr": 'candidate en anglais "{variant}" de {group}',
        "es": 'candidata en inglés "{variant}" de {group}',
        "it": 'candidata in inglese "{variant}" di {group}',
    },
    "rank": {
        "en": "printing {position} of {count} paired by rank",
        "fr": "impression {position} sur {count} associée par rang",
        "es": "impresión {position} de {count} emparejada por rango",
        "it": "stampa {position} di {count} abbinata per rango",
    },
    "jp_printing": {
        "en": "Japanese printing {position} of {count} of {set}",
        "fr": "impression japonaise {position} sur {count} de {set}",
        "es": "impresión japonesa {position} de {count} de {set}",
        "it": "stampa giapponese {position} di {count} di {set}",
    },
    "jp_candidate": {
        "en": "Japanese candidate, printing {position} of {count} of {set}",
        "fr": "candidate en japonais, impression {position} sur {count} de {set}",
        "es": "candidata en japonés, impresión {position} de {count} de {set}",
        "it": "candidata in giapponese, stampa {position} di {count} di {set}",
    },
    "not_matched": {
        "en": ", not matched to an art by the tool",
        "fr": ", non rattachée à une illustration par l'outil",
        "es": ", la herramienta no la asocia a una ilustración",
        "it": ", non abbinata a un'illustrazione dallo strumento",
    },
    "japanese_side": {
        "en": "Japanese: {line}",
        "fr": "En japonais : {line}",
        "es": "En japonés: {line}",
        "it": "In giapponese: {line}",
    },
    "raw_copy": {
        "en": "Raw copy, not the price of the slab: {line}",
        "fr": "Exemplaire non gradé, pas le prix du slab : {line}",
        "es": "Copia sin gradear, no es el precio del slab: {line}",
        "it": "Copia non gradata, non è il prezzo dello slab: {line}",
    },
    "ladder_span": {
        "en": "{market}: {low} ({low_label}) to {high} ({high_label}), {count} printings: no single price "
              "({kind}, {data}{old})",
        "fr": "{market} : {low} ({low_label}) à {high} ({high_label}), {count} impressions : pas de prix unique "
              "({kind}, {data}{old})",
        "es": "{market}: de {low} ({low_label}) a {high} ({high_label}), {count} impresiones: no hay un precio "
              "único ({kind}, {data}{old})",
        "it": "{market}: da {low} ({low_label}) a {high} ({high_label}), {count} stampe: nessun prezzo unico "
              "({kind}, {data}{old})",
    },
    "kind_market": {"en": "market prices", "fr": "prix du marché", "es": "precios de mercado",
                    "it": "prezzi di mercato"},
    "kind_trend": {"en": "trend prices", "fr": "prix de tendance", "es": "precios de tendencia",
                   "it": "prezzi di tendenza"},
    "ladder_cm_label": {
        "en": "expansion {expansion} printing {position} of {count}",
        "fr": "extension {expansion} impression {position} sur {count}",
        "es": "expansión {expansion} impresión {position} de {count}",
        "it": "espansione {expansion} stampa {position} di {count}",
    },
    "cm_unknown_market": {
        "en": "Cardmarket language unknown",
        "fr": "Cardmarket langue inconnue",
        "es": "Cardmarket idioma desconocido",
        "it": "Cardmarket lingua sconosciuta",
    },
    "sales_not_checked": {
        "en": "Last sales: not checked yet",
        "fr": "Dernières ventes : pas encore vérifiées",
        "es": "Últimas ventas: aún sin comprobar",
        "it": "Ultime vendite: non ancora verificate",
    },
    "sales_usable": {
        "en": "Last sales: {median}, {count} sales from {oldest} to {newest}, user-supplied",
        "fr": "Dernières ventes : {median}, {count} ventes du {oldest} au {newest}, fournies par vous",
        "es": "Últimas ventas: {median}, {count} ventas del {oldest} al {newest}, aportadas por ti",
        "it": "Ultime vendite: {median}, {count} vendite dal {oldest} al {newest}, fornite da te",
    },
    "sales_thin": {
        "en": "Last sales: {low} to {high}, {count} sales: thin market, no price",
        "fr": "Dernières ventes : {low} à {high}, {count} ventes : marché trop mince, pas de prix",
        "es": "Últimas ventas: de {low} a {high}, {count} ventas: mercado escaso, sin precio",
        "it": "Ultime vendite: da {low} a {high}, {count} vendite: mercato scarso, nessun prezzo",
    },
    "sales_wide": {
        "en": "Last sales: {low} to {high}: check first",
        "fr": "Dernières ventes : {low} à {high} : à vérifier d'abord",
        "es": "Últimas ventas: de {low} a {high}: compruébalas primero",
        "it": "Ultime vendite: da {low} a {high}: da verificare prima",
    },
    "sales_undated": {
        "en": "Last sales: dates missing, no price yet",
        "fr": "Dernières ventes : dates manquantes, pas encore de prix",
        "es": "Últimas ventas: faltan las fechas, todavía sin precio",
        "it": "Ultime vendite: date mancanti, ancora nessun prezzo",
    },
    "sales_sealed": {
        "en": "Last sales: no data: the link builder covers single cards",
        "fr": "Dernières ventes : pas de données : le générateur de liens ne couvre que les cartes à l'unité",
        "es": "Últimas ventas: sin datos: el generador de enlaces solo cubre cartas sueltas",
        "it": "Ultime vendite: nessun dato: il generatore di link copre solo le carte singole",
    },
    # ---- part 3 ----------------------------------------------------------
    "no_cheapest": {
        "en": "not settled: no cheapest yet",
        "fr": "non tranché : pas encore de prix le plus bas",
        "es": "sin decidir: todavía no hay precio más bajo",
        "it": "non deciso: ancora nessun prezzo più basso",
    },
    "open_links": {
        "en": "not checked yet: open the links",
        "fr": "pas encore vérifié : ouvrez les liens",
        "es": "aún sin comprobar: abre los enlaces",
        "it": "non ancora verificato: apri i link",
    },
    "open_cm": {
        "en": "not checked yet: open the Cardmarket link",
        "fr": "pas encore vérifié : ouvrez le lien Cardmarket",
        "es": "aún sin comprobar: abre el enlace de Cardmarket",
        "it": "non ancora verificato: apri il link di Cardmarket",
    },
    "no_reference": {"en": "no reference yet", "fr": "pas encore de référence", "es": "todavía no hay referencia",
                     "it": "ancora nessun riferimento"},
    "median_reference": {
        "en": "the reference is the median of the last sales in part 2",
        "fr": "la référence est la médiane des dernières ventes de la partie 2",
        "es": "la referencia es la mediana de las últimas ventas de la parte 2",
        "it": "il riferimento è la mediana delle ultime vendite della parte 2",
    },
    "shipping": {
        "en": ", before shipping and import costs",
        "fr": ", avant frais de port et d'importation",
        "es": ", antes de los gastos de envío e importación",
        "it": ", prima delle spese di spedizione e di importazione",
    },
    "no_copy_listed": {
        "en": "no data: no copy listed on TCGplayer in the file, {data}{old}{ending}",
        "fr": "pas de données : aucun exemplaire en vente sur TCGplayer dans le fichier, {data}{old}{ending}",
        "es": "sin datos: ninguna copia a la venta en TCGplayer en el archivo, {data}{old}{ending}",
        "it": "nessun dato: nessuna copia in vendita su TCGplayer nel file, {data}{old}{ending}",
    },
    "asking": {
        "en": "{amount} on TCGplayer, an asking price, {data}{old}",
        "fr": "{amount} sur TCGplayer, un prix demandé, {data}{old}",
        "es": "{amount} en TCGplayer, un precio pedido, {data}{old}",
        "it": "{amount} su TCGplayer, un prezzo richiesto, {data}{old}",
    },
    "asking_named": {
        "en": "{amount} on TCGplayer, an asking price, {name}, {data}{old}{ending}",
        "fr": "{amount} sur TCGplayer, un prix demandé, {name}, {data}{old}{ending}",
        "es": "{amount} en TCGplayer, un precio pedido, {name}, {data}{old}{ending}",
        "it": "{amount} su TCGplayer, un prezzo richiesto, {name}, {data}{old}{ending}",
    },
    "gap_under": {
        "en": "{pct}% under the {amount} of part 2",
        "fr": "{pct} % sous les {amount} de la partie 2",
        "es": "{pct}% por debajo de los {amount} de la parte 2",
        "it": "{pct}% sotto i {amount} della parte 2",
    },
    "gap_over": {
        "en": "{pct}% over the {amount} of part 2",
        "fr": "{pct} % au-dessus des {amount} de la partie 2",
        "es": "{pct}% por encima de los {amount} de la parte 2",
        "it": "{pct}% sopra i {amount} della parte 2",
    },
    # ---- links -----------------------------------------------------------
    "links_none": {
        "en": "none: nothing left to open for this request",
        "fr": "aucun : plus rien à ouvrir pour cette demande",
        "es": "ninguno: no queda nada que abrir para esta petición",
        "it": "nessuno: non resta nulla da aprire per questa richiesta",
    },
    "links_no_code": {
        "en": "none yet: the code comes first",
        "fr": "aucun pour l'instant : le code d'abord",
        "es": "ninguno todavía: primero el código",
        "it": "ancora nessuno: prima il codice",
    },
    "links_sealed": {
        "en": "none: the link builder covers single cards",
        "fr": "aucun : le générateur de liens ne couvre que les cartes à l'unité",
        "es": "ninguno: el generador de enlaces solo cubre cartas sueltas",
        "it": "nessuno: il generatore di link copre solo le carte singole",
    },
    # ---- next ------------------------------------------------------------
    "next_both": {
        "en": "Which page above shows your card, and is it English or Japanese?",
        "fr": "Quelle page ci-dessus montre votre carte, et est-elle en anglais ou en japonais ?",
        "es": "¿Qué página de arriba muestra tu carta, y está en inglés o en japonés?",
        "it": "Quale pagina qui sopra mostra la tua carta, ed è in inglese o in giapponese?",
    },
    "next_version": {
        "en": "Which page above shows your card? Compare the picture, then tell me the set and the art.",
        "fr": "Quelle page ci-dessus montre votre carte ? Comparez l'image, puis donnez-moi le set et "
              "l'illustration.",
        "es": "¿Qué página de arriba muestra tu carta? Compara la imagen y luego dime el set y la ilustración.",
        "it": "Quale pagina qui sopra mostra la tua carta? Confronta l'immagine, poi dimmi il set e "
              "l'illustrazione.",
    },
    "next_art": {
        "en": "Which art is your copy: {arts}?",
        "fr": "Quelle illustration a votre exemplaire : {arts} ?",
        "es": "¿Qué ilustración tiene tu copia: {arts}?",
        "it": "Quale illustrazione ha la tua copia: {arts}?",
    },
    "word_or": {"en": "or", "fr": "ou", "es": "o", "it": "o"},
    "next_art_words": {
        "en": "Which art is your copy? Name it as the seller or the slab label does, for example alternate art "
              "or manga.",
        "fr": "Quelle illustration a votre exemplaire ? Nommez-la comme le vendeur ou l'étiquette du slab, par "
              "exemple alternate art ou manga.",
        "es": "¿Qué ilustración tiene tu copia? Nómbrala como el vendedor o la etiqueta del slab, por ejemplo "
              "alternate art o manga.",
        "it": "Quale illustrazione ha la tua copia? Indicala come il venditore o l'etichetta dello slab, per "
              "esempio alternate art o manga.",
    },
    "next_lang": {
        "en": "Is your card English or Japanese?",
        "fr": "Votre carte est-elle en anglais ou en japonais ?",
        "es": "¿Tu carta está en inglés o en japonés?",
        "it": "La tua carta è in inglese o in giapponese?",
    },
    "next_sales": {
        "en": "Open the links, then bring back 3 sales or more of this exact card, same language and grade, each "
              "with its date, in one currency.",
        "fr": "Ouvrez les liens, puis rapportez 3 ventes ou plus de cette carte exacte, même langue et même "
              "grade, chacune avec sa date, dans une seule devise.",
        "es": "Abre los enlaces y trae 3 ventas o más de esta carta exacta, mismo idioma y mismo grado, cada "
              "una con su fecha, en una sola moneda.",
        "it": "Apri i link, poi riporta 3 vendite o più di questa carta esatta, stessa lingua e stesso voto, "
              "ognuna con la sua data, in una sola valuta.",
    },
    "next_thin": {
        "en": "Fewer than 3 recent sales is a thin market: bring more sales if the sites show any.",
        "fr": "Moins de 3 ventes récentes, c'est un marché trop mince : rapportez d'autres ventes si les sites "
              "en montrent.",
        "es": "Menos de 3 ventas recientes es un mercado escaso: trae más ventas si los sitios muestran alguna.",
        "it": "Meno di 3 vendite recenti è un mercato scarso: riporta altre vendite se i siti ne mostrano.",
    },
    "next_wide": {
        "en": "Check that every sale is this version, language and grade: they are too far apart to be one card.",
        "fr": "Vérifiez que chaque vente est bien cette version, cette langue et ce grade : elles sont trop "
              "éloignées pour être une seule carte.",
        "es": "Comprueba que cada venta sea esta versión, este idioma y este grado: están demasiado separadas "
              "para ser una sola carta.",
        "it": "Verifica che ogni vendita sia questa versione, questa lingua e questo voto: sono troppo distanti "
              "per essere una sola carta.",
    },
    "next_undated": {
        "en": "Give the date of each sale.",
        "fr": "Donnez la date de chaque vente.",
        "es": "Da la fecha de cada venta.",
        "it": "Dai la data di ogni vendita.",
    },
    "next_condition": {
        "en": "Tell me the condition of your copy: the prices of part 2 are for a clean one.",
        "fr": "Dites-moi l'état de votre exemplaire : les prix de la partie 2 valent pour un exemplaire propre.",
        "es": "Dime el estado de tu copia: los precios de la parte 2 son para una copia limpia.",
        "it": "Dimmi la condizione della tua copia: i prezzi della parte 2 valgono per una copia pulita.",
    },
    "next_deal": {
        "en": "Give me a listing or a price and I check the deal.",
        "fr": "Donnez-moi une annonce ou un prix et je vérifie l'affaire.",
        "es": "Dame un anuncio o un precio y reviso la compra.",
        "it": "Dammi un annuncio o un prezzo e verifico l'affare.",
    },
    "next_code": {
        "en": "Which code is printed on your card? It is in a corner of the card, for example OP05-119.",
        "fr": "Quel code est imprimé sur votre carte ? Il est dans un coin de la carte, par exemple OP05-119.",
        "es": "¿Qué código está impreso en tu carta? Está en una esquina de la carta, por ejemplo OP05-119.",
        "it": "Quale codice è stampato sulla tua carta? Si trova in un angolo della carta, per esempio OP05-119.",
    },
    "next_more_words": {
        "en": "Add the set or one more word of the name: {count} entries match.",
        "fr": "Ajoutez le set ou un mot de plus du nom : {count} entrées correspondent.",
        "es": "Añade el set o una palabra más del nombre: coinciden {count} entradas.",
        "it": "Aggiungi il set o un'altra parola del nome: corrispondono {count} voci.",
    },
    "next_sealed": {
        "en": "Which product and which language?",
        "fr": "Quel produit, et dans quelle langue ?",
        "es": "¿Qué producto y en qué idioma?",
        "it": "Quale prodotto e in quale lingua?",
    },
    "footer": {
        "en": "Card list of {date}. Estimate from public data, not financial advice. Nothing was bought, bid on, "
              "offered or listed.",
        "fr": "Liste des cartes : {date}. Estimation à partir de données publiques, pas un conseil financier. "
              "Rien n'a été acheté, enchéri, proposé ni mis en vente.",
        "es": "Lista de cartas: {date}. Estimación con datos públicos, no es un consejo financiero. No se ha "
              "comprado, pujado, ofrecido ni puesto a la venta nada.",
        "it": "Elenco delle carte: {date}. Stima da dati pubblici, non è un consiglio finanziario. Niente è "
              "stato comprato, puntato, offerto o messo in vendita.",
    },
    "unknown_date": {"en": "unknown date", "fr": "date inconnue", "es": "fecha desconocida",
                     "it": "data sconosciuta"},
    # ---- name ------------------------------------------------------------
    "preface_one_code": {
        "en": "One code carries this name in the card list.",
        "fr": "Un seul code porte ce nom dans la liste des cartes.",
        "es": "Un solo código lleva este nombre en la lista de cartas.",
        "it": "Un solo codice porta questo nome nell'elenco delle carte.",
    },
    "name_no_match": {
        "en": 'No card of the card list matches every word of "{query}".',
        "fr": 'Aucune carte de la liste des cartes ne correspond à tous les mots de "{query}".',
        "es": 'Ninguna carta de la lista de cartas coincide con todas las palabras de "{query}".',
        "it": 'Nessuna carta dell\'elenco delle carte corrisponde a tutte le parole di "{query}".',
    },
    "name_count": {
        "en": '{cards} of the card list match "{query}" ({modern} modern, {vintage} from before 2022), {entries} '
              'once versions are grouped.',
        "fr": 'Cartes de la liste qui correspondent à "{query}" : {cards} ({modern} du jeu moderne, {vintage} '
              'd\'avant 2022), {entries} une fois les versions regroupées.',
        "es": 'Cartas de la lista que coinciden con "{query}": {cards} ({modern} del juego moderno, {vintage} '
              'de antes de 2022), {entries} al agrupar las versiones.',
        "it": 'Carte dell\'elenco che corrispondono a "{query}": {cards} ({modern} del gioco moderno, {vintage} '
              'di prima del 2022), {entries} raggruppando le versioni.',
    },
    "cards_one": {"en": "{count} card", "fr": "{count} carte", "es": "{count} carta", "it": "{count} carta"},
    "cards_many": {"en": "{count} cards", "fr": "{count} cartes", "es": "{count} cartas", "it": "{count} carte"},
    "entries_one": {"en": "{count} entry", "fr": "{count} entrée", "es": "{count} entrada", "it": "{count} voce"},
    "entries_many": {"en": "{count} entries", "fr": "{count} entrées", "es": "{count} entradas",
                     "it": "{count} voci"},
    "no_name": {"en": "(no name)", "fr": "(sans nom)", "es": "(sin nombre)", "it": "(senza nome)"},
    "price_no_code": {
        "en": "not settled: no code yet",
        "fr": "non tranché : pas encore de code",
        "es": "sin decidir: todavía no hay código",
        "it": "non deciso: ancora nessun codice",
    },
    # ---- sealed ----------------------------------------------------------
    "sealed_one": {
        "en": "{set} {product}, {lang}, sealed",
        "fr": "{set} {product}, {lang}, produit scellé",
        "es": "{set} {product}, {lang}, producto sellado",
        "it": "{set} {product}, {lang}, prodotto sigillato",
    },
    "sealed_many": {
        "en": "{set} sealed products",
        "fr": "{set}, produits scellés",
        "es": "{set}, productos sellados",
        "it": "{set}, prodotti sigillati",
    },
    "sealed_no_lang_product": {
        "en": "no {lang} product of {set} in the files",
        "fr": "aucun produit {lang} de {set} dans les fichiers",
        "es": "ningún producto {lang} de {set} en los archivos",
        "it": "nessun prodotto {lang} di {set} nei file",
    },
    "sealed_no_jp_asking": {
        "en": "no data: the price files hold no asking price for a Japanese product",
        "fr": "pas de données : les fichiers de prix n'ont aucun prix demandé pour un produit japonais",
        "es": "sin datos: los archivos de precios no tienen ningún precio pedido para un producto japonés",
        "it": "nessun dato: i file dei prezzi non hanno alcun prezzo richiesto per un prodotto giapponese",
    },
    "sealed_no_tcg_row": {
        "en": "no data: no TCGplayer row for this product",
        "fr": "pas de données : aucune ligne TCGplayer pour ce produit",
        "es": "sin datos: ninguna línea de TCGplayer para este producto",
        "it": "nessun dato: nessuna riga TCGplayer per questo prodotto",
    },
    "sealed_not_product": {
        "en": 'No sealed product of {set} is a "{product}" in the files.',
        "fr": 'Aucun produit scellé de {set} n\'est un "{product}" dans les fichiers.',
        "es": 'Ningún producto sellado de {set} es un "{product}" en los archivos.',
        "it": 'Nessun prodotto sigillato di {set} è un "{product}" nei file.',
    },
    "sealed_none": {
        "en": "no sealed product of {set} in the files",
        "fr": "aucun produit scellé de {set} dans les fichiers",
        "es": "ningún producto sellado de {set} en los archivos",
        "it": "nessun prodotto sigillato di {set} nei file",
    },
    "product_tag": {
        "en": ", {lang} product",
        "fr": ", produit {lang}",
        "es": ", producto {lang}",
        "it": ", prodotto {lang}",
    },
    "product_tag_unknown": {
        "en": ", language unknown product",
        "fr": ", produit de langue inconnue",
        "es": ", producto de idioma desconocido",
        "it": ", prodotto di lingua sconosciuta",
    },
    # ---- the flags of prices.py (see FLAG_PATTERNS) ----------------------
    "flag_no_price_row": {
        "en": "no price row: nothing listed or sold recently",
        "fr": "pas de ligne de prix : rien en vente ni vendu récemment",
        "es": "sin línea de precio: nada a la venta ni vendido hace poco",
        "it": "nessuna riga di prezzo: niente in vendita né venduto di recente",
    },
    "flag_low_is_ask": {
        "en": "no recent sales: the low is an asking price, not a sale",
        "fr": "aucune vente récente : le prix bas est un prix demandé, pas une vente",
        "es": "sin ventas recientes: el precio bajo es un precio pedido, no una venta",
        "it": "nessuna vendita recente: il prezzo basso è un prezzo richiesto, non una vendita",
    },
    "flag_ask_above": {
        "en": "lowest ask is {pct}% above market: few copies listed",
        "fr": "le prix demandé le plus bas est {pct} % au-dessus du marché : peu d'exemplaires en vente",
        "es": "el precio pedido más bajo está un {pct}% por encima del mercado: pocas copias a la venta",
        "it": "il prezzo richiesto più basso è del {pct}% sopra il mercato: poche copie in vendita",
    },
    "flag_ask_far_below": {
        "en": "lowest ask is far below market: check the condition or a wrong listing",
        "fr": "le prix demandé le plus bas est très en dessous du marché : vérifiez l'état, ou une annonce "
              "erronée",
        "es": "el precio pedido más bajo está muy por debajo del mercado: revisa el estado o un anuncio erróneo",
        "it": "il prezzo richiesto più basso è molto sotto il mercato: verifica la condizione o un annuncio "
              "sbagliato",
    },
    "flag_no_trend": {
        "en": "no trend price: no usable sales data",
        "fr": "pas de prix de tendance : aucune donnée de vente utilisable",
        "es": "sin precio de tendencia: ningún dato de ventas utilizable",
        "it": "nessun prezzo di tendenza: nessun dato di vendita utilizzabile",
    },
    "flag_no_avg7": {
        "en": "no 7-day average: few or no sales this week",
        "fr": "pas de moyenne sur 7 jours : peu ou pas de ventes cette semaine",
        "es": "sin media de 7 días: pocas o ninguna venta esta semana",
        "it": "nessuna media a 7 giorni: poche o nessuna vendita questa settimana",
    },
    "flag_avg_differ": {
        "en": "avg7 and avg30 differ by {pct}%: moving or thin market",
        "fr": "avg7 et avg30 diffèrent de {pct} % : marché qui bouge ou trop mince",
        "es": "avg7 y avg30 difieren un {pct}%: mercado en movimiento o escaso",
        "it": "avg7 e avg30 differiscono del {pct}%: mercato in movimento o scarso",
    },
    "flag_cm_ask_above": {
        "en": "lowest ask {amount} is above trend: few copies listed",
        "fr": "le prix demandé le plus bas, {amount}, est au-dessus de la tendance : peu d'exemplaires en vente",
        "es": "el precio pedido más bajo, {amount}, está por encima de la tendencia: pocas copias a la venta",
        "it": "il prezzo richiesto più basso, {amount}, è sopra la tendenza: poche copie in vendita",
    },
    "flag_cm_ask_below": {
        "en": "lowest ask {amount} is far below trend: check the condition or a wrong listing",
        "fr": "le prix demandé le plus bas, {amount}, est très en dessous de la tendance : vérifiez l'état, ou "
              "une annonce erronée",
        "es": "el precio pedido más bajo, {amount}, está muy por debajo de la tendencia: revisa el estado o un "
              "anuncio erróneo",
        "it": "il prezzo richiesto più basso, {amount}, è molto sotto la tendenza: verifica la condizione o un "
              "annuncio sbagliato",
    },
}

# The flags prices.py writes on a row, read back into the table. A flag that matches none of these
# stays as prices.py wrote it.
_AMOUNT_RE = r"(?P<amount>\d{1,3}(?:,\d{3})*(?:\.\d+)? [A-Z]{3})"
FLAG_PATTERNS = [
    (re.compile(r"^no price row: nothing listed or sold recently$"), "flag_no_price_row"),
    (re.compile(r"^no recent sales: the low is an asking price, not a sale$"), "flag_low_is_ask"),
    (re.compile(r"^lowest ask is (?P<pct>-?\d+)% above market: few copies listed$"), "flag_ask_above"),
    (re.compile(r"^lowest ask is far below market: check the condition or a wrong listing$"), "flag_ask_far_below"),
    (re.compile(r"^no trend price: no usable sales data$"), "flag_no_trend"),
    (re.compile(r"^no 7-day average: few or no sales this week$"), "flag_no_avg7"),
    (re.compile(r"^avg7 and avg30 differ by (?P<pct>-?\d+)%: moving or thin market$"), "flag_avg_differ"),
    (re.compile(r"^lowest ask " + _AMOUNT_RE + r" is above trend: few copies listed$"), "flag_cm_ask_above"),
    (re.compile(r"^lowest ask " + _AMOUNT_RE + r" is far below trend: check the condition or a wrong listing$"),
     "flag_cm_ask_below"),
]
CM_LADDER_LABEL = re.compile(r"^expansion (?P<expansion>\S+) printing (?P<position>\d+) of (?P<count>\d+)$")

LANG_KEYS = {"en": "lang_en", "jp": "lang_jp", "chinese": "lang_chinese", "korean": "lang_korean",
             "french": "lang_french", "thai": "lang_thai", "other": "lang_other",
             "simplified chinese": "lang_simplified_chinese", "traditional chinese": "lang_traditional_chinese"}


def site_url(url, lang):
    """A Bountypedia page in the reply language: the site has the same page in en, fr, es and it."""
    if lang in ("fr", "es", "it") and url.startswith("https://bountypedia.com/en/"):
        return "https://bountypedia.com/{}/".format(lang) + url[len("https://bountypedia.com/en/"):]
    return url


class Words(object):
    """The fixed sentences of the block in one reply language: words("next_lang"), words("no_data", reason=...)."""

    def __init__(self, lang="en"):
        self.lang = lang if lang in REPLY_LANGS else "en"

    def __call__(self, key, **values):
        return TEXT[key][self.lang].format(**values)

    def data(self, day):
        """'data 2026-12-20', or 'data unknown' when the date of the file is not known."""
        if not day or day == "unknown":
            return self("data_unknown")
        return self("data_of", day=day)

    def days(self, days):
        if len(days) == 1:
            return self.data(days[0])
        return self("data_span", first=days[0], last=days[-1])

    def language(self, code):
        key = LANG_KEYS.get(code)
        return self(key) if key else code

    def flag(self, text):
        for pattern, key in FLAG_PATTERNS:
            m = pattern.match(text)
            if m:
                return self(key, **m.groupdict())
        return text

    def flags(self, flags):
        return [self.flag(f) for f in flags]

    def ladder_label(self, text):
        m = CM_LADDER_LABEL.match(text or "")
        return self("ladder_cm_label", **m.groupdict()) if m else text

    def market(self, name):
        return self("cm_unknown_market") if name == "Cardmarket language unknown" else name


EN = Words("en")
NO_NETWORK = EN("no_network")
GRADED_NO_DATA = EN("graded_no_data")
OTHER_NO_DATA = EN("other_no_data")
VINTAGE_NO_DATA = EN("vintage_no_data")
JP_NO_SET = EN("jp_no_set")
JP_NO_ART = EN("jp_no_art")
NOT_PAIRED = EN("not_paired")
NO_CHEAPEST = EN("no_cheapest")
OPEN_LINKS = EN("open_links")
OPEN_CM = EN("open_cm")
NO_REFERENCE = EN("no_reference")
MEDIAN_REFERENCE = EN("median_reference")
SHIPPING = EN("shipping")
FOR_REFERENCE = EN("for_reference")
OLD_DATA = EN("old_data")

NEXT_BOTH = EN("next_both")
NEXT_VERSION = EN("next_version")
NEXT_ART_WORDS = EN("next_art_words")
NEXT_LANG = EN("next_lang")
NEXT_SALES = EN("next_sales")
NEXT_THIN = EN("next_thin")
NEXT_WIDE = EN("next_wide")
NEXT_UNDATED = EN("next_undated")
NEXT_CONDITION = EN("next_condition")
NEXT_DEAL = EN("next_deal")
NEXT_CODE = EN("next_code")
NEXT_SEALED = EN("next_sealed")

WHY_KEYS = {"user": "why_user", "listing": "why_listing", "slab": "why_slab", "photo": "why_photo"}
WHY = dict((who, EN(key)) for who, key in WHY_KEYS.items())
WHY_ONE = EN("why_one")
WHY_SEALED = EN("why_sealed")

# The words people write for an art, and the variant name prices.py gives the TCGplayer row.
ART_SYNONYMS = {
    "alt art": "Alternate Art", "alternate art": "Alternate Art", "aa": "Alternate Art",
    "manga": "Manga", "manga rare": "Manga", "manga art": "Manga",
    "sp": "SP", "special": "SP",
    "sp gold": "SP Gold", "gold sp": "SP Gold",
    "wanted": "Wanted Poster", "wanted poster": "Wanted Poster",
    "base": "base", "regular": "base", "normal": "base",
    "reprint": "Reprint",
}

# Sealed products: the words people write, and the type prices.py gives the row.
PRODUCT_SYNONYMS = {
    "box": "booster box", "booster box": "booster box", "bb": "booster box",
    "booster display": "booster box", "display": "booster box",
    "case": "case", "box case": "case", "booster box case": "case", "carton": "case",
    "pack": "booster pack", "booster pack": "booster pack", "booster": "booster pack",
    "sleeved pack": "sleeved pack", "sleeved booster": "sleeved pack",
    "sleeved booster pack": "sleeved pack",
    "double pack": "double pack set", "double pack set": "double pack set",
    "deck": "deck", "starter deck": "deck",
}

# Cardmarket sells in the European Union, the EEA, the United Kingdom and Switzerland.
CARDMARKET_REGION = frozenset(
    "AT BE BG HR CY CZ DK EE FI FR DE GR EL HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE "
    "IS LI NO GB UK CH".split())

# ISO 3166-1 alpha-2: a --country that is not one of these is refused, never read as "abroad".
ISO_COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT
BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH
ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT
HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS
LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI
NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG
SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG
UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())
COUNTRY_ALIASES = {"UK": "GB", "EL": "GR"}  # the codes the EU itself uses for these two

LANG_NAMES = dict((code, EN(key)) for code, key in LANG_KEYS.items())

STATED = "Stated by the user, a listing, a photo or a slab label: leave it out when nobody stated it."


class UsageError(Exception):
    """A usage error: one plain line and exit code 2."""


class HelpWanted(Exception):
    """--help: the text to print, exit code 0."""


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def norm_set(text):
    """A set as typed, compared after removing case, hyphens and spaces: 'op-05' -> 'OP05'."""
    return re.sub(r"[\s_\-]+", "", str(text or "")).upper()


def show_set(code):
    """'OP05' -> 'OP-05', as the card list writes a set. Anything else is kept."""
    m = re.match(r"^([A-Z]{2,4})(\d{2})$", code or "")
    return "{}-{}".format(m.group(1), m.group(2)) if m else (code or "")


def amount(d, cur):
    """An amount as the price tools print it: '13,000.00 USD'."""
    return "{} {}".format(prices.money(d), cur)


def avg_text(name, d, words=EN):
    if d is None:
        return words("avg_none", field=name)
    return words("avg", field=name, amount=amount(d, "EUR"))


def as_date(text):
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def today_of(today=None):
    """Today, or the date in BOUNTY_TODAY (YYYY-MM-DD), the same variable as links.py and cardid.py."""
    if today is not None:
        return today
    raw = os.environ.get("BOUNTY_TODAY")
    if raw:
        day = as_date(raw)
        if day is not None:
            return day
    return dt.date.today()


def section(label, lines):
    """Labels at column 0, text at column 14, continuation lines indented 14 spaces."""
    out = []
    for i, text in enumerate(lines):
        out.append((label.ljust(COL) if i == 0 else " " * COL) + text)
    return out


def header(today):
    day = today.isoformat()
    return "THE BOUNTY" + " " * max(1, HEADER_WIDTH - len("THE BOUNTY") - len(day)) + day


def first_sentence(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return re.split(r"(?<=[A-Za-z)])\.\s", text)[0].rstrip(".")


def reason_of(err, host, words=EN):
    """The reason printed after 'no data: ' when a source could not be read. Another problem keeps the
    words of the tool that raised it."""
    if isinstance(err, prices.NoNetwork):
        return words("host_unreachable", host=host)
    if isinstance(err, prices.CacheMiss):
        return words("host_not_cached", host=host)
    return first_sentence(err) or err.__class__.__name__


def art_key(text):
    """Art words compared after removing case, hyphens and extra spaces: 'Gold-Stamped' = 'gold stamped'."""
    return re.sub(r"[\s\-_]+", " ", (text or "").lower()).strip()


def art_target(words):
    """The variant name the user's art words stand for: 'alt-art' -> 'Alternate Art'."""
    key = art_key(words)
    return ART_SYNONYMS.get(key, key)


def longer_name(variant, target):
    """True when a variant holds the target words whole and says more: "SP Gold" for "SP",
    "Alternate Art + Gold-Stamped Signature" or "Super Alternate Art" for "Alternate Art". The
    words never name such a row (equality only), but they fit it: it is a candidate or a
    look-alike, never left out."""
    v, t = art_key(variant), art_key(target)
    if not t or v == t:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", v) is not None


def variant_name(row):
    name = row["variant"]
    if row.get("sub_count", 1) > 1 and row.get("sub_type"):
        name += " [{}]".format(row["sub_type"])
    return name


def pick_language(text):
    try:
        return links.lang_value(text)
    except argparse.ArgumentTypeError as e:
        raise UsageError("--lang: {}".format(e))


def lang_kind(lang):
    if not lang:
        return None
    return lang if lang in ("en", "jp") else "other"


class Parser(argparse.ArgumentParser):
    """argparse with a one-line error and no exit."""

    def error(self, message):
        raise UsageError("{}. Run bounty.py --help for the flags.".format(message))


def reply_value(text):
    lang = (text or "").strip().lower()
    if lang not in REPLY_LANGS:
        raise argparse.ArgumentTypeError("use en, fr, es or it, not {!r}".format(text))
    return lang


def common_flags(p):
    p.add_argument("--reply", default="en", type=reply_value, metavar="en|fr|es|it",
                   help="the language the user writes in: the sentences of the block follow it. en (the "
                        "default), fr, es or it. Labels, amounts, dates, codes, names and addresses stay as they are")
    p.add_argument("--offline", action="store_true", help="read the price cache only, open no connection")
    p.add_argument("--json", action="store_true",
                   help="one JSON object: block (the text), label, candidates, pages, links, next, reply")
    p.add_argument("-h", "--help", action="store_true", help="show this help")


def card_parser():
    p = Parser(prog="bounty.py card", add_help=False, allow_abbrev=False,
               description="The block for one card. Every flag carries a fact. " + STATED)
    p.add_argument("code", nargs="?", help="the code printed on the card, for example OP05-119")
    p.add_argument("--set", help="the set of the copy, for example OP-05, op05 or PRB-01. " + STATED)
    p.add_argument("--art", help='the art or version words, for example "alternate art", "manga", '
                                 '"SP", "wanted poster", "base", "reprint". ' + STATED)
    p.add_argument("--lang", help="the language of the card: en, jp, chinese, korean, french, thai "
                                  "or other. " + STATED)
    p.add_argument("--grade", help='grader and grade of a graded card, for example "PSA 10". ' + STATED)
    p.add_argument("--raw", action="store_true",
                   help="the card is raw, not graded. With neither --grade nor --raw the block says "
                        "raw (assumed). " + STATED)
    p.add_argument("--condition", help="the condition of the copy, in the words given. " + STATED)
    p.add_argument("--page", help="the Bountypedia page (slug or address) the user says shows their "
                                  "copy. " + STATED)
    p.add_argument("--said-by", default="user", choices=("user", "listing", "photo", "slab"),
                   help="who named the printing: user (the default), listing, photo or slab. " + STATED)
    p.add_argument("--country", help="the user's country as an ISO code, for example US, FR or GB. "
                                     + STATED)
    p.add_argument("--sale", action="append",
                   help="one sale the user brought back, YYYY-MM-DD:amount. Repeat the flag, with "
                        "--currency. " + STATED)
    p.add_argument("--currency", help="the 3-letter currency of the --sale amounts, for example USD, "
                                      "EUR or JPY. " + STATED)
    p.add_argument("--buy", action="store_true",
                   help="the user asked where to buy or for the cheapest listing. " + STATED)
    p.add_argument("--grader", help="the grader of a slab: psa, cgc or bgs, with --cert. " + STATED)
    p.add_argument("--cert", help="the certificate number of a slab, with --grader. " + STATED)
    p.add_argument("--with-raw", action="store_true",
                   help="the user asked for the raw price next to a slab. " + STATED)
    common_flags(p)
    return p


def name_parser():
    p = Parser(prog="bounty.py name", add_help=False, allow_abbrev=False,
               description="The block when the user has no code yet: the codes that carry a name.")
    p.add_argument("words", nargs="*", help="the name as the user wrote it, for example shanks")
    p.add_argument("--set", help="the set of the copy, for example OP-09. " + STATED)
    common_flags(p)
    return p


def sealed_parser():
    p = Parser(prog="bounty.py sealed", add_help=False, allow_abbrev=False,
               description="The block for a sealed product: a box, a case, a pack.")
    p.add_argument("set", nargs="?", help="the set code, for example OP05")
    p.add_argument("--product", help='the product as named, for example "booster box", "case", '
                                     '"booster pack". ' + STATED)
    p.add_argument("--lang", help="en or jp, the language of the product. " + STATED)
    p.add_argument("--country", help="the user's country as an ISO code, for example US or FR. " + STATED)
    common_flags(p)
    return p


PARSERS = OrderedDict([("card", card_parser), ("name", name_parser), ("sealed", sealed_parser)])


def main_help():
    lines = [
        "usage: bounty.py card <code> [flags]      the block for one card",
        "       bounty.py <code> [flags]           the same",
        "       bounty.py name \"<words>\" [--set S] the block when the user has no code yet",
        "       bounty.py sealed <set> [--product \"<words>\"] [--lang en|jp] [--country C]",
        "",
        "The one command of the bounty skill. Pass what the user said as flags, then print the",
        "output as it is: it is the whole reply. Each flag carries a fact stated by the user, a",
        "listing, a photo or a slab label: leave it out when nobody stated it.",
        "Common flags: --reply en|fr|es|it (the language of the sentences, en by default),",
        "--offline (read the price cache only), --json, --help.",
        "bounty.py card --help, bounty.py name --help and bounty.py sealed --help list the flags.",
        "",
        "Exit codes: 0 a block was printed; 2 a usage error, in one line; 1 an unexpected problem.",
    ]
    return "\n".join(lines)


def parse_command(argv):
    """(command, options). A first argument that is not a command name is a code."""
    argv = list(argv)
    if not argv:
        raise UsageError("Give a card code, for example: bounty.py OP05-119. Run bounty.py --help "
                         "for the commands")
    if argv[0] in ("-h", "--help"):
        raise HelpWanted(main_help())
    command = argv[0] if argv[0] in PARSERS else "card"
    rest = argv[1:] if argv[0] in PARSERS else argv
    parser = PARSERS[command]()
    opts = parser.parse_args(rest)
    if opts.help:
        raise HelpWanted(parser.format_help())
    return command, opts


# --------------------------------------------------------------------------
# network: prices.Net with a memory of this run
# --------------------------------------------------------------------------
class BountyNet(prices.Net):
    """prices.Net (same cache, same pauses) that keeps each file it read during this run and the
    error of each host that failed, so that one blocked source leaves the other one readable."""

    def __init__(self, *args, **kwargs):
        prices.Net.__init__(self, *args, **kwargs)
        self.memo = {}
        self.failed = OrderedDict()

    def get(self, url, *args, **kwargs):
        if url in self.memo:
            return self.memo[url]
        try:
            result = prices.Net.get(self, url, *args, **kwargs)
        except prices.ToolError as e:
            self.failed.setdefault(urlparse(url).netloc, e)
            raise
        self.memo[url] = result
        return result


def make_net(offline):
    return BountyNet(offline=offline)


def read_card_prices(net, code):
    """gather() of prices.py for one code. A source that cannot be read leaves the other one.
    Returns (g or None, {'tcg': error, 'cm': error}, fx, units)."""
    errors = {}
    g = None
    try:
        g = prices.gather(net, code)
    except Exception as e:  # noqa: BLE001 - a source that fails never stops the block
        failed = getattr(net, "failed", {}) or {}
        if CM_HOST in failed and TCG_HOST not in failed:
            errors["cm"] = failed[CM_HOST]
            try:
                g = prices.gather(net, code, want_cm=False)
            except Exception as e2:  # noqa: BLE001
                errors["tcg"] = failed.get(TCG_HOST, e2)
        elif TCG_HOST in failed:
            errors["tcg"] = failed[TCG_HOST]
            try:
                g = prices.gather(net, code, want_tcg=False)
            except Exception as e2:  # noqa: BLE001
                errors["cm"] = failed.get(CM_HOST, e2)
        else:
            errors["tcg"] = errors["cm"] = e
    fx, units, fx_error = None, [], None
    if g is not None and g.get("tcg_rows") and g.get("cm_rows"):
        try:
            fx = prices.load_fx(net)
        except Exception as e:  # noqa: BLE001
            fx_error = e
        if fx is None and fx_error is None:  # load_fx gives None when the ECB file is not in the cache
            fx_error = "the ECB file is not in the cache"
        try:
            units = prices.build_units(g["tcg_rows"], g["cm_rows"], fx)[0]
        except Exception:  # noqa: BLE001
            units = []
    return g, errors, fx, units, fx_error


def load_updates():
    """updates.py from the same folder, or None when it is missing or broken."""
    try:
        import updates as module  # noqa: E402
        return module
    except KeyboardInterrupt:
        raise
    except BaseException:  # noqa: BLE001 - a missing or broken updates.py changes nothing, even a SystemExit
        return None


def update_text(updates_module, net):
    """updates.notice(state_dir), never raising. state_dir: the price cache folder this run reads,
    the folder `python updates.py` shows (updates.default_state_dir). No folder: no check."""
    module = updates_module if updates_module is not None else load_updates()
    if module is None:
        return None
    try:
        root = net.read_root() if hasattr(net, "read_root") else getattr(net, "root", None)
        if root is None:
            return None
        text = module.notice(str(root))
    except KeyboardInterrupt:
        raise
    except BaseException:  # noqa: BLE001 - a SystemExit from a broken module still prints the block
        return None
    if not isinstance(text, str) or not text.strip():
        return None
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------
# the card list
# --------------------------------------------------------------------------
def load_card_list():
    """(index or None, reason or None)."""
    try:
        return cardid.load_index(), None
    except Exception as e:  # noqa: BLE001
        return None, first_sentence(e) or e.__class__.__name__


def card_list_date(ix, words=EN):
    generated = ix.meta.get("generated") if ix is not None else None
    if not generated:
        return words("unknown_date")
    return str(generated)[:10]


def set_label(ix, set_key):
    """How a set of the card list is named in the block: 'OP-05', 'Anniversary Sets',
    'Hyper Battle > Promotional Cards'."""
    code = prices.index_set_code(set_key)
    if code:
        return show_set(code)
    info = (ix.sets.get(set_key) if ix is not None else None) or {}
    line = set_key.split("/")[0]
    linfo = (ix.lines.get(line) if ix is not None else None) or {}
    name = info.get("name") or set_key
    if linfo.get("era") == "vintage" and linfo.get("name"):
        return "{} > {}".format(linfo["name"], name)
    return name


def resolve_card(ix, typed, list_problem):
    """The card behind what was typed. Returns a dict: code, modern (bool), era, name, versions
    (cardid's descriptions, in the order of the card list). A text that is not a code is a usage
    error."""
    raw = (typed or "").strip()
    if not raw:
        raise UsageError("Give a card code, for example: bounty.py OP05-119")
    modern = None
    try:
        modern = prices.normalize_code(raw)[0]
    except Exception:  # noqa: BLE001 - not a code of the modern game
        modern = None
    versions, code = [], modern
    if ix is not None:
        res = cardid.lookup_code(ix, modern or raw)
        cards = list(res.get("cards") or [])
        match = res.get("match")
        if modern:
            versions = [c for c in cards if cardid.norm_code(c["code"]) == cardid.norm_code(modern)]
        elif match == "loose" and cards:
            near = []
            for c in cards:
                if c["code"] not in near:
                    near.append(c["code"])
            raise UsageError("No card has the code {} exactly as typed. Closest in the card list: {}. "
                             "Run again with the code printed on the card".format(raw, ", ".join(near[:5])))
        elif cards and match in ("exact", "read-as", "slug", "path"):
            code = cards[0]["code"]
            versions = [c for c in cards if cardid.norm_code(c["code"]) == cardid.norm_code(code)]
    if not code:
        if re.search(r"[A-Z]{1,4}-?\d{2}-\d{3}", raw.upper()):
            raise UsageError("Give the code alone, for example OP05-119: {}. The art words go to --art, the set "
                             "to --set, the language to --lang".format(raw))
        if list_problem and not modern:
            raise UsageError("{} is not a code of the modern game, and the card list that would know an "
                             "older code could not be read ({})".format(raw, list_problem))
        raise UsageError("{} is not a card code. Give the code printed on the card, for example OP05-119 "
                         "or C-A2. For a name, run: bounty.py name \"{}\"".format(raw, raw))
    eras = set(v.get("era") for v in versions)
    era = "modern" if modern and (not versions or "modern" in eras) else ("vintage" if versions else None)
    names = []
    for v in versions:
        if v.get("name") and v["name"] not in names:
            names.append(v["name"])
    return {"code": code, "modern": bool(modern) and era == "modern", "era": era, "versions": versions,
            "names": names}


def resolve_page(ix, text, card):
    """The version the user matched, from a slug or an address. Not a page of the code: usage error."""
    if ix is None:
        raise UsageError("--page {} cannot be checked: the card list could not be read".format(text))
    want = (text or "").strip()
    hits = []
    found = ix.resolve_path(want)
    if found is not None:
        path = ix.path_of(found)
        hits = [v for v in card["versions"] if v["path"] == path]
    else:
        slug = want.strip("/").split("/")[-1].lower()
        hits = [v for v in card["versions"] if v["slug"].lower() == slug]
    if not hits:
        raise UsageError("--page {} is not a page of {}. Give one of the pages listed by: bounty.py {}".format(
            want, card["code"], card["code"]))
    if len(hits) > 1:
        raise UsageError("--page {}: several pages of {} carry this name. Give the address of the page".format(
            want, card["code"]))
    return hits[0]


# --------------------------------------------------------------------------
# the comps calculator of links.py
# --------------------------------------------------------------------------
def run_comps(sale_texts, currency, today):
    """The sales the user brought back, through links.py. Returns None when no sale was given."""
    if not sale_texts:
        return None
    try:
        sales = [links.parse_sale(text) for text in sale_texts]
        cur, _note = links.settle_currency(currency, sales)
        result = links.compute_comps(sales, today)
    except links.ToolError as e:
        raise UsageError("--sale: {}".format(e))
    result["currency"] = cur
    result["sales"] = sales
    return result


def exact_money(value, cur):
    """An amount of the user's sales with every digit kept: the median of an even number of sales
    is never rounded (100.015 USD)."""
    if hasattr(links, "exact_money"):
        return links.exact_money(value, cur)
    return links.money(value, cur)


def sale_number(value, cur):
    return exact_money(value, cur).rsplit(" ", 1)[0]


def last_sales_line(comps, words=EN):
    if comps is None:
        return words("sales_not_checked")
    cur = comps["currency"]
    call = comps["call"]
    if call == "usable":
        count = comps["count_recent"] if comps.get("built_on") == "recent" else comps["count"]
        return words("sales_usable", median=exact_money(comps["median"], cur), count=count,
                     oldest=comps["oldest"], newest=comps["newest"])
    if call == "thin":
        return words("sales_thin", low=sale_number(comps["low"], cur), high=exact_money(comps["high"], cur),
                     count=comps["count"])
    if call == "wide":
        return words("sales_wide", low=sale_number(comps["low"], cur), high=exact_money(comps["high"], cur))
    return words("sales_undated")


def usable(comps):
    return comps is not None and comps["call"] == "usable"


# --------------------------------------------------------------------------
# links
# --------------------------------------------------------------------------
def card_links(ix, code, art, lang, grade, grader, cert):
    """The links of links.py for the card (links.card_links), scoped to its language and era, in
    links.py's order."""
    try:
        if hasattr(links, "card_links"):
            return links.card_links(code, version=art, grade=grade, lang=lang, cert=cert, grader=grader,
                                    index=ix)["links"]
        card = links.resolve(code, index=ix) if ix is not None else links.resolve(code)
        version = links.clean_words(re.sub(r"[,;]+", " ", art)) if art else None
        grade_words = links.clean_words(grade, 20) if grade else None
        words = links.search_words(card["code"], card["focus"], card["era"], lang, version, grade_words, None)
        kwargs = dict(name=None, version=version, grade=grade_words, lang=lang, cert=cert,
                      grader=grader or "psa", words=words)
        try:
            if "era" in inspect.signature(links.build_links).parameters:
                kwargs["era"] = card["era"]
        except (TypeError, ValueError):
            pass
        found = links.build_links(card["code"], **kwargs)
        kept, _lang_out, _era_out = links.scope_links(found, lang, False, card["era"])
    except links.ToolError as e:
        raise UsageError(str(e))
    return kept


def pick_links(all_links, sold, cardmarket, asking, grading, tcgplayer=False):
    """The links of LINKS, in links.py's order. tcgplayer: part 3 cites a TCGplayer low, so the
    TCGplayer link stays even when the last sales no longer need it."""
    out = []
    for link in all_links:
        group = link.get("group")
        site = link.get("site") or ""
        take = ((group == "sold" and (sold or (tcgplayer and site.startswith("TCGplayer"))))
                or (group == "asking" and (asking or (cardmarket and site.startswith("Cardmarket"))))
                or (group == "grading" and grading))
        if take:
            out.append(link)
    return out


# --------------------------------------------------------------------------
# the card block
# --------------------------------------------------------------------------
class CardBlock(object):
    """Everything one card block needs, worked out once, then printed."""

    def __init__(self, opts, today, ix, list_problem, card, net, preface=None):
        self.o = opts
        self.today = today
        self.ix = ix
        self.list_problem = list_problem
        self.card = card
        self.net = net
        self.preface = preface
        self.t = Words(getattr(opts, "reply", "en"))
        self.lang = pick_language(opts.lang) if opts.lang else None
        self.kind = lang_kind(self.lang)
        if opts.grade and opts.raw:
            raise UsageError("--grade and --raw say two different things: give one")
        self.graded = bool(opts.grade)
        self.grade = re.sub(r"\s+", " ", opts.grade).strip() if opts.grade else None
        self.art = re.sub(r"\s+", " ", opts.art).strip() if opts.art else None
        self.condition = re.sub(r"\s+", " ", opts.condition).strip() if opts.condition else None
        self.country = self.read_country(opts.country)
        self.cm_first = self.country in CARDMARKET_REGION
        self.abroad = self.country is not None and self.country != "US"
        self.page = resolve_page(ix, opts.page, card) if opts.page else None
        self.set_norm, self.set_shown = self.read_set()
        self.grader = self.read_grader()
        self.comps = run_comps(opts.sale, opts.currency, today)
        # price data
        self.g, self.errors, self.fx, self.units, self.fx_error = None, {}, None, [], None
        self.read_prices = card["modern"] and self.kind != "other"
        if self.read_prices:
            self.g, self.errors, self.fx, self.units, self.fx_error = read_card_prices(net, card["code"])
        self.notes = []
        self.set_matched = None
        self.art_matched = None
        self.settle()

    # ---- facts ----------------------------------------------------------
    @staticmethod
    def read_country(text):
        if not text:
            return None
        code = re.sub(r"[\s.]+", "", text).upper()
        code = COUNTRY_ALIASES.get(code, code)
        if not re.match(r"^[A-Z]{2}$", code) or code not in ISO_COUNTRIES:
            raise UsageError("--country is a 2-letter ISO country code, for example US, FR or GB: {}".format(text))
        return code

    def read_set(self):
        """(normalized set, set as shown). --set wins; else the set of --page."""
        page_set = prices.index_set_code(self.page["set"]) if self.page else None
        if self.o.set:
            mine = norm_set(self.o.set)
            if not re.match(r"^[A-Z0-9]{2,20}$", mine):
                raise UsageError("--set {} is not a set code, for example OP-05 or PRB-01".format(self.o.set))
            if page_set and norm_set(page_set) != mine:
                raise UsageError("--page {} is a page of {}, but --set says {}: give one set".format(
                    self.o.page, show_set(page_set), self.o.set))
            return mine, show_set(mine)
        if page_set:
            return norm_set(page_set), show_set(page_set)
        return None, None

    def read_grader(self):
        if not self.o.cert:
            return self.o.grader
        if self.o.grader:
            return self.o.grader
        first = (self.grade or "").split(" ")[0].lower()
        if first in ("psa", "cgc", "bgs", "beckett"):
            return first
        raise UsageError("--cert needs --grader: psa, cgc or bgs")

    # ---- the data -------------------------------------------------------
    def tcg_ok(self):
        return self.g is not None and "tcg" not in self.errors

    def cm_ok(self):
        return self.g is not None and "cm" not in self.errors

    def no_network(self):
        return (isinstance(self.errors.get("tcg"), prices.NoNetwork)
                and isinstance(self.errors.get("cm"), prices.NoNetwork))

    def tcg_reason(self):
        if "tcg" in self.errors:
            return reason_of(self.errors["tcg"], TCG_HOST, self.t)
        return self.t("tcg_no_printing", code=self.card["code"])

    def cm_reason(self):
        if "cm" in self.errors:
            return reason_of(self.errors["cm"], CM_HOST, self.t)
        return self.t("cm_no_row", code=self.card["code"])

    def no_data(self, reason):
        return self.t("no_data", reason=reason)

    def tcg_rows(self):
        return list(self.g["tcg_rows"]) if self.tcg_ok() else []

    def cm_rows(self):
        return list(self.g["cm_rows"]) if self.cm_ok() else []

    def tcg_date_of(self, row):
        stamp = row.get("file_date")  # prices.py dates each row with its own file
        if stamp is not None:
            return stamp.strftime("%Y-%m-%d")
        dates = {}
        if self.g is not None:
            read = self.g.get("groups_read") or []
            stamps = self.g.get("tcg_dates") or []
            if len(read) == len(stamps):
                for gr, stamp in zip(read, stamps):
                    dates[gr.get("id")] = stamp
            elif stamps:
                for gr in read:
                    dates[gr.get("id")] = max(stamps)
        stamp = dates.get(row.get("group_id"))
        return stamp.strftime("%Y-%m-%d") if stamp else "unknown"

    def cm_date(self):
        meta = (self.g or {}).get("cm_meta") or {}
        created = (meta.get("prices") or {}).get("created")
        if created and as_date(created):
            return str(created)[:10]
        stamp = prices.parse_http_date((meta.get("prices") or {}).get("last_modified"))
        return stamp.strftime("%Y-%m-%d") if stamp else "unknown"

    def old(self, day):
        d = as_date(day)
        return self.t("old_data") if d is not None and (self.today - d).days > OLD_AFTER_DAYS else ""

    # ---- candidates -----------------------------------------------------
    def english(self):
        """English candidates: (rows or None when the rows cannot be read, notes).

        Sets self.set_matched and self.art_matched: None when the user gave no set (no art),
        True when the words picked rows, False when they picked none or only rows that say more."""
        self.set_matched = None
        self.art_matched = None
        rows = self.tcg_rows()
        if not rows:
            return None, []
        notes = []
        if self.set_norm:
            kept = [r for r in rows if norm_set(r["group"]) == self.set_norm]
            if not kept:
                kept = [r for r in rows if self.set_norm in [norm_set(c) for c in r.get("group_codes") or []]]
            if kept:
                rows = kept
                self.set_matched = True
            else:
                self.set_matched = False
                notes.append(self.t("note_no_set_tcg", set=self.set_shown))
        if self.art:
            target = art_target(self.art)
            exact = [r for r in rows if art_key(r["variant"]) == art_key(target)]
            longer = [r for r in rows if longer_name(r["variant"], target)]
            if exact:
                rows = exact
                self.art_matched = True
            elif longer:
                # "SP" when the set has "SP Silver" and "SP Gold" only: the words fit them, name none
                rows = longer
                self.art_matched = False
                notes.append(self.t("note_longer", art=self.art))
            else:
                self.art_matched = False
                notes.append(self.t("note_no_words", art=self.art))
        return rows, notes

    def japanese(self):
        """Japanese candidates: (OrderedDict expansion -> rows in the tool's order, kept ids, notes).

        (None, None, []) when the Cardmarket rows cannot be read; an empty OrderedDict when they were
        read and hold no Japanese row of this code."""
        if not self.cm_ok():
            return None, None, []
        rows = [r for r in self.cm_rows() if r.get("lang") == "JP"]
        exps = OrderedDict()
        for r in sorted(rows, key=prices.cm_sort_key):
            exps.setdefault(r["id_expansion"], []).append(r)
        kept = [e for e in exps if not self.set_norm or norm_set(exps[e][0].get("set")) == self.set_norm]
        notes = []
        if exps and self.set_norm and not kept:
            sets = []
            for e in exps:
                name = exps[e][0].get("set") or "?"
                name = self.t("promo_expansion") if name in ("MIXED", "P") else show_set(name)
                if name not in sets:
                    sets.append(name)
            notes.append(self.t("note_no_set_jp", set=self.set_shown, code=self.card["code"], sets=", ".join(sets)))
        return exps, kept, notes

    def cm_english_count(self):
        return len([r for r in self.cm_rows() if r.get("lang") == "EN"])

    def settle(self):
        versions = self.card["versions"]
        one_version = len(versions) == 1
        stated = bool(self.art or self.set_norm or self.page)
        self.en_rows, en_notes = self.english() if self.card["modern"] else (None, [])
        if self.card["modern"]:
            self.exps, self.jp_kept, jp_notes = self.japanese()
        else:
            self.exps, self.jp_kept, jp_notes = None, None, []
        self.row = None  # the English printing, when one is named
        self.exp = None  # the Japanese expansion, when one is named
        # English: one row left, the words picked it (none of them matched nothing), and either the
        # user stated something or the code has one version and one printing on both markets
        if self.en_rows is not None:
            words_fit = self.art_matched is not False and self.set_matched is not False
            en_unique = (one_version and len(self.tcg_rows()) == 1 and not stated
                         and self.cm_english_count() <= 1)
            en_named = len(self.en_rows) == 1 and words_fit and (stated or en_unique)
        else:  # the rows cannot be read: the user's words name the printing, the price lines say no data
            en_named = bool(self.set_norm and self.art)
            en_unique = False
        # Japanese
        if self.exps is None or not self.exps:
            # not read, or read with no Japanese row of this code: the words name it, part 2 says no data
            jp_named = bool(self.set_norm and (self.art or self.page))
            jp_unique = False
        elif self.jp_kept:
            jp_named = len(self.jp_kept) == 1 and bool(
                self.art or self.page or len(self.exps[self.jp_kept[0]]) == 1)
            jp_unique = (one_version and len(self.exps) == 1 and len(list(self.exps.values())[0]) == 1
                         and not stated)
        else:  # read, and no Japanese printing in the set given: the set does not fit
            jp_named = False
            jp_unique = False
        other_named = bool(self.set_norm) or one_version
        vintage_named = one_version or self.page is not None
        unique = False
        if self.card["era"] == "vintage":
            self.named = self.kind is not None and vintage_named
            version_named = vintage_named
            unique = one_version and not stated
        elif self.kind == "en":
            self.named = version_named = en_named
            unique = en_unique
        elif self.kind == "jp":
            self.named = version_named = jp_named
            unique = jp_unique
        elif self.kind == "other":
            self.named = version_named = other_named
            unique = one_version and not stated
        else:
            self.named = False
            version_named = en_named or jp_named
        if self.card["modern"]:
            if self.kind == "en":
                self.notes = en_notes
            elif self.kind == "jp":
                self.notes = jp_notes
            elif self.kind is None:
                self.notes = en_notes + jp_notes
        self.version_open = not version_named
        self.lang_open = self.kind is None
        if self.named and self.kind == "en" and self.en_rows is not None:
            self.row = self.en_rows[0]
        if self.named and self.kind == "jp" and self.exps and self.jp_kept:
            self.exp = self.jp_kept[0]
        if self.named and self.page is not None:
            self.label = "confirmed"
        elif self.named:
            self.label = "ASSUMED: " + self.t("why_one" if unique else WHY_KEYS[self.o.said_by])
        else:
            self.label = "not settled"

    # ---- part 1 ---------------------------------------------------------
    def language_word(self):
        return self.t.language(self.lang) if self.lang else None

    def state_word(self):
        if self.graded:
            return self.grade
        word = self.t("word_raw") if self.o.raw else self.t("word_raw_assumed")
        return word + ", " + (self.condition or self.t("condition_unknown"))

    def card_name(self):
        names = self.card["names"]
        if len(names) == 1:
            return names[0]
        if len(names) > 1:
            return self.t("names_many", count=len(names))
        if self.g is not None and self.g.get("name"):
            return self.g["name"]
        return self.t("name_missing")

    def printing_set(self):
        """The set shown in line 1: the set given, else the set of the named printing."""
        if self.set_shown:
            return self.set_shown
        if self.row is not None and self.row.get("group_codes"):
            return show_set(self.row["group_codes"][0])
        if self.exp is not None:
            first = self.exps[self.exp][0].get("set")
            if first and re.match(r"^[A-Z]{2,4}\d{2}$", first):
                return show_set(first)
        return None

    def line_one(self):
        head = "{} {}".format(self.card["code"], self.card_name())
        if not self.named:
            return head + "   [not settled]"
        art = self.art
        if self.row is not None and (not self.art or not self.art_matched):
            art = self.row["variant"]  # the words matched no printing: the printing named by the set
        parts = [head] + [x for x in (art, self.printing_set(), self.language_word(), self.state_word()) if x]
        return ", ".join(parts) + "   [{}]".format(self.label)

    def facts(self):
        out = []
        if self.art:
            out.append(self.art)
        if self.set_shown and self.o.set:
            out.append(self.set_shown)
        if self.lang:
            out.append(self.language_word())
        if self.graded:
            out.append(self.grade)
        elif self.o.raw:
            out.append(self.t("word_raw"))
        if self.condition:
            out.append(self.condition)
        if self.page is not None:
            out.append(self.t("page_fact", slug=self.page["slug"]))
        return out

    def lookalikes(self):
        """The printings to rule out: the same art in another group, and the rows whose name holds
        the art of the printing and says more ("SP Gold" for "SP"). A graded card names them with no
        price. Nothing when the price files were not read (another language, before 2022)."""
        if not self.named or self.kind != "en" or not self.read_prices:
            return ""
        if self.row is None:
            return " " + self.t("lookalikes_no_data")
        out = []
        for r in self.tcg_rows():
            if r is self.row:
                continue
            same_art = r["variant"] == self.row["variant"] and r["group"] != self.row["group"]
            if not (same_art or longer_name(r["variant"], self.row["variant"])):
                continue
            data = self.t.data(self.tcg_date_of(r))
            name = dict(variant=variant_name(r), group=r["group"])
            if self.graded:
                out.append(self.t("lookalike_graded", **name))
            elif r["market"] is None and r["low"] is not None:
                out.append(self.t("lookalike_low", amount=amount(r["low"], "USD"), data=data, **name))
            elif r["market"] is None:
                out.append(self.t("lookalike_none", data=data, **name))
            else:
                out.append(self.t("lookalike_market", amount=amount(r["market"], "USD"), data=data, **name))
        return (" " + " ".join(out)) if out else ""

    def versions_line(self):
        n = len(self.card["versions"])
        if self.ix is None:
            return self.t("list_unreadable", problem=self.list_problem)
        if n == 0:
            text = self.t("code_not_listed")
        else:
            text = self.t("versions_one" if n == 1 else "versions_many", count=n)
        return text + self.lookalikes()

    def candidate_set_codes(self):
        """The set codes of the candidates, as lists (one list per candidate); [] for a candidate
        with no set. None: every set."""
        if self.card["era"] == "vintage" or self.kind == "other":
            return [[self.set_norm]] if self.set_norm else None
        groups = []
        langs = [self.kind] if self.kind in ("en", "jp") else ["en", "jp"]
        for lang in langs:
            if lang == "en":
                if self.en_rows is not None:
                    rows = [self.row] if self.row is not None else self.en_rows
                    groups.extend([norm_set(c) for c in (r.get("group_codes") or [])] for r in rows)
                elif self.set_norm:
                    groups.append([self.set_norm])
                else:
                    return None
            else:
                if self.exps is not None and self.jp_kept:
                    kept = [self.exp] if self.exp is not None else self.jp_kept
                    for e in kept:
                        s = norm_set(self.exps[e][0].get("set"))
                        groups.append([s] if s else [])
                elif self.set_norm:
                    groups.append([self.set_norm])
                else:
                    return None
        return groups

    def shown_sets(self):
        """The sets of the card list whose pages are shown, or None for every set."""
        groups = self.candidate_set_codes()
        if groups is None:
            return None
        keys = set()
        for codes in groups:
            hit = [v["set"] for v in self.card["versions"]
                   if norm_set(prices.index_set_code(v["set"]) or "") in codes]
            if not hit:
                return None  # a candidate with no set in the card list: every page stays in view
            keys.update(hit)
        return keys or None

    def page_lines(self):
        if self.ix is None:
            return []
        if self.label == "confirmed":
            return [self.t("page_line", url=site_url(self.page["url"], self.t.lang))]
        versions = self.card["versions"]
        if not versions:
            return []
        by_set = OrderedDict()
        for v in versions:
            by_set.setdefault(v["set"], []).append(v)
        wanted = self.shown_sets()
        keys = [k for k in by_set if wanted is None or k in wanted] or list(by_set)
        out = []
        for k in keys:
            out.append(self.t("pages_to_compare", set=set_label(self.ix, k)))
            out.extend(site_url(v["url"], self.t.lang) for v in by_set[k])
        return out

    def part_one(self):
        lines = []
        if self.preface:
            lines.append(self.preface)
        lines.append(self.line_one())
        if not self.named:
            facts = self.facts()
            if facts:
                lines.append(self.t("you_said", facts=", ".join(facts)))
        lines.extend(self.notes)
        lines.append(self.versions_line())
        lines.extend(self.page_lines())
        return lines

    # ---- part 2 ---------------------------------------------------------
    def paired(self, row):
        for unit in self.units:
            if unit.get("status") != "paired":
                continue
            for pair in unit.get("pairs") or []:
                if pair.get("tcg") is row:
                    return pair.get("cm")
        return None

    def tcg_line(self, row, name):
        day = self.tcg_date_of(row)
        if row["market"] is None:
            text = self.t("tcg_no_sales", name=name, data=self.t.data(day))
        else:
            text = self.t("tcg_market", amount=amount(row["market"], "USD"), name=name, data=self.t.data(day))
        text += self.old(day)
        flags = [f for f in row.get("flags") or [] if not f.startswith("no recent sales")]
        if flags:
            text += "; " + "; ".join(self.t.flags(flags))
        return text

    def cm_line(self, r, name):
        day = self.cm_date()
        if r["trend"] is None:
            text = self.t("cm_no_sales", name=name, data=self.t.data(day))
        else:
            text = self.t("cm_trend", amount=amount(r["trend"], "EUR"), avg7=avg_text("avg7", r.get("avg7"), self.t),
                          avg30=avg_text("avg30", r.get("avg30"), self.t), name=name, data=self.t.data(day))
        text += self.old(day)
        flags = [f for f in r.get("flags") or [] if not f.startswith("no trend price")]
        if flags:
            text += "; " + "; ".join(self.t.flags(flags))
        return text

    def regions(self, tcg_lines, cm_lines):
        """The user's region first; the other region ends with ', for reference' when the country is known."""
        first, second = (cm_lines, tcg_lines) if self.cm_first else (tcg_lines, cm_lines)
        if self.country:
            second = [line + self.t("for_reference") for line in second]
        return first + second

    def english_lines(self, row, candidate=False):
        """The two region lines of one English printing (or candidate)."""
        if self.no_network():
            return [self.t("no_network")]
        if row is None:
            tcg = [self.no_data(self.tcg_reason())]
            cm = [self.no_data(self.cm_reason())] if "cm" in self.errors else [self.t("not_paired")]
            return self.regions(tcg, cm)
        word = ("label_en_candidate" if self.kind is None else "label_candidate") if candidate else "label_printing"
        label = self.t(word, variant=variant_name(row), group=row["group"])
        tcg = [self.tcg_line(row, label)]
        if not self.cm_ok():
            cm = [self.no_data(self.cm_reason())]
        else:
            r = self.paired(row)
            if r is not None:
                rank = self.t("rank", position=r["position"], count=r["count"])
                cm = [self.cm_line(r, (label + ", " + rank) if candidate else rank)]
            elif candidate:
                cm = [self.t("not_paired_with", label=label)]
            elif self.fx is None and self.fx_error is not None:
                cm = [self.t("not_paired_fx")]
            else:
                cm = [self.t("not_paired")]
        return self.regions(tcg, cm)

    def jp_no_row(self, in_set=False):
        """The reason: no Japanese row of this code (in the set given)."""
        if in_set and self.set_shown:
            return self.t("jp_no_row_in", code=self.card["code"], set=self.set_shown)
        return self.t("jp_no_row", code=self.card["code"])

    def jp_where(self, key, r, rows):
        where = self.t(key, position=r["position"], count=r["count"], set=r.get("set") or "?")
        if len(rows) > 1:
            where += self.t("not_matched")
        return where

    def japanese_lines(self, exp_id):
        if self.no_network():
            return [self.t("no_network")]
        if self.exps is None or exp_id is None:
            if "cm" in self.errors:
                return [self.no_data(self.cm_reason())]
            return [self.no_data(self.jp_no_row(in_set=True))]
        rows = self.exps[exp_id]
        return [self.cm_line(r, self.jp_where("jp_printing", r, rows)) for r in rows]

    def ladder_lines(self, cands):
        """Every line of THE LADDER of prices.py (prices.ladder_groups), in its order, over the
        candidates when a word or a set narrowed them. An English card has no Japanese line."""
        if self.no_network():
            return [self.t("no_network")]
        out = []
        all_tcg = self.tcg_rows()
        langs = [x for x in prices.LANG_TITLES if not (self.kind == "en" and x == "JP")]
        cm = self.cm_rows()
        cm_tied = True
        if cands is not None and len(cands) < len(all_tcg):
            if all(r.get("group_codes") for r in cands):
                codes = set(norm_set(c) for r in cands for c in r["group_codes"])
                cm = [r for r in cm if r.get("lang") == "unknown" or norm_set(r.get("set")) in codes]
            else:
                cm_tied = False  # a promo group has no set: no Cardmarket row can be tied to it
        groups = prices.ladder_groups(cands if cands is not None else all_tcg, cm, langs)
        for name, (rows, key, label_fn, cur) in groups.items():
            if name != "TCGplayer":
                continue
            if not self.tcg_ok():
                out.append(self.t("market_no_data", market="TCGplayer", reason=self.tcg_reason()))
            else:
                out.append(self.span_line(name, rows, key, cur, label_fn))
        if not self.cm_ok():
            out.append(self.t("market_no_data", market="Cardmarket", reason=self.cm_reason()))
            return out
        if not cm_tied:
            out.append(self.t("market_no_data", market="Cardmarket", reason=self.t("ladder_promo")))
            return out
        names = [n for n in groups if n != "TCGplayer"]
        if not names:
            out.append(self.t("market_no_data", market="Cardmarket",
                              reason=self.t("ladder_no_printing", code=self.card["code"])))
        for name in names:
            rows, key, label_fn, cur = groups[name]
            out.append(self.span_line(name, rows, key, cur, label_fn))
        return out

    def japanese_not_settled(self):
        """Part 2 of a Japanese card that is not settled: no row, and why."""
        if self.no_network():
            return self.t("no_network")
        if not self.cm_ok():
            return self.no_data(self.cm_reason())
        if not self.set_norm:
            return self.t("jp_no_set")
        if not self.exps:
            return self.no_data(self.jp_no_row())
        if not self.jp_kept:
            return self.no_data(self.jp_no_row(in_set=True))
        return self.t("jp_no_art")

    def japanese_candidate_lines(self):
        """Part 2 of a card whose language is open: the Japanese side next to the English candidates,
        with the rules of a Japanese card (rows only once the set, and the art or the page, are known)."""
        if self.no_network():
            return []
        side = lambda line: self.t("japanese_side", line=line)  # noqa: E731
        if not self.cm_ok():
            return [side(self.no_data(self.cm_reason()))]
        if not self.exps:
            return [side(self.no_data(self.jp_no_row()))]
        if not self.set_norm:
            return [side(self.t("jp_no_set"))]
        if not self.jp_kept:
            return [side(self.no_data(self.jp_no_row(in_set=True)))]
        exp = self.jp_kept[0]
        if len(self.jp_kept) > 1 or not (self.art or self.page or len(self.exps[exp]) == 1):
            return [side(self.t("jp_no_art"))]
        rows = self.exps[exp]
        return [self.cm_line(r, self.jp_where("jp_candidate", r, rows)) for r in rows]

    def span_line(self, market, rows, key, cur, label_fn):
        span = prices.ladder_span(rows, key, label_fn, cur)
        market = self.t.market(market)
        if not rows:
            return self.t("market_no_data", market=market, reason=self.t("ladder_no_printing", code=self.card["code"]))
        if span is None:
            return self.t("market_no_data", market=market, reason=self.t("ladder_no_price", count=len(rows)))
        if key == "market":
            days = sorted(set(self.tcg_date_of(r) for r in rows))
            kind = self.t("kind_market")
        else:
            days = [self.cm_date()]
            kind = self.t("kind_trend")
        return self.t("ladder_span", market=market, low=amount(span["low"], cur),
                      low_label=self.t.ladder_label(span["low_label"]), high=amount(span["high"], cur),
                      high_label=self.t.ladder_label(span["high_label"]), count=span["printings"], kind=kind,
                      data=self.t.days(days), old=self.old(days[0]))

    def raw_lines(self):
        """The price lines of the raw printing that is named, English or Japanese."""
        if self.kind == "en":
            return self.english_lines(self.row)
        return self.japanese_lines(self.exp)

    def part_two(self):
        era = self.card["era"]
        if not self.named:
            if self.graded:
                lines = [self.t("graded_no_data")]
            elif era == "vintage":
                lines = [self.t("vintage_no_data")]
            elif self.kind == "other":
                lines = [self.t("other_no_data")]
            elif self.kind == "jp":
                lines = [self.japanese_not_settled()]
            else:
                cands = self.en_rows
                if cands is not None and 1 <= len(cands) <= 3:
                    lines = []
                    for r in cands:
                        lines.extend(self.english_lines(r, candidate=True))
                    if self.kind is None:  # the language is open: never a lone English price
                        lines.extend(self.japanese_candidate_lines())
                else:
                    narrowed = cands if (cands is not None and len(cands) < len(self.tcg_rows())) else None
                    lines = self.ladder_lines(narrowed)
        elif era == "vintage":
            lines = [self.t("vintage_no_data")]
        elif self.kind == "other":
            lines = [self.t("other_no_data")]
        elif self.graded:
            lines = [self.t("graded_no_data")]
            if self.o.with_raw:
                lines.extend(self.t("raw_copy", line=line) for line in self.raw_lines())
        else:
            lines = self.raw_lines()
        lines.append(last_sales_line(self.comps, self.t))
        return lines

    # ---- part 3 ---------------------------------------------------------
    def english_priced(self):
        return self.named and self.kind == "en" and not self.graded and self.card["era"] == "modern"

    def part_three(self):
        """(lines, opens the Cardmarket link, opens every asking link)."""
        if not self.named:
            return [self.t("no_cheapest")], False, False
        reference = self.t("median_reference") if usable(self.comps) else self.t("no_reference")
        if not self.english_priced() or self.row is None:
            return [self.t("open_links"), reference], False, True
        row = self.row
        lines = [self.t("open_cm")] if self.cm_first else []
        ending = self.t("shipping") if (self.cm_first or self.abroad) else ""
        flags = list(row.get("flags") or [])
        day = self.tcg_date_of(row)
        if row["low"] is None:
            lines.append(self.t("no_copy_listed", data=self.t.data(day), old=self.old(day), ending=ending))
            if row["market"] is None:
                lines.append(self.t("no_reference"))
            return lines, self.cm_first, False
        text = self.t("asking", amount=amount(row["low"], "USD"), data=self.t.data(day), old=self.old(day))
        if flags:
            text += "; " + "; ".join(self.t.flags(flags))
        lines.append(text + ending)
        if row["market"] is None:
            lines.append(self.t("no_reference"))
        elif not flags:
            gap = (row["market"] - row["low"]) / row["market"] * 100
            whole = abs(gap).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            lines.append(self.t("gap_under" if gap >= 0 else "gap_over", pct=whole,
                                amount=amount(row["market"], "USD")))
        return lines, self.cm_first, False

    # ---- next -----------------------------------------------------------
    def needs_sales(self):
        if self.graded or self.card["era"] == "vintage" or self.kind in ("jp", "other"):
            return True
        if self.row is None:
            return True
        if self.row["market"] is None or self.row.get("flags"):
            return True
        cm = self.paired(self.row)
        return bool(cm is not None and cm.get("flags"))

    def next_art(self):
        """NEXT when the user named the page but the art (the price row) is still open."""
        names = []
        for r in self.en_rows or []:
            if r["variant"] not in names:
                names.append(r["variant"])
        if not names:
            return self.t("next_art_words")
        if len(names) == 1:
            return self.t("next_art", arts=names[0])
        return self.t("next_art", arts=", ".join(names[:-1]) + " " + self.t("word_or") + " " + names[-1])

    def next_step(self):
        if not self.named:
            if self.version_open and self.lang_open:
                return self.t("next_both")
            if self.lang_open:
                return self.t("next_lang")
            if self.page is not None:
                return self.next_art()
            return self.t("next_version")
        if self.comps is None and self.needs_sales():
            return self.t("next_sales")
        if self.comps is not None and not usable(self.comps):
            return self.t({"thin": "next_thin", "wide": "next_wide"}.get(self.comps["call"], "next_undated"))
        if not self.graded and not self.condition:
            return self.t("next_condition")
        return self.t("next_deal")

    # ---- the whole block ------------------------------------------------
    def candidates_json(self):
        out = []
        if self.kind in ("en", None) and self.en_rows is not None:
            rows = [self.row] if self.row is not None else self.en_rows
            for r in rows:
                out.append({"market": "TCGplayer", "language": "English", "printing": variant_name(r),
                            "group": r["group"]})
        if self.kind in ("jp", None) and self.exps is not None:
            kept = [self.exp] if self.exp is not None else self.jp_kept
            for e in kept:
                out.append({"market": "Cardmarket", "language": "Japanese", "expansion": e,
                            "set": self.exps[e][0].get("set"), "printings": len(self.exps[e])})
        return out

    def build(self, update):
        part3, open_cm, open_all = self.part_three()
        link_rows = card_links(self.ix, self.card["code"], self.art, self.lang, self.grade, self.grader,
                               self.o.cert)
        cites_tcg = self.english_priced() and self.row is not None and self.row.get("low") is not None
        chosen = pick_links(link_rows, sold=not usable(self.comps), cardmarket=open_cm,
                            asking=bool(self.o.buy) or open_all, grading=bool(self.o.cert),
                            tcgplayer=cites_tcg)
        link_lines = ["{}: {}".format(l["site"], l["url"]) for l in chosen]
        if not link_lines:
            link_lines = [self.t("links_none")]
        nxt = self.next_step()
        lines = [header(self.today)]
        lines += section("1. THE CARD", self.part_one())
        lines += section("2. THE PRICE", self.part_two())
        lines += section("3. CHEAPEST", part3)
        lines += section("LINKS", link_lines)
        lines += section("NEXT", [nxt])
        text = update() if update else None
        if text:
            lines += section("UPDATE", [text])
        lines.append(self.t("footer", date=card_list_date(self.ix, self.t)))
        pages = ([site_url(self.page["url"], self.t.lang)] if self.label == "confirmed" else
                 [line for line in self.page_lines() if line.startswith("http")])
        return {
            "tool": TOOL, "command": "card", "code": self.card["code"], "block": "\n".join(lines),
            "label": self.label, "settled": self.named, "candidates": self.candidates_json(),
            "pages": pages, "links": [{"label": l["site"], "url": l["url"]} for l in chosen],
            "next": nxt, "update": text,
        }


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def command_card(opts, ctx, preface=None):
    if not opts.code:
        raise UsageError("Give a card code, for example: bounty.py card OP05-119")
    ix, problem = ctx["index"]
    card = resolve_card(ix, opts.code, problem)
    block = CardBlock(opts, ctx["today"], ix, problem, card, ctx["net"], preface=preface)
    return block.build(ctx["update"])


def card_options(code, set_text, offline, as_json, reply="en"):
    return argparse.Namespace(code=code, set=set_text, art=None, lang=None, grade=None, raw=False,
                              condition=None, page=None, said_by="user", country=None, sale=None,
                              currency=None, buy=False, grader=None, cert=None, with_raw=False,
                              offline=offline, json=as_json, help=False, reply=reply)


def command_name(opts, ctx):
    words = re.sub(r"\s+", " ", " ".join(opts.words or [])).strip()
    if not words:
        raise UsageError('Give the name, for example: bounty.py name "shanks"')
    ix, problem = ctx["index"]
    if ix is None:
        raise UsageError("The card list could not be read ({}): a name cannot be searched".format(problem))
    query = words + (" " + show_set(norm_set(opts.set)) if opts.set else "")
    try:
        res = cardid.search_cards(ix, query, limit=20)
    except cardid.ToolError as e:
        raise UsageError(str(e))
    counts = res["counts"]
    results = res["results"]
    codes = []
    for d in results:
        if d["code"] not in codes:
            codes.append(d["code"])
    t = ctx["words"]
    if counts["entries"] == counts["shown"] and len(codes) == 1:
        sub = card_options(codes[0], opts.set, opts.offline, opts.json, t.lang)
        out = command_card(sub, ctx, preface=t("preface_one_code"))
        out["command"] = "name"
        return out
    part1 = ["{}   [not settled]".format(words)]
    if not counts["cards"]:
        part1.append(t("name_no_match", query=query))
    else:
        part1.append(t("name_count", query=query, modern=counts["modern_cards"], vintage=counts["vintage_cards"],
                       cards=t("cards_one" if counts["cards"] == 1 else "cards_many", count=counts["cards"]),
                       entries=t("entries_one" if counts["entries"] == 1 else "entries_many",
                                 count=counts["entries"])))
    many = counts["entries"] > 20
    if counts["cards"] and not many:
        for d in results:
            part1.append("{} {}, {}".format(d["code"], d.get("name") or t("no_name"), set_label(ix, d["set"])))
    nxt = t("next_more_words", count=counts["entries"]) if many else t("next_code")
    lines = [header(ctx["today"])]
    lines += section("1. THE CARD", part1)
    lines += section("2. THE PRICE", [t("price_no_code")])
    lines += section("3. CHEAPEST", [t("no_cheapest")])
    lines += section("LINKS", [t("links_no_code")])
    lines += section("NEXT", [nxt])
    text = ctx["update"]() if ctx["update"] else None
    if text:
        lines += section("UPDATE", [text])
    lines.append(t("footer", date=card_list_date(ix, t)))
    return {"tool": TOOL, "command": "name", "block": "\n".join(lines), "label": "not settled",
            "settled": False,
            "candidates": [] if many else [{"code": d["code"], "name": d.get("name"), "set": set_label(ix, d["set"])}
                                           for d in results],
            "pages": [], "links": [], "next": nxt, "update": text}


def sealed_date_tcg(net, group_ids, abbr):
    gid = group_ids.get(abbr)
    url = prices.URL_TCG_GROUP.format(gid=gid, kind="prices")
    memo = getattr(net, "memo", {}) or {}
    meta = memo[url][1] if url in memo else None
    if meta is None:
        try:
            meta = net.read_meta(url)
        except Exception:  # noqa: BLE001
            meta = None
    if not meta:
        return "unknown"
    try:
        return prices.group_file_date(meta, abbr, []).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return "unknown"


def command_sealed(opts, ctx):
    if not opts.set:
        raise UsageError("Give the set code, for example: bounty.py sealed OP05")
    try:
        set_code = prices.normalize_set(opts.set)
    except prices.ToolError as e:
        raise UsageError(str(e))
    lang = None
    if opts.lang:
        lang = {"en": "en", "english": "en", "jp": "jp", "ja": "jp", "japanese": "jp"}.get(opts.lang.strip().lower())
        if lang is None:
            raise UsageError("--lang of a sealed product is en or jp: {}".format(opts.lang))
    country = CardBlock.read_country(opts.country)
    cm_first = country in CARDMARKET_REGION
    abroad = country is not None and country != "US"
    product = re.sub(r"\s+", " ", opts.product).strip() if opts.product else None
    target = PRODUCT_SYNONYMS.get(product.lower(), product.lower()) if product else None
    ix, _problem = ctx["index"]
    net = ctx["net"]
    today = ctx["today"]
    t = ctx["words"]

    data, error = None, None
    ns = argparse.Namespace(set=set_code, json=True, fx=None, currency=None, offline=opts.offline)
    try:
        data = prices.cmd_sealed(ns, net)
    except Exception as e:  # noqa: BLE001
        error = e
    tcg, cmr, tcg_date, cm_date = [], [], {}, "unknown"
    if data is not None:
        tcg = data["tcgplayer"]["rows"]
        cmr = data["cardmarket"]["rows"]
        # prices.py gives the date of each file in its JSON; the older way stays for an older prices.py
        tcg_date.update(data["tcgplayer"].get("file_dates") or {})
        group_ids = None
        for r in tcg:
            if r["group"] not in tcg_date:
                if group_ids is None:
                    try:
                        groups, _ = prices.load_groups(net)
                        group_ids = {g["abbr"]: g["id"] for g in groups}
                    except Exception:  # noqa: BLE001
                        group_ids = {}
                tcg_date[r["group"]] = sealed_date_tcg(net, group_ids, r["group"])
        cm_date = data["cardmarket"].get("price_guide_date") or "unknown"
        if cm_date == "unknown":
            try:
                guide, _meta = prices.load_json(net, prices.URL_CM_PRICES)
                created = guide.get("createdAt")
                cm_date = str(created)[:10] if created and as_date(created) else "unknown"
            except Exception:  # noqa: BLE001
                cm_date = "unknown"

    def old(day):
        d = as_date(day)
        return t("old_data") if d is not None and (today - d).days > OLD_AFTER_DAYS else ""

    def tcg_line(r):
        day = tcg_date.get(r["group"], "unknown")
        if r.get("market_usd") is None:
            return t("tcg_no_sales", name=r["name"], data=t.data(day)) + old(day)
        return t("tcg_market", amount=amount(Decimal(r["market_usd"]), "USD"), name=r["name"],
                 data=t.data(day)) + old(day)

    def cm_line(r, with_lang):
        tag = ""
        if with_lang:
            row_lang = {"EN": "en", "JP": "jp"}.get(r.get("lang"))
            tag = t("product_tag", lang=t.language(row_lang)) if row_lang else t("product_tag_unknown")
        if r.get("trend_eur") is None:
            return t("cm_no_sales", name=r["name"] + tag, data=t.data(cm_date)) + old(cm_date)
        return t("cm_trend_plain", amount=amount(Decimal(r["trend_eur"]), "EUR"), name=r["name"] + tag,
                 data=t.data(cm_date)) + old(cm_date)

    def ordered(tcg_lines, cm_lines):
        first, second = (cm_lines, tcg_lines) if cm_first else (tcg_lines, cm_lines)
        if country:
            second = [line + t("for_reference") for line in second]
        return first + second

    shown_set = show_set(set_code)
    lang_word = t.language(lang) if lang else None
    wanted_cm = {"en": ("EN",), "jp": ("JP",)}.get(lang)
    match_tcg = [r for r in tcg if target and r.get("type") == target] if lang in (None, "en") else []
    match_cm = [r for r in cmr if target and r.get("type") == target and (wanted_cm is None or r.get("lang") in wanted_cm)]
    settled = bool(product and lang and (match_tcg or match_cm or data is None))
    errors_line = None
    if data is None:
        if isinstance(error, prices.NoNetwork):
            errors_line = t("no_network")
        else:
            failed = getattr(net, "failed", {}) or {}
            host = next(iter(failed)) if failed else ""
            errors_line = t("no_data", reason=reason_of(error, host, t) if error is not None else t("files_unreadable"))
    part1, part2, part3 = [], [], []
    if settled:
        part1.append(t("sealed_one", set=shown_set, product=product, lang=lang_word)
                     + "   [ASSUMED: {}]".format(t("why_sealed")))
        if errors_line:
            part2.append(errors_line)
            part3.append(errors_line)
        else:
            part2.extend(ordered([tcg_line(r) for r in match_tcg],
                                 [cm_line(r, False) for r in match_cm]) or
                         [t("no_data", reason=t("sealed_no_lang_product", lang=lang_word, set=shown_set))])
            if lang == "jp":
                part3.append(t("sealed_no_jp_asking"))
            elif not match_tcg:
                part3.append(t("sealed_no_tcg_row"))
            for r in match_tcg:
                day = tcg_date.get(r["group"], "unknown")
                ending = t("shipping") if (cm_first or abroad) else ""
                if r.get("low_usd") is None:
                    part3.append(t("no_copy_listed", data=t.data(day), old=old(day), ending=ending))
                else:
                    part3.append(t("asking_named", amount=amount(Decimal(r["low_usd"]), "USD"), name=r["name"],
                                   data=t.data(day), old=old(day), ending=ending))
        nxt = t("next_deal")
        label = "ASSUMED: " + t("why_sealed")
    else:
        part1.append(t("sealed_many", set=shown_set) + "   [not settled]")
        said = [x for x in (product, lang_word) if x]
        if said:
            part1.append(t("you_said", facts=", ".join(said)))
        if product and data is not None and not (match_tcg or match_cm):
            part1.append(t("sealed_not_product", set=shown_set, product=product))
        if errors_line:
            part2.append(errors_line)
        else:
            list_tcg = tcg if lang in (None, "en") else []
            list_cm = [r for r in cmr if wanted_cm is None or r.get("lang") in wanted_cm]
            if product and (match_tcg or match_cm):
                list_tcg, list_cm = match_tcg, match_cm
            part2.extend(ordered([tcg_line(r) for r in list_tcg], [cm_line(r, True) for r in list_cm]) or
                         [t("no_data", reason=t("sealed_none", set=shown_set))])
        part3.append(t("no_cheapest"))
        nxt = t("next_sealed")
        label = "not settled"
    part2.append(t("sales_sealed"))
    lines = [header(today)]
    lines += section("1. THE CARD", part1)
    lines += section("2. THE PRICE", part2)
    lines += section("3. CHEAPEST", part3)
    lines += section("LINKS", [t("links_sealed")])
    lines += section("NEXT", [nxt])
    text = ctx["update"]() if ctx["update"] else None
    if text:
        lines += section("UPDATE", [text])
    lines.append(t("footer", date=card_list_date(ix, t)))
    return {"tool": TOOL, "command": "sealed", "set": set_code, "block": "\n".join(lines), "label": label,
            "settled": settled, "candidates": [], "pages": [], "links": [], "next": nxt, "update": text}


COMMANDS = {"card": command_card, "name": command_name, "sealed": command_sealed}


def run(argv=None, net=None, today=None, updates=None):
    """Run one command. Returns (exit code, text for stdout, text for stderr). Used by main() and the tests.

    net: a prices.Net to use (the tests give one); today: a date; updates: a module with notice()."""
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        command, opts = parse_command(argv)
        ctx = {"today": today_of(today), "index": load_card_list(), "words": Words(opts.reply),
               "net": net if net is not None else make_net(opts.offline)}
        ctx["update"] = None if opts.offline else (lambda: update_text(updates, ctx["net"]))
        result = COMMANDS[command](opts, ctx)
    except HelpWanted as h:
        return 0, str(h), ""
    except UsageError as e:
        return 2, "", "Error: {}".format(re.sub(r"\s+", " ", str(e)).strip().rstrip(".") + ".")
    except Exception as e:  # noqa: BLE001 - never a traceback: one line, and no block
        return 1, "", "Error: bounty.py stopped on an unexpected problem ({}: {}). No block was printed.".format(
            e.__class__.__name__, re.sub(r"\s+", " ", str(e)).strip())
    if opts.json:
        result["reply"] = opts.reply  # the language of the sentences of the block and of "next"
        return 0, json.dumps(result, ensure_ascii=False, indent=1), ""
    return 0, result["block"], ""


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    code, out, err = run(argv)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
