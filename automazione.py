#!/usr/bin/env python3
"""
Automazione eventi Iron and Rubber - modulo usato dal tasto ADMIN in app.

Unisce in un solo programma i due passaggi che Dante faceva a mano:
1) raccolta eventi da motoraduni.it e bikershotel.it (come scrapping_due_siti.py)
2) recupero descrizione completa e locandina (come l'app AI Studio)

Non scrive su Google Sheet, sito o GitHub. Produce solo file locali:
- eventi-prova.csv      colonne uguali al Google Sheet (senza fonte)
- controllo-interno.csv stesso elenco + Link Sorgente e note di qualita'
- report-prova.md       numeri ed esempi della prova

Solo libreria standard Python: niente da installare.
Richieste lente (default 1,2 s di pausa), timeout, stop sul sito se 403/429.
"""
import argparse
import csv
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

PROVINCE_REGIO = {
    'CH': 'Abruzzo', 'AQ': 'Abruzzo', 'PE': 'Abruzzo', 'TE': 'Abruzzo',
    'MT': 'Basilicata', 'PZ': 'Basilicata',
    'CZ': 'Calabria', 'CS': 'Calabria', 'KR': 'Calabria', 'RC': 'Calabria', 'VV': 'Calabria',
    'AV': 'Campania', 'BN': 'Campania', 'CE': 'Campania', 'NA': 'Campania', 'SA': 'Campania',
    'BO': 'Emilia-Romagna', 'FE': 'Emilia-Romagna', 'FC': 'Emilia-Romagna', 'MO': 'Emilia-Romagna',
    'PR': 'Emilia-Romagna', 'PC': 'Emilia-Romagna', 'RA': 'Emilia-Romagna', 'RE': 'Emilia-Romagna',
    'RN': 'Emilia-Romagna',
    'GO': 'Friuli-Venezia Giulia', 'PN': 'Friuli-Venezia Giulia', 'TS': 'Friuli-Venezia Giulia',
    'UD': 'Friuli-Venezia Giulia',
    'FR': 'Lazio', 'LT': 'Lazio', 'RI': 'Lazio', 'RM': 'Lazio', 'VT': 'Lazio',
    'GE': 'Liguria', 'IM': 'Liguria', 'SP': 'Liguria', 'SV': 'Liguria',
    'BG': 'Lombardia', 'BS': 'Lombardia', 'CO': 'Lombardia', 'CR': 'Lombardia', 'LC': 'Lombardia',
    'LO': 'Lombardia', 'MB': 'Lombardia', 'MI': 'Lombardia', 'MN': 'Lombardia', 'PV': 'Lombardia',
    'SO': 'Lombardia', 'VA': 'Lombardia',
    'AN': 'Marche', 'AP': 'Marche', 'FM': 'Marche', 'MC': 'Marche', 'PU': 'Marche', 'PS': 'Marche',
    'CB': 'Molise', 'IS': 'Molise',
    'AL': 'Piemonte', 'AT': 'Piemonte', 'BI': 'Piemonte', 'CN': 'Piemonte', 'NO': 'Piemonte',
    'TO': 'Piemonte', 'VB': 'Piemonte', 'VC': 'Piemonte',
    'BA': 'Puglia', 'BT': 'Puglia', 'BR': 'Puglia', 'FG': 'Puglia', 'LE': 'Puglia', 'TA': 'Puglia',
    'CA': 'Sardegna', 'NU': 'Sardegna', 'OR': 'Sardegna', 'SS': 'Sardegna', 'SU': 'Sardegna',
    'AG': 'Sicilia', 'CL': 'Sicilia', 'CT': 'Sicilia', 'EN': 'Sicilia', 'ME': 'Sicilia',
    'PA': 'Sicilia', 'RG': 'Sicilia', 'SR': 'Sicilia', 'TP': 'Sicilia',
    'AR': 'Toscana', 'FI': 'Toscana', 'GR': 'Toscana', 'LI': 'Toscana', 'LU': 'Toscana',
    'MS': 'Toscana', 'PI': 'Toscana', 'PT': 'Toscana', 'PO': 'Toscana', 'SI': 'Toscana',
    'BZ': 'Trentino-Alto Adige', 'TN': 'Trentino-Alto Adige',
    'PG': 'Umbria', 'TR': 'Umbria',
    'AO': "Valle d'Aosta",
    'BL': 'Veneto', 'PD': 'Veneto', 'RO': 'Veneto', 'TV': 'Veneto', 'VE': 'Veneto',
    'VR': 'Veneto', 'VI': 'Veneto',
}

