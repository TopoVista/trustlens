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

def source_rows(query:str,chunks:list[dict])->list[dict]:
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

# Match only textually aligned numerical reports. Units, currencies, subjects,
# qualifiers and adjoining words remain in the skeleton. This is not a claim
# that a policy changed, a value prevailed, or different passages contradict.
COMPARISON_NUMBER = re.compile(r"(?<![\w])\d+(?:[.,]\d+)*(?![\w])")
COMPARISON_QUERY_WORDS = {"differ", "differs", "differed", "differences", "changed", "changes", "change", "report", "reports", "version", "versions", "policy", "policies"}

def aligned_numeric_comparison(query, chunks):
    by_doc=defaultdict(list)
    for chunk in chunks:
        doc_id=chunk.get("document_id")
        if isinstance(doc_id,str) and doc_id.strip() and chunk.get("text","").strip():
            by_doc[doc_id].append(chunk)
    # Avoid silently picking one pair out of a larger retrieved document set.
    if len(by_doc)!=2:return None
    titles=[group[0].get("document_title","") for group in by_doc.values()]
    # A document identity must not have conflicting retrieved titles.
    if any(any(c.get("document_title","") != group[0].get("document_title","")
               for c in group) for group in by_doc.values()):return None
    title_matches=[re.compile(r"(?<![\w])"+re.escape(title)+r"(?![\w])",re.I)
                   for title in titles if title]
    explicitly_named=[m for m in title_matches if m.search(query)]
    if len(explicitly_named)==1:return None
    # Bind each requested version to a separate, unambiguous document title.
    versions=re.compile(r"\b(?:v|version\s*)\d+(?:\.\d+)?\b",re.I)
    def version_set(text):
        return {re.sub(r"\s+","",v.casefold()).replace("version","v") for v in versions.findall(text)}
    requested_versions=version_set(query)
    if requested_versions:
        per_document=[version_set(title) for title in titles]
        if len(requested_versions)!=2 or any(len(v)!=1 for v in per_document):return None
        if set().union(*per_document)!=requested_versions:return None
    # Strip only explicitly named title spans, not arbitrary topic words
    # shared by the query and a title. Remaining topics must be in both excerpts.
    topical_query=query
    for pattern in sorted(explicitly_named,key=lambda p:len(p.pattern),reverse=True):
        topical_query=pattern.sub(" ",topical_query)
    terms=tokens(versions.sub(" ",topical_query))-COMPARISON_QUERY_WORDS
    # Only broad comparisons or clearly matching topics qualify. Refuse an
    # inferred explanation, approval, current value or temporal adjudication.
    intent_check=re.sub(r"^how (?:does|did|do) (?=[^?.;]{0,160}\bdiffer(?:s|ed)?\b)", "", query, flags=re.I)
    if UNSUPPORTED_VALUE_INTENT.search(intent_check) or CURRENT_QUERY.search(query) or FINAL_QUERY.search(query) or APPROVAL.search(query):
        return None
    def extract(group):
        rows=defaultdict(dict)
        for chunk in group:
            text=chunk["text"]; cursor=0
            for sent in split_into_claims(text):
                start=text.find(sent,cursor)
                if start<0:continue
                end=start+len(sent);cursor=end
                if INSTRUCTION.search(sent) or sent.endswith("?") or qualifier(sent) in {"CONTEXT_REQUIRED","PROPOSED","SUPERSEDED"}:continue
                if terms and not terms.issubset(tokens(sent)):continue
                numbers=tuple(COMPARISON_NUMBER.findall(sent))
                if not numbers:continue
                skeleton=" ".join(COMPARISON_NUMBER.sub("<number>",sent.casefold()).split())
                # Retain one exact occurrence for each distinct stated value,
                # but don't pair an ambiguous multi-value source.
                ref={"document_id":chunk["document_id"],"chunk_id":chunk.get("chunk_id"),
                     "source":chunk.get("document_title","Source"),"filename":chunk.get("filename",""),
                     "authority_level":(chunk.get("authority_level") or "MEDIUM").upper(),
                     "location":chunk.get("location_info",""),"passage":sent,
                     "span_start":start,"span_end":end,"chunk_sha256":hashlib.sha256(text.encode()).hexdigest(),
                     "score":float(chunk.get("score",0))}
                rows[skeleton].setdefault(numbers,ref)
        return rows
    groups=list(by_doc.values())
    left,right=map(extract,groups)
    refs=[]; claims=[]; pairs=[]; lines=[]
    for skeleton in sorted(left.keys() & right.keys()):
        if len(left[skeleton])!=1 or len(right[skeleton])!=1:continue
        a_numbers,a=next(iter(left[skeleton].items()))
        b_numbers,b=next(iter(right[skeleton].items()))
        if a_numbers==b_numbers:continue
        ids=[]
        for item in (a,b):
            cid=len(refs)+1; ids.append(cid);refs.append({**item,"citation_id":cid})
            claims.append({"statement":item["passage"],"status":"UNRESOLVED","scope":"SOURCE_REPORT","source_document":item["source"],"authority":item["authority_level"],"citation_ids":[cid],"cited_passage":item["passage"]})
            lines.append(f"Source reports [{cid}]: {item['passage']}")
        pairs.append({"claim_a":a["passage"],"doc_a":a["source"],"claim_b":b["passage"],"doc_b":b["source"],
                      "cause":"REPORTED_NUMERIC_DIFFERENCE","field":"Aligned numerical reports",
                      "explanation":"These textually aligned excerpts contain different numerical literals. Check units, scope, document status and dates before interpreting the difference.",
                      "severity":"NOTICE","citation_ids":ids,"authority_a":a["authority_level"],"authority_b":b["authority_level"],"resolution":"REVIEW_REQUIRED"})
        if len(pairs)>=4:break
    if not pairs:return None
    unknowns=["Only textually aligned numerical differences in retrieved passages are shown; no completeness, revision order, prevailing value or independent truth has been established."]
    return {"answer":"\n".join(lines)+"\nUnresolved: "+unknowns[0],"confidence":0.0,"answer_coverage":0.0,
            "response_status":"PARTIAL","verification_mode":"EXTRACTIVE_REPORT","claims":claims,
            "evidence":refs,"contradictions":pairs,"unknowns":unknowns,
            "assumptions":["Source authority is user-declared; reported statements are not independently verified."]}

