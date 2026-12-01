import json
import re
import unicodedata

from backend.config import ROOT


def normalize(name):
    return re.sub(r"[\s.·_-]+", "", unicodedata.normalize("NFKC", name).casefold()).strip()


ALIASES = json.loads((ROOT / "data/catalog/ingredient_aliases.json").read_text())
LOOKUP = {normalize(name): key for key, names in ALIASES.items() for name in [key, *names]}


def skincare_source_text(row):
    """Dataset-authored ingredient explanations, not generated model reasoning."""
    return '\n'.join(dict.fromkeys([row['answer'], *[
        item['text'] for item in row.get('ingredient_explanations', [])]]))


def canonical(name):
    name = name.rstrip(' *')
    name = re.sub(r"\(\s*[\d,.]+\s*(?:ppm|ppb|%)\s*\)$", "", name, flags=re.I)
    name = re.sub(r"\s+[\d,.]+\s*(?:ppm|ppb|%)$", "", name, flags=re.I)
    return LOOKUP.get(normalize(name), "raw:" + normalize(name))


def split_ingredients(raw):
    # Commas inside parentheses must not split one ingredient name.
    parts = [x.strip() for x in re.split(r"(?:(?<!\d)[,，]|[,，](?!\d)|[;；@])(?![^()]*\))", raw.replace('\n', ' ')) if x.strip()]
    if len(parts) == 1:
        words = re.split(r"\s+(?![^()]*\))", parts[0])
        if len(words) > 5 and all(re.search(r"[가-힣]", word) for word in words):
            return words
    return parts


def split_formulas(raw):
    markers = list(re.finditer(r"\[([^\]\n]+)\]|【([^】\n]+)】", raw))
    if len(markers) < 2:
        return []
    return [{"label": match.group(1) or match.group(2), "raw": raw[match.end():markers[index + 1].start() if index + 1 < len(markers) else len(raw)].strip()} for index, match in enumerate(markers)]


def ingredient_ids(raw):
    return sorted(set(canonical(x) for x in split_ingredients(raw)))


def present_in_text(name, text):
    key = canonical(name)
    names = ALIASES.get(key, [name])
    def pattern(alias):
        suffix = r"(?=$|[^\w]|(?:은|는|이|가|을|를|과|와|의|등|이나|나)(?=$|[^\w])|성분)" if re.search(r"[가-힣]", alias) else r"(?![A-Za-z0-9])"
        return r"(?<![\w])" + re.escape(alias) + suffix
    for alias in names:
        for match in re.finditer(pattern(alias), text, re.I):
            # A space or hyphen in a modified name is not an ingredient boundary.
            if re.search(r'(?:[\w]-|(?:에틸|ethyl)\s+)$', text[:match.start()], re.I):
                continue
            if re.match(r'\s*(?:유도체|derivatives?\b|의\s*(?:\w+\s+){0,2}유도체)', text[match.end():], re.I):
                continue
            return True
    return False


def supporting_passages(name, text):
    if canonical(name) in ('water', 'fragrance', 'ethanol', 'alcohol_denat'):
        return []
    sentences = re.split(r"(?<=[.!?。])\s+|\n", text)
    negative = r"피하|피할|피해야|피하는|제외|삼가|사용하지|권장하지|추천하지|자극을 유발|자극적|주의"
    return [sentence for sentence in sentences if present_in_text(name, sentence) and not re.search(negative, sentence)]


def supports_candidate(name, text):
    return bool(supporting_passages(name, text))
