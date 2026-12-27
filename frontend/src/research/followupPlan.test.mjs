import test from 'node:test';
import assert from 'node:assert/strict';
import {investigate,SAMPLE} from './engine.js';
import {generatePlan,reviewFingerprint,updateTask,validDay,addDays,shiftMonth,calendarDays,calendarFile} from './followupPlan.js';
const r=investigate(SAMPLE.documents,SAMPLE.question);
test('dates are valid UTC civil days across leap/month/year boundaries',()=>{
 assert.equal(validDay('2024-02-29'),true);assert.equal(validDay('2025-02-29'),false);assert.equal(validDay('2025-04-31'),false);assert.equal(validDay('2024-2-01'),false);
 assert.equal(addDays('2024-02-28',2),'2024-03-01');assert.equal(addDays('2026-12-31',2),'2027-01-02');
 assert.equal(shiftMonth('2026-12',1),'2027-01');assert.equal(shiftMonth('2027-01',-1),'2026-12');
 assert.equal(calendarDays('2024-02').filter(Boolean).length,29);assert.equal(calendarDays('2024-02')[3],'2024-02-01');
 assert.throws(()=>generatePlan(r,{},'2100-12-31','abc'));
});
test('only bounded gaps or explicit reviews generate drafts, preserved evidence and proposed dates',()=>{
 const before=structuredClone(r),reviews={1:{disposition:'blocked',owner:'SecOps',action:'Request signed version'}};
 const p=generatePlan(r,reviews,'2026-12-30','abc');assert.deepEqual(r,before);
 assert.equal(p.tasks.length,3);assert.equal(p.tasks[0].owner,'SecOps');assert.equal(p.tasks[0].action,'Request signed version');assert.equal(p.tasks[0].due,'2026-12-31');assert.equal(p.tasks[1].due,'2027-01-01');assert.equal(p.tasks[2].owner,'');assert.equal(p.tasks[0].retrievalStatus,'competing');
 assert.ok(p.tasks.every(t=>t.sourceIds.every(id=>r.citations.some(c=>c.id===id))));
 assert.notEqual(reviewFingerprint(r,reviews),reviewFingerprint(r,{}));
 const supported=investigate([{title:'SLA',text:'Atlas retention is 30 days.'}],'What is Atlas retention?');
 assert.equal(generatePlan(supported,{},'2026-12-30','abc').tasks.length,0);
 assert.equal(generatePlan(supported,{1:{action:'Review source'}},'2026-12-30','abc').tasks.length,1);
});
test('edit does not mutate plan/evidence; calendar includes tentative pending dated tasks only and generic content',()=>{
 const p=generatePlan(r,{1:{action:'Secret\nBEGIN:VEVENT',owner:'Private owner'}},'2026-12-30','abc');
 let edited=updateTask(p,p.tasks[0].id,'due','2027-02-01');edited=updateTask(edited,p.tasks[1].id,'done',true);edited=updateTask(edited,p.tasks[2].id,'due','');
 assert.notEqual(p.tasks[0].due,edited.tasks[0].due);assert.throws(()=>updateTask(p,p.tasks[0].id,'due','2027-02-31'));
 assert.equal(updateTask(p,p.tasks[0].id,'retrievalStatus','verified'),p);
 const text=calendarFile(edited,new Date('2027-01-01T12:00:00Z'));assert.ok(text.includes('DTSTART;VALUE=DATE:20270201'));assert.equal(text.match(/BEGIN:VEVENT/g).length,1);assert.ok(text.includes('STATUS:TENTATIVE'));assert.ok(!text.includes('Secret'));assert.ok(!text.includes('Private owner'));assert.ok(!text.includes('Atlas'));assert.ok(text.endsWith('END:VCALENDAR\r\n'));
});
