# -*- coding: utf-8 -*-
"""Hindi / Hinglish / English cue lexicon for DadiVoice.

Everything here works on text that has been through clean(): NFC-normalised,
no zero-width joiners, hyphens turned into spaces. Python's \\b does not work
with Devanagari matras, so we use explicit look-arounds (B1/B2) instead.
"""
import re
import unicodedata

NUKTA = "\u093c"
B1 = r"(?<![\w\u0900-\u097F])"
B2 = r"(?![\w\u0900-\u097F])"


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def clean(s):
    s = _nfc(s or "")
    s = s.replace("\u200d", "").replace("\u200c", "")
    s = re.sub(r"[-\u2013\u2014_]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _alts(s):
    """'a|b c|d' -> regex alternation, longest first, spaces flexible, nukta optional."""
    parts = sorted({_nfc(a.strip()) for a in s.split("|") if a.strip()}, key=len, reverse=True)
    out = [re.escape(p).replace("\\ ", r"\s+").replace(" ", r"\s+") for p in parts]
    return "|".join(out).replace(NUKTA, NUKTA + "?")


def phrases(s, flags=re.I):
    return re.compile(B1 + "(?:" + _alts(s) + ")" + B2, flags)


def nfc_set(items):
    return {_nfc(i).lower() for i in items}


# ---------------------------------------------------------------- vague amounts
VAGUE_QTY = [
    ("chutki", phrases("एक चुटकी|चुटकी भर|चुटकी|ek chutki|chutki bhar|chutki|a pinch of|a pinch|pinch of")),
    ("mutthi", phrases("एक मुट्ठी|मुट्ठी भर|मुट्ठी|ek mutthi|mutthi bhar|mutthi|a handful of|a handful|handful of")),
    ("andaaz", phrases("अंदाज़ से|अंदाजे से|अंदाज़े से|अंदाज से|andaaz se|andaze se|andaj se|by eye|to taste|as per taste|"
                       "स्वादानुसार|स्वाद अनुसार|swadanusar|swad anusar|swadanusaar")),
    ("jitna", phrases("जितना चाहिए|जितनी चाहिए|जितना भी|जितनी भी|jitna chahiye|jitni chahiye|jitna bhi|jitni bhi|"
                      "as much as you like|as needed")),
    ("bahut", phrases("बहुत सारा|बहुत सारी|ढेर सारा|ढेर सारी|bahut sara|bahut saara|bahut saari|dher sara|"
                      "dher saara|dher saari|lots of")),
    ("little", phrases("थोड़ा सा|थोड़ी सी|थोड़े से|थोड़ा|थोड़ी|थोड़े|thoda sa|thodi si|thode se|thoda|thodi|thode|"
                       "ज़रा सा|ज़रा|जरा सा|जरा|zara sa|zara|a little bit|a little|a bit of|a bit|little bit|"
                       "a dash of|a splash of")),
]

VAGUE_TIME = phrases("थोड़ी देर तक|थोड़ी देर|थोड़ा समय|कुछ देर|कुछ समय|thodi der|thoda time|thoda samay|kuch der|"
                     "kuch time|a while|for a bit|a few minutes|some time")

GESTURE = phrases("इतना सा|इतनी सी|इतने से|इतना|इतनी|इतने|उतना|उतनी|उतने|ऐसे|ऐसा|ऐसी|इस तरह|"
                  "itna sa|itni si|itna|itni|itne|utna|utni|utne|aise|aisa|aisi|is tarah|"
                  "this much|that much|like this|like that|like so|this way")

# "until it looks right" cues
TRIG1 = nfc_set(["तक", "until", "till"])  # only used after jab/tab; see analyzer
TRIGGERS = [("जब तक", 2), ("तब तक", 2), ("jab tak", 2), ("tab tak", 2), ("until", 1), ("till", 1)]
END_TOK = nfc_set(["जाए", "जाये", "जाएँ", "जाएं", "जाती", "जाता", "जाते", "लगे", "लगें", "दिखे", "दिखने", "आए",
                   "आये", "हो", "होने", "jaye", "jaaye", "jae", "jata", "jati", "lage", "dikhe", "aaye", "ho",
                   "looks", "turns", "becomes", "browns", "thickens", "dries", "melts", "softens", "changes", "done"])

# ---------------------------------------------------------------- quantities
_NUM = _alts("एक|दो|तीन|चार|पाँच|पांच|छह|छः|छे|सात|आठ|नौ|दस|आधा|आधी|आधे|डेढ़|डेढ|ढाई|सवा|"
             "ek|do|teen|char|paanch|panch|chhe|chheh|saat|aath|nau|das|aadha|aadhi|adha|dedh|dhai|sava|"
             "one|two|three|four|five|six|seven|eight|nine|ten|half|quarter")
_UNIT = _alts("कप|गिलास|कटोरी|कटोरा|चम्मच|चमच|ग्राम|किलो|लीटर|मिली|टुकड़े|टुकड़ा|दाने|"
              "cups|cup|glasses|glass|katoris|katori|chammach|chamach|spoons|spoon|tsp|tbsp|teaspoons|teaspoon|"
              "tablespoons|tablespoon|grams|gram|gm|kg|kilos|kilo|litres|litre|liters|liter|ml|pieces|piece|cloves|clove")
QTY = re.compile(B1 + r"(?:\d+(?:[./]\d+)?|" + _NUM + r")\s*(?:" + _UNIT + r")" + B2, re.I)
UNIT_KIND = {
    "चम्मच": "spoon", "चमच": "spoon", "chamach": "spoon", "chammach": "spoon", "spoon": "spoon", "spoons": "spoon",
    "कटोरी": "katori", "कटोरा": "katori", "katori": "katori", "katoris": "katori",
    "गिलास": "glass", "glass": "glass", "glasses": "glass",
}
SIZED_SPOON = phrases("tsp|tbsp|teaspoon|teaspoons|tablespoon|tablespoons|टीस्पून|टेबलस्पून")

NUMWORDS = {
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छे": 6, "सात": 7, "आठ": 8,
    "नौ": 9, "दस": 10, "पंद्रह": 15, "बीस": 20, "पच्चीस": 25, "तीस": 30,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9,
    "das": 10, "pandrah": 15, "bees": 20, "tees": 30,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20, "thirty": 30,
}
_NW = _alts("|".join(NUMWORDS))
DURATION = re.compile(B1 + r"(\d+|" + _NW + r")(?:\s+(?:\d+|" + _NW + r"))?\s*(?:मिनट|मिनिट|minutes|minute|mins|min)" + B2, re.I)
HALF_HOUR = phrases("आधा घंटा|आधा घण्टा|aadha ghanta|adha ghanta|half an hour|half hour")

# ---------------------------------------------------------------- vocab indexes
def build_index(rows):
    idx = []
    for eng, cls, forms in rows:
        for f in forms.split("|"):
            f = _nfc(f.strip()).lower()
            if not f:
                continue
            pre = f.endswith("*")
            f = f.rstrip("*")
            for v in {f, f.replace(NUKTA, "")}:
                idx.append((v, pre, eng, cls))
    idx.sort(key=lambda r: -len(r[0]))
    return idx


def lookup(idx, token):
    t = _nfc(token).strip(".,;:!?()\"'।॥").lower()
    if not t:
        return None
    for f, pre, eng, cls in idx:
        if t == f or (pre and t.startswith(f)):
            return eng, cls
    return None


INGREDIENTS = build_index([
    ("carrots", "other", "गाजर*|gajar|gajjar|carrot|carrots"),
    ("milk", "liquid", "दूध|दुध|doodh|dudh|milk"),
    ("ghee", "fat", "घी|ghee"),
    ("sugar", "sweet", "चीनी*|शक्कर*|शकर|cheeni|chini|shakkar|sugar"),
    ("jaggery", "sweet", "गुड़|गुड|gur|gud|jaggery"),
    ("khoya", "other", "खोया*|मावा*|khoya|mawa|mava"),
    ("cardamom", "spice", "इलायची*|elaichi|ilaichi|cardamom"),
    ("cashews", "dry", "काजू|kaju|cashew|cashews"),
    ("almonds", "dry", "बादाम|badam|almond|almonds"),
    ("raisins", "dry", "किशमिश|kishmish|raisin|raisins"),
    ("pistachios", "dry", "पिस्ता|pista|pistachio|pistachios"),
    ("coconut", "dry", "नारियल|nariyal|coconut"),
    ("water", "liquid", "पानी|pani|water"),
    ("salt", "spice", "नमक|namak|salt"),
    ("turmeric", "spice", "हल्दी|haldi|turmeric"),
    ("chilli", "spice", "मिर्च*|mirch|mirchi|chilli|chili"),
    ("cumin", "spice", "जीरा|jeera|zeera|cumin"),
    ("oil", "fat", "तेल|tel|oil"),
    ("wheat flour", "other", "आटा|आटे|atta|flour"),
    ("gram flour", "other", "बेसन|besan"),
    ("semolina", "other", "सूजी|suji|sooji|semolina"),
    ("rice", "other", "चावल|chawal|rice"),
    ("lentils", "other", "दाल|dal|daal"),
    ("onion", "other", "प्याज*|pyaz|pyaaz|onion"),
    ("tomato", "other", "टमाटर*|tamatar|tomato|tomatoes"),
    ("ginger", "other", "अदरक|adrak|ginger"),
    ("garlic", "other", "लहसुन|lahsun|garlic"),
    ("coriander", "other", "धनिया|dhania|coriander"),
    ("yogurt", "liquid", "दही|dahi|curd|yogurt|yoghurt"),
    ("cream", "fat", "मलाई|malai|cream"),
    ("butter", "fat", "मक्खन|makhan|makkhan|butter"),
    ("saffron", "spice", "केसर|kesar|saffron"),
    ("paneer", "other", "पनीर|paneer"),
    ("potato", "other", "आलू|aloo|aalu|potato|potatoes"),
    ("peas", "other", "मटर|matar|peas"),
    ("sesame", "dry", "तिल|til|sesame"),
    ("peanuts", "dry", "मूंगफली|मूँगफली|moongfali|peanut|peanuts"),
    ("mustard greens", "other", "सरसों|sarson|साग|saag"),
    ("maize flour", "other", "मक्के|मक्का|मक्की|makki|makka|cornmeal"),
    ("fenugreek", "other", "मेथी|methi"),
    ("spinach", "other", "पालक|palak|spinach"),
    ("masala", "spice", "मसाला|masala"),
    ("edible gum", "other", "गोंद|gond"),
    ("cinnamon", "spice", "दालचीनी|dalchini|cinnamon"),
    ("cloves", "spice", "लौंग|laung|clove|cloves"),
])

ACTIONS = build_index([
    ("Add", "", "डाल*|dalo|daalo|dalna|daalna|dalen|daalen|dalte|daalte|add|pour|put"),
    ("Mix", "", "मिला*|मसल*|घोल*|milao|milana|mila|mix|combine|ghol"),
    ("Stir", "", "हिला*|hilao|hilana|stir"),
    ("Sauté", "", "भून*|सेंक*|तलो|तलें|तलना|bhuno|bhunna|bhun|bhunein|saute|fry|roast|senko|talo"),
    ("Boil", "", "उबाल*|ubalo|ubaalo|ubalna|ubaal|boil"),
    ("Cook", "", "पका*|pakao|pakaao|pakana|cook|simmer"),
    ("Strain", "", "छान*|chhano|chhaano|chano|strain"),
    ("Grate", "", "कद्दूकस*|kaddukas|grate|grated"),
    ("Chop", "", "काट*|कतर*|kato|kaato|katna|chop|chopped|slice|cut"),
    ("Heat", "", "गरम*|गर्म*|garam|heat|preheat"),
    ("Cover", "", "ढक*|ढँक*|dhako|dhakna|dhak|cover"),
    ("Peel", "", "छील*|chheelo|cheel|peel"),
    ("Wash", "", "धो|धोना|धोकर|धोओ|dho|dhona|wash"),
    ("Soak", "", "भिगो*|bhigo|bhigona|soak"),
    ("Knead", "", "गूंथ*|गूँथ*|goondho|gundho|knead"),
    ("Roll", "", "बेल*|belo|belna|roll"),
    ("Grind", "", "पीस*|piso|pisna|grind"),
    ("Garnish", "", "सजा*|sajao|garnish"),
    ("Take out", "", "निकाल*|nikalo|nikaalo|nikalna"),
    ("Wait", "", "रुको|रुकिए|ruko|wait|rest"),
])

CUES = [
    ("golden", phrases("सुनहरा|सुनहरी|सुनहरे|sunehra|sunehri|golden")),
    ("light pink", phrases("गुलाबी|gulabi|pink")),
    ("brown", phrases("भूरा|भूरी|bhura|bhuri|brown|browned")),
    ("fragrant", phrases("खुशबू|ख़ुशबू|महक|khushbu|mehak|aroma|fragrant")),
    ("thick", phrases("गाढ़ा|गाढ़ी|gaadha|gadha|gaadhi|thick|thickens")),
    ("sticky", phrases("चिपचिपा|चिपचिपी|chipchipa|sticky")),
    ("dries up", phrases("सूख|सूखे|सूखा|sookh|sukh|dry|dries")),
    ("ghee separates", phrases("घी छोड़|ghee chhod|ghee alag|घी अलग|oil separates")),
    ("foamy", phrases("झाग|jhaag|foam|froth|foamy")),
    ("boiling", phrases("उबाल|ubaal|ubal|boil|boils|boiling")),
    ("translucent", phrases("पारदर्शी|paardarshi|translucent")),
]

# ---------------------------------------------------------------- step splitting
START1 = nfc_set(["फिर", "फ़िर", "अब", "आख़िर", "आखिर", "then", "now", "next", "finally", "fir", "phir", "ab", "akhir"])
START2 = nfc_set(["सबसे पहले", "उसके बाद", "इसके बाद", "uske baad", "iske baad", "sabse pehle", "after that"])

# ---------------------------------------------------------------- answer options
QTY_OPTIONS = {
    "spice": ["A pinch (about 1/8 tsp)", "1/4 tsp", "1/2 tsp", "1 tsp"],
    "sweet": ["1 tbsp", "2 tbsp", "1/4 cup", "1/2 cup"],
    "fat": ["1 tbsp", "2 tbsp", "1/4 cup", "1/2 cup"],
    "liquid": ["1/4 cup", "1/2 cup", "1 cup", "2 cups"],
    "dry": ["1 tbsp, chopped", "2 tbsp, chopped", "A small handful", "1/4 cup"],
    "other": ["A little (1/4 tsp)", "1 tsp", "1 tbsp", "1/4 cup"],
}
KIND_OPTIONS = {
    "chutki": ["1 pinch (about 1/8 tsp)", "2 pinches", "1/4 tsp"],
    "mutthi": ["Small handful (about 2 tbsp)", "Full handful (about 1/4 cup)", "Two handfuls"],
    "spoon": ["Teaspoon (about 5 ml)", "Tablespoon (about 15 ml)", "Serving spoon, ask the cook"],
    "katori": ["Small katori (about 100 ml)", "Regular katori (about 150 ml)", "Large katori (about 250 ml)"],
    "glass": ["Small glass (about 150 ml)", "Regular glass (about 200 ml)", "Large glass (about 250 ml)"],
}
TIME_OPTIONS = ["1 to 2 minutes", "3 to 5 minutes", "5 to 10 minutes", "10 to 15 minutes"]
ENDPOINT_OPTIONS = [
    "Colour changes (golden or light pink)", "All the liquid has evaporated", "Ghee separates at the edges",
    "It smells nutty and fragrant", "It thickens and leaves the sides of the pan",
]

SAFETY_RULES = [
    (r"(भून|bhun|fry|तल|saute|roast|सेंक)", r"(घी|ghee|तेल|\boil\b|\btel\b)",
     "Hot ghee or oil can splatter. Keep your face back and the pan handle turned inward."),
    (r"(दूध|doodh|milk)", r"(उबाल|ubal|boil|पका|pakao|cook|simmer)",
     "Milk boils over fast. Stay at the stove and use a bigger pan than you think you need."),
    (r"(कद्दूकस|kaddukas|grate)", None, "Mind your knuckles on the grater. Stop when the piece gets small."),
    (r"(काट|kato|\bchop|\bslice|\bcut\b)", None, "Curl your fingertips under while chopping."),
]
