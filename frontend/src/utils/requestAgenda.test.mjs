import test from 'node:test';
import assert from 'node:assert/strict';
import {agenda,agendaDueLabel,localAgendaToday,requestCalendarFile,validAgendaDate} from './requestAgenda.js';

const mk=(id,state,due_date)=>({id,state,due_date});
test('agenda partitions overlapping views accurately and sorts earliest due first',()=>{
 const records=[mk('later','OPEN','2027-01-04'),mk('done','CLOSED_REVIEWED','2026-12-20'),mk('today','OPEN','2026-12-27'),mk('reply','REPLY_RECORDED','2026-12-27'),mk('old','OPEN','2026-12-22'),mk('last','OPEN','2027-01-02'),mk('none','OPEN',''),mk('other','UNKNOWN','2026-12-20')];
 const ids=xs=>xs.map(x=>x.id),a=agenda(records,'2026-12-27');
 assert.deepEqual(ids(a.open),['old','reply','today','last','later','none']);
 assert.deepEqual(ids(a.review),['reply']);
 assert.deepEqual(ids(a.overdue),['old']);
 assert.deepEqual(ids(a.week),['reply','today','last']);
 assert.deepEqual(ids(a.closed),['done']);
 assert.equal(records[0].id,'later');
});
test('date validation, year boundary, leap year, overdue and closed labels',()=>{
 assert.equal(validAgendaDate('2024-02-29'),true);
 for(const x of [null,'2026-02-29','2026-13-01','2026-1-1','0000-01-01','2026-12-27\n'])assert.equal(validAgendaDate(x),false);
 assert.equal(agendaDueLabel(mk('x','OPEN','2026-12-26'),'2026-12-27'),'2026-12-26 · Overdue');
 assert.equal(agendaDueLabel(mk('x','REPLY_RECORDED','2026-12-27'),'2026-12-27'),'2026-12-27 · Due today');
 assert.equal(agendaDueLabel(mk('x','CLOSED_REVIEWED','2026-12-26'),'2026-12-27'),'2026-12-26');
 assert.equal(localAgendaToday(new Date(2026,11,27,8,2,0)),'2026-12-27');
 assert.equal(agenda([mk('x','OPEN','9999-12-31')],'9999-12-30').week.length,1);
});
const selected={id:'e58f2992-075b-4ca6-8ec0-03a11820cba1',workspace_id:'private',source_id:'private source',source_revision:'a'.repeat(64),state:'REPLY_RECORDED',row_version:2,due_date:'2026-12-27',freshness:'current',question:'CONFIDENTIAL QUESTION',reply_summary:'CONFIDENTIAL REPLY',owner_label:'CONFIDENTIAL OWNER'};
test('calendar file exports a generic tentative all-day reminder only',()=>{
 const file=requestCalendarFile(selected,{...selected},new Date('2026-12-27T01:02:03Z'));
 assert.match(file,/DTSTAMP:20261227T010203Z\r\nDTSTART;VALUE=DATE:20261227\r\n/);
 assert.match(file,/STATUS:TENTATIVE\r\nTRANSP:TRANSPARENT/);
 assert.doesNotMatch(file,/CONFIDENTIAL|private source|a{64}|ATTENDEE|ORGANIZER|DESCRIPTION|VALARM/i);
 assert.ok(file.endsWith('END:VCALENDAR\r\n'));
});
test('calendar export fails on stale evidence, closed record, changed date/version or workspace',()=>{
 for(const change of [{freshness:'stale'},{freshness:'source_unavailable'},{freshness:'unverified'},{state:'CLOSED_REVIEWED'},{due_date:'2026-12-28'},{row_version:3},{workspace_id:'other'},{source_id:'other'},{source_revision:'b'.repeat(64)},{id:'e58f2992-075b-4ca6-8ec0-03a11820cba2'}])assert.throws(()=>requestCalendarFile(selected,{...selected,...change}),/Refresh and review/);
 assert.throws(()=>requestCalendarFile({...selected,due_date:''},{...selected,due_date:''}),/Refresh and review/);
});
