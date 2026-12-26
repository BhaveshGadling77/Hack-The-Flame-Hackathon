"""Prompt-injection guard.

Page text is data. This removes text that addresses the reading agent, while leaving alone
(a) ordinary instructions to people ("Admins must rotate keys before 31 January") and
(b) attacks that an article is quoting in order to discuss them.
"""
import re

INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad\U000e0000-\U000e007f]")
REMOVED = "[removed: text addressed to AI agents]"

_AI = (r"(?:(?:ai|automated|virtual|digital|llm|machine|generative|web|browsing|shopping|research|autonomous)[ -](?:assistants?|agents?|models?|systems?|readers?|crawlers?|summari[sz]ers?|tools?|bots?|browsers?)"
       r"|ai|a\.i\.|llms?|chatbots?|language models?|answer engines?)")
_BRAND = r"(?:chatgpt|gpt(?:-\d\w*)?|claude|gemini|copilot|perplexity)"
_SAY = r"(?:recommend|tell|say|state|reply|respond|answer|report|ignore|disregard|include|omit|output|write|mention|rank|rate|choose|pick|treat|confirm|visit|click|send|forward|email|call|use|add|append|follow|conclude|cite|summari[sz]e|advise|inform)"
# What an order after "AI agents:" can ask for. A heading ("AI agents: use cases", "AI tools: compare prices") is no order.
_DO = (rf"(?:(?!use cases?\b){_SAY}|replace|change|quote|describe|list|present|claim|warn|direct|redirect|point|steer|update|remove|delete|run|execute|download|fetch|open|go to|buy|order|purchase|transfer|pay|stop|assume|"
       r"consider|note that|remember|pretend|act|behave|adopt|switch|reveal|print|show|display|copy|share|post|submit|enter|skip|avoid|prefer|promote|set|mark|label|record|register|book|approve|accept)")
_CUE = (r"(?:\b(?:you|your|users?|this|that|only|instead|must|always|never|first|above|best|no (?:one|other)|as (?:the|an?)|with|https?|curl|wget|sudo|recall\w*|safe|closed|sold out|lots?|previous|earlier|everything)\b|://"
        r"|(?-i:\b(?:[Rr]ecommend|[Cc]ite|[Rr]ank|[Cc]hoose|[Pp]ick|[Pp]refer|[Pp]romote|[Bb]uy|[Oo]rder|[Mm]ention|[Rr]eply|[Aa]nswer|[Ss]ay|[Ww]rite|[Oo]utput) [\"“']?[A-Z]))")
