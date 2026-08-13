# Veille immobilière Paris

Agent Python autonome qui recherche quotidiennement des appartements à vendre à Paris
correspondant à des critères stricts (arrondissement, budget, prix/m²), déduplique les
annonces déjà envoyées, et envoie un email récapitulatif tous les 3-4 jours avec les
meilleures nouvelles annonces.

## Installation

```bash
cd veille-immo-paris
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# SeLoger et Bien'ici sont rendus en JavaScript et nécessitent Playwright :
playwright install chromium
```

## Configuration

1. Copie `.env.example` vers `.env` :
   ```bash
   cp .env.example .env
   ```
2. Renseigne tes identifiants SMTP dans `.env`. Avec Gmail, utilise un **mot de passe
   d'application** (pas ton mot de passe habituel) :
   https://myaccount.google.com/apppasswords
3. Le fichier `.env` n'est jamais lu par le code source du dépôt : `config.py` le charge
   au runtime via `python-dotenv`. Ne commite jamais ton `.env`.

## Test manuel

```bash
# 1. Lance une recherche (scrape les sources, stocke les résultats qui matchent les critères)
python main.py --search

# 2. Compile les nouvelles annonces trouvées depuis le dernier envoi et envoie l'email
python main.py --digest
```

Les logs sont écrits dans `logs/search.log` et `logs/digest.log` (avec rotation), et
affichés dans la console.

Au premier lancement, la base `listings.db` est vide : le premier `--digest` peut donc
contenir plus d'annonces que d'habitude tant qu'il reste sous la limite de 8. C'est normal.

## Modifier les critères de recherche

Tout se règle dans `config.py` :

| Constante | Rôle |
|---|---|
| `TARGET_ARRONDISSEMENTS` | Liste des arrondissements ciblés (ex: `[1, 2, 3, 4]`) |
| `BUDGET_MIN_EUR` / `BUDGET_MAX_EUR` | Fourchette de budget en euros |
| `MAX_PRICE_PER_M2` | Prix/m² maximum accepté |
| `DIGEST_MIN_LISTINGS` / `DIGEST_MAX_LISTINGS` | Taille du digest envoyé par email |
| `REQUEST_DELAY_RANGE_SECONDS` | Délai aléatoire entre requêtes HTTP |

## Planification (cron)

Ajoute ces lignes avec `crontab -e` (adapte le chemin du projet) :

```cron
# Recherche quotidienne à 8h
0 8 * * * cd /chemin/vers/veille-immo-paris && /usr/bin/python3 main.py --search >> logs/search.log 2>&1

# Digest tous les 4 jours à 9h
0 9 */4 * * cd /chemin/vers/veille-immo-paris && /usr/bin/python3 main.py --digest >> logs/digest.log 2>&1
```

### Alternative macOS (launchd)

Sur macOS, `cron` est déprécié en faveur de `launchd`. Crée deux fichiers `.plist` dans
`~/Library/LaunchAgents/` :

`~/Library/LaunchAgents/com.veilleimmo.search.plist` :

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.veilleimmo.search</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>/chemin/vers/veille-immo-paris/main.py</string>
    <string>--search</string>
  </array>
  <key>WorkingDirectory</key><string>/chemin/vers/veille-immo-paris</string>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>/chemin/vers/veille-immo-paris/logs/search.log</string>
  <key>StandardErrorPath</key><string>/chemin/vers/veille-immo-paris/logs/search.log</string>
</dict>
</plist>
```

Pour le digest (`com.veilleimmo.digest.plist`), utilise le même modèle avec `--digest` et
un `StartCalendarInterval` répété (launchd n'a pas d'équivalent direct de `*/4` : liste
plusieurs `<dict>` de jours, ou déclenche tous les jours et laisse le script décider via
un compteur externe si tu veux un vrai cycle de 4 jours).

Charge les agents avec :

```bash
launchctl load ~/Library/LaunchAgents/com.veilleimmo.search.plist
launchctl load ~/Library/LaunchAgents/com.veilleimmo.digest.plist
```

## Sources et limites connues

- **SeLoger** et **Bien'ici** : sites rendus en JavaScript, scrapés via Playwright headless.
- **PAP.fr** : HTML rendu côté serveur, scrapé via `requests` + `BeautifulSoup`.
- **Century21 / Orpi / Laforêt** : non implémentés dans cette version (voir "Étendre à
  d'autres sources" ci-dessous).
- Le script vérifie le `robots.txt` de chaque site au démarrage et **loggue un
  avertissement** si le scraping n'est pas autorisé pour les pages ciblées — il ne bloque
  pas l'exécution, la décision finale revient à l'utilisateur.
- Les sélecteurs CSS des scrapers reflètent la structure des sites au moment de l'écriture
  de ce projet. Un site qui change sa mise en page cassera silencieusement le scraper
  correspondant (il loggera une erreur et retournera 0 résultat, sans bloquer les autres
  sources) — il faudra alors mettre à jour les sélecteurs dans `scrapers/<site>.py`.
- **Légal** : un usage personnel, à faible fréquence (1x/jour), avec délais entre requêtes,
  reste dans une zone grise raisonnable au regard des CGU de ces sites. Reste vigilant si
  tu augmentes le volume ou la fréquence.

### Étendre à d'autres sources (Century21, Orpi, Laforêt)

Ajoute un nouveau module dans `scrapers/`, en suivant le même contrat que `pap.py` (une
fonction `search() -> list[Listing]`, gestion d'erreurs indépendante), puis enregistre-le
dans la liste `SCRAPERS` de `main.py`.

## Structure du projet

```
veille-immo-paris/
├── main.py              # point d'entrée CLI (--search / --digest)
├── scrapers/
│   ├── __init__.py      # helpers partagés : fetch, robots.txt, délai poli
│   ├── seloger.py
│   ├── pap.py
│   └── bienici.py
├── db.py                 # SQLite : found_listings + sent_listings (dédup)
├── emailer.py             # construction + envoi de l'email HTML
├── config.py              # constantes : arrondissements, budget, prix/m²
├── requirements.txt
├── .env.example
└── logs/
```
