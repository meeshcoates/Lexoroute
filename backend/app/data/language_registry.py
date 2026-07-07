from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageEntry:
    name: str
    qid: str | None = None
    lat: float | None = None
    lng: float | None = None
    era: int | None = None


# Code-keyed registry: BCP-47 lang code → language metadata.
# This is the source of truth for QID assignments.
# Wikidata QIDs verified at https://www.wikidata.org/wiki/<QID>
LANGUAGE_REGISTRY: dict[str, LanguageEntry] = {
    # Modern languages
    "en":      LanguageEntry("English",             qid="Q1860",      lat=51.5,  lng=-0.1,  era=1000),
    "fr":      LanguageEntry("French",              qid="Q150",       lat=48.8,  lng=2.3,   era=900),
    "de":      LanguageEntry("German",              qid="Q188",       lat=52.5,  lng=13.4,  era=800),
    "es":      LanguageEntry("Spanish",             qid="Q1321",      lat=40.4,  lng=-3.7,  era=1200),
    "it":      LanguageEntry("Italian",             qid="Q652",       lat=41.9,  lng=12.5,  era=1200),
    "pt":      LanguageEntry("Portuguese",          qid="Q5146",      lat=38.7,  lng=-9.1,  era=1200),
    "nl":      LanguageEntry("Dutch",               qid="Q7411",      lat=52.4,  lng=4.9,   era=1100),
    "ru":      LanguageEntry("Russian",             qid="Q7918",      lat=55.7,  lng=37.6,  era=1000),
    "ar":      LanguageEntry("Arabic",              qid="Q13955",     lat=24.7,  lng=46.7,  era=700),
    "fa":      LanguageEntry("Persian",             qid="Q9129",      lat=35.7,  lng=51.4,  era=900),
    "tr":      LanguageEntry("Turkish",             qid="Q256",       lat=39.9,  lng=32.8,  era=1300),
    "hi":      LanguageEntry("Hindi",               qid="Q11059",     lat=28.6,  lng=77.2,  era=1200),
    "he":      LanguageEntry("Hebrew",              qid="Q9288",      lat=31.8,  lng=35.2,  era=-1000),
    "sa":      LanguageEntry("Sanskrit",            qid="Q58680",     lat=28.6,  lng=77.2,  era=-1500),
    "bn":      LanguageEntry("Bengali",             qid="Q9610",      lat=23.7,  lng=90.4,  era=1000),
    "sv":      LanguageEntry("Swedish",             qid="Q9027",      lat=59.3,  lng=18.1,  era=1200),
    "pl":      LanguageEntry("Polish",              qid="Q809",       lat=52.2,  lng=21.0,  era=1000),
    "uk":      LanguageEntry("Ukrainian",           qid="Q8798",      lat=50.4,  lng=30.5,  era=1000),
    "ca":      LanguageEntry("Catalan",             qid="Q7026",      lat=41.4,  lng=2.2,   era=1000),
    "gl":      LanguageEntry("Galician",            qid="Q9307",      lat=42.9,  lng=-8.5,  era=1100),
    "ro":      LanguageEntry("Romanian",            qid="Q7913",      lat=44.4,  lng=26.1,  era=1300),
    "da":      LanguageEntry("Danish",              qid="Q9035",      lat=55.7,  lng=12.6,  era=1200),
    "nb":      LanguageEntry("Norwegian Bokmål",    qid="Q9043",      lat=59.9,  lng=10.7,  era=1200),
    "cs":      LanguageEntry("Czech",               qid="Q9056",      lat=50.1,  lng=14.4,  era=1100),
    "fi":      LanguageEntry("Finnish",             qid="Q1412",      lat=60.2,  lng=24.9,  era=1200),
    "hu":      LanguageEntry("Hungarian",           qid="Q9067",      lat=47.5,  lng=19.0,  era=1000),
    "el":      LanguageEntry("Modern Greek",        qid="Q36510",     lat=37.9,  lng=23.7,  era=1450),
    "sw":      LanguageEntry("Swahili",             qid="Q7838",      lat=-6.8,  lng=39.3,  era=1500),
    "ha":      LanguageEntry("Hausa",               qid="Q56475",     lat=12.0,  lng=8.6,   era=1500),
    "am":      LanguageEntry("Amharic",             qid="Q28244",     lat=9.0,   lng=38.7,  era=1200),
    "yo":      LanguageEntry("Yoruba",              qid="Q34311",     lat=7.4,   lng=3.9,   era=1400),
    "zu":      LanguageEntry("Zulu",                qid="Q10179",     lat=-29.6, lng=30.9,  era=1700),
    "zh":      LanguageEntry("Chinese",             qid="Q7850",      lat=39.9,  lng=116.4, era=1000),
    "ko":      LanguageEntry("Korean",              qid="Q9176",      lat=37.6,  lng=127.0, era=1400),
    "ja":      LanguageEntry("Japanese",            qid="Q5287",      lat=35.7,  lng=139.7, era=800),
    # Historical — English branch
    "enm":     LanguageEntry("Middle English",      qid="Q1568",      lat=51.5,  lng=-0.1,  era=1200),
    "ang":     LanguageEntry("Old English",         qid="Q42365",     lat=51.5,  lng=-1.5,  era=700),
    # Historical — French / Gallo-Romance
    "fro":     LanguageEntry("Old French",          qid="Q35222",     lat=48.8,  lng=2.3,   era=800),
    "frm":     LanguageEntry("Middle French",       qid="Q35226",     lat=48.8,  lng=2.3,   era=1400),
    "pro":     LanguageEntry("Old Occitan",         qid="Q35032",     lat=43.6,  lng=1.4,   era=900),
    # Historical — Germanic
    "gem-pro": LanguageEntry("Proto-Germanic",      qid="Q35219",     lat=54.5,  lng=10.0,  era=-200),
    "gmw-pro": LanguageEntry("Proto-West Germanic", qid="Q56388",     lat=53.0,  lng=10.0,  era=200),
    "gmh":     LanguageEntry("Middle High German",  qid="Q188044",    lat=51.0,  lng=10.5,  era=1100),
    "goh":     LanguageEntry("Old High German",     qid="Q35218",     lat=51.0,  lng=10.5,  era=750),
    "osx":     LanguageEntry("Old Saxon",           qid="Q36652",     lat=52.5,  lng=9.0,   era=800),
    "dum":     LanguageEntry("Middle Dutch",        qid="Q20522",     lat=52.4,  lng=4.9,   era=1300),
    "non":     LanguageEntry("Old Norse",           qid="Q33918",     lat=60.0,  lng=10.0,  era=800),
    "got":     LanguageEntry("Gothic",              qid="Q35722",     lat=47.0,  lng=22.0,  era=350),
    # Historical — Latin / Italic
    "la":      LanguageEntry("Latin",               qid="Q397",       lat=41.9,  lng=12.5,  era=-100),
    "la-lat":  LanguageEntry("Late Latin",          qid="Q397",       lat=41.9,  lng=12.5,  era=300),
    "la-vul":  LanguageEntry("Vulgar Latin",        qid="Q20107594",  lat=41.9,  lng=12.5,  era=300),
    "la-med":  LanguageEntry("Medieval Latin",      qid="Q397",       lat=41.9,  lng=12.5,  era=800),
    "ML.":     LanguageEntry("Medieval Latin",      qid="Q397",       lat=41.9,  lng=12.5,  era=800),
    "la-cla":  LanguageEntry("Classical Latin",     qid="Q397",       lat=41.9,  lng=12.5,  era=-50),
    "itc-pro": LanguageEntry("Proto-Italic",        qid="Q35238",     lat=43.0,  lng=12.0,  era=-800),
    # Historical — Greek
    "grc":     LanguageEntry("Ancient Greek",       qid="Q35497",     lat=37.9,  lng=23.7,  era=-400),
    # Historical — Iranian
    "peo":     LanguageEntry("Old Persian",         qid="Q9168",      lat=32.0,  lng=53.0,  era=-500),
    "pal":     LanguageEntry("Middle Persian",      qid="Q56452",     lat=32.0,  lng=53.0,  era=300),
    "fa-cls":  LanguageEntry("Classical Persian",   qid="Q58606",     lat=35.7,  lng=51.4,  era=800),
    # Bactrian: verified Q756651 (not Q9129 Persian)
    "xbc":     LanguageEntry("Bactrian",            qid="Q756651",    lat=36.0,  lng=67.0,  era=-200),
    # Historical — Slavic
    "sla-pro": LanguageEntry("Proto-Slavic",        qid="Q34228",     lat=52.0,  lng=30.0,  era=500),
    # Old East Slavic: verified Q35228 (not Q7918 Russian)
    "orv":     LanguageEntry("Old East Slavic",     qid="Q35228",     lat=50.5,  lng=30.5,  era=900),
    "cu":      LanguageEntry("Old Church Slavonic", qid="Q35499",     lat=43.0,  lng=22.0,  era=900),
    # Historical — Indo-Iranian / Indo-European
    "ine-pro": LanguageEntry("Proto-Indo-European", qid="Q37575",     lat=46.0,  lng=48.0,  era=-3500),
    "ira-pro": LanguageEntry("Proto-Iranian",       qid="Q37575",     lat=46.0,  lng=48.0,  era=-3500),
    "iir-pro": LanguageEntry("Proto-Indo-Iranian",  qid="Q37575",     lat=46.0,  lng=48.0,  era=-3500),
    # Historical — Semitic
    "ar-cls":  LanguageEntry("Classical Arabic",    qid="Q13955",     lat=24.7,  lng=46.7,  era=700),
    # Proto-Semitic: verified Q1658554 (reconstructed ancestor of the Semitic family)
    "sem-pro": LanguageEntry("Proto-Semitic",       qid="Q1658554",   lat=30.0,  lng=40.0,  era=-3750),
    # Proto-West Semitic: verified Q98021726
    "sem-wes-pro": LanguageEntry("Proto-West Semitic", qid="Q98021726", lat=32.0, lng=37.0,  era=-3000),
    # Classical Syriac: verified Q33538 (not Q9168 Old Persian)
    "syc":     LanguageEntry("Classical Syriac",    qid="Q33538",     lat=36.0,  lng=37.0,  era=300),
    # Historical — Armenian
    # Classical Armenian: verified Q181074 (not Q9288 Hebrew)
    "xcl":     LanguageEntry("Classical Armenian",  qid="Q181074",    lat=40.1,  lng=44.5,  era=400),
    # Historical — other
    "ota":     LanguageEntry("Ottoman Turkish",     qid="Q256",       lat=39.9,  lng=32.8,  era=1300),
    # Mesoamerican
    "nci":     LanguageEntry("Classical Nahuatl",   qid="Q559242",    lat=19.4,  lng=-99.1, era=1300),
    "nah":     LanguageEntry("Nahuatl",             qid="Q13300",     lat=19.4,  lng=-99.1, era=500),
}

# Reverse map: Wikidata QID → BCP-47 lang code, or None for ambiguous QIDs.
# When multiple codes share one QID (e.g. la/la-lat/la-med/la-cla all → Q397,
# or ine-pro/ira-pro/iir-pro all → Q37575) no code is a safe choice, so we map
# to None. Callers that get None must fall back to the `und-qid-<QID>` sentinel
# rather than guessing a code. Only unique QID → exactly one code mappings are set.
_qid_use_count: dict[str, int] = {}
for _entry in LANGUAGE_REGISTRY.values():
    if _entry.qid:
        _qid_use_count[_entry.qid] = _qid_use_count.get(_entry.qid, 0) + 1

QID_TO_LANG: dict[str, str | None] = {}
for _code, _entry in LANGUAGE_REGISTRY.items():
    if _entry.qid and _entry.qid not in QID_TO_LANG:
        QID_TO_LANG[_entry.qid] = _code if _qid_use_count[_entry.qid] == 1 else None
