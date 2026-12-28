/**
 * Verification web app for the FFZ candidate sheet.
 *
 * Colleagues open it from the website's "Verify or update" button, sign in with Google,
 * and can set a candidate's status, correct checklist answers and mark evidence rows as
 * checked. Every change is also written as an Evidence row ("Recorded by: Person").
 *
 * Deploy (see README): paste this file and Verify.html into Extensions > Apps Script of the
 * candidate sheet, then Deploy > New deployment > Web app,
 *   Execute as: User accessing the web app
 *   Who has access: Anyone within your organisation (or Anyone with a Google account)
 * Only people who can edit the sheet can save changes.
 */

const QKEYS = ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7'];
const QLABEL = ['Q1 Extraction', 'Q2 Electricity', 'Q3 Heating', 'Q4 Appliances', 'Q5 Vehicles', 'Q6 Cooking', 'Q7 Backup'];
const STATUSES = ['To verify', 'Contacted', 'Confirmed', 'Not eligible'];
const ANSWERS = ['No', 'Partly', 'Yes', '?'];

function sheet_() { return SpreadsheetApp.getActiveSpreadsheet(); }

function doGet(e) {
  const t = HtmlService.createTemplateFromFile('Verify');
  t.candidate = (e && e.parameter && e.parameter.candidate) || '';
  return t.evaluate().setTitle('Verify FFZ candidate')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function findRow_(ws, name) {
  const names = ws.getRange(1, 1, ws.getLastRow(), 1).getValues();
  for (let i = 1; i < names.length; i++) if (String(names[i][0]).trim() === name) return i + 1;
  return -1;
}

/** Data for one candidate, called from the page. */
function getCandidate(name) {
  const ss = sheet_();
  const cws = ss.getSheetByName('Candidates');
  const row = findRow_(cws, name);
  if (row < 0) return { error: 'Candidate not found: ' + name };
  const r = cws.getRange(row, 1, 1, 18).getDisplayValues()[0];
  const ews = ss.getSheetByName('Evidence');
  const ev = [];
  const last = ews.getLastRow();
  if (last > 1) {
    const vals = ews.getRange(2, 1, last - 1, 13).getDisplayValues();
    vals.forEach((v, i) => { if (v[0] === name) ev.push({ row: i + 2, q: v[1], fuel: v[2], answer: v[3], level: v[4], excerpt: v[5], source: v[6], by: v[7], date: v[8], checked: v[11], note: v[12] }); });
  }
  return {
    name: r[0], place: r[1], type: r[2], status: r[3], category: r[4],
    answers: QKEYS.map((k, i) => r[5 + i] || '?'), stillToAsk: r[12], summary: r[13],
    evidence: ev, statuses: STATUSES, answerOptions: ANSWERS, user: Session.getActiveUser().getEmail(),
  };
}

/** Save a person's review. */
function saveReview(p) {
  const ss = sheet_();
  const cws = ss.getSheetByName('Candidates');
  const ews = ss.getSheetByName('Evidence');
  const row = findRow_(cws, p.name);
  if (row < 0) throw new Error('Candidate not found');
  const who = Session.getActiveUser().getEmail() || 'unknown';
  const today = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd');
  const cur = cws.getRange(row, 1, 1, 18).getDisplayValues()[0];
  const log = [];

  if (p.status && STATUSES.indexOf(p.status) >= 0 && p.status !== cur[3]) {
    cws.getRange(row, 4).setValue(p.status);
    log.push([p.name, 'Category', 'All', '?', p.level || 'A Official', 'Status changed from ' + cur[3] + ' to ' + p.status + (p.note ? ': ' + p.note : ''), p.source || '', 'Person', today, '', '', 'Yes', 'Reviewed by ' + who]);
  }
  (p.answers || []).forEach((a, i) => {
    if (ANSWERS.indexOf(a) >= 0 && a !== (cur[5 + i] || '?')) {
      cws.getRange(row, 6 + i).setValue(a);
      log.push([p.name, QLABEL[i], 'All', a, p.level || 'A Official', (p.note || 'Corrected by a person') , p.source || '', 'Person', today, '', '', 'Yes', 'Was ' + (cur[5 + i] || '?') + '. Reviewed by ' + who]);
    }
  });
  (p.checkedRows || []).forEach((r) => { if (r > 1) ews.getRange(r, 12).setValue('Yes'); });
  if (!log.length && p.note) {
    log.push([p.name, 'Category', 'All', '?', 'D AI inference', p.note, p.source || '', 'Person', today, '', '', 'Yes', 'Note by ' + who]);
  }
  if (log.length) ews.getRange(ews.getLastRow() + 1, 1, log.length, 13).setValues(log);
  return { saved: log.length, checked: (p.checkedRows || []).length };
}
