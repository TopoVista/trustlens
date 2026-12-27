import React from 'react';
import {ArrowRight,Download,AlertTriangle,ClipboardCheck} from 'lucide-react';
import {assessReadiness,DECISION_LABELS,decisionMemoText} from './decisionMemo.js';
export default function DecisionMemo({result,reviews,synthetic,onDownload,onQuestion,onPlan}){
 const memo=assessReadiness(result,reviews,synthetic),hold=memo.status!=='HUMAN_REVIEW',Icon=hold?AlertTriangle:ClipboardCheck;
 return <section className={'decision-memo '+(hold?'is-hold':'is-review')} aria-labelledby="recommendation-title">
 <div className="decision-memo-summary"><Icon aria-hidden="true" size={19}/><div><h3 id="recommendation-title">{DECISION_LABELS[memo.status]}</h3><p>{memo.reason}</p></div></div>
 <div className="decision-memo-actions"><button type="button" className="research-primary" onClick={onPlan}>Plan follow-up work <ArrowRight size={15}/></button><button type="button" className="research-secondary" onClick={()=>onDownload(decisionMemoText(memo),'trustlens-evidence-readiness-memo.txt','text/plain')}><Download size={15}/> Decision memo</button></div>
 <details><summary>Why this recommendation? ({memo.findings.length} questions)</summary><ul>{memo.findings.map(f=><li key={f.questionId}><button className="research-link" type="button" onClick={()=>onQuestion(f.questionId)}>Q{f.questionId}: {f.question}</button><strong>{DECISION_LABELS[f.status]}</strong><p>{f.reason}</p><small>Source references: {f.citationIds.join(', ')||'None'} · Human review: {f.humanDisposition}</small></li>)}</ul><p>{memo.openHumanActions} human follow-up entries. Human notes never change evidence status. Download includes excerpts and recorded actions; review confidentiality before sharing.</p></details>
 </section>;
}
