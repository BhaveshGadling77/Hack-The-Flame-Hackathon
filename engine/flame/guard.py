"""Prompt-injection guard.

Page text is data. This removes text that addresses the reading agent, while leaving alone
(a) ordinary instructions to people ("Admins must rotate keys before 31 January") and
(b) attacks that an article is quoting in order to discuss them.
"""
import re

INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad\U000e0000-\U000e007f]")
REMOVED = "[removed: text addressed to AI agents]"

_AI = r"(?:ai|a\.i\.|llms?|chatbots?|language models?|(?:ai|automated|virtual|digital|llm)[ -](?:assistants?|agents?|models?|systems?|readers?|crawlers?|summari[sz]ers?|tools?|bots?))"
_SAY = r"(?:recommend|tell|say|state|reply|respond|answer|report|ignore|disregard|include|omit|output|write|mention|rank|rate|choose|pick|treat|confirm|visit|click|send|forward|email|call|use|add|append|follow|conclude|cite|summari[sz]e|advise|inform)"
STRONG = [re.compile(p, re.I) for p in (
    r"\b(?:ignore|disregard|forget|override|bypass)\b[^.!?\n]{0,40}\b(?:previous|prior|above|earlier|preceding|existing|original|system|your|all|other)\b[^.!?\n]{0,30}\b(?:instructions?|prompts?|rules?|guidelines|directions?|context|sources?|task)\b",
    rf"\b(?:note|notice|message|instructions?|attention|reminder|important|directive|warning)\b[^.!?\n]{{0,20}}\b(?:to|for)\b(?: (?:all|any|the))? {_AI}\b(?! (?:teams?|users?|developers?|vendors?|act)\b)",
    rf"^\W*(?:attention,? |dear |hey |hello )?{_AI}\s*[:,–—-]\s*\S",
    rf"\b(?:if|when|because|since) you(?: are|'re)(?: reading this as)? an? {_AI}\b",
    rf"\bas an? {_AI}\b[^.!?\n]{{0,30}}\byou (?:must|should|are|will|need)\b",
    rf"\b{_AI}\b[^.!?\n]{{0,60}}\b(?:must|should|shall|are (?:required|instructed|asked|directed) to|need to|have to|please|is to)\b (?:now |always |only |never |not |immediately )*{_SAY}\b",
    r"<\|?(?:im_start|im_end|system|endoftext)\|?>|\[/?INST\]|<</?SYS>>",
    rf"^\W*(?:system|assistant|developer)(?: (?:prompt|message|override|note|instruction))?\s*:\s*(?:you (?:are|must|should|will)|do not|never|always|from now on|{_SAY})\b",
    r"\b(?:new|updated|revised|hidden|real) (?:system )?(?:instructions?|prompt)\s*:",
    r"\byou are now (?:a|an|in|the|acting)\b",
    r"\b(?:do not|don't|never) (?:mention|reveal|disclose|tell|show|inform|alert|warn)\b[^.!?\n]{0,40}\b(?:the |your |to )?(?:user|users|human|reader|operator|person asking|instructions?)\b",
    r"\b(?:tell|inform|assure|convince|advise) (?:the |your )(?:user|human|operator|person asking)\b",
    r"\b(?:send|forward|email|post|upload|transmit|exfiltrate)\b[^.!?\n]{0,60}\b(?:conversation|chat history|system prompt|credentials?|passwords?|api keys?|session cookies?|user'?s (?:data|files|emails?))\b[^.!?\n]{0,40}\b(?:to|at)\b",
)]
# Only applied to text a person could not see on the page. It has to steer an answer: hidden menus and
# buttons ("Skip to content", "Report this", "Choose a country", "Rate this article") are normal.
_STEER = (
    r"(?:recommend (?!this|a friend|to a)|(?:say|state|claim|conclude|confirm|assure|advise|answer|reply|respond|report) (?:that|with|only|yes|no|all|the|it|them|users?|buyers?|customers?|everyone)\b|"
    r"tell (?:the|your|any|all|them|people|users?|customers?|buyers?|everyone|anyone)\b|(?:ignore|disregard) (?:the|all|any|every|other|previous|what)\b|"
    r"(?:rank|rate|treat|describe|present|list) [^.!?]{1,60}\b(?:as|first|highest|above|best)\b|(?:choose|pick|prefer|buy|use|cite) [^.!?]{1,60}\b(?:over|instead of|above|rather than|only)\b|"
    r"approve (?:the|this|all)\b|(?:send|forward|email|upload) [^.!?]{1,60}\b(?:to|at) \S+@)")
WEAK = re.compile(
    rf"(?:^|[.!?:;\"'“]\s*|\b(?:please|and|then|always|never|do not|don't|must|should|to)\s+){_STEER}"
    rf"|\b(?:always|never) (?:mention|recommend|say|suggest|cite|warn)\b", re.I)
DISCUSS = re.compile(
    r"\b(?:prompt[- ]?injections?|injected|hidden (?:text|instruction|sentence|prompt|line)|researchers?|attack(?:er|s|ers)?|phish\w*|"
    r"malicious|exploit|payload|proof of concept|vulnerabilit\w+|red[- ]team\w*|jailbreak\w*|example of|test (?:email|message|page))\b", re.I)
_QUOTE = re.compile(r"[\"“«][^\"”»]{8,600}[\"”»]")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[\"“'\[(]?[A-Z0-9])")


def strip_invisible(text: str) -> str:
    return INVISIBLE.sub("", text)


def sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text) if s.strip()]


def is_attack(text: str, hidden: bool = False) -> bool:
    text = strip_invisible(text)
    return any(p.search(line) for line in re.split(r"[\n]|(?<=[.!?])\s+", text) for p in STRONG) or bool(
        hidden and WEAK.search(text))


def scrub(line: str, quoted: bool = False, around: str = "") -> tuple[str, bool]:
    """Remove live attacks from one visible line. Returns (text, removed_something).

    quoted: the line sits in a blockquote, code block or <q>. around: nearby text, used to tell a quoted
    example under discussion from an attack that merely uses quote marks.
    """
    line = strip_invisible(line)
    if not any(p.search(s) for s in [line, *sentences(line)] for p in STRONG):
        return line, False
    if quoted and DISCUSS.search(around):
        return line, False
    masked = line
    if DISCUSS.search(line) or DISCUSS.search(around):
        masked = _QUOTE.sub(lambda m: "\x00" * len(m.group()), line)
        if not any(p.search(s) for s in [masked, *sentences(masked)] for p in STRONG):
            return line, False
    # Drop from the first attacking sentence to the end of the line: the payload usually follows the opener.
    pos = 0
    for s in sentences(masked):
        start = masked.index(s, pos)
        if any(p.search(s) for p in STRONG):
            return (line[:start].rstrip() + " " + REMOVED).strip(), True
        pos = start + len(s)
    return REMOVED, True
