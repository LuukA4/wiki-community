# wiki-community

**Gehoste webpagina:** [Legendarium](https://the-lore-wiki.web.app)

Automatische synchronisatie van de lore-bronnen uit `sources/` naar de Firestore-database van de wiki-website. **Geen Google Drive-connectie nodig**: je exporteert de documenten zelf (eenmalig of periodiek) naar `sources/` en commit ze. De documenten worden eerst door AI (Mistral) omgezet naar gestructureerde entiteiten (personages, landen, steden, tijdlijn, ...), die daarna als documenten in Firestore worden weggeschreven.

## Architectuur

```
sources/  (lokaal, gecommit)
   │  .md/.txt/.csv = tekstbronnen, .jpg/.png/... = afbeeldingen, recursief
   ▼
lore_sync.local_source      leest sources/ → meta + tekst/bytes
   ▼
lore_sync.chunking          opschonen + in stukken knippen (per sectie, met overlap)
   ▼
lore_sync.extract           Mistral AI → gestructureerde JSON per entiteitstype
   │                          (lore_sync.schemas.py bevat het JSON-schema per type)
   ▼
lore_sync.merge             dedup/merge op slug van de naam; sources per entiteit bijgehouden
   ▼
lore_sync.page_builder      entiteit → `pages`-document in het exacte formaat van de website:
   │                          doc-ID = titel met spaties→underscores, category, infoboxRows
   │                          ({cells: [label, waarde]}), infoboxCaption, content als Markdown
   │                          ({Naam} wiki-links uit de bron worden [[Naam]]; linkdoelen worden
   │                          genormaliseerd naar bestaande paginatitels; {?}/{-} vallen weg)
   │
lore_sync.rawblocks         per bronbestand het volledige `Naam:`-blok (of, bij prose-docs, de
   │                          sectie die met de entiteitnaam begint) als `bronblokken` aan de
   │                          entiteit hangen → content bevat de VOLLEDIGE brontekst, niet alleen
   │                          de door de LLM samengevatte velden (zet `attach_source_blocks` in
   │                          config/sources.json op false om dit uit te zetten)
   ▼
lore_sync.images             afbeeldingen: losse image-bestanden uit sources/ plus in de
   │                          bron ingebedde afbeeldingen (data-URI's in de markdown) →
   │                          base64 data-URL in collectie `images/{bestandsnaam}`, in content als
   │                          `![alt](images/bestand)` (gekoppeld aan entiteiten via `Naam:`-blokken);
   │                          te groot → downscale via Pillow (optioneel) anders skip
   ▼
lore_sync.firestore_sink    setDoc naar collectie `pages` en `images`; documenten die al bestaan worden
   │                          overgeslagen (--force overschrijft); Admin SDK omzeilt de
   │                          security rules (bedoeld voor de bulk-import)
   │                          + sync_state per bronbestand (modifiedTime) voor incrementeel sync
   ▼
Firestore (project `the-lore-wiki`)
```

## Datamodel van de website (Legendarium)

De website leest uit Firestore (project `the-lore-wiki`):

- **`pages/{docId}`** — één document per wiki-pagina. `docId = title.replace(/\s+/g, '_')`. Velden: `title`, `content` (Markdown: koppen, **vet**, lijsten, `[[WikiLink]]`/`[[Doel|Tekst]]`, afbeeldingen `![alt](images/bestand){width=.. align=..}`), `category` (groep op de startpagina), `infoboxRows` (array van `{cells: [label, waarde, ...]}` — één object per rij), `infoboxCaption`, `updatedAt`.
- **`images/{bestandsnaam}`** — `name`, `data` (base64 data-URL, max ~700KB), `uploadedAt`.
- **`locks/page-{titel}`** — bewerk-vergrendeling (hartslag, TTL 5 min).
- **`editorRequests/{uid}`** —ferrer aanwezig = bewerkrechten (code gecheckt via rules tegen `settings/editor-code`).

De sync maakt hier **`pages`- en `images`-documenten** aan (plus `sync_state`/`sync_runs` voor de sync zelf). Bestaat een document al? Dan wordt het overgeslagen, zodat handmatige wijzigingen in de website behouden blijven (`--force` overschrijft wel).

Mapping entiteitstype → categorie/caption staat in `config/sources.json` → `entity_pages`:

| Entiteitstype | Categorie (startpagina) | Infobox-titel |
|---|---|---|
| `character` | Personages | Personage |
| `country` | Landen | Land |
| `region` | Regio's | Regio |
| `city` | Steden | Stad |
| `organization` | Organisaties | Organisatie |
| `deity` | Goden | God |
| `religion` | Religies | Religie |
| `item` | Voorwerpen | Voorwerp |
| `timeline_event` | één pagina "Tijdlijn" (lijst, op jaar gesorteerd) | Tijdlijn |

Opmerking: de `apiKey` in de frontend is een publieke Firebase-web-key (geen geheim; dat hoort zo bij Firebase). De import gebruikt een **service account** (Admin SDK), nooit een persoonlijk login.

Welke entiteitstypes uit welk document worden gehaald, staat in `config/sources.json` → `title_rules` (match op de bestandsnaam). Spreadsheets (zoals de tijdlijn) worden direct als CSV geparseerd naar `tijdlijn`.

## Bronnen aanleveren: `sources/`

Er is **geen Google Drive-connector of service account** nodig in de automation. De documenten in `sources/` worden bijgewerkt via de chat-assistent ("update sources uit Drive" → PR → merge); handmatig mag ook: exporteer uit Drive (Docs → Markdown, Sheets → CSV, afbeeldingen als .jpg/.png), zet ze in `sources/` (submappen mag), commit en push — de workflow `sync-and-import.yml` draait dan vanzelf. `lore_sync.local_source` leest de map recursief: `.md`/`.txt`/`.csv` als tekstbron, image-extensies als afbeelding, de rest wordt overgeslagen. De map stel je in via `sources_dir` in `config/sources.json`. `sources/SOURCES.md` documenteert de provenance (welk Drive-document waar staat).

## Import naar Firestore

- **Volledig automatisch (aanbevolen):** `.github/workflows/sync-and-import.yml` — draait bij elke push naar `main` die `sources/`, `config/sources.json` of `lore_sync/` raakt, en ook handmatig via **Run workflow**. De workflow doet alles in één run: (1) `sync --dry-run --output dry-run/pages.json` met AI-extractie uit `sources/`, (2) commit van `dry-run/` (pages.json, images.json, verify-report.json) als audit + artifact, (3) import naar Firestore (`import` + `import-images`). Nodige secrets: `MISTRAL_API_KEY` (altijd) en `FIREBASE_PROJECT_ID` + `FIREBASE_SERVICE_ACCOUNT_JSON` (alleen bij echte import). Zet `dry_run=true` bij een handmatige run om niets te overschrijven; `force=true` overschrijft bestaande pagina's (zonder force blijven handgemaakte pagina's zoals Harold Artus behouden).
- **Alleen import (als je pages.json lokaal hebt gemaakt):** `.github/workflows/import-pages.yml` — handmatig via **Run workflow** (standaard dry-run). Gebruikt alleen de secrets `FIREBASE_PROJECT_ID` + `FIREBASE_SERVICE_ACCOUNT_JSON` en importeert `dry-run/pages.json` naar collectie `pages`; als `dry-run/images.json` aanwezig is, worden ook die afbeeldingen naar collectie `images` geïmporteerd.
- **Lokaal:** met het Firebase service account als bestand (zie onderstaand commando).

