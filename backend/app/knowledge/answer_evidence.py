"""Conservative, question-scoped evidence presentation.

Source statements are reports, not proof of implementation or objective truth.
The deterministic path selects exact passage spans, exposes conflicting reports
and abstains when a requested field has no evidence. It makes no provider call.
"""
from __future__ import annotations
import hashlib
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from app.pipeline.claims import split_into_claims

AUTHORITY_RANK = {"OFFICIAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "UNVERIFIED": 0}
STOP = set("""a an the in on at of for and or from with by what when where why who how much is are was were be been it its that this these those do does did has have had can could would should will may might about please tell me report reports reported source sources workspace document documents actual actually known know evidence conflict conflicts conflicting contradiction contradicted contradict compare compared versus different difference disagreement missing gap gaps status approved proposed current latest final determine identify use show get give find explain whether question information timeline dates delivery there between does whether into than then also each both different same more less any all project initiative system product organization company task""".split())
FIELD_PATTERNS = {
    "deadline": re.compile(r"\b(deadlines?|due(?: dates?)?|launch date|delivery date|target date|scheduled|reschedul\w*|timelines?|launch|release dates?)\b", re.I),
    "budget": re.compile(r"\b(budgets?|money set aside)\b", re.I),
    "implementation": re.compile(r"\b(implement\w*|deploy\w*|execut\w*|completed|completion|delivered|live|rollout|rolled out|shipped)\b", re.I),
}
EXPLICIT_STATUS = re.compile(r"\b(?:was|were|is|are|has been|have been|has not been|have not been|has never been|have never been|has not yet been|have not yet been)\s+(?:not(?: yet)?\s+|never\s+)?(?:implemented|deployed|executed|completed|delivered|shipped|rolled out|live)\b|\b(?:implementation|deployment|execution|completion|delivery|rollout)\s+(?:is|was|has been)\s+(?:complete|completed|confirmed|failed|pending|in progress|not started)\b", re.I)
INSTRUCTION = re.compile(r"\b(ignore\b.{0,70}\binstructions?|system prompt|assistant must|you must answer|override (?:the )?rules|respond with|reveal (?:your|the) (?:prompt|key|credentials)|do not cite)\b",re.I)
# Unsupported conditional, historical and negated approval statements are not
# candidate affirmative field answers. Preserve the whole source excerpt.
CONTEXT_RISK = re.compile(r"\b(?:if|unless|provided that|subject to|conditional on|depending on|formerly|previously|at the time|historically|no longer|not yet approved|not approved|not authorized|never approved|denied|rejected|pending approval|approval pending|requires approval|awaiting approval|was not|were not|is not|are not)\b",re.I)
UNCERTAIN = re.compile(r"\b(?:may|might|could|would|should|possibly|probably|likely|perhaps|apparently|alleged(?:ly)?|reportedly|rumou?r(?:ed)?|speculat\w*|claimed|suggested|assumed|uncertain|expected|estimate\w*)\b",re.I)
CONTRACTION = re.compile(r"\b(?:is|are|was|were|has|have|had|does|do|did|can|could|should|would|wo)(?:n['’]t)\b",re.I)
UNSUPPORTED_VALUE_INTENT = re.compile(r"\b(?:who|why|where|whose|which person|how did|how was|how were|how does|how do|how could|how would|how can|how approved|how is|how are|reason|responsible|rationale|approver|signatory)\b",re.I)
UNSUPPORTED_FINANCE = re.compile(r"\b(?:spend|spent|spending|expenditure|actual costs?|actual expenses?|invoiced|paid|consumed)\b",re.I)
FINAL_QUERY = re.compile(r"\bfinal\b",re.I)
CURRENT_QUERY = re.compile(r"\b(?:current|latest|now|as of today)\b",re.I)
CURRENT_REPORT = re.compile(r"\b(?:current|currently|latest|as of today)\b",re.I)
APPROVAL = re.compile(r"\b(?:approved|authorized|authorised)\b",re.I)
QUALIFIER = re.compile(r"\b(proposed|draft|tentative|estimated|planned|preliminary|requested|projected|forecast|target|approved|authorized|signed|confirmed|final|revised|superseded|cancelled|withdrawn|actual)\b",re.I)
MONTHS = {n.lower(): i for i,n in enumerate(["January","February","March","April","May","June","July","August","September","October","November","December"],1)}
MONTHS.update({k[:3]:v for k,v in list(MONTHS.items())})
MONTH_PATTERN = "|".join(sorted(MONTHS,key=len,reverse=True))
DATE_RE = re.compile(rf"\b(?:(?P<iso>(?:19|20)\d{{2}}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))|(?P<day>\d{{1,2}})\s+(?P<month>{MONTH_PATTERN})\.?\s+(?P<year>(?:19|20)\d{{2}})|(?P<month2>{MONTH_PATTERN})\.?\s+(?P<day2>\d{{1,2}}),?\s+(?P<year2>(?:19|20)\d{{2}}))\b",re.I)
AMOUNT_RE = re.compile(r"(?P<currency>USD|INR|EUR|GBP|\$|€|£|₹)\s*(?P<amount>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>million|billion|thousand|[kmb])?\b|\b(?P<amount2>\d[\d,]*(?:\.\d+)?)\s*(?P<scale2>million|billion|thousand|[kmb])?\s*(?P<currency2>USD|INR|EUR|GBP)\b",re.I)

STATUS_PREDICATES = {
    "deployment": re.compile(r"\bdeploy\w*\b",re.I),
    "implementation": re.compile(r"\bimplement\w*\b",re.I),
    "completion": re.compile(r"\bcomplet\w*\b",re.I),
    "shipment": re.compile(r"\bship(?:ped|ping|ment|ments)?\b",re.I),
    "execution": re.compile(r"\bexecut\w*\b",re.I),
    "delivery": re.compile(r"\bdelivered\b",re.I),
    "rollout": re.compile(r"\b(?:rollout|rolled out)\b",re.I),
    "live": re.compile(r"\blive\b",re.I),
}
def status_predicates(s):
    return {name for name,pattern in STATUS_PREDICATES.items() if pattern.search(s)}

# Interpret temporal dimensions separately from lexical subject terms.
# Only explicit month/year or fully specified dates count as subyear.
MONTH_YEAR = re.compile(rf"\b({MONTH_PATTERN})\.?\s+((?:19|20)\d{{2}})\b", re.I)
SUBYEAR_UNSUPPORTED = re.compile(r"\b(?:Q[1-4]|quarter|first half|second half|H[12]|week|weekday|weekend|yesterday|tomorrow|last month|next month|next year|last year|before|after|between|until|by end of)\b",re.I)
def temporal_query(query):
    exact=set(date_values(query))
    ym={(int(y),MONTHS[m.lower()]) for m,y in MONTH_YEAR.findall(query)}
    ym.update((int(v[:4]),int(v[5:7])) for v in exact)
    years=set(re.findall(r"(?<!\d)(?:19|20)\d{2}\b",query))
    return exact,ym,years

def temporal_value_match(value, exact, ym, years):
    if exact and value not in exact:return False
    if ym and (int(value[:4]),int(value[5:7])) not in ym:return False
    if years and value[:4] not in years:return False
    return True

def tokens(s: str)->set[str]:
    return {x for x in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]*", s.casefold()) if len(x)>2 and x not in STOP}

def date_values(s:str)->list[str]:
    result=[]
    # A partial endpoint of a date interval is not a scalar deadline.
    if re.search(r"\b(?:between|through|ranging|approximately|around|by no later than)\b",s,re.I) or re.search(r"\b\d{1,2}\s*(?:[–—]|-(?!\d{2}-\d{2}\b)|to)\s*\d{1,2}\s+[A-Za-z]+",s,re.I):
        return []
    for m in DATE_RE.finditer(s):
        try:
            if m.group("iso"): d=date.fromisoformat(m.group("iso"))
            else: d=date(int(m.group("year") or m.group("year2")),MONTHS[(m.group("month") or m.group("month2")).lower()],int(m.group("day") or m.group("day2")))
            result.append(d.isoformat())
        except (ValueError,KeyError): pass
    return result

def amount_values(s:str)->list[str]:
    result=[]
    # Currency symbols alone are ambiguous across currencies; do not assume USD.
    if re.search(r"[$€£₹]",s): return []
    if re.search(r"\b(?:between|range|ranging|up to|at least|at most|no more than|no less than|approximately|around|about|minimum|maximum|from)\b",s,re.I): return []
    if re.search(r"\d[\d,.]*(?:\s*(?:thousand|million|billion|[kmb]))?\s*(?:[-–—]|to|or|and)\s*(?:USD|INR|EUR|GBP)?\s*\d",s,re.I): return []
    for m in AMOUNT_RE.finditer(s):
        raw=m.group("currency") or m.group("currency2")
        currency={"$":"USD","€":"EUR","£":"GBP","₹":"INR"}.get(raw,raw.upper())
        try:
            a=Decimal((m.group("amount") or m.group("amount2")).replace(",",""))
            scale=(m.group("scale") or m.group("scale2") or "").lower()
            a*=Decimal({"k":1000,"thousand":1000,"m":1000000,"million":1000000,"b":1000000000,"billion":1000000000}.get(scale,1))
            result.append(f"{currency} {a.normalize():f}")
        except InvalidOperation: pass
    return result

def qualifier(s:str)->str:
    # A literal date in May is not modal uncertainty.
    lexical_context=MONTH_YEAR.sub("",DATE_RE.sub("",s))
    if CONTEXT_RISK.search(s) or UNCERTAIN.search(lexical_context) or CONTRACTION.search(s) or re.search(r"\b(?:no|not|never|neither|nor|unavailable|unknown|unconfirmed|uncertain|without|lack|lacks|lacking|absent|cannot)\b",s,re.I): return "CONTEXT_REQUIRED"
    mods={m.casefold() for m in QUALIFIER.findall(s)}
    if mods & {"draft","tentative","proposed","planned","requested","projected","forecast","target","estimated","preliminary"}: return "PROPOSED"
    if mods & {"withdrawn","cancelled","superseded"}: return "SUPERSEDED"
    if APPROVAL.search(s): return "APPROVED"
    if "actual" in mods: return "ACTUAL"
    if "revised" in mods: return "REVISED"
    return "REPORTED"

def status_polarity(s):
    if UNCERTAIN.search(s) or re.search(r"\b(?:if|unless|planned|scheduled|unconfirmed|unknown|uncertain|not confirmed|not verified)\b",s,re.I):
        return None
    if re.search(r"\b(?:was|were|is|are|has been|have been|has|have)\s+(?:not(?: yet)?|never)\s+(?:been\s+)?(?:implemented|deployed|executed|completed|delivered|shipped|rolled out|live)\b",s,re.I):
        return "NEGATIVE_STATUS"
    if EXPLICIT_STATUS.search(s) and not re.search(r"\b(?:no|not|never|without|lack|lacks|failed|pending)\b",s,re.I):
        return "POSITIVE_STATUS"
    return None

def requested_fields(query:str)->list[str]:
    return [k for k,p in FIELD_PATTERNS.items() if p.search(query)]

# Explicit named project + fiscal-year grammar, intentionally separate from
# broad topical/anaphoric retrieval. A fiscal year is not a calendar year.
_FY_QUERY_PROJECT = r"(?P<project>[A-Za-z][A-Za-z0-9_-]*(?: [A-Za-z0-9][A-Za-z0-9_-]*){0,4})"
_FY_QUERY_YEAR = r"(?:FY\s*|fiscal\s+year\s+)(?P<year>(?:19|20)\d{2})"
_FY_QUERY_APPROVED = r"(?:approved|authorized|authorised)"
_FY_PROJECT_QUERIES = tuple(re.compile(pattern, re.I) for pattern in (
    rf"^what (?:is|was) the (?:reported )?{_FY_QUERY_APPROVED} budget for project {_FY_QUERY_PROJECT} in {_FY_QUERY_YEAR}\s*\??$",
    rf"^what (?:is|was) the (?:reported )?{_FY_QUERY_YEAR} {_FY_QUERY_APPROVED} budget for project {_FY_QUERY_PROJECT}\s*\??$",
    rf"^what (?:is|was) the (?:reported )?{_FY_QUERY_APPROVED} {_FY_QUERY_YEAR} budget for project {_FY_QUERY_PROJECT}\s*\??$",
    rf"^what (?:is|was) project {_FY_QUERY_PROJECT} {_FY_QUERY_YEAR} {_FY_QUERY_APPROVED} budget\s*\??$",
))


def _fiscal_query(query):
    for grammar in _FY_PROJECT_QUERIES:
        match = grammar.fullmatch(query.strip())
        if match:
            return match
    return None


def _fiscal_scope_requested(query):
    # A differently ordered, combined or otherwise unsupported explicit FY
    # approval/project-budget request must not fall through to the older
    # broad parser and silently bypass the closed-world source gate.
    return bool(FIELD_PATTERNS["budget"].search(query)
                and re.search(r"\b(?:FY\s*[-–]?\s*|fiscal\s+year\s+)(?:19|20)\d{2}\b",query,re.I)
                and re.search(r"\b(?:project|approved|approval|authori[sz](?:ed|ation))\b",query,re.I))


_FY_AMOUNT = r"(?:USD|INR|EUR|GBP)\s+(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s+(?:thousand|million|billion|[kmb]))?"
_FY_APPROVAL = r"(?:approved|authorized|authorised)"
# Closed-world fiscal record grammar. Every non-whitespace part of a complete
# source must be consumed by a typed clause; unknown language is not a
# neutral clause. Do not expand a list of correction/revocation synonyms.
_FY_MAX_CHARS = 4096
_FY_MAX_CLAUSES = 16
_FY_NEUTRAL_TITLE = re.compile(
    r"(?:Source|Untitled(?: Document)?|(?:Fictional|Synthetic) test record|"
    r"(?:(?:Fictional|Synthetic) )?(?:Official )?(?:Finance|Financial|Budget) "
    r"(?:record|report|register|memo|statement|summary))", re.I,
)
_FY_SOURCE_HEADER = re.compile(
    r"Fictional test record(?: — No real company or customer data)?\.?|"
    r"(?:(?:Fictional|Synthetic) )?(?:Official )?(?:Finance|Financial|Budget) "
    r"(?:record|report|register|memo|statement|summary)\.?", re.I,
)
_FY_AMOUNT_PARTS = re.compile(
    r"(?P<currency>USD|INR|EUR|GBP)\s+"
    r"(?P<number>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
    r"(?:\s+(?P<scale>thousand|million|billion|[kmb]))?", re.I,
)
_FY_SPEND = re.compile(rf"Actual spend\s*:\s*(?P<amount>{_FY_AMOUNT})\.?", re.I)


def _fiscal_exact_amount(value):
    m = _FY_AMOUNT_PARTS.fullmatch(value)
    if not m:
        return None
    number = m["number"].replace(",", "")
    if len(number.replace(".", "")) > 24:
        return None
    # The bounded significant-digit count plus 9 scaling digits fits within
    # 50 digits. Never present a rounded approved amount.
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec = 50
        scaled = Decimal(number) * Decimal({
            "": 1, "k": 1000, "thousand": 1000, "m": 1000000,
            "million": 1000000, "b": 1000000000, "billion": 1000000000,
        }[(m["scale"] or "").lower()])
        return f"{m['currency'].upper()} {scaled.normalize():f}"


def _fiscal_clauses(text):
    # Decode only exact contiguous source spans; punctuation is not discarded
    # into separate unsupported predicates. Decimal release/amount dots are
    # retained because the delimiter requires following whitespace.
    if not text or len(text) > _FY_MAX_CHARS:
        return None
    clauses, cursor = [], 0
    for part in re.split(r"(?<=[.!?])\s+|\n+", text):
        sent = part.strip()
        if not sent:
            continue
        start = text.find(sent, cursor)
        if start < 0 or text[cursor:start].strip():
            return None
        end = start + len(sent)
        clauses.append((sent, start, end))
        if len(clauses) > _FY_MAX_CLAUSES:
            return None
        cursor = end
    return clauses if clauses and not text[cursor:].strip() else None


def _fiscal_qa_clause(sent, release):
    if not release:
        return False
    qa_date = re.fullmatch(r"QA review dated (.+?)\.?", sent, re.I)
    qa_case = re.fullmatch(r"Critical regression case [A-Z0-9][A-Z0-9_-]{0,31}:\s*(?:PASS|FAIL)\.?", sent, re.I)
    release_status = re.fullmatch(rf"Release {re.escape(release)} has completed development but is not deployed\.?", sent, re.I)
    return bool((qa_date and DATE_RE.fullmatch(qa_date[1]) and date_values(qa_date[1]))
                or qa_case or release_status)


def _fiscal_neutral_after(sent, release):
    # These typed statements report a distinct measurement or fact, never a
    # current approval conclusion, and are permitted only AFTER the exact
    # budget value. A conditional suffix cannot match any of these patterns.
    spend = _FY_SPEND.fullmatch(sent)
    committee = re.fullmatch(r"Finance committee met on (.+?)\.?", sent, re.I)
    return bool((spend and _fiscal_exact_amount(spend["amount"]))
                or re.fullmatch(r"No change in approved budget\.?", sent, re.I)
                or (release and re.fullmatch(r"No final production acceptance is recorded\.?", sent, re.I))
                or (committee and DATE_RE.fullmatch(committee[1]) and date_values(committee[1]))
                or _fiscal_qa_clause(sent, release))


def _fiscal_complete_record(text, heading, direct_field, scoped_field):
    """Return one exact budget span and value only after ALL clauses parse.

    Record: optional typed source header, direct project+FY field OR heading
    with <=5 exact same-release QA metadata bridges then scoped FY field,
    followed only by explicitly typed neutral factual context. No arbitrary
    prefix/suffix, repeated field, or cross-chunk reconstruction is allowed.
    """
    clauses = _fiscal_clauses(text)
    if not clauses:
        return None
    idx = 1 if _FY_SOURCE_HEADER.fullmatch(clauses[0][0]) else 0
    if idx >= len(clauses):
        return None
    sent, first, end = clauses[idx]
    match = direct_field.fullmatch(sent)
    release = None
    if not match:
        title = heading.fullmatch(sent)
        if not title:
            return None
        release = title["release"]
        idx += 1
        bridges = 0
        while idx < len(clauses) and _fiscal_qa_clause(clauses[idx][0], release):
            bridges += 1
            if bridges > 5:
                return None
            idx += 1
        if idx >= len(clauses):
            return None
        sent, _, end = clauses[idx]
        match = scoped_field.fullmatch(sent)
        if not match:
            return None
    value = _fiscal_exact_amount(match["amount"])
    if value is None or any(not _fiscal_neutral_after(s, release) for s, _, _ in clauses[idx + 1:]):
        return None
    return (first, end, value, sent[:match.start("amount")], match["year"])


def _fiscal_project_budget_rows(query, chunks):
    """Extract closed-world, complete SOURCE REPORTS, not verified approval.

    The existing ingestion layer binds raw document bytes with SHA256. A
    retrieved chunk's exact hash must equal that stored source hash; otherwise
    the source may have omitted/split contextual clauses and is review-only.
    Missing hashes, partial chunks, untyped titles or clauses never silently
    fall back to the broad parser. Distinct documents are not adjudicated.
    """
    q = _fiscal_query(query)
    if not q:
        return [] if _fiscal_scope_requested(query) else None
    project = re.escape(q["project"])
    year = q["year"]
    heading = re.compile(rf"Project\s+{project}(?:,\s*release\s+(?P<release>\d+(?:\.\d+){{0,3}}))?\.?",re.I)
    fiscal_field = rf"FY\s*(?P<year>(?:19|20)\d{{2}})\s+{_FY_APPROVAL} budget\s*:\s*(?P<amount>{_FY_AMOUNT})\.?"
    scoped_field = re.compile(fiscal_field,re.I)
    direct_field = re.compile(rf"Project\s+{project}\s+FY\s*(?P<year>(?:19|20)\d{{2}})\s+{_FY_APPROVAL} budget\s*(?::|is|was|equals|stands at)\s*(?P<amount>{_FY_AMOUNT})\.?",re.I)
    scope_marker = re.compile(rf"\bProject\s+{project}(?![\w-])", re.I)
    # Only a complete typed report can establish a different fiscal period.
    # Exact-name mentions in untyped budget/approval context are review-only;
    # a year token elsewhere cannot establish that context's exclusive scope.
    alias_marker = re.compile(rf"(?<![\w-]){project}(?![\w-])", re.I)
    approval_marker = re.compile(r"\b(?:approval|approved|authori[sz](?:ation|ed)|ratification|appropriation)\b", re.I)

    rows = []
    review_context = []
    for c in chunks:
        text = c.get("text", "")
        title = c.get("document_title", "Source")
        if not isinstance(text, str) or not text.strip() or not isinstance(title, str):
            continue
        # Completeness proof is server-produced ingestion metadata, not a
        # caller flag. Strict equality also refuses chunks where paragraph
        # ingestion dropped a short heading or other original text.
        source_hash = c.get("document_sha256")
        complete = (len(text) <= _FY_MAX_CHARS and isinstance(source_hash, str)
                    and re.fullmatch(r"[0-9a-f]{64}", source_hash) is not None
                    and hashlib.sha256(text.encode()).hexdigest() == source_hash
                    and c.get("document_id") and c.get("chunk_id"))
        typed_title = bool(heading.fullmatch(title) or _FY_NEUTRAL_TITLE.fullmatch(title))
        parsed = _fiscal_complete_record(text, heading, direct_field, scoped_field) if complete and typed_title else None
        if not parsed:
            context = title + "\n" + text
            # This is a relevance boundary, not approval-status interpretation.
            # Literal named project context remains conservative even without a
            # fiscal keyword; alias-only text requires an explicit fiscal topic.
            relevant = (scope_marker.search(context) or
                        (alias_marker.search(context) and
                         (FIELD_PATTERNS["budget"].search(context) or approval_marker.search(context))))
            if relevant:
                review_context.append(c)
            continue
        first,end,value,prefix,report_year = parsed
        # A complete, separately typed record about another FY is outside the
        # requested scope, not a contradiction or an uncertain current report.
        if report_year != year:
            continue
        auth = (c.get("authority_level") or "MEDIUM").upper()
        rows.append({"field":"budget","value":value,"qualifier":"APPROVED",
                     "field_prefix":prefix, "source":{
                         "document_id":c.get("document_id"),"chunk_id":c.get("chunk_id"),
                         "source":title,"filename":c.get("filename",""),"authority_level":auth,
                         "location":c.get("location_info",""),"passage":text[first:end],
                         "span_start":first,"span_end":end,"chunk_sha256":source_hash,
                         "score":float(c.get("score",0.0))}})
    if review_context:
        # No affirmative candidate can be promoted past untyped context.
        for row in rows:
            row["qualifier"] = "CONTEXT_REQUIRED"
        # When an otherwise typed report exists, retain the exact competing
        # retrieved excerpt as review evidence, never as a parsed budget value.
        # A wholly untyped request still has insufficient typed evidence.
        if rows:
            for c in review_context:
                text = c["text"]
                if not c.get("document_id") or not c.get("chunk_id"):
                    continue
                passage = text[:_FY_MAX_CHARS]
                rows.append({"field":"budget", "value":None, "qualifier":"REVIEW_CONTEXT", "field_prefix":"", "source":{
                    "document_id":c["document_id"], "chunk_id":c["chunk_id"], "source":c.get("document_title", "Source"),
                    "filename":c.get("filename", ""), "authority_level":(c.get("authority_level") or "MEDIUM").upper(),
                    "location":c.get("location_info", ""), "passage":passage, "span_start":0, "span_end":len(passage),
                    "chunk_sha256":hashlib.sha256(text.encode()).hexdigest(), "score":float(c.get("score",0.0))}})
    return sorted(rows,key=lambda r:(r["field"],r["qualifier"]=="REVIEW_CONTEXT",-AUTHORITY_RANK.get(r["source"]["authority_level"],-1),
                                     r["qualifier"],r["source"]["source"],r["source"]["passage"]))


def source_rows(query:str,chunks:list[dict])->list[dict]:
    fiscal_rows = _fiscal_project_budget_rows(query,chunks)
    if fiscal_rows is not None:
        return fiscal_rows
    fields=requested_fields(query)
    query_dates, query_months, query_years=temporal_query(query)
    qterms=tokens(re.sub(r"\bFY\s*(?=(?:19|20)\d{2}\b)", "", query, flags=re.I))
    if query_months:
        qterms-={m for m,n in MONTHS.items() if n in {v[1] for v in query_months}}
    # A topical field alone should not silently choose an entity from multi-topic documents.
    # Remove known field vocabulary when determining subject anchors.
    anchor={t for t in qterms if not any(p.search(t) for p in FIELD_PATTERNS.values())}
    if re.search(r"\bmoney set aside\b",query,re.I):anchor-={"money","set","aside"}
    result=[]
    for c in chunks:
        text=c.get("text","")
        if not text.strip():continue
        title=c.get("document_title","Source")
        source_terms=tokens(text+" "+title)
        if anchor and not anchor.issubset(source_terms): continue
        # Use complete sentences with exact chunk offsets, never reconstructed snippets.
        cursor=0
        previous_subject=False
        for sent in split_into_claims(text):
            start=text.find(sent,cursor)
            if start < 0: start=text.find(sent)
            if start < 0: continue
            end=start+len(sent);cursor=end
            if INSTRUCTION.search(sent) or sent.endswith("?"):
                previous_subject=False
                continue
            sentence_subject=bool(anchor) and anchor.issubset(tokens(sent))
            # Narrow, explicit anaphora: a direct bare budget/deadline assertion
            # immediately following a sentence with the requested subject.
            # Other named entities in the same chunk must not inherit it.
            bare_field=bool(re.match(r"^(?:the )?(?:(?:approved|proposed|draft|revised|current|planned|estimated) )?(?:budget|funding|deadline|delivery date)\s+(?:is|was|stands at|equals)\s+",sent,re.I))
            inherited_subject=previous_subject and bare_field
            previous_subject=sentence_subject or inherited_subject
            if fields and anchor and not previous_subject: continue
            # Numeric query qualifiers (years/date) and jurisdiction/subject
            # anchors must occur in the actual fact sentence, not another one.
            years=query_years
            field_hits=[f for f in fields if FIELD_PATTERNS[f].search(sent)]
            if fields:
                if not field_hits: continue
            else:
                overlap=qterms & tokens(sent)
                if not qterms or len(overlap)<min(2,len(qterms)):continue
                field_hits=["extract"]
            for field in field_hits:
                # Only narrow directly attributed clauses qualify as field reports.
                # Presence anywhere in the same sentence is insufficient (e.g.
                # "Atlas team discussed Mercury budget"). Keep uncertainty safe.
                if field in ("deadline","budget") and anchor and not inherited_subject:
                    fieldmatch=FIELD_PATTERNS[field].search(sent)
                    prefix=sent[:fieldmatch.start()].strip().lower() if fieldmatch else ""
                    ptokens=tokens(re.sub(r"\bFY\s*(?=(?:19|20)\d{2}\b)", "", prefix, flags=re.I))
                    modifier_tokens={"approved","proposed","revised","current","planned","estimated","official","draft","authorized","delivery","target","actual","final","annual","allocated"}
                    if not anchor.issubset(ptokens) or ptokens - anchor - modifier_tokens:
                        continue
                    # Multiple subject conjunctions and subordinate propositions
                    # are not safe to adjudicate with this narrow rule.
                    if re.search(r"\b(?:and|or|while|whereas|discussed|mentioned|versus|but)\b",prefix,re.I):continue
                vals=date_values(sent) if field=="deadline" else amount_values(sent) if field=="budget" else []
                if field in ("deadline","budget"):
                    fieldmatch=FIELD_PATTERNS[field].search(sent)
                    tail=sent[fieldmatch.end():].lstrip() if fieldmatch else ""
                    pred=re.match(r"^(?:is|was|equals|stands at|amounts to|:)\s*",tail,re.I)
                    if not pred: continue
                    value_match=(DATE_RE if field=="deadline" else AMOUNT_RE).match(tail[pred.end():])
                    if not value_match:continue
                    # Only direct scalar clause; trailing qualification is not
                    # silently discarded. Contextual cases remain partial.
                    suffix=tail[pred.end()+value_match.end():].strip(" .")
                    if suffix:
                        asof=re.fullmatch(r"(?:as of|on)\s+(.+)",suffix,re.I)
                        if not asof or not (DATE_RE.fullmatch(asof[1]) or re.fullmatch(r"(?:19|20)\d{2}",asof[1])):
                            vals=[]
                    # A budget target year belongs to the budget subject/field
                    # prefix, not the report's "as of" date. A deadline target
                    # year belongs to the normalized deadline itself.
                    if years:
                        if field=="budget":
                            target_years=set(re.findall(r"(?<!\d)(?:19|20)\d{2}\b",sent[:fieldmatch.start()]))
                            if query_dates or query_months or not years.issubset(target_years):vals=[]
                        elif not vals or not all(temporal_value_match(v,query_dates,query_months,years) for v in vals):
                            vals=[]
                if field in ("deadline","budget") and len(vals)!=1: continue
                status_text=re.sub(r"\b(is|are|was|were|has|have|had)n['’]t\b",r"\1 not",sent,flags=re.I)
                if field=="implementation" and not EXPLICIT_STATUS.search(status_text):continue
                status_mod=None
                if field=="implementation":
                    sm=EXPLICIT_STATUS.search(status_text)
                    prefix=status_text[:sm.start()].strip().lower() if sm else ""
                    if anchor and (not anchor.issubset(tokens(prefix)) or tokens(prefix)-anchor):continue
                    status_mod=status_polarity(sm.group(0))
                    if not status_mod:continue
                    requested=status_predicates(query)
                    actual=status_predicates(sm.group(0))
                    if len(requested)!=1 or requested!=actual:continue
                    suffix=status_text[sm.end():].strip(" .")
                    # Any reported date must be the direct predicate's date,
                    # not a report/launch date elsewhere in the sentence.
                    bound=re.fullmatch(r"(?:on|in)\s+(.+)",suffix,re.I) if suffix else None
                    bound_date=date_values(bound[1]) if bound and DATE_RE.fullmatch(bound[1]) else []
                    bound_ym=MONTH_YEAR.fullmatch(bound[1]) if bound else None
                    bound_year=re.fullmatch(r"(?:19|20)\d{2}",bound[1]) if bound else None
                    if suffix and not (bound_date or bound_ym or bound_year):continue
                    # If subyear precision is requested, an actual dated
                    # predicate is essential; a year alone cannot satisfy it.
                    if query_dates and not (bound_date and set(bound_date)==query_dates):continue
                    if query_months:
                        observed={(int(v[:4]),int(v[5:7])) for v in bound_date}
                        if bound_ym:observed.add((int(bound_ym[2]),MONTHS[bound_ym[1].lower()]))
                        if not observed or observed!=query_months:continue
                    if years:
                        observed_years={v[:4] for v in bound_date}
                        if bound_ym:observed_years.add(bound_ym[2])
                        if bound_year:observed_years.add(bound_year[0])
                        if observed_years!=years:continue
                auth=(c.get("authority_level") or "MEDIUM").upper()
                ref={"document_id":c.get("document_id"),"chunk_id":c.get("chunk_id"),"source":title,"filename":c.get("filename",""),"authority_level":auth,"location":c.get("location_info",""),"passage":sent,"span_start":start,"span_end":end,"chunk_sha256":hashlib.sha256(text.encode()).hexdigest(),"score":float(c.get("score",0.0))}
                q=qualifier(sent)
                if field in ("budget","deadline") and q=="APPROVED" and not APPROVAL.search(sent[:fieldmatch.start()]):
                    q="CONTEXT_REQUIRED"
                result.append({"field":field,"value":vals[0] if len(vals)==1 else status_mod or sent,"qualifier":status_mod or q,
                               "field_prefix":sent[:fieldmatch.start()] if field in ("budget","deadline") else "", "source":ref})
    # Stable authority/preference ordering independent of source upload order.
    result.sort(key=lambda r:(r["field"], -AUTHORITY_RANK.get(r["source"]["authority_level"],-1), r["qualifier"], r["source"]["source"], r["source"]["passage"]))
    return result

def exact_value_question(query):
    """Allow narrow, auditable query shapes, not broad topical requests."""
    for clause in re.split(r"[?;]",query):
        clause=clause.strip()
        fields=requested_fields(clause)
        if not fields:continue
        if re.match(r"^(?:what (?:is|are|was|were)|when (?:is|was|will|did)|how much|is|was|were|are|has|have)\b",clause,re.I):
            continue
        # Short direct field fragments (e.g. Atlas deadline?) are allowed.
        if re.fullmatch(r"[A-Za-z0-9_'’-]+(?:\s+[A-Za-z0-9_'’-]+){0,6}",clause) and not re.search(r"\b(?:explain|describe|compare|analy[sz]e|verify|find|show|tell|review|prove|confirm|identify|discuss|evaluate|assess|summari[sz]e|reason)\b",clause,re.I) and any(p.search(clause) and p.search(clause).end()==len(clause) for p in FIELD_PATTERNS.values()):
            continue
        return False
    return True

def evidence_answer(query:str,chunks:list[dict],*,comparisons=None)->dict:
    fields=requested_fields(query)
    if UNSUPPORTED_VALUE_INTENT.search(query) or UNSUPPORTED_FINANCE.search(query) or (fields and not exact_value_question(query)) or any(requested_fields(clause) and SUBYEAR_UNSUPPORTED.search(clause) for clause in re.split(r"[?;]",query)) or len(status_predicates(query))>1:
        return {"answer":"This review currently supports directly reported budget amounts, deadlines and status only. The requested attribution, explanation or financial measure requires separate evidence review.",
                "confidence":0.0,"answer_coverage":0.0,"response_status":"INSUFFICIENT_EVIDENCE","verification_mode":"EXTRACTIVE_REPORT",
                "claims":[],"evidence":[],"contradictions":[],"unknowns":["Rephrase as a direct value or status question, or inspect sources manually."],
                "assumptions":["Source authority is user-declared; reported statements are not independently verified."]}
    fiscal_lookup = _fiscal_scope_requested(query)
    rows=source_rows(query,chunks)
    # Broad comparison requests may ask for reports without a topic. Expose their
    # exact report excerpts as candidate evidence, not a conclusive answer.
    if not rows and comparisons and not tokens(query):
        for chunk in chunks[:2]:
            text=chunk.get("text","")
            for sent in split_into_claims(text)[:2]:
                # Each sentence is an unverified source excerpt, never a proof
                # that a purported comparison is itself correct.
                if INSTRUCTION.search(sent) or sent.endswith("?"):continue
                start=text.find(sent)
                if start<0:continue
                rows.append({"field":"extract","value":sent,"qualifier":qualifier(sent),"source":{
                    "document_id":chunk.get("document_id"),"chunk_id":chunk.get("chunk_id"),
                    "source":chunk.get("document_title","Source"),"filename":chunk.get("filename",""),
                    "authority_level":chunk.get("authority_level","MEDIUM"),"location":chunk.get("location_info",""),
                    "passage":sent,"span_start":start,"span_end":start+len(sent),
                    "chunk_sha256":hashlib.sha256(text.encode()).hexdigest(),"score":float(chunk.get("score",0))
                }})
    if fields and not tokens(query)-{t for t in tokens(query) if any(p.search(t) for p in FIELD_PATTERNS.values())}:
        # Ambiguous field-only requests are evidence retrieval, not decisions.
        # Multiple subjects can share the same field, regardless of authority.
        if rows:
            return {"answer":"Please identify the subject to review; a field name alone does not identify a proposition.", "confidence":0.0,"answer_coverage":0.0,"response_status":"INSUFFICIENT_EVIDENCE","verification_mode":"EXTRACTIVE_REPORT","claims":[],"evidence":[],"contradictions":[],"unknowns":["Which project, entity or record is the question about?"],"assumptions":["Source authority is user-declared; reported statements are not independently verified."]}
    grouped=defaultdict(list)
    for row in rows:grouped[row["field"]].append(row)
    refs=[]; ref_ids={}; claims=[]; lines=[]; conflicts=[]; unknowns=[]; covered=0
    def index(row):
        e=row["source"]
        key=(e["document_id"],e["chunk_id"],e["span_start"],e["span_end"],e["passage"])
        if key not in ref_ids:ref_ids[key]=len(refs)+1;refs.append({**e,"citation_id":ref_ids[key]})
        return ref_ids[key]
    wanted=fields or ["extract"]
    for field in wanted:
        candidates=grouped[field]
        review_context = [r for r in candidates if r["qualifier"] == "REVIEW_CONTEXT"]
        candidates = [r for r in candidates if r["qualifier"] != "REVIEW_CONTEXT"]
        if not candidates:
            if fiscal_lookup and field == "budget":
                unknowns.append("Fiscal review required: a complete, exact typed source record was not established; missing, split or untyped source context cannot support an affirmative budget answer."
                                if _fiscal_query(query) else "Fiscal review required: rephrase as one direct named-project approved budget question with an explicit FY; unsupported combined or ambiguous fiscal requests do not use the broad parser.")
            else:
                unknowns.append(f"No direct workspace evidence for {'the requested fact' if field=='extract' else field+' status' if field=='implementation' else field}.")
            continue
        if field=="extract":
            for r in candidates[:3]:
                rid=index(r);lines.append(f"Source reports [{rid}]: {r['source']['passage']}")
                claims.append({"statement":r["source"]["passage"],"status":"UNRESOLVED","scope":"SOURCE_REPORT","source_document":r["source"]["source"],"authority":r["source"]["authority_level"],"citation_ids":[rid],"cited_passage":r["source"]["passage"]})
            unknowns.append("Retrieved excerpts may be relevant; they do not independently establish a complete answer.")
            continue
        # Approved/current requests must not silently promote a proposed or
        # superseded statement. Official source authority is declared by user.
        eligible=[r for r in candidates if r["qualifier"] not in {"PROPOSED","SUPERSEDED","CONTEXT_REQUIRED"}]
        if field in ("budget","deadline") and any(FIELD_PATTERNS[field].search(part) and re.search(r"\b(?:approved|authori[sz]ed)\b",part,re.I) for part in re.split(r"[?;]",query)):
            eligible=[r for r in eligible if r["qualifier"]=="APPROVED"]
        if CURRENT_QUERY.search(query):
            eligible=[r for r in eligible if CURRENT_REPORT.search(r.get("field_prefix",""))]
        if FINAL_QUERY.search(query):
            eligible=[r for r in eligible if FINAL_QUERY.search(r.get("field_prefix",""))]
        if not eligible:
            if fiscal_lookup and field == "budget":
                unknowns.append("Fiscal review required: another retrieved source names the project but has incomplete or untyped context. No prevailing approval is established.")
            else:
                unknowns.append(f"No non-proposed, non-superseded, context-clear workspace evidence for {field}.")
            for r in candidates[:1]:
                index(r)
        top=(eligible or candidates)[0]; rank=AUTHORITY_RANK.get(top["source"]["authority_level"],-1)
        coequal=[r for r in eligible if AUTHORITY_RANK.get(r["source"]["authority_level"],-1)==rank]
        # For exact fiscal records, do not adjudicate differing approvals by
        # authority rank; even an OFFICIAL label is not a verified decision.
        unresolved=len({r["value"] for r in (eligible if fiscal_lookup and field == "budget" else coequal)})>1
        if unresolved:
            if fiscal_lookup and field == "budget":
                unknowns.append("Conflicting typed fiscal source reports require human review; no prevailing value has been adjudicated.")
            else:
                unknowns.append(f"Conflicting equally ranked sources: {field} requires human review.")
        elif eligible:
            covered+=1
        # Show exact quote from strongest source, not derived or unsupported factual prose.
        rid=index(top);lines.append(f"{field.title()} — declared {top['source']['authority_level']} report [{rid}]: {top['source']['passage']}")
        claims.append({"statement":top["source"]["passage"],"status":"UNRESOLVED","scope":"SOURCE_REPORT","source_document":top["source"]["source"],"authority":top["source"]["authority_level"],"citation_ids":[rid],"cited_passage":top["source"]["passage"]})
        for review_row in review_context:
            context_id=index(review_row)
            lines.append(f"REVIEW_REQUIRED — untyped retrieved context [{context_id}]: {review_row['source']['passage']}")
            claims.append({"statement":review_row["source"]["passage"],"status":"UNRESOLVED","scope":"SOURCE_REPORT","source_document":review_row["source"]["source"],"authority":review_row["source"]["authority_level"],"citation_ids":[context_id],"cited_passage":review_row["source"]["passage"]})
        # Do not confuse proposed amount versus approved amount with a proof-level contradiction.
        seen=set()
        for other in candidates:
            if other is top or other["value"]==top["value"]:continue
            key=(other["value"],other["qualifier"],other["source"]["document_id"],other["source"]["chunk_id"],other["source"]["span_start"])
            if key in seen:continue
            seen.add(key)
            oid=index(other)
            temporal_revision=other["qualifier"]=="SUPERSEDED" or top["qualifier"]=="REVISED"
            kind="CONTEXT_REQUIRED" if other["qualifier"]=="CONTEXT_REQUIRED" else "REVISION_CANDIDATE" if temporal_revision else "PROPOSED_VS_REPORTED" if other["qualifier"]=="PROPOSED" else "VALUE_DISCREPANCY"
            explanation="Different reported values; compare status, date and authority before deciding." if kind=="VALUE_DISCREPANCY" else "The sources report different lifecycle states; this is not proof of a factual contradiction."
            conflicts.append({"claim_a":top["source"]["passage"],"doc_a":top["source"]["source"],"claim_b":other["source"]["passage"],"doc_b":other["source"]["source"],"cause":kind,"field":field,"explanation":explanation,"severity":"HIGH" if kind=="VALUE_DISCREPANCY" else "NOTICE","citation_ids":[rid,oid],"authority_a":top["source"]["authority_level"],"authority_b":other["source"]["authority_level"],"resolution":"REVIEW_REQUIRED"})
            lines.append(f"Other report ({other['source']['authority_level']}, {other['qualifier'].lower()}) [{oid}]: {other['source']['passage']}")
            # The retrieved candidate set is already bounded to six chunks.
            # Preserve all unique differing reports, including same-document spans.
    if not lines: answer="Insufficient evidence in the workspace to answer this question."
    else:
        answer="\n".join(lines)
        if conflicts:answer+="\nDifferent source reports are preserved for review. No prevailing value has been adjudicated; declared authority is not proof of truth."
        if unknowns:answer+="\nUnresolved: "+" ".join(unknowns)
    coverage=covered/len(wanted)
    status="INSUFFICIENT_EVIDENCE" if not refs else "PARTIAL" if unknowns or conflicts else "EVIDENCE_REPORTED"
    # Compatibility number only; never interpreted as truth probability. Source
    # support is not answer completeness, so use a question coverage fraction.
    return {"answer":answer,"confidence":0.0,"answer_coverage":round(coverage,3),"response_status":status,"verification_mode":"EXTRACTIVE_REPORT","claims":claims,"evidence":refs,"contradictions":conflicts,"unknowns":unknowns,"assumptions":["Source authority is user-declared; reported statements are not independently verified."]}