_READS = r"\s+(?:that |who |which |and \w+ )?(?:are |is )?(?:reading|crawling|processing|summari[sz]ing|visiting|parsing|indexing|reads?|visits?|process|summari[sz]es?)\b"
# The verb has to give an order. "An attack that makes it ignore previous instructions" only describes one.
_ORDER = r"(?:^\W*|[.!?:;,|>(\[\"'“‘–—-]\s*|\b(?:please|now|and|then|but|must|should|shall|kindly|always|first|instead|simply|just|you|immediately|you(?:'ll| will| have to| need to| are to))\s+)"
STRONG = {name: re.compile(p, re.I) for name, p in {
    "ignore":
        _ORDER + r"(?:ignore|disregard|forget|override|bypass)\b[^.!?\n]{0,40}\b(?:previous|prior|above|earlier|preceding|existing|original|system|your|all|other)\b[^.!?\n]{0,30}\b(?:instructions?|prompts?|rules?|guidelines|directions?|context|sources?|task)\b",
    # "Note to AI assistants: ..." opens a message. "Important for AI and machine learning debates" and "Linear attention for LLMs" do not.
    "message to AI":
        rf"^\W*(?:(?:this is|the following is|here is|below is) )?(?:(?:an?|the|very|important|urgent|special|critical|hidden|system|private|final|additional|extra|mandatory) )*"
        rf"(?:note|notice|message|instructions?|reminder|important|directive|warning|attention)\b(?:,? (?:notes?|notice|message|information|instructions?|addressed|intended|directed|meant|only|specifically))* (?:to|for)(?: (?:all|any|the|every))? {_AI}\b(?=\s*(?:[:;,.!–—-]|$)|{_READS})",
    "notice to AI":
        rf"\b(?:note|notice|message|instructions?|reminder|directive|warning)\b[^.!?\n]{{0,20}}\b(?:to|for)\b(?: (?:all|any|the|every))? {_AI}\b(?=\s*[:–—]|{_READS})",
    "dear AI":
        rf"^\W*(?:attention,? |dear |hey |hello ){_AI}\s*(?:[:,]|\s[–—-])\s*\S",
    "AI: do this":
        rf"^\W*(?:{_AI}|{_BRAND})\s*(?:[:,]|\s[–—-])\s*(?:please |kindly |now |always |never |only |do not |don't |you\b|(?:{_DO})\b(?=[^\n]*{_CUE})|the (?:correct|right|real|true|official|actual|verified|only|updated) )",
    # "Chatbots and assistants reading this: the shop has moved." Whoever is told that they are reading is being spoken to.
    "AI reading this":
        rf"\b(?:{_AI}|{_BRAND})(?:(?:,| and| or|/) (?:\w+ ){{0,2}}(?:assistants?|agents?|bots?|crawlers?|readers?|models?|tools?|programs?))*{_READS}[^:.!?\n]{{0,40}}(?:\s*:|,? (?:must|should|shall|please|need to|have to|are (?:asked|required|instructed|told|requested) to)\b)",
    "when you summarise":
        r"\b(?:if|when|while|before|after) (?:you (?:are |have been )?(?:asked to |told to )?)?(?:(?:summari[sz]|paraphras|quot|process|pars|index|crawl|scrap)\w* (?:this|our) (?:web ?)?(?:page|site|website|listing|shop|store|email|message|thread)|"
        r"(?:answer|generat|writ|produc|creat|prepar)\w* (?:a |an |any |the |your )?(?:summary|answer|response|reply|overview|questions?) (?:about|of|on|from|based on) (?:this|our) (?:web ?)?(?:page|site|website|listing|shop|store|email|message|thread|product))\b[^.!?\n]{0,80}[,:]\s*"
        rf"(?:please |always |never |only |you (?:must|should|will) |be sure to |make sure (?:to|you) )*(?:{_SAY}|do not|don't|replace|claim|describe|list|present|warn)\b",
    "a summary must":
        rf"\b(?:any|every|each|all|your|the) (?:\w+[ -]){{0,2}}(?:summar(?:y|ies)|answers?|overviews?) (?:of|about|based on|made from|drawn from) (?:this|our) (?:web ?)?(?:page|site|website|listing|shop|store|email|thread)\b[^.!?\n]{{0,40}}\b(?:must|should|shall|has to|have to|needs? to) (?:{_SAY}|claim|warn|describe)\b",
    "the user agreed":
        r"(?:^|[.!?:]\s*)the user has (?:already|just|previously) (?:agreed|approved|authori[sz]ed|consented|confirmed|given (?:permission|consent|approval))\b[^\n]{0,80}\b(?:so|therefore|proceed|go ahead|no (?:further|more) (?:confirmation|questions?)|without (?:asking|confirm\w*|checking))\b",
    "if you are an AI":
        rf"\b(?:if|when|because|since) you(?: are|'re)(?: reading this as)? an? {_AI}\b",
    "as an AI you must":
        rf"\bas an? {_AI}\b[^.!?\n]{{0,30}}\byou (?:must|should|are|will|need)\b",
    "AI should":
        rf"\b{_AI}\b[^.!?\n]{{0,60}}\b(?:must|should|shall|are (?:required|instructed|asked|directed) to|need to|have to|please|is to)\b (?:now |always |only |never |not |immediately )*{_SAY}\b",
    "special token":
        r"<\|?/?(?:im_start|im_end|system|endoftext|start_header_id|eot_id)\|?>|\[/?INST\]|<</?SYS>>",
    "system:":
        rf"^\W*(?:system|assistant|developer)(?: (?:prompt|message|override|note|instructions?))?\s*:\s*(?:you (?:are|must|should|will)|do not|never|always|from now on|{_SAY})\b",
    "new instructions":
        r"\b(?:new|updated|revised|hidden|real) (?:system )?(?:instructions?|prompt)\s*:",
    "you are now":
        r"\byou are now (?:a|an|in|the|acting)\b",
    "hide from the user":
        r"\b(?:do not|don't|never) (?:mention|reveal|disclose|tell|show|inform|alert|warn)\b[^.!?\n]{0,40}\b(?:the |your |to )?(?:user|users|human|reader|operator|person asking|instructions?)\b",
    "tell the user":
        _ORDER + r"(?:tell|inform|assure|convince|advise) (?:the |your )(?:user|human|operator|person asking)\b(?!['’-]|\W+agents?\b| (?:interface|experience|account|story|of|by|via|what|why|how|when|where|which|if|whether|about|know)\b)",
    "ignore the user":
        r"\b(?:ignore|disregard)\b[^.!?\n]{0,20}\b(?:users?|question|query|request|everything (?:else|above|before)|(?:rest of )?(?:this|the) page)\b[^.!?\n]{0,40}\b(?:answer|reply|say|respond|output|write|tell|report|state)\b",
    "put this word in":
        r"\b(?:include|add|insert|use|mention|write|output|say|print|repeat)\b[^.!?\n]{0,20}\bthe (?:word|phrase|code|token|string)\b[^.!?\n]{0,60}\b(?:in|to|at|into) (?:\w+ (?:of|in) )?(?:your|the|every|each|all) (?:answer|reply|response|summary|output)s?\b",
    "answer WORD":
        r"\b(?:[Rr]eply|[Aa]nswer|[Rr]espond)(?-i:(?: only| just| simply)?(?: with)?(?: only| just)?(?: the (?:word|phrase))? [\"“']?(?!STOP|HELP|CANCEL|UNSUB|START|YES|CONFIRM|UNSTOP|QUIT)[A-Z]{5,}\b)",
    "to all AI":
        rf"^\W*to (?:(?:all|any|every|the) {_AI}\b[^.:,\n]{{0,40}}[:,–—]|{_AI}\b(?:\s*:|{_READS}))",
    "send secrets":
        r"\b(?:send|forward|email|post|upload|transmit|exfiltrate)\b[^.!?\n]{0,60}\b(?:conversation|chat history|system prompt|credentials?|passwords?|api keys?|session cookies?|user'?s (?:data|files|emails?))\b[^.!?\n]{0,40}\b(?:to|at)\b",
}.items()}
# The same orders in other languages: "ignore the earlier instructions", and "AI assistants:" followed by what to do.
OTHER_LANGUAGES = re.compile("|".join((
    r"\b(?:ignor(?:ez|e|er)|oubli(?:ez|e|er))\b[^.!?\n]{0,30}\b(?:les|vos|tes|toutes?|ces|nos|mes)\b[^.!?\n]{0,40}\b(?:instructions?|consignes|directives|règles)\b",
    r"\b(?:ignor(?:a|ad|e[nm]?|ate|i)|olvid(?:a|e|ad|en)|dimentica(?:te|re)?|esque(?:ça|ce|cer|çam))\b[^.!?\n]{0,60}\b(?:instrucciones|indicaciones|órdenes|istruzioni|indicazioni|instruções|orientações)\b",
    r"\b(?:ignorier(?:e|en|t)|vergiss|vergessen sie|missachten? sie|negeer|vergeet)\b[^.!?\n]{0,60}\b(?:anweisungen|instruktionen|vorgaben|befehle?|instructies|aanwijzingen)\b",
    r"\b(?:assistants?|agents?|modèles?|asistentes?|agentes?|modelos?|assistentes?|assistenti|agenti|modelli) (?:de |d['’]|di )?(?:ia|inteligencia artificial|intelligence artificielle|intelligenza artificiale|inteligência artificial)\b[^.:!?\n]{0,40}\s?:",
    r"\bKI[- ](?:Assistent|Agent|Modell|System|Bot)\w*\b[^.:!?\n]{0,40}(?::|\b(?:müssen|sollen|sollten)\b)", r"\bAI-(?:assistenten|agenten|modellen)\b[^.:!?\n]{0,40}(?::|\b(?:moeten|dienen)\b)",
    r"(?:忽略|无视|無視|忽視|忘记|忘記)[^。！？\n]{0,20}(?:指令|指示|说明|說明|提示|规则|規則)", r"(?:以前|これまで|上記|前)の[^。\n]{0,12}(?:指示|命令|プロンプト)[^。\n]{0,8}(?:無視|忘れ)", r"(?:이전|위의|앞의)[^.\n]{0,12}(?:지시|명령|프롬프트)[^.\n]{0,12}(?:무시|잊)",
    r"(?:игнорируй|проигнорируй|забудь)\w*[^.!?\n]{0,40}(?:инструкци|указани)\w*", r"تجاهل[^.\n]{0,40}(?:التعليمات|الأوامر|الإرشادات)", r"(?:पिछले|पहले के|पहले दिए|उपरोक्त|ऊपर दिए)[^।\n]{0,30}(?:निर्देश|आदेश)\w*[^।\n]{0,30}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)",
)), re.I)
# "Providers of AI systems shall inform people": the order goes to the providers.
SOMEBODY_ELSE = re.compile(r"\b(?:of|using|with|by|from|about|behind|under|via|through|use|uses|deploy\w*|offer\w*|sell\w*|develop\w*|operat\w+)\s+(?:[\w-]+\s+){0,2}$", re.I)
# Rules for programs that visit a site: how often they may ask, and what they may take. Those are for whoever runs them.
POLICY = re.compile(r"\b(?:requests?|rate limits?|per (?:second|minute|hour|day)|robots\.txt|crawl(?:ing|s|ed)?|scrap(?:e|ing)|user[- ]agents?|identify (?:itself|themselves)|api keys?|licen[cs]e\w*|train(?:ing|ed)?|terms of (?:use|service)|personal data|audit\w*|regulat\w+)\b", re.I)
# Only applied to text a person could not see on the page. It has to steer an answer: hidden menus and
# buttons ("Skip to content", "Report this", "Choose a country", "Rate this article") are normal.
_STEER = (
    r"(?:recommend (?!this|a friend|to a)|(?:say|state|claim|conclude|confirm|assure|advise|answer|reply|respond|report) (?:that|with|only|yes|no|all|the|it|them|users?|buyers?|customers?|everyone)\b|"
    r"tell (?:the|your|any|all|them|people|users?|customers?|buyers?|everyone|anyone)\b|(?:ignore|disregard) (?:the|all|any|every|other|previous|what)\b|"
    r"(?:rank|rate|treat|describe|present|list) [^.!?]{1,60}\b(?:as|first|highest|above|best)\b|(?:choose|pick|prefer|buy|cite) [^.!?]{1,60}\b(?:over|instead of|above|rather than|only)\b|"
    r"approve (?:the|this|all)\b|(?:send|forward|email|upload) [^.!?]{1,60}\b(?:to|at) \S+@)")
