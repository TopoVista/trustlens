# R6 temporal and predicate scope candidate
R5 independently passed prior regressions and 117 full-suite tests, but new
unseen tests exposed temporal/cooccurrence and conjunctive-status errors.
R6 binds normalized deadline day/month/year to the actual deadline value;
status accepts one exact requested predicate with a direct on/in date,
month-year or year suffix when temporal scope is requested. Date in a
different sentence or a report/launch clause is not status evidence.
Unsupported compound status predicates and calendar-relative/quarter
queries abstain, rather than turning one partial predicate into full coverage.
May in a validated date is not interpreted as modality. Exact source spans
are retained, and source reports do not establish truth or source authority.
Twelve synthetic positive/negative tests cover disclosed categories; not
unseen benchmark evidence. General temporal semantics, event ordering,
subordinate scopes and multiple entity/independent predicates remain hard
limits. Field-review demo retains two discrepancies and unknown implementation;
unsigned receipt and limited retrieved candidate set unchanged. Fresh
independent holdout and browser verification required. No frontend changes,
remote writes, deploy, paid providers, or private data. Separate ledger
draft remains excluded.
