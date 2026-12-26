export const HEADERS={orders:['vendor','po','po_line','sku','currency','unit','quantity','unit_price'],receipts:['receipt','receipt_line','vendor','po','po_line','sku','currency','unit','quantity'],invoices:['vendor','invoice','invoice_line','invoice_date','po','po_line','sku','currency','unit','quantity','unit_price','amount']};
const fail=s=>{throw new Error(s)}, key=(...s)=>JSON.stringify(s), bytes=s=>new TextEncoder().encode(s).length;
function decimal(s,scale,label){if(typeof s!=='string'||!/^\d{1,8}(?:\.\d{1,3})?$/.test(s)||((s.split('.')[1]||'').length>scale))fail(label+' must be a nonnegative decimal with up to '+scale+' decimal places.');const [w,f='']=s.split('.');return BigInt(w)*10n**BigInt(scale)+BigInt(f.padEnd(scale,'0'))}
const qty=(s,l)=>decimal(s,3,l),money=(s,l)=>decimal(s,2,l),abs=n=>n<0n?-n:n;
function fmt(n,scale){const sign=n<0n?'-':'';const s=abs(n).toString().padStart(scale+1,'0');return sign+s.slice(0,-scale)+'.'+s.slice(-scale)}
export const formatQuantity=n=>n==null?'Unknown':fmt(BigInt(n),3),formatMoney=n=>n==null?'Unknown':fmt(BigInt(n),2);
export function parseCSV(raw,kind){
 if(typeof raw!=='string'||bytes(raw)>500000)fail(kind+' CSV must be at most 500 KB.');
 if(raw[0]==='\uFEFF')raw=raw.slice(1);
 const rows=[];let record=[],field='',quoted=false,closed=false;
 const cell=()=>{record.push(field);field='';closed=false},row=()=>{cell();if(record.some(x=>x.trim()))rows.push(record);record=[];if(rows.length>2001)fail(kind+' exceeds 2,000 data rows.')};
 for(let i=0;i<raw.length;i++){const c=raw[i];if(quoted){if(c==='"'){if(raw[i+1]==='"'){field+='"';i++}else{quoted=false;closed=true}}else field+=c;continue}
 if(closed&&c!==','&&c!=='\n'&&c!=='\r')fail('Unexpected text after quoted field.');
 if(c==='"'){if(field)fail('Unexpected quote.');quoted=true}else if(c===',')cell();else if(c==='\n'||c==='\r'){if(c==='\r'&&raw[i+1]==='\n')i++;row()}else field+=c}
 if(quoted)fail('Unclosed quote.');if(field||record.length||closed)row();
 const h=HEADERS[kind];if(!h||!rows.length||rows[0].map(s=>s.trim()).join(',')!==h.join(','))fail(kind+' header must match template exactly.');
 return rows.slice(1).map((r,i)=>{if(r.length!==h.length)fail(kind+' data row '+(i+1)+' has wrong field count.');const obj={row:i+1};h.forEach((f,j)=>{const v=r[j].trim();if(!v||v.length>100||/[\u0000-\u001f\u007f]/.test(v))fail(kind+' data row '+(i+1)+' invalid '+f);obj[f]=v});return obj})
}
const ref=r=>key(r.vendor,r.po,r.po_line),invId=r=>key(r.vendor,r.invoice,r.invoice_line),recvId=r=>key(r.vendor,r.receipt,r.receipt_line);
function group(rows,f){const m=new Map();for(const r of rows){const k=f(r);if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return m}
const pointerLimit=10;const ptr=(k,rows)=>rows.slice(0,pointerLimit).map(r=>k+' data row '+r.row),sum=rs=>rs.reduce((a,r)=>a+r.q,0n);
function parseRows(raw,kind){return parseCSV(raw,kind).map(r=>{const l=kind+' row '+r.row,q=qty(r.quantity,l+' quantity'),p=kind==='receipts'?null:money(r.unit_price,l+' price'),a=kind==='invoices'?money(r.amount,l+' amount'):null;if(!/^[A-Z]{3}$/.test(r.currency))fail(l+' currency must be three uppercase letters.');if(kind==='invoices'&&(!/^\d{4}-\d{2}-\d{2}$/.test(r.invoice_date)||!Number.isFinite(Date.parse(r.invoice_date))||new Date(r.invoice_date).toISOString().slice(0,10)!==r.invoice_date))fail(l+' date must be YYYY-MM-DD.');return {...r,q,p,a}})}
const REASON={missing:['PO missing','Procurement'],duplicatePO:['Duplicate PO line','Data steward'],duplicateReceipt:['Duplicate receipt line','Receiving'],duplicateInvoice:['Duplicate invoice line','Accounts payable'],zero:['Zero quantity in group','Accounts payable'],unit:['Unit, currency or SKU mismatch','Data steward'],amount:['Invoice amount differs from rounded quantity × price','Accounts payable'],price:['Unit-price variance exceeds tolerance','Procurement'],receipt:['Cumulative invoiced quantity exceeds supplied receipts or no receipt','Receiving'],order:['Cumulative invoiced quantity exceeds ordered quantity','Procurement'],excessReceipt:['Cumulative receipt quantity exceeds ordered quantity','Receiving']};
export function evaluateBatch(input){
 if(!input||typeof input!=='object')fail('Import a source packet.');
 const qt=qty(input.quantityTolerance??'0','Quantity tolerance'),pt=money(input.priceTolerance??'0','Unit price tolerance'),pc=money(input.priceTolerancePercent??'0','Percentage tolerance');
 if(pc>10000n)fail('Percentage tolerance cannot exceed 100%.');if(!['absolute','percent',undefined].includes(input.priceToleranceMode))fail('Unknown price tolerance mode.');
 const priceMatch=(p,e)=>input.priceToleranceMode==='percent'?abs(p-e)*10000n<=e*pc:abs(p-e)<=pt;
 const orders=parseRows(input.orders,'orders'),receipts=parseRows(input.receipts,'receipts'),invoices=parseRows(input.invoices,'invoices'),pos=group(orders,ref),rs=group(receipts,ref),ins=group(invoices,ref),dr=group(receipts,recvId),di=group(invoices,invId);
 const results=[];
 for(const [k,lines] of ins){
  const ps=pos.get(k)||[],rcts=rs.get(k)||[],po=ps.length===1?ps[0]:null,g=[];
  if(!ps.length)g.push('missing');if(ps.length>1)g.push('duplicatePO');
  if(rcts.some(r=>dr.get(recvId(r)).length>1))g.push('duplicateReceipt');if(lines.some(r=>di.get(invId(r)).length>1))g.push('duplicateInvoice');
  if(po&&[...rcts,...lines].some(r=>r.currency!==po.currency||r.unit!==po.unit||r.sku!==po.sku))g.push('unit');
  if(po?.q===0n||[...rcts,...lines].some(r=>r.q===0n))g.push('zero');
  const valid=!g.length,received=valid?sum(rcts):null,invoiced=valid?sum(lines):null;
  if(valid&&received>po.q+qt)g.push('excessReceipt');
  const byDate=group(lines,r=>r.invoice_date),runningByDate=new Map();let running=0n;for(const date of [...byDate.keys()].sort()){running+=sum(byDate.get(date));runningByDate.set(date,running)}
  const poPointers=ptr('PO',ps),receiptPointers=ptr('Receipt',rcts),invoicePrefix=lines.slice(0,pointerLimit+1);
  const pointerTotal=ps.length+rcts.length+lines.length;
  for(const r of lines){const pointers=[...ptr('Invoice',[r]),...poPointers,...receiptPointers,...ptr('Invoice',invoicePrefix.filter(l=>l!==r))];const codes=[...g],cum=valid?runningByDate.get(r.invoice_date):null;
   if(valid&&cum>po.q+qt)codes.push('order');if(valid&&(!rcts.length||cum>received+qt))codes.push('receipt');
   if((r.q*r.p+500n)/1000n!==r.a)codes.push('amount');if(po&&r.currency===po.currency&&!priceMatch(r.p,po.p))codes.push('price');
   const reasons=[...new Set(codes)].map(code=>({code,label:REASON[code][0],owner:REASON[code][1]}));
   const naiveMatch=!!po&&r.currency===po.currency&&r.unit===po.unit&&r.sku===po.sku&&r.q>0n&&r.q<=po.q+qt&&priceMatch(r.p,po.p);
   results.push({id:invId(r)+'#'+r.row,row:r.row,vendor:r.vendor,invoice:r.invoice,line:r.invoice_line,date:r.invoice_date,po:r.po,poLine:r.po_line,sku:r.sku,currency:r.currency,unit:r.unit,qty:r.q.toString(),unitPrice:r.p.toString(),amount:r.a.toString(),expectedUnitPrice:po?.p.toString()??null,ordered:po?.q.toString()??null,received:received?.toString()??null,invoiced:invoiced?.toString()??null,cumulative:cum?.toString()??null,gap:received===null?null:(cum-received).toString(),state:reasons.length?'held':'matched',reasons,naiveMatch,pointers,pointerTotal,pointersOmitted:pointerTotal-pointers.length});
  }
 }
 const heldInvoiceIds=new Set(results.filter(r=>r.state==='held').map(r=>key(r.vendor,r.invoice)));for(const r of results)r.invoiceState=heldInvoiceIds.has(key(r.vendor,r.invoice))?'held':'matched';
 return results.sort((a,b)=>a.row-b.row)
}
export function validateDecision(row,d){if(row?.state!=='held')fail('Only held lines require a follow-up record.');if(!d||!['request corrected invoice','request receipt confirmation','request PO correction','defer for review'].includes(d.action)||typeof d.owner!=='string'||!d.owner.trim()||d.owner.length>100||typeof d.note!=='string'||!d.note.trim()||d.note.length>1000)fail('Choose a follow-up, owner and reason.');return {action:d.action,owner:d.owner.trim(),note:d.note.trim()}}
export function csv(rows){return rows.map(row=>row.map(v=>{let s=String(v??'');if(/^[\t\r\n]|^[\s\p{Cf}]*[=+\-@＝＋－＠]/u.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}).join(',')).join('\r\n')+'\r\n'}
const header=k=>HEADERS[k].join(',')+'\n';
export const SYNTHETIC={priceTolerance:'0.05',quantityTolerance:'0',priceToleranceMode:'absolute',priceTolerancePercent:'0',orders:header('orders')+'ACME,PO-100,1,BOLT,USD,EA,100,2.50\nACME,PO-100,2,NUT,USD,EA,50,1.00\nNORD,PO-200,1,CASE,USD,EA,20,12.00\nNORD,PO-201,1,TAPE,USD,EA,30,3.00\n',receipts:header('receipts')+'GR-1,1,ACME,PO-100,1,BOLT,USD,EA,40\nGR-2,1,ACME,PO-100,1,BOLT,USD,EA,30\nGR-3,1,ACME,PO-100,2,NUT,USD,EA,25\nGR-4,1,NORD,PO-200,1,CASE,USD,EA,20\nGR-5,1,NORD,PO-201,1,TAPE,USD,EA,30\n',invoices:header('invoices')+'ACME,INV-101,1,2026-12-12,PO-100,1,BOLT,USD,EA,40,2.50,100.00\nACME,INV-102,1,2026-12-15,PO-100,1,BOLT,USD,EA,30,2.50,75.00\nACME,INV-103,1,2026-12-12,PO-100,2,NUT,USD,EA,40,1.00,40.00\nNORD,INV-201,1,2026-12-12,PO-200,1,CASE,USD,EA,20,12.50,250.00\nNORD,INV-202,1,2026-12-12,PO-201,1,TAPE,USD,EA,10,3.00,30.00\nNORD,INV-202,1,2026-12-12,PO-201,1,TAPE,USD,EA,10,3.00,30.00\n'};
