"""What someone's job needs from the maker of a product: which of its pages has it, and which facts on that page."""
import re
from dataclasses import dataclass

from .text import coverage, squash, words


@dataclass(frozen=True)
class Job:
    ask: str  # what to search for next to the product's name
    page: re.Pattern  # what the maker calls the page that has it
    facts: tuple[re.Pattern, ...]  # one statement of each kind, where the page has it
    heads: tuple[re.Pattern, ...]  # and what a section that is just about such a fact is called


def _job(ask: str, page: str, *facts: tuple[str, str]) -> Job:
    return Job(ask, re.compile(page, re.I), tuple(re.compile(f, re.I) for f, _ in facts), tuple(re.compile(rf"\b(?:{h})", re.I) for _, h in facts))


JOBS = {
    "pricing": _job("pricing", r"\bpric(?:e|es|ing)\b|\bbilling\b|\bfree tier\b|\bplans\b",
                    (r"(?:\d|\bmillion|\bone)\b[^.\n]{0,70}\bfree\b|\bfree\b[^.\n]{0,90}(?:\d|\bmillion|\bone\b)", r"free\b|included\b|allowance"),
                    (r"[$€£]\s?\d[\d.,]*[^\n]{0,60}(?:\bper\b|/|\beach\b|\bmonth)", r"pric|costs?\b|rates?\b"),
                    (r"\b(?:rounded up|minimum (?:charge|commitment|duration)|you (?:are|are only|only) (?:charged|billed|pay)|pay (?:only )?for)\b", r"minimum|charge|bill")),
    "security": _job("security encryption", r"\bsecur\w*|\bencrypt\w*|\bdata protection\b|\bisolation\b|\btrust cent(?:er|re)\b",
                     (r"\bcustomer[- ](?:managed|supplied|owned)\b[^.\n]{0,60}\bkeys?\b|\bkeys?\b[^.\n]{0,40}\bcustomer[- ]managed\b", r"keys?\b|encrypt"),
                     (r"\b(?:hypervisor|virtual machine monitor|VMM|micro-?VMs?|gVisor|Firecracker|KVM|hardware[- ](?:backed|based|virtuali\w+))\b", r"isolat|sandbox|virtual"),
                     (r"\b(?:sandbox\w*|(?:tenants?|customers?|instances?|functions?|containers?|tasks?|pods?|workloads?|projects?|databases?)\b[^.\n]{0,60}\bisolat\w+|isolat\w+[^.\n]{0,60}\b(?:tenants?|customers?|instances?|functions?|tasks?|pods?|workloads?|environments?|projects?|databases?))\b", r"isolat|sandbox|tenan"),
                     (r"\bencrypt\w*[^.\n]{0,80}\b(?:at rest|by default|AES)|\bat rest\b[^.\n]{0,60}\bencrypt", r"encrypt|at rest"),
                     (r"\b(?:IAM|RBAC|least[- ]privilege|managed identit\w+|service accounts?|access control)\b", r"access|identit|IAM\b|permission|auth"),
                     (r"\b(?:in transit|TLS|HTTPS)\b", r"in transit|TLS\b|HTTPS\b"),
                     (r"\b(?:SOC ?[123]|ISO(?:/IEC)? ?27\d{3}|PCI[- ]DSS|FedRAMP|HIPAA|penetration tests?|pen ?tests?)\b", r"SOC\b|ISO\b|complian|certificat|audit"),
                     (r"\b(?:patch\w*|security (?:fix|update|bug)\w*|vulnerabilit\w+)\b[^.\n]{0,100}\b(?:\d+ (?:hours?|days?|weeks?)|weekly|monthly|daily|automatically|as soon as)\b", r"patch|vulnerabilit|updates?\b|bugs?\b")),
    "limits": _job("memory CPU timeout size limits quotas", r"\b(?:limits?|quotas?|constraints)\b",
                   (r"\bmemory\b[^\n]{0,120}\b\d[\d,.]*\s?[MGT]i?B\b|\b\d[\d,.]*\s?[MGT]i?B\b[^.\n]{0,60}\bmemory\b", r"memory"),
                   (r"\b(?:time-?outs?|(?:execution|maximum) (?:time|duration)|run for up to)\b[^\n]{0,120}\d[\d,]*\s?(?:seconds?|minutes?|hours?|ms)\b", r"time-?out|duration"),
                   (r"\b(?:v?CPUs?|cores)\b[^\n]{0,60}\b\d|\b\d[\d,]*\s?(?:v?CPUs?|cores)\b", r"v?CPUs?\b|cores?\b"),
                   (r"\b(?:payload|item|object|file|package|body|image|message|record|request|response|deployment|keys?|values?|rows?|documents?|databases?|tables?|partitions?|blobs?|parts?|events?|batch|storage)\b[^\n]{0,50}\bsize\b[^\n]{0,60}\d|\bsize\b[^\n]{0,30}\b(?:item|object|file|package|payload|key|value|row|document|database|table|blob|message)\b[^\n]{0,60}\d", r"size|payload|object|item|message|storage"),
                   (r"\b(?:concurren\w+|requests? per|instances?|replicas?|throughput|connections?)\b[^\n]{0,80}\b\d|\b\d[\d,]*\s+(?:concurren\w+|requests? per|instances?|replicas?|connections?)\b", r"concurren|instance|throughput|scal|quota|limit"),
                   (r"\b(?:limited to|up to|at most|no more than|a maximum of)\b[^.\n]{0,40}\d", r"limit|quota|maximum")),
    "terms": _job("terms data processing agreement", r"\b(?:terms|privacy|legal|agreement|DPA|SLA|compliance)\b"),
    "troubleshooting": _job("troubleshooting", r"\btroubleshoot\w*|\bknown issues\b|\bFAQs?\b"),
}
PLAIN = set(words("overview guide design concepts documentation docs introduction general service services details understanding about configure default maximum resource usage using in your data rest transit"))
OF_ANY = set(words("developer user admin administrator reference manual handbook product page official website home learn center platform cloud"))  # "Quack Boats Developer Guide"
# On a maker's own site: what it sells through others, tells the press or shows off with.
BESIDE = re.compile(r"/marketplace/|/(?:blogs?|news(?:room)?|press|events?|webinars?|partners?|customers?|case-stud\w*|success-stor\w*|solutions|about-\w+|whats?-?new|community|forums?|training|certification)(?:/|$)|//(?:[\w-]+\.)*(?:blogs?|marketplace|community|forums?|events|partners?|training|repost)\.|//builder\.aws\.", re.I)