MESI = {
    'gennaio': 1, 'febbraio': 2, 'marzo': 3, 'aprile': 4, 'maggio': 5, 'giugno': 6,
    'luglio': 7, 'agosto': 8, 'settembre': 9, 'ottobre': 10, 'novembre': 11, 'dicembre': 12,
    'gen': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'mag': 5, 'giu': 6,
    'lug': 7, 'ago': 8, 'set': 9, 'ott': 10, 'nov': 11, 'dic': 12,
}

# Parole chiave fattuali per la descrizione riscritta (mai frasi copiate).
CARATTERISTICHE = [
    (r'\b(concerto|musica dal vivo|live music|band|dj set)\b', 'musica dal vivo'),
    (r'\b(giro|motogiro|tour|passeggiata)\b', 'motogiro'),
    (r'\b(pranzo|cena|ristoro|food|street food|grigliata)\b', 'ristoro'),
    (r'\b(colazione)\b', 'colazione'),
    (r'\b(aperitivo)\b', 'aperitivo'),
    (r'\b(iscrizion[ei]|quota|ingresso)\b', 'iscrizione sul posto'),
    (r'\b(premiazione|trofe[io]|premio)\b', 'premiazioni'),
    (r'\b(mercatino|stand|espositori)\b', 'stand e mercatino'),
    (r'\b(benedizione)\b', 'benedizione delle moto'),
    (r'\b(babbo natale|babbi)\b', 'tema natalizio'),
    (r'\b(custom|harley|chopper|cafe racer)\b', 'mondo custom'),
    (r'\b(camping|tendata|pernottamento)\b', 'possibilita di pernottare'),
]


