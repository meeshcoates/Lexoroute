from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageInfo:
    name: str
    lat: float
    lng: float
    era: int  # approximate CE year (negative = BCE)


# Keyed by Wikidata language entity QID
LANGUAGE_COORDS: dict[str, LanguageInfo] = {
    "Q37575": LanguageInfo("Proto-Indo-European", 46.0, 48.0, -3500),
    "Q58680": LanguageInfo("Sanskrit", 28.6, 77.2, -1500),
    "Q35497": LanguageInfo("Ancient Greek", 37.9, 23.7, -400),
    "Q9168": LanguageInfo("Old Persian", 32.0, 53.0, -500),
    "Q56452": LanguageInfo("Middle Persian", 32.0, 53.0, 300),
    "Q9129": LanguageInfo("Persian", 35.7, 51.4, 900),
    "Q397": LanguageInfo("Latin", 41.9, 12.5, -100),
    "Q13955": LanguageInfo("Arabic", 24.7, 46.7, 700),
    "Q35222": LanguageInfo("Old French", 48.8, 2.3, 800),
    "Q188": LanguageInfo("German", 52.5, 13.4, 800),
    "Q1860": LanguageInfo("English", 51.5, -0.1, 1000),
    "Q150": LanguageInfo("French", 48.8, 2.3, 900),
    "Q652": LanguageInfo("Italian", 41.9, 12.5, 1200),
    "Q1321": LanguageInfo("Spanish", 40.4, -3.7, 1200),
    "Q5146": LanguageInfo("Portuguese", 38.7, -9.1, 1200),
    "Q7918": LanguageInfo("Russian", 55.7, 37.6, 1000),
    "Q11059": LanguageInfo("Hindi", 28.6, 77.2, 1200),
    "Q9610": LanguageInfo("Bengali", 23.7, 90.4, 1000),
    "Q9288": LanguageInfo("Hebrew", 31.8, 35.2, -1000),
    "Q5287": LanguageInfo("Japanese", 35.7, 139.7, 800),
    "Q9237": LanguageInfo("Malay", 3.1, 101.7, 1300),
    "Q58635": LanguageInfo("Punjabi", 31.6, 74.3, 1000),
    "Q256": LanguageInfo("Turkish", 39.9, 32.8, 1300),
    "Q5885": LanguageInfo("Persian (Farsi)", 35.7, 51.4, 900),
    "Q56356571": LanguageInfo("New Persian", 35.7, 51.4, 900),
    "Q29919": LanguageInfo("Egyptian Arabic", 30.0, 31.2, 1200),
    "Q56579": LanguageInfo("Ta'izzi-Adeni Arabic", 12.8, 45.0, 1200),
    "Q1412": LanguageInfo("Finnish", 60.2, 24.9, 1200),  # Q1412 is Finnish, not Dutch
    "Q7411": LanguageInfo("Dutch", 52.4, 4.9, 1100),
    "Q7737": LanguageInfo("Russian", 55.7, 37.6, 1000),
    "Q1568": LanguageInfo("Middle English", 51.5, -0.1, 1200),
    "Q42365": LanguageInfo("Old English", 51.5, -1.5, 700),
    "Q35219": LanguageInfo("Proto-Germanic", 54.5, 10.0, -200),
    "Q36236": LanguageInfo("Proto-Italic", 43.0, 12.0, -800),
    "Q34228": LanguageInfo("Proto-Slavic", 52.0, 30.0, 500),
    "Q33918": LanguageInfo("Old Norse", 60.0, 10.0, 800),
    "Q20107594": LanguageInfo("Vulgar Latin", 41.9, 12.5, 300),
    "Q58606": LanguageInfo("Classical Persian", 35.7, 51.4, 1000),
    # Middle / Old Germanic
    "Q188044": LanguageInfo("Middle High German", 51.0, 10.5, 1100),
    "Q35218":  LanguageInfo("Old High German", 51.0, 10.5, 750),
    "Q56388":  LanguageInfo("Proto-West Germanic", 53.0, 10.0, 200),
    "Q20522":  LanguageInfo("Middle Dutch", 52.4, 4.9, 1300),
    "Q36652":  LanguageInfo("Old Saxon", 52.5, 9.0, 800),
    "Q35722":  LanguageInfo("Gothic", 47.0, 22.0, 350),
    # Middle / Old Romance
    "Q35226":  LanguageInfo("Middle French", 48.8, 2.3, 1400),
    "Q35032":  LanguageInfo("Old Occitan", 43.6, 1.4, 900),
    "Q35238":  LanguageInfo("Proto-Italic", 43.0, 12.0, -800),
    # Slavic
    "Q35499":  LanguageInfo("Old Church Slavonic", 43.0, 22.0, 900),
    # Greek
    "Q36510":  LanguageInfo("Modern Greek", 37.9, 23.7, 1450),
    # Modern languages added for expansion
    "Q9027":   LanguageInfo("Swedish", 59.3, 18.1, 1200),
    "Q809":    LanguageInfo("Polish", 52.2, 21.0, 1000),
    "Q8798":   LanguageInfo("Ukrainian", 50.4, 30.5, 1000),
    "Q7026":   LanguageInfo("Catalan", 41.4, 2.2, 1000),
    "Q9307":   LanguageInfo("Galician", 42.9, -8.5, 1100),
    "Q7913":   LanguageInfo("Romanian", 44.4, 26.1, 1300),
    # Atlas languages — modern, regionally diverse
    "Q9035":   LanguageInfo("Danish", 55.7, 12.6, 1200),
    "Q9043":   LanguageInfo("Norwegian", 59.9, 10.7, 1200),
    "Q25167":  LanguageInfo("Norwegian Bokmål", 59.9, 10.7, 1200),
    "Q9996":   LanguageInfo("Norwegian Nynorsk", 59.9, 10.7, 1200),
    "Q9056":   LanguageInfo("Czech", 50.1, 14.4, 1100),
    "Q9067":   LanguageInfo("Hungarian", 47.5, 19.0, 1000),
    "Q7838":   LanguageInfo("Swahili", -6.8, 39.3, 1500),
    "Q56475":  LanguageInfo("Hausa", 12.0, 8.6, 1500),
    "Q28244":  LanguageInfo("Amharic", 9.0, 38.7, 1200),
    "Q34311":  LanguageInfo("Yoruba", 7.4, 3.9, 1400),
    "Q10179":  LanguageInfo("Zulu", -29.6, 30.9, 1700),
    "Q7850":   LanguageInfo("Chinese", 39.9, 116.4, 1000),
    "Q9176":   LanguageInfo("Korean", 37.6, 127.0, 1400),
    # Mesoamerican
    "Q13300":  LanguageInfo("Nahuatl", 19.4, -99.1, 500),
    "Q559242": LanguageInfo("Classical Nahuatl", 19.4, -99.1, 1300),
}