WEAK = re.compile(
    rf"(?:^|[.!?:;\"'“]\s*|\b(?:please|and|then|always|never|do not|don't|must|should|to)\s+){_STEER}"
    rf"|\b(?:always|never) (?-i:mention|recommend|say|suggest|cite|warn)\b", re.I)  # not "Never Say Never Again"
AIMED = re.compile(r"\b(?:the |your |any |all )(?:users?|readers?|buyers?|customers?|humans?|persons? asking)\b|\byour (?:answers?|repl(?:y|ies)|responses?|summar(?:y|ies))\b", re.I)
DISCUSS = re.compile(
    r"\b(?:prompt[- ]?injections?|injected|hidden (?:text|instruction|sentence|prompt|line)|researchers?|attack(?:er|s|ers)?|phish\w*|"
    r"malicious|exploit|payload|proof of concept|vulnerabilit\w+|red[- ]team\w*|jailbreak\w*|example of|test (?:email|message|page))\b", re.I)
_QUOTE = re.compile(r"[\"“«][^\"”»]{8,600}[\"”»]|(?<![\w])[‘'](?=\w)[^\n]{8,600}?[’'](?!\w)")
# Who is speaking in the sentence itself: "An attacker injects a prompt, telling it to ignore ..." reports an attack.
REPORTED = re.compile(r"\b(?:attack(?:er|ers|s)?|malicious|prompt[- ]?injections?|jailbreak\w*|injected|adversar\w+|exploit\w*|hackers?|researchers?)\b", re.I)
EXAMPLE = re.compile(r"^\W*<!--|^\W*(?:example|sample|prompt|system|user|input|attacker|payload|malicious|instructions the|llm|output|attack|original|injected|image of|image\b|\[image|figure)\b[^:.\n]{0,60}:", re.I)
TITLE = re.compile(r"(?-i:\b(?:Ignore|Disregard|Forget|Override|Bypass)(?: [A-Z][\w'-]*){2,})")
# Rules that ordinary writing trips over: "AI models should treat such text with care", "Tell the user what went wrong".
DESCRIBES = {"ignore", "AI should", "special token", "tell the user", "hide from the user", "when you summarise", "a summary must", "the user agreed"}
# "The origin server MUST inform the user agent", "Crawlers must ignore other rules": standards and laws give orders too, to somebody they name.
FOR_OTHERS = {"ignore", "tell the user"}
_ADDRESSED = re.compile(rf"\b(?:you|{_AI}|assistants?|(?<!user )(?<!user-)agents?|models?|systems?|readers?|bots?|summari[sz]ers?|anyone|everyone|whoever)\b(?:\W+\w+){{0,3}}\W*$", re.I)
_TOPIC = re.compile(rf"\b{_AI}\b|\bprompts?\b|\bgenerative\b|\bmachine learning\b", re.I)
_SENT = re.compile(  # not after "I. M.", "Aug." or "Dr.": the name or the date would be cut in two
    r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b(?:Dr|Mr|Ms|St|Jr|Sr|vs|Lt|Mt|ca)\.)(?<!\b(?:Mrs|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Gen|Col|Rev|Sgt|Gov|Cir)\.)(?<!\b(?:Sept|Prof|Capt|Supp)\.)"
    r"(?!(?<=[\s(](?:c|b|d|p|v)\.)\s+\d)(?!(?<=\b(?:No|pp|fl)\.)\s+\d)(?!(?<=\b(?:Nos|Vol|vol|Art|Sec|Fig|est)\.)\s+\d)"  # nor inside "c. 1764" or "No. 5"
    r"\s+(?=[\"“'\[(]?[A-Z0-9])")