class Pagina(HTMLParser):
    """Estrae titolo, meta, immagini, link, JSON-LD e testo visibile."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titolo = ''
        self.meta = {}
        self.immagini = []
        self.link = []
        self.jsonld = []
        self._testo = []
        self._in_titolo = False
        self._salta = 0
        self._in_jsonld = False
        self._buf_jsonld = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'noscript', 'svg'):
            if tag == 'script' and 'ld+json' in (a.get('type') or ''):
                self._in_jsonld = True
                self._buf_jsonld = []
            else:
                self._salta += 1
        elif tag == 'title':
            self._in_titolo = True
        elif tag == 'meta':
            chiave = (a.get('property') or a.get('name') or '').lower()
            if chiave and a.get('content'):
                self.meta.setdefault(chiave, a['content'].strip())
        elif tag == 'link' and 'image_src' in (a.get('rel') or '') and a.get('href'):
            self.immagini.append(a['href'])
        elif tag == 'img':
            for attr in ('src', 'data-src', 'data-lazy-src', 'data-full-url'):
                if a.get(attr):
                    self.immagini.append(a[attr])
                    break
        elif tag == 'a' and a.get('href'):
            self.link.append(a['href'])

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'svg'):
            if tag == 'script' and self._in_jsonld:
                self._in_jsonld = False
                try:
                    self.jsonld.append(json.loads(''.join(self._buf_jsonld)))
                except Exception:
                    pass
            elif self._salta:
                self._salta -= 1
        elif tag == 'title':
            self._in_titolo = False

    def handle_data(self, data):
        if self._in_jsonld:
            self._buf_jsonld.append(data)
            return
        if self._salta:
            return
        if self._in_titolo:
            self.titolo += data
        testo = data.strip()
        if testo:
            self._testo.append(testo)

    @property
    def testo(self):
        return re.sub(r'\s+', ' ', ' '.join(self._testo)).strip()


class Raccoglitore:
    def __init__(self, delay=1.2, timeout=15):
        self.delay = max(delay, 1.0)
        self.timeout = timeout
        self.bloccati = {}   # dominio -> motivo
        self.richieste = 0
        self._ultima = 0.0

    def fetch(self, url):
        dominio = urllib.parse.urlparse(url).netloc
        if dominio in self.bloccati:
            return None, f'saltato: {dominio} bloccato ({self.bloccati[dominio]})'
        attesa = self.delay - (time.time() - self._ultima)
        if attesa > 0:
            time.sleep(attesa)
        req = urllib.request.Request(url, headers={
            'User-Agent': USER_AGENT,
            'Accept-Language': 'it-IT,it;q=0.9',
            'Accept': 'text/html,application/xhtml+xml',
        })
        self.richieste += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                self._ultima = time.time()
                grezzo = r.read(3_000_000)
                charset = r.headers.get_content_charset() or 'utf-8'
                return grezzo.decode(charset, errors='replace'), r.geturl()
        except urllib.error.HTTPError as e:
            self._ultima = time.time()
            if e.code in (403, 429):
                self.bloccati[dominio] = f'HTTP {e.code}'
            return None, f'HTTP {e.code}'
        except Exception as e:
            self._ultima = time.time()
            return None, f'errore: {e.__class__.__name__}'

    def pagina(self, url):
        contenuto, info = self.fetch(url)
        if contenuto is None:
            return None, info
        p = Pagina()
        try:
            p.feed(contenuto)
        except Exception:
            pass
        return p, info  # info = URL finale


def normalizza(testo):
    testo = unicodedata.normalize('NFKD', testo or '')
    testo = ''.join(c for c in testo if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', testo.lower()).strip()


def pulisci_titolo(titolo):
    titolo = html.unescape(titolo or '').strip()
    titolo = re.split(r'\s+[|–-]\s+(Motoraduni|Bikers ?Hotel).*$', titolo, flags=re.I)[0]
    titolo = re.sub(r'^(Motoraduno|MOTORADUNO)\s+(?!(?:di|del|della|dei|delle)\b)', '', titolo, flags=re.I).strip()
    return titolo


def parse_data(testo):
    """Trova la prima data plausibile. Ritorna (date|None, stringa)."""
    if not testo:
        return None, ''
    # ISO da JSON-LD
    m = re.search(r'\b(202\d)-(\d{2})-(\d{2})\b', testo)
    candidati = []
    if m:
        candidati.append((m.start(), int(m.group(3)), int(m.group(2)), int(m.group(1))))
    for m in re.finditer(r'\b(\d{1,2})[/.-](\d{1,2})[/.-](202\d)\b', testo):
        candidati.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    mesi = '|'.join(MESI)
    for m in re.finditer(rf'\b(\d{{1,2}})\s+({mesi})\.?\s+(202\d)\b', testo, flags=re.I):
        candidati.append((m.start(), int(m.group(1)), MESI[m.group(2).lower()], int(m.group(3))))
    # intervallo tipo "19 e 20 dicembre 2026" / "19-20 dicembre 2026"
    for m in re.finditer(rf'\b(\d{{1,2}})\s*(?:e|-|–)\s*\d{{1,2}}\s+({mesi})\.?\s+(202\d)\b', testo, flags=re.I):
        candidati.append((m.start(), int(m.group(1)), MESI[m.group(2).lower()], int(m.group(3))))
    for _, giorno, mese, anno in sorted(candidati):
        try:
            d = date(anno, mese, giorno)
        except ValueError:
            continue
        return d, d.strftime('%d/%m/%Y')
    return None, ''


def trova_luogo_regione(testo, titolo=''):
    # Formato strutturato delle schede: "Data: 20/12/2026 - Massa, MS, Toscana"
    m = re.search(r'Data:\s*\d{1,2}/\d{1,2}/202\d\s*-\s*(?:\d{1,2}/\d{1,2}/202\d\s+)?([^,]{2,40}),\s*([A-Z]{2})\b', testo or '')
    if m and m.group(2) in PROVINCE_REGIO:
        return f"{m.group(1).strip().title()} ({m.group(2)})", PROVINCE_REGIO[m.group(2)]
    # "Comune, XX" senza parentesi
    for m in re.finditer(r'\b([A-ZÀ-Ú][A-Za-zÀ-ú\'’\- ]{1,34}?),\s*([A-Z]{2})\b', testo or ''):
        if m.group(2) in PROVINCE_REGIO:
            comune = m.group(1).strip(' ,-–').title()
            if 2 < len(comune) <= 40 and comune.lower() not in ('data', 'regioni'):
                return f'{comune} ({m.group(2)})', PROVINCE_REGIO[m.group(2)]
    for sorgente in (titolo, testo):
        for m in re.finditer(r"([A-ZÀ-Ú][A-Za-zÀ-ú'’\-\. ]{1,38}?)\s*\(([A-Z]{2})\)", sorgente or ''):
            sigla = m.group(2)
            if sigla in PROVINCE_REGIO:
                comune = m.group(1).strip(' ,-–')
                comune = re.split(r'\b(?:a|ad|in|presso|localita|comune di)\b\s+', comune, flags=re.I)[-1]
                comune = comune.strip(' ,-–').title()
                if 2 < len(comune) <= 40:
                    return f'{comune} ({sigla})', PROVINCE_REGIO[sigla]
    # sigla provincia da sola nel testo
    sigle = [s for s in re.findall(r'\b([A-Z]{2})\b', testo or '') if s in PROVINCE_REGIO]
    if sigle:
        sigla = Counter(sigle).most_common(1)[0][0]
        return f'Sede in ({sigla})', PROVINCE_REGIO[sigla]
    return 'Vedi Dettaglio', 'Da definire'


def trova_locandina(pagina, url_base):
    candidati = []
    for chiave in ('og:image', 'twitter:image', 'twitter:image:src'):
        if pagina.meta.get(chiave):
            candidati.append((100, pagina.meta[chiave]))
    for img in pagina.immagini:
        punti = 0
        basso = img.lower()
        if any(k in basso for k in ('locandina', 'poster', 'flyer', 'volantino')):
            punti += 60
        if 'uploads' in basso:
            punti += 30
        if any(k in basso for k in ('logo', 'icon', 'avatar', 'banner', 'placeholder')):
            punti -= 80
        if re.search(r'-\d{2,4}x\d{2,4}\.(jpe?g|png|webp)', basso):
            punti -= 10  # thumbnail
        candidati.append((punti, img))
    for punti, img in sorted(candidati, key=lambda x: -x[0]):
        if punti < 0:
            continue
        assoluto = urllib.parse.urljoin(url_base, html.unescape(img))
        if assoluto.startswith('http'):
            return assoluto
    return ''


def dati_jsonld(pagina):
    """Estrae startDate/location da eventuali blocchi Event JSON-LD."""
    trovati = {}

    def visita(nodo):
        if isinstance(nodo, dict):
            tipo = str(nodo.get('@type', ''))
            if 'Event' in tipo:
                if nodo.get('startDate'):
                    trovati.setdefault('data', str(nodo['startDate'])[:10])
                luogo = nodo.get('location')
                if isinstance(luogo, dict):
                    nome = luogo.get('name') or ''
                    indirizzo = luogo.get('address')
                    if isinstance(indirizzo, dict):
                        nome = nome or indirizzo.get('addressLocality') or ''
                    if nome:
                        trovati.setdefault('luogo', str(nome))
                if nodo.get('image'):
                    img = nodo['image']
                    if isinstance(img, list):
                        img = img[0] if img else ''
                    if isinstance(img, dict):
                        img = img.get('url', '')
                    if img:
                        trovati.setdefault('immagine', str(img))
            for v in nodo.values():
                visita(v)
        elif isinstance(nodo, list):
            for v in nodo:
                visita(v)

    for blocco in pagina.jsonld:
        visita(blocco)
    return trovati


def descrizione_riscritta(nome, data_str, luogo, regione, testo_fonte):
    """Descrizione breve e fattuale, costruita da template: nessuna frase copiata."""
    basso = (testo_fonte or '').lower()
    caratteristiche = []
    for pattern, etichetta in CARATTERISTICHE:
        if re.search(pattern, basso) and etichetta not in caratteristiche:
            caratteristiche.append(etichetta)
    ora = ''
    m = re.search(r'\b(?:ore|dalle|ritrovo(?:\s+alle)?|partenza(?:\s+alle)?)\s*(\d{1,2})[:.](\d{2})\b', basso)
    if m:
        ora = f'{int(m.group(1)):02d}:{m.group(2)}'

    pezzi = []
    dove = luogo if luogo != 'Vedi Dettaglio' else 'in Italia'
    quando = f' il {data_str}' if data_str else ''
    pezzi.append(f'Appuntamento custom a {dove}{quando}.')
    if regione != 'Da definire':
        pezzi.append(f'In {regione}, per chi vive la strada e i raduni.')
    if ora:
        pezzi.append(f'Ritrovo dalle {ora}.')
    if caratteristiche:
        pezzi.append('In programma: ' + ', '.join(caratteristiche[:4]) + '.')
    pezzi.append('Dettagli e aggiornamenti sul posto con gli organizzatori.')
    return ' '.join(pezzi)


def scopri_link(raccoglitore, url_lista, pattern, base):
    pagina, info = raccoglitore.pagina(url_lista)
    if pagina is None:
        return []
    visti, link = set(), []
    for href in pagina.link:
        assoluto = urllib.parse.urljoin(base, html.unescape(href)).split('#')[0]
        if re.search(pattern, assoluto) and assoluto.rstrip('/') != url_lista.rstrip('/'):
            chiave = assoluto.rstrip('/')
            if chiave not in visti:
                visti.add(chiave)
                link.append(assoluto)
    return link


def estrai_evento(raccoglitore, url, oggi):
    pagina, info = raccoglitore.pagina(url)
    if pagina is None:
        return None, info
    titolo = pulisci_titolo(
        pagina.meta.get('og:title') or pagina.titolo
    )
    # h1 spesso piu' pulito del title tag: se il titolo e' lunghissimo, accorcia
    if len(titolo) > 110:
        titolo = titolo[:107].rsplit(' ', 1)[0] + '...'
    if not titolo or len(titolo) < 3:
        return None, 'titolo mancante'
    testo = pagina.testo
    ld = dati_jsonld(pagina)
    data_obj, data_str = parse_data(ld.get('data', ''))
    if not data_obj:
        data_obj, data_str = parse_data(titolo + ' ' + testo[:4000])
    luogo, regione = trova_luogo_regione(testo, titolo)
    if ld.get('luogo') and luogo == 'Vedi Dettaglio':
        luogo = ld['luogo']
    locandina = trova_locandina(pagina, info if isinstance(info, str) and info.startswith('http') else url)
    if not locandina and ld.get('immagine'):
        locandina = urllib.parse.urljoin(url, ld['immagine'])
    descrizione = descrizione_riscritta(titolo, data_str, luogo, regione, testo)

    note = []
    if not data_str:
        note.append('data non trovata')
    elif data_obj and data_obj < oggi:
        note.append('data passata')
    if luogo == 'Vedi Dettaglio':
        note.append('luogo non trovato')
    elif luogo.startswith('Sede in'):
        note.append('luogo generico (solo provincia)')
    if regione == 'Da definire':
        note.append('regione da definire')
    if not locandina:
        note.append('locandina mancante')
    if len(testo) < 300:
        note.append('testo fonte molto corto')

    evento = {
        'Nome Evento / Raduno': titolo,
        'Data': data_str or 'Vedi nel sito',
        'Luogo': luogo,
        'Regione': regione,
        'Dettagli / Note': descrizione,
        'Locandina': locandina,
        'Partecipanti': 0,
        '_data_obj': data_obj,
        '_link': url,
        '_note': '; '.join(note) if note else 'ok',
        '_testo_fonte_caratteri': len(testo),
    }
    return evento, 'ok'



def chiave_evento(nome, data):
    return (normalizza(nome), str(data).strip())


def raccogli_eventi_nuovi(chiavi_esistenti, max_eventi=30, progresso=None):
    """Cerca eventi futuri e ritorna (righe_per_sheet, riepilogo).
    chiavi_esistenti: set di (nome_normalizzato, data) gia' nel foglio.
    Le righe hanno le 7 colonne del Google Sheet, senza fonte."""
    oggi = date.today()
    raccoglitore = Raccoglitore(delay=1.0)
    sorgenti = [
        ('https://motoraduni.it/', r'motoraduni\.it/motoraduno/[^/]+/?$', 'https://motoraduni.it/'),
        ('https://bikershotel.it/motoraduni/',
         r'(bikershotel\.it/(motoraduno|evento)|motoraduni\.it/motoraduno)/[^/]+/?$',
         'https://bikershotel.it/'),
    ]
    candidati = []
    for url_lista, pattern, base in sorgenti:
        candidati.extend(scopri_link(raccoglitore, url_lista, pattern, base))

    righe, visti_url, visti_chiave = [], set(), set(chiavi_esistenti)
    # Stesso giorno + stesso luogo preciso ma nome diverso: spesso la fonte
    # spezza un unico evento in piu' schede (es. le band ospiti). Non
    # scartiamo in automatico (potrebbero essere due eventi veri): segniamo
    # la riga in "da verificare" cosi' Dante la riconosce subito.
    visti_data_luogo = {}
    possibili_doppioni = 0
    saltati = 0
    for _i, url in enumerate(candidati):
        if progresso:
            progresso(_i, len(candidati), len(righe))
        if len(righe) >= max_eventi:
            break
        if url.rstrip('/') in visti_url:
            continue
        visti_url.add(url.rstrip('/'))
        evento, _esito = estrai_evento(raccoglitore, url, oggi)
        if evento is None:
            saltati += 1
            continue
        if not evento['_data_obj'] or evento['_data_obj'] < oggi:
            saltati += 1
            continue
        chiave = chiave_evento(evento['Nome Evento / Raduno'], evento['Data'])
        if chiave in visti_chiave:
            saltati += 1
            continue
        visti_chiave.add(chiave)
        dettagli = evento['Dettagli / Note']
        luogo = evento['Luogo']
        if luogo and luogo != 'Vedi Dettaglio' and not luogo.startswith('Sede in'):
            chiave_luogo = (str(evento['Data']).strip(), normalizza(luogo))
            primo = visti_data_luogo.get(chiave_luogo)
            if primo and normalizza(primo) != normalizza(evento['Nome Evento / Raduno']):
                possibili_doppioni += 1
                dettagli = (
                    f"⚠️ Possibile doppione di «{primo}» (stesso giorno e luogo): "
                    f"controlla prima di pubblicare. {dettagli}"
                )
            elif not primo:
                visti_data_luogo[chiave_luogo] = evento['Nome Evento / Raduno']
        righe.append([
            evento['Nome Evento / Raduno'], evento['Data'], evento['Luogo'],
            evento['Regione'], dettagli, evento['Locandina'], 0,
        ])
    riepilogo = {
        'candidati': len(candidati), 'nuovi': len(righe), 'saltati': saltati,
        'possibili_doppioni': possibili_doppioni,
        'bloccati': dict(raccoglitore.bloccati),
    }
    return righe, riepilogo
