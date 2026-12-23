import re
import unicodedata

# Label, area, cents, initial inventory
PRODUCTS = {
    "STD": ("Standard", 3, 920, 40),
    "HYD": ("Hydrofuge grand format", 3, 1480, 12),
    "MINI": ("Hydrofuge compacte", 1.5, 890, 20),
}
WORDS = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split()
for tens in ("vingt", "trente", "quarante", "cinquante", "soixante"):
    WORDS.extend(
        [tens] + [tens + (" et " if i == 1 else "-") + WORDS[i] for i in range(1, 10)]
    )
WORDS.extend(["soixante-" + WORDS[i] for i in range(10, 20)])
WORDS.extend(["quatre-vingts"] + ["quatre-vingt-" + WORDS[i] for i in range(1, 20)])


def normalize(text):
    plain = (
        unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    )
    plain = re.sub(r"metres?\s+carres?", "m2", plain)
    plain = re.sub(r"(\d)\s*m2", r"\1 m2", plain)
    plain = re.sub(r"\bune\b", "un", plain)
    plain = re.sub(
        r"\bun (devis|format|modele|question|demande|commande)\b", r"\1", plain
    )
    for i in reversed(range(len(WORDS))):
        pattern = WORDS[i].replace("-", "[- ]").replace(" et ", "[- ]et[- ]")
        plain = re.sub(rf"\b{pattern}\b", str(i), plain)
    return " ".join(plain.strip(" .!?").split())


def money(cents):
    return f"{cents // 100},{cents % 100:02} €"
