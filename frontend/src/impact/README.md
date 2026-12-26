# Policy change review (local vertical slice)

The root route is now a local policy impact desk; the existing hosted evidence review is available from the Verify an answer tab (/ask). This feature makes no provider calls or hosted persistence requests with imported content. A review is held in React component memory only. Export before refreshing, navigating away, or replacing a package. The local desk is independent of hosted sign-in; switching the hosted account does not clear the current local tab, and anyone with access to that tab can see the draft.

## Source format

Use Example JSON to download an original fictional operations handbook. The import object has four fields:

- baseline and current: each is an object with version, source, and controls (array of {id,title,requirement,guidance?}). IDs must remain stable across releases; source labels are supplied, not independently verified.
- procedures: array of {id,title,owner?,evidence?,dependsOn?}; dependsOn is a list of other procedure IDs, describing supplied upstream dependencies.
- mappings: array of {controlId,procedureId,reason}. Only these explicit links are propagated; no AI or fuzzy matching creates new links.

Limits: 500 KB source input (up to 600 KB normalized); 8 MB saved review import, 250 controls per version, 250 procedures, 800 mappings and dependency edges combined, controlled field lengths. The normalized package and each version receive deterministic SHA-256 fingerprints. These are integrity checks, not signatures or proof of source authenticity. Review decisions are editable draft records, not authenticated attestations.

For repeat reviews, export the existing review, then load the next version object by itself using Prepare next revision. The current version becomes baseline and existing procedures and mappings are reused. Obsolete links cause an explicit validation error; edit and resolve them before comparing. Prior decisions are never carried into a new review. Import a previously exported packet to restore its decisions; its input digest and derived findings are recomputed and mismatches rejected. Compact review exports omit duplicate derived findings and are constrained to the same 8 MB byte limit as reimport.

Review outcomes are human-entered, not legal or compliance verdicts. Missing mappings and owners remain visibly unresolved. No tickets, downstream integrations, collaborative editing, identity-bound approval, source retrieval, or durable storage are implemented. Existing RAG routes and backend are unchanged.

## Test

Run npm test and npm run build in the frontend. Engine tests cover stable ID diff, explicit dependencies and cycles, normalized integrity, invalid packets, decision prerequisites, reimport and successor mapping reuse. Browser QA can use the synthetic example only; no production content or services are needed.
