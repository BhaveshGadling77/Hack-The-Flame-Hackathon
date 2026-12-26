"""Some PDFs lose the letters a printer joined together: "the court affrmed", "a fnancial report". Put them back."""
import re

_WORDS = """affirm confirm infirm first final financ find firm five fifth figur film fiscal fiduciar fight field suffici insuffici diffic offic effici profit confid confin config defici
    defin indefin conflict influenc inflict inflat influx reflect flow flexib fluid floor float""".split()
_FIED = "speci signi identi justi quali disquali modi classi certi noti satis veri uni clari simpli ampli scienti arti codi rati recti testi falsi nulli quanti paci magni bene".split()  # specific, identified, benefit
_EXACT = {"fle": "file", "fles": "files", "fled": "filed", "fling": "filing", "flings": "filings", "fne": "fine", "fnes": "fines", "fned": "fined", "fll": "fill", "flled": "filled",
          "fxed": "fixed", "faw": "flaw", "faws": "flaws", "fawed": "flawed", "trafc": "traffic", "traffc": "traffic"}
_LOST = {re.sub("f[il]", "f", w, count=1): w for w in _WORDS}
_STEM = re.compile(rf"\b(un|re|non|dis|mis|pre|over|under)?(?:({'|'.join(sorted(_LOST, key=len, reverse=True))})|({'|'.join(_FIED)})f(?=[cet]))", re.I)
_WHOLE = re.compile(rf"\b(?:{'|'.join(_EXACT)})\b", re.I)
SIGNS = re.compile(r"\b(?:affrm|frst|fnanc|fnd(?:s|ing)?\b|specifc|signifcan|suffcien|diffcult|offc[ei]|confrm|identifed|defned|beneft|confict|refect|infuenc)", re.I)


def lost_letters(text: str) -> bool:
    return len(SIGNS.findall(text)) >= 3


def _like(word: str, model: str) -> str:
    return word.upper() if model.isupper() and len(model) > 1 else word[0].upper() + word[1:] if model[0].isupper() else word


def restore(text: str) -> str:
    def stem(m):
        lost = m[2] or f"{m[3]}f"
        return (m[1] or "") + _like(_LOST[lost.lower()] if m[2] else f"{lost}i".lower(), lost)
    return _WHOLE.sub(lambda m: _like(_EXACT[m[0].lower()], m[0]), _STEM.sub(stem, text))
