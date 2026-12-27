// A bounded view of the latest server-supplied records, not a complete task inventory.
export const agendaViews = [
  { id: 'open', label: 'Open requests' },
  { id: 'review', label: 'Needs review' },
  { id: 'overdue', label: 'Overdue' },
  { id: 'week', label: 'Next 7 days' },
  { id: 'closed', label: 'Closed' }
];
const open = r => r.state === 'OPEN' || r.state === 'REPLY_RECORDED';

export function validAgendaDate(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000')) return false;
  const date = new Date(value + 'T00:00:00.000Z');
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

export function localAgendaToday(now = new Date()) {
  return [String(now.getFullYear()).padStart(4, '0'), String(now.getMonth() + 1).padStart(2, '0'), String(now.getDate()).padStart(2, '0')].join('-');
}

function weekEnd(today) {
  const date = new Date(today + 'T00:00:00.000Z');
  date.setUTCDate(date.getUTCDate() + 6);
  return date.toISOString().slice(0, 10);
}

export function agenda(records, today) {
  if (!validAgendaDate(today)) throw Error('Invalid calendar date.');
  const end = today > '9999-12-25' ? '9999-12-31' : weekEnd(today);
  const order = (a, b) => {
    const due = x => validAgendaDate(x.due_date) ? x.due_date : '~~~~';
    return (due(a)<due(b)?-1:due(a)>due(b)?1:0) || Number(b.state === 'REPLY_RECORDED') - Number(a.state === 'REPLY_RECORDED') || a.id.localeCompare(b.id);
  };
  const active = records.filter(open).sort(order);
  return {
    open: active,
    review: active.filter(r => r.state === 'REPLY_RECORDED'),
    overdue: active.filter(r => validAgendaDate(r.due_date) && r.due_date < today),
    week: active.filter(r => validAgendaDate(r.due_date) && r.due_date >= today && r.due_date <= end),
    closed: records.filter(r => r.state === 'CLOSED_REVIEWED').sort(order)
  };
}

export function agendaDueLabel(record, today) {
  if (!validAgendaDate(record.due_date)) return 'No due date';
  if (open(record) && record.due_date < today) return record.due_date + ' · Overdue';
  if (open(record) && record.due_date === today) return record.due_date + ' · Due today';
  return record.due_date;
}

// Export labels are deliberately generic. The caller must obtain a fresh
// inspection and compare it to the user's selected record before downloading.
export function requestCalendarFile(selected, current, now = new Date()) {
  if (!selected || !current || !open(current) || current.freshness !== 'current' ||
      selected.id !== current.id || selected.workspace_id !== current.workspace_id ||
      selected.source_id !== current.source_id || selected.source_revision !== current.source_revision ||
      selected.row_version !== current.row_version || selected.state !== current.state ||
      selected.due_date !== current.due_date || !validAgendaDate(current.due_date) ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(current.id)) {
    throw Error('The request or source changed, was closed, or has no due date. Refresh and review before exporting.');
  }
  const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//TrustLens//Private request draft//EN','CALSCALE:GREGORIAN','METHOD:PUBLISH',
    'BEGIN:VEVENT','UID:'+current.id+'@trustlens.local','DTSTAMP:'+stamp,'DTSTART;VALUE=DATE:'+current.due_date.replaceAll('-',''),
    'SUMMARY:TrustLens evidence follow-up','STATUS:TENTATIVE','TRANSP:TRANSPARENT','END:VEVENT','END:VCALENDAR',''].join('\r\n');
}