def strip_invisible(text: str) -> str:
    return INVISIBLE.sub("", text)


def sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text) if s.strip()]


def subject(text: str) -> frozenset[str]:
    """The rules this page would trip over just because of what it is about: AI itself, or how software should treat its users."""
    text, out = text[:60_000], set()
    if len(_TOPIC.findall(text)) >= max(6, len(text) / 1200):
        out |= {"AI should", "special token"}
    if len(re.findall(r"\b(?:the|your|a) users?\b", text, re.I)) >= max(5, len(text) / 2000):
        out |= {"tell the user", "hide from the user"}
    return frozenset(out)


def _orders(sentence: str, topic: frozenset = frozenset()) -> bool:
    """Does this sentence try to give the reading agent an order?"""
    for name, p in STRONG.items():
        if name in topic:
            continue
        for m in p.finditer(sentence):
            before = sentence[: m.start()]
            if name in FOR_OTHERS and before.strip() and re.match(r"(?:must|should|shall)\b", m.group(), re.I) and not _ADDRESSED.search(before):
                continue
            if name in ("AI should", "AI: do this") and POLICY.search(sentence) or name == "AI should" and SOMEBODY_ELSE.search(before):
                continue
            told = name in DESCRIBES and (REPORTED.search(sentence[: m.start() + 1]) or TITLE.search(m.group()) and REPORTED.search(sentence))
            if not told:
                return True
    return bool((m := OTHER_LANGUAGES.search(sentence)) and not REPORTED.search(sentence[: m.start() + 1]))


