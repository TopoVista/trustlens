// Fixed public synthetic responses captured from the verified local Desk R6 public GET engine.
// Not live API responses: preview UI identifies them as offline snapshots.
export default {
  "missing": {
    "answer": "Insufficient evidence in the workspace to answer this question.",
    "answer_coverage": 0.0,
    "assumptions": [
      "Source authority is user-declared; reported statements are not independently verified."
    ],
    "claims": [],
    "confidence": 0.0,
    "contradictions": [],
    "evidence": [],
    "intent": "SYNTHETIC_DEMO",
    "latency_ms": 0.5,
    "plan_trace": [
      "Reviewed fixed synthetic source passages; no workspace storage or model calls."
    ],
    "query": "Is Atlas actually implemented?",
    "related_knowledge": {
      "demo": true
    },
    "response_status": "INSUFFICIENT_EVIDENCE",
    "retrieval_mode": "FIXED_SYNTHETIC",
    "review_receipt": {
      "payload_json": "{\"answer\":\"Insufficient evidence in the workspace to answer this question.\",\"assumptions\":[\"Source authority is user-declared; reported statements are not independently verified.\"],\"authority_policy\":\"Declared labels order reports; they do not authenticate or resolve them.\",\"claims\":[],\"coverage\":0.0,\"coverage_definition\":\"Fraction of recognized requested fields with eligible source reports; not truth or full semantic question coverage.\",\"discrepancies\":[],\"evidence\":[],\"format\":\"trustlens/evidence-review/2\",\"query\":\"Is Atlas actually implemented?\",\"response_status\":\"INSUFFICIENT_EVIDENCE\",\"retrieval_mode\":\"FIXED_SYNTHETIC\",\"retrieval_scope\":\"RETRIEVED_CANDIDATES_ONLY\",\"review_state\":\"UNREVIEWED\",\"scope\":\"PUBLIC_SYNTHETIC\",\"source_candidates\":[{\"authority\":\"OFFICIAL\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-official-1\",\"chunk_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"document_id\":\"demo-official\",\"document_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"location\":\"Paragraph 1\"},{\"authority\":\"MEDIUM\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-draft-1\",\"chunk_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"document_id\":\"demo-draft\",\"document_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"location\":\"Paragraph 1\"}],\"unknowns\":[\"No direct workspace evidence for implementation status.\"],\"verification_mode\":\"EXTRACTIVE_REPORT\"}",
      "sha256": "3e0cd3878af91962bf3aaa7715e9f43a684b2b7937421fe3ffa1df8f7d006c72",
      "signature": null
    },
    "unknowns": [
      "No direct workspace evidence for implementation status."
    ],
    "verification_mode": "EXTRACTIVE_REPORT"
  },
  "review": {
    "answer": "Deadline — declared OFFICIAL report [1]: Atlas delivery deadline is 22 February 2027.\nOther report (MEDIUM, reported) [2]: Atlas delivery deadline is 15 February 2027.\nBudget — declared OFFICIAL report [3]: Approved budget is USD 95,000.\nOther report (MEDIUM, proposed) [4]: Proposed budget is USD 120,000.\nDifferent source reports are preserved for review. No prevailing value has been adjudicated; declared authority is not proof of truth.\nUnresolved: No direct workspace evidence for implementation status.",
    "answer_coverage": 0.667,
    "assumptions": [
      "Source authority is user-declared; reported statements are not independently verified."
    ],
    "claims": [
      {
        "authority": "OFFICIAL",
        "citation_ids": [
          1
        ],
        "cited_passage": "Atlas delivery deadline is 22 February 2027.",
        "scope": "SOURCE_REPORT",
        "source_document": "Official memo (synthetic)",
        "statement": "Atlas delivery deadline is 22 February 2027.",
        "status": "UNRESOLVED"
      },
      {
        "authority": "OFFICIAL",
        "citation_ids": [
          3
        ],
        "cited_passage": "Approved budget is USD 95,000.",
        "scope": "SOURCE_REPORT",
        "source_document": "Official memo (synthetic)",
        "statement": "Approved budget is USD 95,000.",
        "status": "UNRESOLVED"
      }
    ],
    "confidence": 0.0,
    "contradictions": [
      {
        "authority_a": "OFFICIAL",
        "authority_b": "MEDIUM",
        "cause": "VALUE_DISCREPANCY",
        "citation_ids": [
          1,
          2
        ],
        "claim_a": "Atlas delivery deadline is 22 February 2027.",
        "claim_b": "Atlas delivery deadline is 15 February 2027.",
        "doc_a": "Official memo (synthetic)",
        "doc_b": "Working draft (synthetic)",
        "explanation": "Different reported values; compare status, date and authority before deciding.",
        "field": "deadline",
        "resolution": "REVIEW_REQUIRED",
        "severity": "HIGH"
      },
      {
        "authority_a": "OFFICIAL",
        "authority_b": "MEDIUM",
        "cause": "PROPOSED_VS_REPORTED",
        "citation_ids": [
          3,
          4
        ],
        "claim_a": "Approved budget is USD 95,000.",
        "claim_b": "Proposed budget is USD 120,000.",
        "doc_a": "Official memo (synthetic)",
        "doc_b": "Working draft (synthetic)",
        "explanation": "The sources report different lifecycle states; this is not proof of a factual contradiction.",
        "field": "budget",
        "resolution": "REVIEW_REQUIRED",
        "severity": "NOTICE"
      }
    ],
    "evidence": [
      {
        "authority_level": "OFFICIAL",
        "chunk_id": "demo-official-1",
        "chunk_sha256": "761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89",
        "citation_id": 1,
        "document_id": "demo-official",
        "filename": "demo-official.txt",
        "location": "Paragraph 1",
        "passage": "Atlas delivery deadline is 22 February 2027.",
        "score": 1.0,
        "source": "Official memo (synthetic)",
        "span_end": 44,
        "span_start": 0
      },
      {
        "authority_level": "MEDIUM",
        "chunk_id": "demo-draft-1",
        "chunk_sha256": "2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4",
        "citation_id": 2,
        "document_id": "demo-draft",
        "filename": "demo-draft.txt",
        "location": "Paragraph 1",
        "passage": "Atlas delivery deadline is 15 February 2027.",
        "score": 1.0,
        "source": "Working draft (synthetic)",
        "span_end": 44,
        "span_start": 0
      },
      {
        "authority_level": "OFFICIAL",
        "chunk_id": "demo-official-1",
        "chunk_sha256": "761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89",
        "citation_id": 3,
        "document_id": "demo-official",
        "filename": "demo-official.txt",
        "location": "Paragraph 1",
        "passage": "Approved budget is USD 95,000.",
        "score": 1.0,
        "source": "Official memo (synthetic)",
        "span_end": 75,
        "span_start": 45
      },
      {
        "authority_level": "MEDIUM",
        "chunk_id": "demo-draft-1",
        "chunk_sha256": "2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4",
        "citation_id": 4,
        "document_id": "demo-draft",
        "filename": "demo-draft.txt",
        "location": "Paragraph 1",
        "passage": "Proposed budget is USD 120,000.",
        "score": 1.0,
        "source": "Working draft (synthetic)",
        "span_end": 76,
        "span_start": 45
      }
    ],
    "intent": "SYNTHETIC_DEMO",
    "latency_ms": 9.7,
    "plan_trace": [
      "Reviewed fixed synthetic source passages; no workspace storage or model calls."
    ],
    "query": "What is the reported Atlas delivery deadline? What is the approved budget? Is there a conflict between sources? Is actual implementation status known?",
    "related_knowledge": {
      "demo": true
    },
    "response_status": "PARTIAL",
    "retrieval_mode": "FIXED_SYNTHETIC",
    "review_receipt": {
      "payload_json": "{\"answer\":\"Deadline — declared OFFICIAL report [1]: Atlas delivery deadline is 22 February 2027.\\nOther report (MEDIUM, reported) [2]: Atlas delivery deadline is 15 February 2027.\\nBudget — declared OFFICIAL report [3]: Approved budget is USD 95,000.\\nOther report (MEDIUM, proposed) [4]: Proposed budget is USD 120,000.\\nDifferent source reports are preserved for review. No prevailing value has been adjudicated; declared authority is not proof of truth.\\nUnresolved: No direct workspace evidence for implementation status.\",\"assumptions\":[\"Source authority is user-declared; reported statements are not independently verified.\"],\"authority_policy\":\"Declared labels order reports; they do not authenticate or resolve them.\",\"claims\":[{\"authority\":\"OFFICIAL\",\"citation_ids\":[1],\"cited_passage\":\"Atlas delivery deadline is 22 February 2027.\",\"scope\":\"SOURCE_REPORT\",\"source_document\":\"Official memo (synthetic)\",\"statement\":\"Atlas delivery deadline is 22 February 2027.\",\"status\":\"UNRESOLVED\"},{\"authority\":\"OFFICIAL\",\"citation_ids\":[3],\"cited_passage\":\"Approved budget is USD 95,000.\",\"scope\":\"SOURCE_REPORT\",\"source_document\":\"Official memo (synthetic)\",\"statement\":\"Approved budget is USD 95,000.\",\"status\":\"UNRESOLVED\"}],\"coverage\":0.667,\"coverage_definition\":\"Fraction of recognized requested fields with eligible source reports; not truth or full semantic question coverage.\",\"discrepancies\":[{\"authority_a\":\"OFFICIAL\",\"authority_b\":\"MEDIUM\",\"cause\":\"VALUE_DISCREPANCY\",\"citation_ids\":[1,2],\"claim_a\":\"Atlas delivery deadline is 22 February 2027.\",\"claim_b\":\"Atlas delivery deadline is 15 February 2027.\",\"doc_a\":\"Official memo (synthetic)\",\"doc_b\":\"Working draft (synthetic)\",\"explanation\":\"Different reported values; compare status, date and authority before deciding.\",\"field\":\"deadline\",\"resolution\":\"REVIEW_REQUIRED\",\"severity\":\"HIGH\"},{\"authority_a\":\"OFFICIAL\",\"authority_b\":\"MEDIUM\",\"cause\":\"PROPOSED_VS_REPORTED\",\"citation_ids\":[3,4],\"claim_a\":\"Approved budget is USD 95,000.\",\"claim_b\":\"Proposed budget is USD 120,000.\",\"doc_a\":\"Official memo (synthetic)\",\"doc_b\":\"Working draft (synthetic)\",\"explanation\":\"The sources report different lifecycle states; this is not proof of a factual contradiction.\",\"field\":\"budget\",\"resolution\":\"REVIEW_REQUIRED\",\"severity\":\"NOTICE\"}],\"evidence\":[{\"authority_level\":\"OFFICIAL\",\"chunk_id\":\"demo-official-1\",\"chunk_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"citation_id\":1,\"document_id\":\"demo-official\",\"filename\":\"demo-official.txt\",\"location\":\"Paragraph 1\",\"passage\":\"Atlas delivery deadline is 22 February 2027.\",\"score\":1.0,\"source\":\"Official memo (synthetic)\",\"span_end\":44,\"span_start\":0},{\"authority_level\":\"MEDIUM\",\"chunk_id\":\"demo-draft-1\",\"chunk_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"citation_id\":2,\"document_id\":\"demo-draft\",\"filename\":\"demo-draft.txt\",\"location\":\"Paragraph 1\",\"passage\":\"Atlas delivery deadline is 15 February 2027.\",\"score\":1.0,\"source\":\"Working draft (synthetic)\",\"span_end\":44,\"span_start\":0},{\"authority_level\":\"OFFICIAL\",\"chunk_id\":\"demo-official-1\",\"chunk_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"citation_id\":3,\"document_id\":\"demo-official\",\"filename\":\"demo-official.txt\",\"location\":\"Paragraph 1\",\"passage\":\"Approved budget is USD 95,000.\",\"score\":1.0,\"source\":\"Official memo (synthetic)\",\"span_end\":75,\"span_start\":45},{\"authority_level\":\"MEDIUM\",\"chunk_id\":\"demo-draft-1\",\"chunk_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"citation_id\":4,\"document_id\":\"demo-draft\",\"filename\":\"demo-draft.txt\",\"location\":\"Paragraph 1\",\"passage\":\"Proposed budget is USD 120,000.\",\"score\":1.0,\"source\":\"Working draft (synthetic)\",\"span_end\":76,\"span_start\":45}],\"format\":\"trustlens/evidence-review/2\",\"query\":\"What is the reported Atlas delivery deadline? What is the approved budget? Is there a conflict between sources? Is actual implementation status known?\",\"response_status\":\"PARTIAL\",\"retrieval_mode\":\"FIXED_SYNTHETIC\",\"retrieval_scope\":\"RETRIEVED_CANDIDATES_ONLY\",\"review_state\":\"UNREVIEWED\",\"scope\":\"PUBLIC_SYNTHETIC\",\"source_candidates\":[{\"authority\":\"OFFICIAL\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-official-1\",\"chunk_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"document_id\":\"demo-official\",\"document_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"location\":\"Paragraph 1\"},{\"authority\":\"MEDIUM\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-draft-1\",\"chunk_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"document_id\":\"demo-draft\",\"document_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"location\":\"Paragraph 1\"}],\"unknowns\":[\"No direct workspace evidence for implementation status.\"],\"verification_mode\":\"EXTRACTIVE_REPORT\"}",
      "sha256": "3f51df8da473d6b4a8aea827f82557f2973d5c274a43256fd20917ee22b1d55d",
      "signature": null
    },
    "unknowns": [
      "No direct workspace evidence for implementation status."
    ],
    "verification_mode": "EXTRACTIVE_REPORT"
  },
  "unrelated": {
    "answer": "Insufficient evidence in the workspace to answer this question.",
    "answer_coverage": 0.0,
    "assumptions": [
      "Source authority is user-declared; reported statements are not independently verified."
    ],
    "claims": [],
    "confidence": 0.0,
    "contradictions": [],
    "evidence": [],
    "intent": "SYNTHETIC_DEMO",
    "latency_ms": 0.5,
    "plan_trace": [
      "Reviewed fixed synthetic source passages; no workspace storage or model calls."
    ],
    "query": "What is the capital of Mars?",
    "related_knowledge": {
      "demo": true
    },
    "response_status": "INSUFFICIENT_EVIDENCE",
    "retrieval_mode": "FIXED_SYNTHETIC",
    "review_receipt": {
      "payload_json": "{\"answer\":\"Insufficient evidence in the workspace to answer this question.\",\"assumptions\":[\"Source authority is user-declared; reported statements are not independently verified.\"],\"authority_policy\":\"Declared labels order reports; they do not authenticate or resolve them.\",\"claims\":[],\"coverage\":0.0,\"coverage_definition\":\"Fraction of recognized requested fields with eligible source reports; not truth or full semantic question coverage.\",\"discrepancies\":[],\"evidence\":[],\"format\":\"trustlens/evidence-review/2\",\"query\":\"What is the capital of Mars?\",\"response_status\":\"INSUFFICIENT_EVIDENCE\",\"retrieval_mode\":\"FIXED_SYNTHETIC\",\"retrieval_scope\":\"RETRIEVED_CANDIDATES_ONLY\",\"review_state\":\"UNREVIEWED\",\"scope\":\"PUBLIC_SYNTHETIC\",\"source_candidates\":[{\"authority\":\"OFFICIAL\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-official-1\",\"chunk_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"document_id\":\"demo-official\",\"document_sha256\":\"761c986cbe4cf0f14ac88c1b53b8d91b4d461e3b9013d02b5f3524c14c65ca89\",\"location\":\"Paragraph 1\"},{\"authority\":\"MEDIUM\",\"authority_basis\":\"USER_DECLARED\",\"chunk_id\":\"demo-draft-1\",\"chunk_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"document_id\":\"demo-draft\",\"document_sha256\":\"2bedabde214e8dc7cda0c549af6640518cf1808488a7e03aebff28e48213f9c4\",\"location\":\"Paragraph 1\"}],\"unknowns\":[\"No direct workspace evidence for the requested fact.\"],\"verification_mode\":\"EXTRACTIVE_REPORT\"}",
      "sha256": "d0129ca58840322986050949e217549d20b37a15cbf70e51a37c094dd74c60f9",
      "signature": null
    },
    "unknowns": [
      "No direct workspace evidence for the requested fact."
    ],
    "verification_mode": "EXTRACTIVE_REPORT"
  }
};
