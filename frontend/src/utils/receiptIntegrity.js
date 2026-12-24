export const MAX_RECEIPT_BYTES=2*1024*1024;
const DIGEST=/^[a-f0-9]{64}$/;
const failures=(status,message)=>({status,message});
const isObject=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const badSurrogate=s=>{
  for(let i=0;i<s.length;i++){
    const c=s.charCodeAt(i);
    if(c>=0xd800&&c<=0xdbff){const next=s.charCodeAt(++i);if(!(next>=0xdc00&&next<=0xdfff))return true;}
    else if(c>=0xdc00&&c<=0xdfff)return true;
  }
  return false;
};
/** Verify original payload bytes, not reserialized JSON or authenticity. No I/O. */
export async function verifyReceiptBytes(bytes,expectedDigest='',cryptoApi=globalThis.crypto){
  if(!(bytes instanceof Uint8Array)||bytes.byteLength>MAX_RECEIPT_BYTES)
    return failures('invalid','Receipt must be a UTF-8 JSON file of at most 2 MiB.');
  const expected=expectedDigest.trim().toLowerCase();
  if(expected&&!DIGEST.test(expected))return failures('invalid','Independent fingerprint must contain exactly 64 hexadecimal characters.');
  let wrapper,payload;
  try{
    wrapper=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if(!isObject(wrapper)||typeof wrapper.payload_json!=='string'||badSurrogate(wrapper.payload_json)||
      typeof wrapper.sha256!=='string'||!DIGEST.test(wrapper.sha256)||wrapper.signature!==null)
      return failures('invalid','Expected an unsigned TrustLens receipt with a payload and SHA-256 fingerprint.');
    payload=JSON.parse(wrapper.payload_json);
  }catch{return failures('invalid','Malformed receipt JSON or UTF-8.');}
  if(!isObject(payload)||payload.format!=='trustlens/evidence-review/2'||
    !['PUBLIC_SYNTHETIC','PRIVATE_WORKSPACE'].includes(payload.scope)||
    payload.retrieval_scope!=='RETRIEVED_CANDIDATES_ONLY'||payload.review_state!=='UNREVIEWED'||
    typeof payload.query!=='string'||typeof payload.answer!=='string'||
    !['claims','evidence','source_candidates','discrepancies','unknowns','assumptions'].every(k=>Array.isArray(payload[k])))
    return failures('invalid','Unsupported receipt format or missing expected evidence-review fields.');
  if(!cryptoApi?.subtle)return failures('unavailable','Local SHA-256 verification is unavailable in this browser. No scan was performed.');
  let digest;
  try{
    const hash=await cryptoApi.subtle.digest('SHA-256',new TextEncoder().encode(wrapper.payload_json));
    digest=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
  }catch{return failures('unavailable','Local hash calculation failed. No integrity result is available.');}
  if(digest!==wrapper.sha256)return failures('mismatch','Payload does not match its embedded fingerprint. Do not rely on this copy.');
  if(expected&&digest!==expected)return failures('mismatch','Payload matches its embedded fingerprint but not your independent fingerprint. Do not rely on this copy.');
  return {status:'consistent',message:expected?'Payload matches both fingerprints. This is not proof of authorship or accuracy.':'Payload matches its embedded fingerprint. Anyone can recompute an unsigned fingerprint; authenticity is not established.',scope:payload.scope,digest,independentMatch:Boolean(expected)};
}