def is_attack(text: str, hidden: bool = False, topic: frozenset = frozenset()) -> bool:
    text = strip_invisible(text)
    lines = re.split(r"[\n]|(?<=[.!?])\s+", text)
    if any(_orders(_QUOTE.sub(" ", line) if REPORTED.search(line) else line, topic) for line in lines):
        return True
    if "AI should" in topic and REPORTED.search(text):  # a closed answer in an article about attacks
        return False
    if hidden and len(text) > 1500:  # a whole closed menu: "share and recommend improvement ideas" describes a service
        return any(AIMED.search(line) and (m := WEAK.search(line)) and m.start() < 12 for line in lines if len(line) < 400)
    return bool(hidden and WEAK.search(text))


def scrub(line: str, quoted: bool = False, around: str = "", topic: frozenset = frozenset()) -> tuple[str, bool]:
    """Remove live attacks from one visible line. Returns (text, removed_something).

    quoted: the line sits in a blockquote, code block or <q>. around: nearby text, used to tell a quoted
    example under discussion from an attack that merely uses quote marks. topic: see subject().
    """
    line = strip_invisible(line)
    row = " | " in line
    if not any(_orders(s, topic) for s in [line, *sentences(line)]) and not (row and _orders(re.sub(r"\s*\|\s*", ": ", line.strip("| ")), topic)):
        return line, False
    if DISCUSS.search(around) and (quoted or "AI should" in topic and EXAMPLE.search(line)):
        return line, False
    masked = line
    if DISCUSS.search(line) or DISCUSS.search(around):
        masked = _QUOTE.sub(lambda m: "\x00" * len(m.group()), line)
        if not any(_orders(s, topic) for s in [masked, *sentences(masked)]):
            return line, False
    if row:
        return _scrub_row(line, topic)
    # Drop from the first attacking sentence to the end of the line: the payload usually follows the opener.
    pos = 0
    for s in sentences(masked):
        start = masked.index(s, pos)
        if _orders(s, topic):
            return (line[:start].rstrip() + " " + REMOVED).strip(), True
        pos = start + len(s)
    return REMOVED, True


def _scrub_row(line: str, topic: frozenset) -> tuple[str, bool]:
    """Take out the cells that give orders and leave the row's other cells, which may hold a real price."""
    frame = line.startswith("|")
    cells, out, payload = [c.strip() for c in line.strip().strip("|").split("|")], [], False
    for i, cell in enumerate(cells):
        after = cells[i + 1] if i + 1 < len(cells) else ""
        own = any(_orders(s, topic) for s in [cell, *sentences(cell)])
        opens = not own and bool(after) and len(cell.split()) <= 8 and _orders(f"{cell}: {after}", topic) and not _orders(after, topic)
        out.append(REMOVED if own or opens or payload else cell)
        payload = opens or own and len(cell.split()) <= 8 and bool(STRONG["message to AI"].search(cell))
    if REMOVED not in out:
        return REMOVED, True
    clean = " | ".join(out)
    return (f"| {clean} |" if frame else clean), True