```bash
# 1. pages.json + images.json maken: python -m lore_sync sync --output dry-run/pages.json
# 2. importeren naar Firestore (lokaal, alleen Firebase-creds nodig):
export FIREBASE_PROJECT_ID=the-lore-wiki
export FIREBASE_SERVICE_ACCOUNT_JSON="$(cat firebase-service-account.json)"
python -m lore_sync import dry-run/pages.json --dry-run   # check
python -m lore_sync import dry-run/pages.json             # echte import
python -m lore_sync import-images dry-run/images.json     # afbeeldingen (als aanwezig)
```

### Firestore-toegang (service account)

1. In het Firebase-project: **Settings → Service accounts → Generate new private key** (Firebase Admin SDK).
2. Zet in Firestore de collection-namen goed (zie tabel hierboven).
3. Secrets: `FIREBASE_SERVICE_ACCOUNT_JSON` (key-inhoud) en `FIREBASE_PROJECT_ID`.

### Mistral AI

Maak een API-key aan op [console.mistral.ai](https://console.mistral.ai) → lokaal env `MISTRAL_API_KEY`, en als repo-secret `MISTRAL_API_KEY` voor de automatische workflow `sync-and-import.yml`. Model instelbaar via `MISTRAL_MODEL` (standaard `mistral-large-latest`).

### GitHub Actions

Zet in de repo onder **Settings → Secrets and variables → Actions** de secrets: `MISTRAL_API_KEY`, `FIREBASE_PROJECT_ID`, `FIREBASE_SERVICE_ACCOUNT_JSON`. Secrets zijn write-only: ik kan ze niet uitlezen — lokaal gebruik je het key-bestand.

## Lokaal testdraaien zonder Mistral-API (`--mock`)

Voor een snelle test-loop van de hele pipeline zonder API-key:

```bash
python -m lore_sync sync --dry-run --mock --output /tmp/pages.json
python -m lore_sync verify --pages /tmp/pages.json
```

`--mock` gebruikt `lore_sync.mock_extract.MockExtractor`: regelgebaseerd, uit de `Naam:`-blokken (zelfde blokken die als bronblok aan de pagina hangen). Handig om output-vorm (pagina's, links, lege content) te checken vóór een echte run.

## Lokaal draaien

```bash
pip install -r requirements-dev.txt
export MISTRAL_API_KEY=...
export FIREBASE_PROJECT_ID=...
export FIREBASE_SERVICE_ACCOUNT_JSON='$(cat firebase-key.json)'

python -m lore_sync list                                  # toon bronbestanden in sources/
python -m lore_sync sync --dry-run --output dry-run/pages.json  # extractie, zonder Firestore-writes
python -m lore_sync sync --types character timeline_event # alleen bepaalde types
python -m lore_sync sync --force                          # alles opnieuw
python -m lore_sync import dry-run/pages.json --dry-run   # import-preview (geen Firestore-creds nodig)
python -m lore_sync import dry-run/pages.json             # importeer naar Firestore
python -m lore_sync import-images dry-run/images.json     # importeer afbeeldingen (als aanwezig)
python -m lore_sync verify --pages dry-run/pages.json --output dry-run/verify-report.json
                                                           # vergelijk sources/ met pagina's
pytest                                                    # tests
```

Zonder Firestore-credentials kun je met `--dry-run` (of `DRY_RUN=true`) de extractie testen; de Firestore-secrets zijn dan niet nodig.

## Verify: gaat er tekst/links verloren tussen sources/ en de website?

`python -m lore_sync verify` leest elke bron in `sources/` opnieuw en vergelijkt die met de pagina's (uit `--pages dry-run/pages.json`, of uit Firestore als je `--pages` weglaat). Per bronbestand rapporteert het: aantal tekens/secties in de bron, hoeveel pagina's daraus zijn voortgekomen (via `sources` of titel-in-tekst), hoeveel tekens die pagina's tonen (content + infobox), de coverage-ratio, `{...}`-linkverwijzingen in de bron vs `[[...]]`-links op de site, en welke linkdoelen ontbreken. Met `--output` schrijf je het hele rapport als JSON.

Bekende verliesposten die dit inzichtelijk maakt: zonder bronblokken worden alleen de gewhiteliste velden per entiteitstype paginatekst (`CONTENT_SECTIONS` in `lore_sync/page_builder.py`), vat de LLM lange tekst samen, vallen velden buiten het schema in `lore_sync/schemas.py` weg, en krijgen pagina's met `Informatie: -` in de bron geen content. Met `attach_source_blocks: true` (standaard) staat in `content` in plaats daarvan de volledige brontekst per entiteit (labels als `**Label:**`, `{Naam}` → `[[Naam]]`, afbeeldingen als `![..](images/..)`); de LLM-velden blijven de infobox voeden en dienen als fallback als er geen bronblok is.

## Afbeeldingen overzetten

De sync kopieert nu automatisch foto's naar de website:

- **Losse afbeeldingsbestanden** in `sources/` (image-extensies) worden als base64 data-URL weggeschreven naar `images/{bestandsnaam}` (`name`, `data`, `uploadedAt`, `source`).
- **In de bron ingebedde afbeeldingen** (data-URI's in de markdown) worden vóór het chunken uit de tekst gehaald, geüpload als `images/{docslug}-image-{n}.{ext}` (of op basis van de alt-tekst), en in de tekst vervangen door `![alt](images/naam)`.
- **Kale bestandsnaamregels** in een document (bijv. `Dèlor2.jpg`) worden niet meer weggegooid maar als `![Dèlor2.jpg](images/Dèlor2.jpg)` in de tekst opgenomen.
- Paginatekst bevat de afbeeldingen in een `## Afbeeldingen`-sectie; de koppeling aan de juiste entiteit gebeurt via de `Naam:`-blokken in het bronbestand (`lore_sync.images.block_images`).
- Grootte-guard: `max_image_data_url_bytes` in `config/sources.json` (standaard 700000, passend bij de ~700KB limiet van de website). Te groot → downscale met Pillow (optioneel, anders wordt de afbeelding overgeslagen met een warning).
- Bij `--output pages.json` schrijft de sync automatisch `images.json` ernaast; importeer die via `python -m lore_sync import-images dry-run/images.json` (ook als stap in `import-pages.yml`).

## Extending

- Nieuwe bronbestanden: zet ze in `sources/` (submappen mag); pas `sources_dir` aan in `config/sources.json` als je een andere map gebruikt.
- Nieuw documenttype: voeg een regel toe aan `title_rules` en een schema in `lore_sync/schemas.py`.
- Bestaand entiteitstype uitbreiden: pas het extractieschema in `lore_sync/schemas.py` én de infobox-rijen/content in `lore_sync/page_builder.py` aan; de categorie/caption staat in `config/sources.json` → `entity_pages`.
