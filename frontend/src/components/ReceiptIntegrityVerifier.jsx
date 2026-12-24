import React,{useEffect,useId,useRef,useState} from 'react';
import {MAX_RECEIPT_BYTES,verifyReceiptBytes} from '../utils/receiptIntegrity';

export default function ReceiptIntegrityVerifier(){
  const id=useId(),generation=useRef(0);
  const [expected,setExpected]=useState(''),[result,setResult]=useState(null),[busy,setBusy]=useState(false);
  useEffect(()=>()=>{generation.current++;},[]);
  async function check(event){
    const file=event.target.files?.[0];
    event.target.value='';
    if(!file)return;
    const stamp=++generation.current;
    setResult(null);setBusy(true);
    try{
      const next=file.size>MAX_RECEIPT_BYTES
        ? {status:'invalid',message:'Receipt is larger than the 2 MiB local limit.'}
        : await verifyReceiptBytes(new Uint8Array(await file.arrayBuffer()),expected);
      if(stamp===generation.current)setResult(next);
    }catch{
      if(stamp===generation.current)setResult({status:'unavailable',message:'The selected file could not be read locally.'});
    }finally{if(stamp===generation.current)setBusy(false);}
  }
  return <details className="tl-evidence-provenance mt-3">
    <summary>Check a downloaded receipt locally</summary>
    <p className="tl-evidence-meta">Verify the exact payload against its SHA-256 fingerprint. Nothing is uploaded. No signature, source authenticity, canonical JSON validation or factual verdict is checked.</p>
    <label className="tl-evidence-label" htmlFor={id+'-fingerprint'}>Independent fingerprint (optional)</label>
    <input id={id+'-fingerprint'} value={expected} maxLength={64} onChange={e=>{generation.current++;setExpected(e.target.value);setResult(null);setBusy(false);}} placeholder="64 hexadecimal characters" autoComplete="off" className="my-2 w-full min-h-11 rounded border border-current bg-transparent p-2 text-sm"/>
    <label className="tl-evidence-label" htmlFor={id+'-file'}>Choose receipt JSON (up to 2 MiB)</label>
    <input id={id+'-file'} type="file" accept=".json,application/json" onChange={check} className="my-2 block w-full min-h-11 text-sm"/>
    <div role="status" aria-live="polite">
      {busy?'Checking locally…':result?<p className="tl-evidence-meta">{result.message}{result.digest&&<><br/><span className="break-all">SHA-256: {result.digest}</span></>}</p>:null}
    </div>
  </details>;
}