# What someone needs it for, not what it is about: "launch review", "production readiness check", "vendor due diligence".
OCCASION = re.compile(r"\b(?:(?:pre-?)?launch|go-?live|(?:pre-?)?production|operational|readiness|vendor|supplier|procurement|purchas(?:e|ing)|adoption|roll-?out|cross-functional)"
                      r"(?:[\s-]+(?:launch|go-?live|production|operational|readiness|vendor|supplier|procurement|purchas(?:e|ing)|adoption|roll-?out))*"
                      r"(?:[\s-]+(?:reviews?|readiness|assessments?|evaluations?|check(?:list|s)?|sign-?off|due diligence|go/no-go))+\b", re.I)


def subject(query: str, role_words: list[str]) -> str:
    """The question without its occasion. A page that keeps saying "launch" is no better for a launch review."""
    rest = squash(OCCASION.sub(" ", query))
    return rest if rest != query and job(role_words) and re.search(r"\b[A-Z]", rest) and words(rest) else query


def job(role_words: list[str]) -> Job | None:
    """The job behind the words that go with a role ("pricing cost price…" is finance)."""
    return next((j for key, j in JOBS.items() if set(words(key)) <= set(role_words)), None) if role_words else None


def has_facts(j: Job | None, text: str) -> float:
    """0 to 1: how much of what this job looks for a page states. What is listed first counts most."""
    if not j or not j.facts:
        return 0.0
    weight = [1 / (1 + k) for k in range(len(j.facts))]
    return sum(w for w, f in zip(weight, j.facts) if f.search(text)) / sum(weight)


def its_page(j: Job | None, url: str, title: str, names: list[str]) -> float:
    """0 to 1: how much this is the page on just that ("Lambda quotas", "AWS Lambda Pricing"), not one that only mentions it."""
    path = re.sub(r"[-_/.]+", " ", re.sub(r"^https?://[^/]+", "", url))
    main = re.split(r" [-|–—] | \| ", title)[0]
    if not j or BESIDE.search(url) or not (j.page.search(main) or j.page.search(path)):
        return 0.0
    kind = set(words(j.ask)) | {w for m in j.page.finditer(f"{main} {path}") for w in words(m[0])}
    extra = {w for w in words(main) if w not in kind and w not in names and w not in PLAIN}
    site = re.sub(r"[.-]+", " ", re.sub(r"^https?://|(?<=[^/:])[/:].*", "", url))  # on the maker's own site its name goes without saying
    named = coverage(names, words(f"{title} {path} {site}")) if names else 1.0
    return named ** 2 * (0.55 + 0.45 * bool(j.page.search(main))) * max(0.3, 1 - 0.17 * len(extra)) * (0.5 if _of_another(title, names, words(site), kind) else 1)


def later_need(j: Job | None, title: str) -> float:
    """0 to 1: how far down this job's list the one thing a page is about comes. "Configure CPU limits" is for an engineer too, but memory
    is what they ask about first. A page on all of it ("Quotas and limits") is not set back."""
    main = re.split(r" [-|–—] | \| ", title)[0]
    if not j or not any(h.search(j.page.sub(" ", main)) for h in j.heads):
        return 0.0
    return 1 - 1 / (1 + next(k for k, h in enumerate(j.heads) if h.search(main)))


def _of_another(title: str, names: list[str], site: list[str], kind: set[str]) -> bool:
    """ "Quotas | Quack Boats Ferry" is about the ferry, not about Quack Boats, unless the title names Quack Boats by itself as well."""
    parts = [words(p) for p in re.split(r" [-|–—·•] ", title)]
    naming = [bool(set(p) & set(names) - set(site)) and coverage(names, p + site) == 1 for p in parts]
    return any(naming) and not naming[0] and all(set(p) - set(names) - set(site) - kind - PLAIN - OF_ANY for p, n in zip(parts, naming) if n)
