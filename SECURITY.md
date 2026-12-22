# Security

Report a vulnerability privately, never in a public issue: on GitHub, open the Security tab of this repository and choose "Report a vulnerability".

What the pack does on your computer, so you can judge the risk:

- The tools are Python files of the standard library. They install nothing and run no other program.
- They read four public sources at most once a day (tcgcsv.com, downloads.s3.cardmarket.com, www.ecb.europa.eu, yuyu-tei.jp) and, once a day, `https://bountypedia.com/skill/version.json` for the update check (`BOUNTY_UPDATE_CHECK=0` turns it off). They send no card, no identifier and no cookie.
- They write only in their cache folder (`BOUNTY_CACHE`, else `~/.cache/bounty-skill`, else the temporary folder).
- The update check reads one field, a version number checked against a strict pattern: the text you see is built from fixed words, so a changed file on the server cannot put its own words in front of you or of your AI.