def evidence_answer(query:str,chunks:list[dict],*,comparisons=None,comparison_requested=False)->dict:
    if comparison_requested:
        aligned=aligned_numeric_comparison(query,chunks)
        if aligned is not None:return aligned
    fields=requested_fields(query)
    if UNSUPPORTED_VALUE_INTENT.search(query) or UNSUPPORTED_FINANCE.search(query) or (fields and not exact_value_question(query)) or any(requested_fields(clause) and SUBYEAR_UNSUPPORTED.search(clause) for clause in re.split(r"[?;]",query)) or len(status_predicates(query))>1:
        return {"answer":"This review currently supports directly reported budget amounts, deadlines and status only. The requested attribution, explanation or financial measure requires separate evidence review.",
                "confidence":0.0,"answer_coverage":0.0,"response_status":"INSUFFICIENT_EVIDENCE","verification_mode":"EXTRACTIVE_REPORT",
                "claims":[],"evidence":[],"contradictions":[],"unknowns":["Rephrase as a direct value or status question, or inspect sources manually."],
                "assumptions":["Source authority is user-declared; reported statements are not independently verified."]}
    rows=source_rows(query,chunks)
    # Broad comparison requests may ask for reports without a topic. Expose their
    # exact report excerpts as candidate evidence, not a conclusive answer.
    if not rows and comparisons and not tokens(query):
        # Rank order selects a representative passage per document; one
        # excerpt each keeps the two sides visible within the three-row cap.
        distinct = set()
        for chunk in chunks:
            document_id = chunk.get("document_id")
            text=chunk.get("text","")
            if (not isinstance(document_id, str) or not document_id.strip()
                or document_id in distinct or not text.strip()):
                continue
            distinct.add(document_id)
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
                break
            if len(distinct) == 2:
                break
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
        if not candidates:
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
            unknowns.append(f"No non-proposed, non-superseded, context-clear workspace evidence for {field}.")
            for r in candidates[:1]:
                index(r)
        top=(eligible or candidates)[0]; rank=AUTHORITY_RANK.get(top["source"]["authority_level"],-1)
        coequal=[r for r in eligible if AUTHORITY_RANK.get(r["source"]["authority_level"],-1)==rank]
        unresolved=len({r["value"] for r in coequal})>1
        if unresolved:
            unknowns.append(f"Conflicting equally ranked sources: {field} requires human review.")
        elif eligible:
            covered+=1
        # Show exact quote from strongest source, not derived or unsupported factual prose.
        rid=index(top);lines.append(f"{field.title()} — declared {top['source']['authority_level']} report [{rid}]: {top['source']['passage']}")
        claims.append({"statement":top["source"]["passage"],"status":"UNRESOLVED","scope":"SOURCE_REPORT","source_document":top["source"]["source"],"authority":top["source"]["authority_level"],"citation_ids":[rid],"cited_passage":top["source"]["passage"]})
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
