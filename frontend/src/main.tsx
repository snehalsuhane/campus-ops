import React, { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type Person = { id: number; name: string; username: string; role: string; designation: string };
type Place = { id: number; name: string; full_name: string; kind: string; parent_id: number | null };
type Registry = { locations: Place[]; categories: { id: string; name: string }[]; staff: Person[]; assets: { id: number; name: string; code: string; location_id: number; category: string }[]; states: Record<string, string> };
type PriorityDecision = { id: number; priority: string; source: string; rule_id: string; policy_version: string; reason: string; actor: Person | null; override_safety_acknowledged: boolean; created_at: string };
type NlpSuggestion = { model_version: string; category: string; category_confidence: number; category_source: string; priority: string; priority_confidence: number; priority_source: string; needs_review: boolean };
type Entry = { location_detail: string; equipment_detail: string; id: string; reference: string; title: string; description: string; category: string; location: { id: number; name: string }; asset: { id: number; name: string; code: string } | null; priority: string; priority_reason: string; nlp_suggestion?: NlpSuggestion | null; state: string; revision: number; work_order_id: number; incident_id?: number; canonical_id?: number | null; overdue: boolean; assignee: Person | null; reporter: Person; created_at: string; acknowledgement_due: string; resolution_due: string; acknowledged_at: string | null; resolved_at: string | null; closed_at: string | null; safety_concern: boolean; source: string; attachments: { id: number; name: string; url: string }[]; history?: History[]; priority_history?: PriorityDecision[]; escalation_log?: {id:number; threshold_type:string; level:number; contacts:number[]; created_at:string}[] };
type History = { id: number; action: string; actor: Person; note: string; internal: boolean; created_at: string; previous_state: string; new_state: string };
type Dashboard = { total: number; open: number; closed: number; awaiting_verification: number; critical: number; unassigned: number; overdue: number; by_state: Record<string, number>; recent: Entry[]; upcoming_maintenance?: number; recurring_assets?: { asset_id: number; asset_name: string; asset_code: string; incident_count: number; last_resolved: string | null }[] };
type InAppNotification = { id: number; event_type: string; message: string; read: boolean; complaint_ref: string; work_order_id: number | null; created_at: string };
type MaintenanceSchedule = { id: number; title: string; description: string; category: string; interval_days: number; asset_id: number | null; location_id: number | null; owner: Person; start_date: string; next_due_date: string; generation_policy: string; version: number; active: boolean; checklist_template: { id: string; label: string; required: boolean }[]; created_at: string };
type MaintenanceOccurrence = { id: number; schedule_id: number; schedule_title: string; due_date: string; status: string; work_order_id: number | null; completed_at: string | null; completed_by: Person | null; skipped_at: string | null; skip_reason: string; has_checklist: boolean; overdue?: boolean; schedule_template?: { id: string; label: string; required: boolean }[]; checklist_result?: { id: number; items: { id: string; checked: boolean; note?: string }[]; findings: string; has_findings: boolean; completed_by: Person | null; created_at: string } };
type AssetHistory = { asset: { id: number; name: string; code: string; category: string; manufacturer: string; model_number: string; installed_at: string | null; is_active: boolean }; history: { work_order_id: number; reference: string; source: string; source_key: string; priority: string; state: string; assignee: Person | null; root_cause: string; resolution_notes: string; resolved_at: string | null; created_at: string }[]; total: number; open: number; recurrence_flag: boolean; recent_incident_count: number; recurrence_window_days: number };
type PeriodMetrics = { period: { start: string; end: string }; volume: { total_complaints: number; total_incidents: number; deduplication_ratio: number; reopened_count: number; reopened_rate: number }; service_levels: { median_acknowledgement_hours: number | null; median_resolution_hours: number | null; sla_compliance_rate: number; sla_eligible_count: number; sla_compliant_count: number }; maintenance: { due_count: number; completed_count: number; compliance_rate: number }; breakdowns: { by_category: { category: string; count: number }[]; by_state: { state: string; count: number }[]; by_priority: { priority: string; count: number }[] } };
type ReportRunEntry = { id: number; report_type: string; report_type_display: string; export_format: string; status: string; parameters: Record<string, any>; file_size_bytes: number; row_count: number; error_message: string | null; requested_by: Person; created_at: string | null; completed_at: string | null; has_file: boolean };

const paths: Record<string, ReactNode> = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
  tickets: <><path d="M5 3h14v18l-3-2-4 2-4-2-3 2V3Z"/><path d="M9 8h6M9 12h6"/></>,
  tools: <><path d="m14 6 4 4M4 20l6-6M8 4l12 12-4 4L4 8V4h4Z"/><path d="m14 4 6 6M4 14l6 6"/></>,
  building: <><rect x="5" y="3" width="14" height="18" rx="1"/><path d="M9 7h1m4 0h1M9 11h1m4 0h1M10 21v-5h4v5M3 21h18"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  arrow: <path d="M5 12h14m-5-5 5 5-5 5"/>,
  search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
  x: <path d="m6 6 12 12M6 18 18 6"/>,
  exit: <><path d="M10 4H4v16h6M9 12h12m-4-4 4 4-4 4"/></>,
  alert: <><path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v5m0 3v.2"/></>,
  leaf: <><path d="M20 3C6 2 2 8 5 15s16 6 15-12Z"/><path d="M4 21 15 10"/></>,
  file: <><path d="M5 3h9l5 5v13H5V3Z"/><path d="M14 3v6h5M9 13h6M9 17h6"/></>,
  upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 16v5h16v-5"/></>,
  chevron: <path d="m9 5 7 7-7 7"/>,
  menu: <path d="M4 6h16M4 12h16M4 18h16"/>,
  wrench: <><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76Z"/></>,
  link2: <><path d="M9 17H7A5 5 0 0 1 7 7h2"/><path d="M15 7h2a5 5 0 1 1 0 10h-2"/><line x1="8" y1="12" x2="16" y2="12"/></>,
  chart: <><path d="M18 20V10M12 20V4M6 20v-6"/><path d="M3 20h18"/></>,
  download: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></>,
};
function Icon({ name, size = 20 }: { name: string; size?: number }) { return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.file}</svg>; }
function Mark() { return <span className="brand-mark" aria-hidden="true"><i/><i/><i/><i/></span>; }
const initials = (s: string) => s.split(' ').slice(0, 2).map(w => w[0]).join('');
const label = (s: string) => s.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());
const date = (s: string, time = false) => new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', ...(time ? { hour: 'numeric', minute: '2-digit' } : {}) }).format(new Date(s));
const shortLocation = (s: string) => s.replace(/^Campus \/ /, '');

async function api<T>(url: string, options: RequestInit = {}): Promise<T> {
  const token = document.cookie.split('; ').find(c => c.startsWith('csrftoken='))?.split('=')[1] || '';
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  if (options.method && options.method !== 'GET') headers.set('X-CSRFToken', decodeURIComponent(token));
  const response = await fetch(`/api/${url}`, { ...options, headers, credentials: 'same-origin' });
  const data = await response.json().catch(() => ({ error: 'The server could not process the request. Refresh and try again.' }));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

function Badge({ kind, children }: { kind: string; children?: ReactNode }) { return <span className={`badge ${kind}`}><span className="badge-dot"/>{children || label(kind)}</span>; }
function Modal({ title, eyebrow, children, onClose, wide = false }: { title: string; eyebrow?: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); const d = ref.current; return () => d?.close(); }, []);
  return <dialog ref={ref} className={`modal ${wide ? 'wide' : ''}`} onCancel={onClose} onClick={e => { if (e.target === ref.current) onClose(); }}><div className="modal-head"><div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h2>{title}</h2></div><button className="icon-button" onClick={onClose} aria-label="Close dialog"><Icon name="x"/></button></div>{children}</dialog>;
}

function Login({ onLogin }: { onLogin: (user: Person) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) { e.preventDefault(); setBusy(true); setError(''); try { const data = await api<{ user: Person }>('login', { method: 'POST', body: JSON.stringify({ username, password }) }); onLogin(data.user); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }
  return <div className="login-layout"><section className="login-story"><a className="brand" href="/"><Mark/>Campus<span>Ops</span><small>FACILITY SERVICES</small></a><div className="story-content"><span className="light-pill"><span/> A connected campus starts here</span><h1>Campus care.<br/>Without the<br/><em>loose ends.</em></h1><p>From the first report to the final repair,<br/>bring your people and their work together.</p><div className="campus-illustration" aria-hidden="true"><svg viewBox="0 0 470 190"><g fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M10 170h450M75 170V77l80-40 80 40v93M90 77h130M113 170v-34h25v34M170 170v-34h25v34M100 95h18v18h-18zM150 95h18v18h-18zM198 95h18v18h-18zM155 37V17m0 0h35v18h-35M270 170V100h100v70M287 120h20v20h-20zM333 120h20v20h-20zM392 170v-55M392 142c-42-10-37-51 0-60 37 9 42 50 0 60Z"/><circle cx="51" cy="129" r="20"/><path d="M51 129v41M252 160h-12"/></g></svg></div></div><div className="story-footer"><Icon name="leaf" size={18}/> Less chasing. More caring.</div></section><section className="login-panel"><div className="login-card"><span className="eyebrow">CAMPUS FACILITY SERVICES</span><h2>Welcome to CampusOps.</h2><p className="muted">Sign in with your campus account to access your workspace.</p><form onSubmit={submit}><div className="login-fields"><label>Username<input value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" required/></label><label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required/></label></div>{error && <div className="error" role="alert">{error}</div>}<button className="button primary full" disabled={busy}>{busy ? 'Signing in…' : 'Enter workspace'}<Icon name="arrow" size={18}/></button></form><p className="login-note"><Icon name="file" size={16}/> Need access? Contact your campus administrator.</p></div></section></div>;
}

// HTTP over a local Wi-Fi address is not a secure browser context, so
// randomUUID may be unavailable. getRandomValues still provides secure keys.
function submissionKey() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function ComplaintForm({ registry, onClose, onCreated }: { registry: Registry; onClose: () => void; onCreated: (c: Entry) => void }) {
  const [place, setPlace] = useState('');
  const [subPlace, setSubPlace] = useState('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [key, setKey] = useState(() => submissionKey());
  const lastPayload = useRef('');
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setError(''); const form = new FormData(e.currentTarget);
    form.set('location_id', subPlace || place);
    if (photo) form.set('photo', photo);
    const fingerprint = [...form.entries()].map(([k, v]) => `${k}:${typeof v === 'string' ? v : `${v.name}:${v.size}:${v.lastModified}`}`).join('|');
    const requestKey = lastPayload.current && lastPayload.current !== fingerprint ? submissionKey() : key;
    setKey(requestKey); lastPayload.current = fingerprint; setBusy(true);
    try { const data = await api<{ complaint: Entry }>('complaints', { method: 'POST', body: form, headers: { 'Idempotency-Key': requestKey } }); onCreated(data.complaint); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const children = registry.locations.filter(l => String(l.parent_id) === place);
  const requiresDetail = !!place && !subPlace;
  const availableAssets = registry.assets.filter(a => String(a.location_id) === (subPlace || place));
  return <Modal title="Let's get it sorted." eyebrow="NEW COMPLAINT" onClose={onClose}>
    <form onSubmit={submit} className="complaint-form">
      <p className="muted">Tell us what's happening. We'll send it to the responsible team.</p>
      <label>What needs attention?<input name="title" placeholder="e.g. Staircase light is not working" required minLength={5} maxLength={160}/></label>
      <div className="form-row">
        <label>Building or area<select aria-label="Building or area" value={place} onChange={e => { setPlace(e.target.value); setSubPlace(''); }} required><option value="">Choose a building or area</option>{registry.locations.filter(l => ['building', 'outdoor'].includes(l.kind)).map(l => <option value={l.id} key={l.id}>{shortLocation(l.full_name)}</option>)}</select></label>
        <label>Service category<select aria-label="Service category" name="category" defaultValue="" required><option value="">Choose a service</option>{registry.categories.map(c => <option value={c.id} key={c.id}>{c.name}</option>)}</select></label>
      </div>
      {children.length > 0 && <label>Exact location<select aria-label="Exact location" value={subPlace} onChange={e => setSubPlace(e.target.value)}><option value="">Other / not listed</option>{children.map(l => <option value={l.id} key={l.id}>{l.name}</option>)}</select></label>}
      {requiresDetail && <label>Room, department, road or nearby landmark<input name="location_detail" required maxLength={240} placeholder="e.g. CSE office, 2nd floor or near main gate"/></label>}
      <label>Registered equipment <span className="optional">(optional)</span><select aria-label="Registered equipment" name="asset_id" key={subPlace || place} defaultValue=""><option value="">{availableAssets.length ? 'Not listed / not sure' : 'No registered equipment at this location'}</option>{availableAssets.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
      <label>Equipment name or description <span className="optional">(optional)</span><input name="equipment_detail" maxLength={240} placeholder="e.g. Corridor light, water cooler, or fan"/><small className="field-hint">Type this when the equipment is not in the list.</small></label>
      <label>A little more detail<textarea name="description" rows={4} placeholder="When did you notice it? Who is affected?" required minLength={10} maxLength={5000}/></label>
      <label className="safety-checkbox"><input type="checkbox" name="safety_concern" value="true"/><span><strong>There may be a safety concern</strong><small>Flag a possible risk for urgent staff review. Describe any immediate hazard above.</small></span><Icon name="alert" size={21}/></label>
      <label className="upload-box"><Icon name="upload"/><span><strong>{photo ? photo.name : 'Add a photo'}</strong><small>Optional · JPEG or PNG · Up to 5 MB</small></span><input type="file" accept="image/png,image/jpeg" onChange={e => { const file = e.target.files?.[0] || null; if (file && file.size > 5 * 1024 * 1024) { setError('Choose a photo smaller than 5 MB.'); return; } setPhoto(file); }}/></label>
      {photo && <button type="button" className="text-button" onClick={() => setPhoto(null)}>Remove photo</button>}
      {error && <div className="error" role="alert">{error}</div>}
      <div className="modal-footer"><span className="muted">Every report gets a tracking number.</span><button className="button primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit complaint'}<Icon name="arrow" size={17}/></button></div>
    </form>
  </Modal>;
}

function Detail({ entry, user, registry, onClose, onChange }: { entry: Entry; user: Person; registry: Registry; onClose: () => void; onChange: () => void }) {
  const [item, setItem] = useState(entry);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [internal, setInternal] = useState(false);
  const [action, setAction] = useState('');
  const [assignee, setAssignee] = useState('');
  const [newPriority, setNewPriority] = useState('normal');
  const [safetyAck, setSafetyAck] = useState(false);
  const [showPriorityHistory, setShowPriorityHistory] = useState(false);
  const [mergeIncidentId, setMergeIncidentId] = useState('');
  const [candidateQuery, setCandidateQuery] = useState('');
  const [candidates, setCandidates] = useState<{incident_id:number;reference:string;title:string;location:string;state:string}[]>([]);
  const [mergeReason, setMergeReason] = useState('');
  const reporter = user.role === 'reporter';
  useEffect(() => { let active = true; api<{ complaint: Entry }>(`complaints/${entry.id}`).then(d => { if (active) { setItem(d.complaint); setLoading(false); } }).catch(e => { if (active) { setError(e.message); setLoading(false); } }); return () => { active = false; }; }, [entry.id]);
  useEffect(() => {
    if (action !== 'link' || !item.incident_id) return;
    let active = true;
    const timer = window.setTimeout(() => {
      api<{results: typeof candidates}>(`incidents/${item.incident_id}/candidates?q=${encodeURIComponent(candidateQuery)}`)
        .then(d => { if (active) setCandidates(d.results); })
        .catch(e => { if (active) setError((e as Error).message); });
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [action, candidateQuery, item.incident_id]);
  async function refreshDetail() {
    try { const d = await api<{complaint: Entry}>(`complaints/${item.id}`); setItem(d.complaint); setError(''); }
    catch (e) { setError((e as Error).message); }
  }
  const canAct = item.assignee?.id === user.id || ['coordinator', 'administrator'].includes(user.role);
  const canAssign = ['engineer', 'coordinator', 'administrator'].includes(user.role) && !['resolved', 'closed'].includes(item.state);
  const canChangePriority = ['engineer', 'coordinator', 'administrator'].includes(user.role) && !['closed'].includes(item.state);
  const choices: { id: string; title: string }[] = [];
  if (item.reporter.id === user.id) {
    if (item.state === 'resolved') choices.push({ id: 'verify', title: 'Confirm resolution' });
    if (['resolved', 'closed'].includes(item.state)) choices.push({ id: 'reopen', title: 'Issue still exists' });
  }
  if (!reporter) {
    if (canAct) {
      if (item.state === 'assigned') choices.push({ id: 'acknowledge', title: 'Acknowledge task' });
      if (['acknowledged', 'waiting'].includes(item.state)) choices.push({ id: 'start', title: 'Start work' });
      if (['acknowledged', 'in_progress'].includes(item.state)) choices.push({ id: 'wait', title: 'Waiting for parts' });
      if (['in_progress', 'waiting'].includes(item.state)) choices.push({ id: 'resolve', title: 'Mark resolved' });
      if (item.state !== 'closed') choices.push({ id: 'note', title: 'Add a progress note' });
    }
    if (canAssign) choices.push({ id: 'assign', title: 'Assign / reassign' });
    if (canChangePriority) choices.push({ id: 'change_priority', title: 'Change priority' });
    if (['coordinator', 'administrator'].includes(user.role) && !['closed', 'merged'].includes(item.state) && item.incident_id) {
      choices.push({ id: 'link', title: 'Link duplicate incident' });
    }
  }
  async function execute(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('');
    const payload: Record<string, unknown> = { action, note, revision: item.revision };
    if (action === 'note') payload.internal = internal;
    if (action === 'assign') payload.assignee_id = assignee;
    if (action === 'change_priority') { payload.new_priority = newPriority; if (safetyAck) payload.override_safety_acknowledged = true; }
    if (action === 'link') {
      try {
        await api(`incidents/${item.incident_id}/link`, { method: 'POST', body: JSON.stringify({ merge_incident_id: Number(mergeIncidentId), reason: mergeReason }) });
        const d = await api<{ complaint: Entry }>(`complaints/${item.id}`);
        setItem(d.complaint); setAction(''); setMergeIncidentId(''); setMergeReason(''); onChange();
      } catch (e) {
        setError((e as Error).message);
      } finally { setBusy(false); }
      return;
    }
    try {
      const d = await api<{ complaint: Entry }>(`complaints/${item.id}`, { method: 'POST', body: JSON.stringify(payload) });
      setItem(d.complaint); setAction(''); setNote(''); setInternal(false); setSafetyAck(false); onChange();
    } catch (e) {
      setError((e as Error).message);
      if ((e as Error).message.includes('changed')) { const d = await api<{ complaint: Entry }>(`complaints/${item.id}`); setItem(d.complaint); }
    } finally { setBusy(false); }
  }
  const isSafetyCriticalDowngrade = action === 'change_priority' && item.priority === 'critical' && newPriority !== 'critical';
  return <Modal title={item.title} eyebrow={item.reference} onClose={onClose} wide><div className="detail-body"><div className="detail-main"><div className="detail-badges"><Badge kind={item.priority}/><Badge kind={item.state}>{registry.states[item.state]}</Badge>{item.overdue && <Badge kind="overdue">Overdue</Badge>}</div>{(item.state === 'merged' || item.canonical_id) && <div className="incident-merge-banner"><Icon name="link2" size={16}/><span>This complaint is merged with another incident. Updates are consolidated under the canonical ticket.</span></div>}<h3>What's happening</h3><p className="description">{item.description}</p><div className="reason-box"><Icon name="leaf"/><div><strong>Why this priority?</strong><p>{item.priority_reason}</p><small>Priority based on configured service rules</small></div></div>
  {!reporter && item.nlp_suggestion && <div className="reason-box"><Icon name="alert"/><div><strong>NLP suggestion · staff review</strong><p>Category: {registry.categories.find(c => c.id === item.nlp_suggestion?.category)?.name || item.nlp_suggestion.category} ({item.nlp_suggestion.category_source === 'domain_rule' ? 'keyword' : 'model'}; score {Math.round(item.nlp_suggestion.category_confidence * 100)}%). Priority: {label(item.nlp_suggestion.priority)} ({item.nlp_suggestion.priority_source === 'domain_rule' ? 'keyword' : 'model'}; score {Math.round(item.nlp_suggestion.priority_confidence * 100)}%).</p><small>{item.nlp_suggestion.needs_review ? 'Review this suggestion.' : 'Suggestion only.'} Scores are uncalibrated. Rules still set the priority above. Model: {item.nlp_suggestion.model_version}</small></div></div>}
  {/* Priority decision history (staff only) */}
  {item.priority_history && item.priority_history.length > 0 && <div className="priority-history-section"><button className="text-button history-toggle" onClick={() => setShowPriorityHistory(v => !v)}><Icon name="clock" size={15}/>{showPriorityHistory ? 'Hide' : 'Show'} priority history ({item.priority_history.length})</button>{showPriorityHistory && <ol className="priority-history-list">{item.priority_history.map((pd, i) => <li key={pd.id} className={`pd-row pd-${pd.priority}`}><span className="pd-badge"><Badge kind={pd.priority}/></span><div><div className="pd-meta"><strong>{pd.source === 'system' ? 'System assessment' : pd.actor?.name || 'Staff'}</strong><time>{date(pd.created_at, true)}</time>{pd.policy_version && <code>{pd.policy_version}</code>}</div><p className="pd-reason">{pd.reason}</p>{pd.override_safety_acknowledged && <span className="safety-ack-tag">⚠ Safety override acknowledged</span>}</div></li>)}</ol>}</div>}
  {item.attachments.length > 0 && <div className="photos">{item.attachments.map(a => <a href={a.url} key={a.id} target="_blank" rel="noreferrer"><img src={a.url} alt="Photo attached to the complaint"/></a>)}</div>}<h3 className="history-title">The story so far</h3>{loading && <p className="muted">Loading activity…</p>}<ol className="timeline">{item.history?.map(h => <li key={h.id}><span className={`timeline-dot ${h.action === 'verify' ? 'done' : ''}`}><Icon name={h.action === 'verify' ? 'check' : 'clock'} size={13}/></span><div><div className="timeline-top"><strong>{({ submitted: 'Complaint registered', prioritised: 'Priority assessed', assigned: 'Routed to engineer', acknowledge: 'Task acknowledged', start: 'Work started', resolve: 'Repair completed', verify: 'Resolution confirmed', policy_close: 'Closed under no-response policy', reopen: 'Issue reopened', assign: 'Responsibility updated', note: 'Progress update', wait: 'Waiting for parts', change_priority: 'Priority changed', escalation: 'Escalation triggered' } as Record<string, string>)[h.action] || label(h.action)}</strong>{h.internal && <span className="private-tag">Staff only</span>}<time>{date(h.created_at, true)}</time></div>{h.note && <p>{h.note}</p>}<small>{h.actor.name}</small></div></li>)}</ol></div><aside className="detail-side"><h3>At a glance</h3><dl><dt>Location</dt><dd><Icon name="building" size={17}/>{shortLocation(item.location.name)}{item.location_detail ? ` · ${item.location_detail}` : ''}</dd><dt>Category</dt><dd>{registry.categories.find(c => c.id === item.category)?.name}</dd><dt>Assigned to</dt><dd>{item.assignee ? <span className="person"><span className="avatar small">{initials(item.assignee.name)}</span>{item.assignee.name}</span> : 'Awaiting coordinator assignment'}</dd><dt>Reported by</dt><dd>{item.reporter.name}</dd><dt>Received</dt><dd>{date(item.created_at, true)}</dd><dt>Response due</dt><dd>{date(item.acknowledgement_due, true)}</dd><dt>Resolution due</dt><dd>{date(item.resolution_due, true)}</dd>{(item.asset || item.equipment_detail) && <><dt>Equipment</dt><dd>{item.asset ? `${item.asset.code} · ${item.asset.name}` : item.equipment_detail}</dd></>}</dl>{choices.length > 0 && <div className="action-panel"><h3>Next action</h3>{!action ? <div className="action-buttons">{choices.map((c, i) => <button key={c.id} className={`button ${i === 0 ? 'primary' : 'secondary'}`} onClick={() => { setAction(c.id); setError(''); }}>{c.title}{i === 0 && <Icon name="arrow" size={16}/>}</button>)}</div> : <form onSubmit={execute}><h4>{choices.find(c => c.id === action)?.title}</h4>{action === 'assign' && <label>Team member<select aria-label="Team member" value={assignee} onChange={e => setAssignee(e.target.value)} required><option value="">Choose a staff member</option>{registry.staff.map(s => <option key={s.id} value={s.id}>{s.name} · {label(s.role)}</option>)}</select></label>}{action === 'link' && <><label>Find related complaint<input value={candidateQuery} onChange={e => { setCandidateQuery(e.target.value); setMergeIncidentId(''); }} placeholder="Tracking number, title, asset or location" /></label><label>Complaint to link<select value={mergeIncidentId} onChange={e => setMergeIncidentId(e.target.value)} required><option value="">Choose a matching complaint</option>{candidates.map(c => <option key={c.incident_id} value={c.incident_id}>{c.reference} · {c.title} · {shortLocation(c.location)} · {label(c.state)}</option>)}</select></label><label>Merge reason<textarea rows={2} value={mergeReason} onChange={e => setMergeReason(e.target.value)} required placeholder="e.g. Duplicate report regarding the same equipment" /></label></>}
          {action === 'change_priority' && <><label>New priority<select aria-label="New priority" value={newPriority} onChange={e => setNewPriority(e.target.value)} required><option value="normal">Normal</option><option value="urgent">Urgent</option><option value="critical">Critical</option></select></label>{isSafetyCriticalDowngrade && <div className="safety-warning"><Icon name="alert" size={18}/><span>This complaint has a <strong>safety-critical</strong> priority. Check the box below to confirm you are intentionally lowering it.</span><label className="inline-check"><input type="checkbox" checked={safetyAck} onChange={e => setSafetyAck(e.target.checked)} required/>I confirm I am intentionally overriding a safety-critical priority.</label></div>}</>}<label>{action === 'resolve' ? 'Repair summary' : action === 'reopen' ? 'What still needs attention?' : action === 'change_priority' ? 'Reason for change (required)' : 'Notes'}<textarea rows={4} value={note} onChange={e => setNote(e.target.value)} required={['resolve', 'reopen', 'assign', 'wait', 'note', 'change_priority'].includes(action)} placeholder={action === 'resolve' ? 'Describe the work done and the outcome.' : action === 'change_priority' ? 'Explain why the priority should change.' : 'Add a useful update…'}/></label>{action === 'note' && <label className="inline-check"><input type="checkbox" checked={internal} onChange={e => setInternal(e.target.checked)}/>Visible to staff only</label>}<div className="action-form-footer"><button type="button" className="text-button" onClick={() => setAction('')}>Cancel</button><button className="button primary" disabled={busy || (isSafetyCriticalDowngrade && !safetyAck)}>{busy ? 'Saving…' : 'Save update'}</button></div></form>}</div>}{error && <div className="error" role="alert">{error}</div>}<button className="text-button" onClick={refreshDetail}>Refresh complaint</button></aside></div></Modal>;
}


function RecordsTable({ items, registry, onSelect }: { items: Entry[]; registry: Registry; onSelect: (c: Entry) => void }) {
  return <div className="table-scroll"><table className="records-table"><thead><tr><th>Complaint</th><th>Priority</th><th>Status</th><th>Assigned to</th><th>Received</th><th><span className="sr-only">Open</span></th></tr></thead><tbody>{items.map(c => <tr key={c.id}><td><button className="row-title" onClick={() => onSelect(c)}><span className="reference">{c.reference}</span><strong>{c.title}</strong><span className="location-text">{shortLocation(c.location.name)}</span></button></td><td><Badge kind={c.priority}/></td><td><Badge kind={c.state}>{registry.states[c.state]}</Badge>{c.overdue && <span className="overdue-text">Response / resolution overdue</span>}</td><td>{c.assignee ? <span className="person"><span className="avatar small">{initials(c.assignee.name)}</span><span>{c.assignee.name}</span></span> : <span className="unassigned">Not assigned</span>}</td><td className="date-cell">{date(c.created_at)}</td><td><button className="icon-button" onClick={() => onSelect(c)} aria-label={`Open ${c.reference}`}><Icon name="chevron" size={17}/></button></td></tr>)}</tbody></table>{items.length === 0 && <div className="empty-state"><span className="empty-icon"><Icon name="tickets" size={28}/></span><h3>No complaints here.</h3><p>New reports and updates will appear in this view.</p></div>}</div>;
}


function AssetHistoryModal({ assetId, onClose, registry }: { assetId: number; onClose: () => void; registry: Registry }) {
  const [data, setData] = useState<AssetHistory | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => { let active = true; api<AssetHistory>(`assets/${assetId}/history`).then(d => { if (active) setData(d); }).catch(e => { if (active) setErr(e.message); }); return () => { active = false; }; }, [assetId]);
  const asset = data?.asset;
  return <Modal title={asset ? `${asset.code} · ${asset.name}` : 'Loading…'} eyebrow="ASSET SERVICE HISTORY" onClose={onClose} wide>
    <div className="asset-history-panel">
      {err && <div className="error">{err}</div>}
      {!data && !err && <p className="muted" style={{padding:'24px 28px'}}>Loading history…</p>}
      {data && <>
        <div className="asset-history-meta">
          <dl>
            <dt>Category</dt><dd>{registry.categories.find(c => c.id === asset?.category)?.name}</dd>
            {asset?.manufacturer && <><dt>Manufacturer</dt><dd>{asset.manufacturer}</dd></>}
            {asset?.model_number && <><dt>Model</dt><dd>{asset.model_number}</dd></>}
            {asset?.installed_at && <><dt>Installed</dt><dd>{date(asset.installed_at)}</dd></>}
            <dt>Status</dt><dd>{asset?.is_active ? 'Active' : 'Decommissioned'}</dd>
          </dl>
          <div className="asset-history-counts">
            <div><strong>{data.total}</strong><span>Total WOs</span></div>
            <div><strong>{data.open}</strong><span>Open</span></div>
            {data.recurrence_flag && <div className="recurrence-badge-block"><span className="recurrence-badge">⚠ Recurrence</span><small>{data.recent_incident_count} incidents in {data.recurrence_window_days}d</small></div>}
          </div>
        </div>
        {data.history.length === 0 && <div className="empty-state" style={{padding:'40px 28px'}}><p>No work orders on record for this asset yet.</p></div>}
        {data.history.length > 0 && <div className="history-timeline">
          {data.history.map(h => <div key={h.work_order_id} className="history-item">
            <div className="history-item-top">
              <span className="reference">{h.reference}</span>
              <Badge kind={h.priority}/>
              <Badge kind={h.state}>{h.state}</Badge>
              <span className="history-source small-tag">{h.source}</span>
              <time className="date-cell">{h.created_at ? date(h.created_at) : '—'}</time>
            </div>
            {h.root_cause && <p className="history-cause"><strong>Root cause:</strong> {h.root_cause}</p>}
            {h.resolution_notes && <p className="history-notes">{h.resolution_notes}</p>}
            <small className="muted">{h.assignee ? `Assigned to ${h.assignee.name}` : 'Unassigned'}{h.resolved_at ? ` · Resolved ${date(h.resolved_at)}` : ''}</small>
          </div>)}
        </div>}
      </>}
    </div>
  </Modal>;
}

function MaintenancePage({ user, registry }: { user: Person; registry: Registry }) {
  const [tab, setTab] = useState<'upcoming'|'schedules'>('upcoming');
  const [schedules, setSchedules] = useState<MaintenanceSchedule[]>([]);
  const [occurrences, setOccurrences] = useState<MaintenanceOccurrence[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const [selectedOcc, setSelectedOcc] = useState<MaintenanceOccurrence | null>(null);
  const [showScheduleForm, setShowScheduleForm] = useState(false);
  const [createErr, setCreateErr] = useState('');
  const [busy, setBusy] = useState(false);
  const canCreate = ['coordinator', 'administrator'].includes(user.role);

  const load = () => {
    setLoading(true); setErr('');
    Promise.all([
      api<{ schedules: MaintenanceSchedule[] }>('maintenance/schedules'),
      api<{ occurrences: MaintenanceOccurrence[] }>('maintenance/occurrences'),
    ]).then(([s, o]) => { setSchedules(s.schedules); setOccurrences(o.occurrences); setLoading(false); })
      .catch(e => { setErr(e.message); setLoading(false); });
  };
  useEffect(load, []);

  async function createSchedule(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setCreateErr('');
    const fd = new FormData(e.currentTarget);
    const templateRaw = fd.get('checklist_template') as string;
    let template: { id: string; label: string; required: boolean }[] = [];
    if (templateRaw.trim()) {
      template = templateRaw.split('\n').filter(Boolean).map((line, i) => ({ id: String(i + 1), label: line.trim(), required: true }));
    }
    const payload = { title: fd.get('title'), category: fd.get('category'), interval_days: Number(fd.get('interval_days')), start_date: fd.get('start_date'), generation_policy: fd.get('generation_policy'), owner_id: Number(fd.get('owner_id')), description: fd.get('description'), checklist_template: template, asset_id: fd.get('asset_id') ? Number(fd.get('asset_id')) : null, location_id: fd.get('location_id') ? Number(fd.get('location_id')) : null };
    try { await api('maintenance/schedules', { method: 'POST', body: JSON.stringify(payload) }); setShowScheduleForm(false); load(); }
    catch (e) { setCreateErr((e as Error).message); }
    finally { setBusy(false); }
  }

  const today = new Date().toISOString().split('T')[0];
  const overdue = occurrences.filter(o => o.overdue);
  const upcoming = occurrences.filter(o => !o.overdue && o.status !== 'skipped');
  const skipped = occurrences.filter(o => o.status === 'skipped');

  return <>
    <section className="page-heading">
      <div><p className="eyebrow">PREVENTIVE MAINTENANCE</p><h1>Scheduled care.</h1><p>Upcoming inspections, active schedules, and overdue tasks at a glance.</p></div>
      {canCreate && <button className="button primary" onClick={() => setShowScheduleForm(true)}><Icon name="plus" size={18}/>New schedule</button>}
    </section>
    {err && <div className="error global-error">{err}<button className="text-button" onClick={load}>Retry</button></div>}
    <div className="maintenance-tabs">
      <button className={`tab-btn${tab === 'upcoming' ? ' active' : ''}`} onClick={() => setTab('upcoming')}>Upcoming &amp; Overdue{overdue.length > 0 && <span className="nav-count" style={{background:'#c05c3a44',color:'#c05c3a'}}>{overdue.length}</span>}</button>
      <button className={`tab-btn${tab === 'schedules' ? ' active' : ''}`} onClick={() => setTab('schedules')}>All Schedules<span className="nav-count">{schedules.length}</span></button>
    </div>
    {loading && <div className="empty-state"><p className="muted">Loading…</p></div>}
    {!loading && tab === 'upcoming' && <section className="panel occurrence-list">
      {occurrences.length === 0 && <div className="empty-state"><span className="empty-icon"><Icon name="wrench" size={28}/></span><h3>All clear.</h3><p>No maintenance tasks due in the next 30 days.</p></div>}
      {overdue.length > 0 && <><div className="panel-heading"><div><h2>Overdue</h2><p>{overdue.length} task{overdue.length !== 1 ? 's' : ''} past due date</p></div></div>{overdue.map(o => <div key={o.id} className="occurrence-item occurrence-overdue" onClick={() => setSelectedOcc(o)}><div className="occurrence-top"><strong>{o.schedule_title}</strong><span className="recurrence-badge">Overdue</span></div><div className="occurrence-meta"><span className="date-cell">Due {date(o.due_date)}</span>{o.work_order_id && <span className="small-tag">WO-{o.work_order_id}</span>}<span className={`badge ${o.status}`}>{o.status}</span></div></div>)}</>}
      {upcoming.length > 0 && <><div className="panel-heading" style={{paddingTop:overdue.length?'0':'21px'}}><div><h2>Coming up</h2><p>{upcoming.length} task{upcoming.length !== 1 ? 's' : ''} in next 30 days</p></div></div>{upcoming.map(o => <div key={o.id} className="occurrence-item" onClick={() => setSelectedOcc(o)}><div className="occurrence-top"><strong>{o.schedule_title}</strong></div><div className="occurrence-meta"><span className="date-cell">Due {date(o.due_date)}</span>{o.work_order_id && <span className="small-tag">WO-{o.work_order_id}</span>}<span className={`badge ${o.status}`}>{o.status}</span></div></div>)}</>}
      {skipped.length > 0 && <><div className="panel-heading"><div><h2>Skipped in the last 30 days</h2><p>Review the reason recorded for each missed inspection.</p></div></div>{skipped.map(o => <div key={o.id} className="occurrence-item" onClick={() => setSelectedOcc(o)}><div className="occurrence-top"><strong>{o.schedule_title}</strong><span className="small-tag">Skipped</span></div><p className="muted">{o.skip_reason}</p><div className="occurrence-meta"><span>Due {date(o.due_date)}</span>{o.work_order_id && <span className="small-tag">WO-{o.work_order_id}</span>}</div></div>)}</>}
    </section>}
    {!loading && tab === 'schedules' && <section className="panel schedule-list">
      {schedules.length === 0 && <div className="empty-state"><span className="empty-icon"><Icon name="wrench" size={28}/></span><h3>No schedules yet.</h3><p>Create the first preventive maintenance schedule.</p></div>}
      {schedules.map(s => <div key={s.id} className="schedule-item"><div className="schedule-item-top"><strong>{s.title}</strong>{!s.active && <span className="small-tag">Inactive</span>}</div><div className="schedule-meta"><span className="small-tag">{registry.categories.find(c => c.id === s.category)?.name || s.category}</span><span className="small-tag">Every {s.interval_days}d</span><span className="small-tag">Next: {date(s.next_due_date)}</span><span className="muted" style={{fontSize:13}}>{s.owner.name}</span></div>{s.description && <p className="muted" style={{fontSize:14,margin:'6px 0 0'}}>{s.description}</p>}</div>)}
    </section>}
    {showScheduleForm && <Modal title="New maintenance schedule" eyebrow="PREVENTIVE MAINTENANCE" onClose={() => setShowScheduleForm(false)}>
      <form onSubmit={createSchedule} className="complaint-form">
        <label>Title<input name="title" required placeholder="e.g. Fire extinguisher inspection"/></label>
        <label>Description<textarea name="description" rows={2} placeholder="Optional details…"/></label>
        <div className="form-row">
          <label>Category<select name="category" required>{registry.categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>Interval (days)<input name="interval_days" type="number" min={1} required placeholder="30"/></label>
        </div>
        <div className="form-row">
          <label>Asset <span className="optional">(or location)</span><select name="asset_id" defaultValue=""><option value="">— select asset —</option>{registry.assets.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
          <label>Location <span className="optional">(or asset)</span><select name="location_id" defaultValue=""><option value="">— select location —</option>{registry.locations.filter(l => ['room','outdoor','building'].includes(l.kind)).map(l => <option key={l.id} value={l.id}>{l.full_name}</option>)}</select></label>
        </div>
        <div className="form-row">
          <label>Start date<input name="start_date" type="date" required defaultValue={today}/></label>
          <label>Missed-occurrence policy<select name="generation_policy"><option value="catch_up">Catch up all missed</option><option value="skip_missed">Skip missed, start fresh</option></select></label>
        </div>
        <label>Owner<select name="owner_id" required><option value="">Choose responsible staff</option>{registry.staff.map(s => <option key={s.id} value={s.id}>{s.name} · {label(s.role)}</option>)}</select></label>
        <label>Checklist items <span className="optional">(one per line)</span><textarea name="checklist_template" rows={4} placeholder="Check pressure gauge&#10;Inspect nozzle&#10;Verify seal intact"/></label>
        {createErr && <div className="error">{createErr}</div>}
        <div className="modal-footer"><span className="muted">Occurrences are generated automatically.</span><button className="button primary" disabled={busy}>{busy ? 'Creating…' : 'Create schedule'}<Icon name="arrow" size={17}/></button></div>
      </form>
    </Modal>}
    {selectedOcc && <OccurrenceModal occ={selectedOcc} onClose={() => setSelectedOcc(null)} onRefresh={load}/>}
  </>;
}

function OccurrenceModal({ occ, onClose, onRefresh }: { occ: MaintenanceOccurrence; onClose: () => void; onRefresh: () => void }) {
  const [detail, setDetail] = useState<MaintenanceOccurrence | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [checkItems, setCheckItems] = useState<Record<string, boolean>>({});
  const [findings, setFindings] = useState('');
  const [skipReason, setSkipReason] = useState('');
  const [showSkip, setShowSkip] = useState(false);

  useEffect(() => {
    let active = true;
    api<{ occurrence: MaintenanceOccurrence }>(`maintenance/occurrences/${occ.id}`)
      .then(d => { if (active) setDetail(d.occurrence); })
      .catch(e => { if (active) setErr(e.message); });
    return () => { active = false; };
  }, [occ.id]);

  async function submitChecklist(e: FormEvent) {
    e.preventDefault(); setBusy(true); setErr('');
    const items = Object.entries(checkItems).map(([id, checked]) => ({ id, checked }));
    try { await api(`maintenance/occurrences/${occ.id}/checklist`, { method: 'POST', body: JSON.stringify({ items, findings }) }); onRefresh(); onClose(); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  async function skipOccurrence(e: FormEvent) {
    e.preventDefault(); setBusy(true); setErr('');
    try { await api(`maintenance/occurrences/${occ.id}/skip`, { method: 'POST', body: JSON.stringify({ reason: skipReason }) }); onRefresh(); onClose(); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  const cr = detail?.checklist_result;
  const hasChecklist = detail?.has_checklist;
  const templateItems = detail?.schedule_template ?? [];

  return <Modal title={occ.schedule_title} eyebrow={`DUE ${occ.due_date.toUpperCase()}`} onClose={onClose} wide>
    <div className="detail-body">
      <div className="detail-main">
        <div className="detail-badges"><Badge kind={occ.status}>{occ.status}</Badge>{occ.overdue && <Badge kind="overdue">Overdue</Badge>}</div>
        {err && <div className="error">{err}</div>}
        {!detail && !err && <p className="muted">Loading…</p>}
        {detail && !hasChecklist && <form onSubmit={submitChecklist} className="checklist-form">
          <h3>Inspection checklist</h3>
          <p className="muted">Check each item and add any findings before submitting.</p>
          {templateItems.length === 0 && <p className="muted">No checklist template defined for this schedule.</p>}
          {templateItems.map((item: { id: string; label: string; required: boolean }) => <label key={item.id} className={`checklist-item${item.required ? ' required' : ''}`}>
            <input type="checkbox" checked={!!checkItems[item.id]} onChange={e => setCheckItems(prev => ({ ...prev, [item.id]: e.target.checked }))}/>
            <span>{item.label}{item.required && <span className="optional" style={{color:'#c05c3a'}}> *required</span>}</span>
          </label>)}
          <label style={{marginTop:16}}>Findings / notes<textarea rows={3} value={findings} onChange={e => setFindings(e.target.value)} placeholder="Any issues observed during inspection…"/></label>
          <div className="action-form-footer" style={{marginTop:16}}>
            <button type="button" className="text-button" onClick={() => setShowSkip(true)}>Skip occurrence</button>
            <button className="button primary" disabled={busy}>{busy ? 'Submitting…' : 'Complete inspection'}</button>
          </div>
        </form>}
        {detail && hasChecklist && cr && <div>
          <h3>Inspection completed</h3>
          <p className="muted">Submitted by {cr.completed_by?.name ?? '—'} on {date(cr.created_at, true)}</p>
          {cr.has_findings && <div className="reason-box" style={{marginTop:14}}><Icon name="alert"/><div><strong>Findings recorded</strong><p>{cr.findings}</p></div></div>}
          {!cr.has_findings && <div className="reason-box" style={{marginTop:14}}><Icon name="check"/><div><strong>No issues found</strong><p>Inspection passed with no findings.</p></div></div>}
        </div>}
        {showSkip && <form onSubmit={skipOccurrence} style={{marginTop:16}}>
          <label>Reason for skipping<textarea rows={2} value={skipReason} onChange={e => setSkipReason(e.target.value)} required placeholder="e.g. Equipment temporarily decommissioned"/></label>
          <div className="action-form-footer"><button type="button" className="text-button" onClick={() => setShowSkip(false)}>Cancel</button><button className="button secondary" disabled={busy}>{busy ? 'Skipping…' : 'Confirm skip'}</button></div>
        </form>}
      </div>
      <aside className="detail-side">
        <h3>Details</h3>
        <dl>
          <dt>Status</dt><dd>{label(occ.status)}</dd>
          <dt>Due date</dt><dd>{date(occ.due_date)}</dd>
          {occ.work_order_id && <><dt>Work order</dt><dd>WO-{occ.work_order_id}</dd></>}
          {occ.completed_by && <><dt>Completed by</dt><dd>{occ.completed_by.name}</dd></>}
          {occ.completed_at && <><dt>Completed at</dt><dd>{date(occ.completed_at, true)}</dd></>}
          {occ.skipped_at && <><dt>Skipped at</dt><dd>{date(occ.skipped_at, true)}</dd></>}
          {occ.skip_reason && <><dt>Skip reason</dt><dd>{occ.skip_reason}</dd></>}
        </dl>
      </aside>
    </div>
  </Modal>;
}

function ExportModal({
  registry,
  defaultDates,
  onClose,
  onCreated,
}: {
  registry: Registry;
  defaultDates: { start: string; end: string };
  onClose: () => void;
  onCreated: (run: ReportRunEntry) => void;
}) {
  const [reportType, setReportType] = useState('monthly_service');
  const [format, setFormat] = useState('csv');
  const [startDate, setStartDate] = useState(defaultDates.start);
  const [endDate, setEndDate] = useState(defaultDates.end);
  const [locationId, setLocationId] = useState('');
  const [category, setCategory] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function submitExport(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const params: Record<string, any> = {};
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      if (locationId) params.location_id = Number(locationId);
      if (category) params.category = category;

      const res = await api<{ report_run: ReportRunEntry }>('reports/runs', {
        method: 'POST',
        body: JSON.stringify({
          report_type: reportType,
          export_format: format,
          parameters: params,
        }),
      });
      onCreated(res.report_run);
      onClose();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Generate period report" eyebrow="AUDITABLE DATA EXPORT" onClose={onClose}>
      <form onSubmit={submitExport} className="complaint-form">
        <label>
          Report type
          <select value={reportType} onChange={e => setReportType(e.target.value)}>
            <option value="monthly_service">Monthly SLA &amp; Service Trends</option>
            <option value="weekly_operational">Weekly Operational Summary</option>
            <option value="raw_complaints">Complaints &amp; Incidents Ledger</option>
            <option value="maintenance_compliance">Preventive Maintenance Ledger</option>
          </select>
        </label>
        <div className="form-row">
          <label>
            Export format
            <select value={format} onChange={e => setFormat(e.target.value)}>
              <option value="csv">CSV (.csv)</option>
              <option value="json">JSON (.json)</option>
            </select>
          </label>
          <label>
            Category <span className="optional">(optional)</span>
            <select value={category} onChange={e => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {registry.categories.map(c => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="form-row">
          <label>
            Start date
            <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} required />
          </label>
          <label>
            End date
            <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} required />
          </label>
        </div>
        <label>
          Location <span className="optional">(optional)</span>
          <select value={locationId} onChange={e => setLocationId(e.target.value)}>
            <option value="">Campus-wide</option>
            {registry.locations.filter(l => ['building', 'room'].includes(l.kind)).map(l => (
              <option key={l.id} value={l.id}>{l.full_name}</option>
            ))}
          </select>
        </label>
        {err && <div className="error">{err}</div>}
        <div className="modal-footer">
          <span className="muted">Reports are saved to protected storage.</span>
          <button className="button primary" disabled={busy}>
            {busy ? 'Generating…' : 'Generate export'}
            <Icon name="download" size={17} />
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ReportsPage({ user, registry }: { user: Person; registry: Registry }) {
  const today = new Date().toISOString().slice(0, 10);
  const thirtyDaysAgo = new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10);

  const [preset, setPreset] = useState<'7d' | '30d' | '90d' | 'custom'>('30d');
  const [startDate, setStartDate] = useState(thirtyDaysAgo);
  const [endDate, setEndDate] = useState(today);
  const [locationId, setLocationId] = useState('');
  const [category, setCategory] = useState('');
  const [metrics, setMetrics] = useState<PeriodMetrics | null>(null);
  const [runs, setRuns] = useState<ReportRunEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showExport, setShowExport] = useState(false);
  const [toast, setToast] = useState('');

  function applyPreset(p: '7d' | '30d' | '90d' | 'custom') {
    setPreset(p);
    const end = new Date().toISOString().slice(0, 10);
    setEndDate(end);
    if (p === '7d') {
      setStartDate(new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10));
    } else if (p === '30d') {
      setStartDate(new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10));
    } else if (p === '90d') {
      setStartDate(new Date(Date.now() - 90 * 86400000).toISOString().slice(0, 10));
    }
  }

  function loadData() {
    setLoading(true);
    setError('');
    const params = new URLSearchParams({
      start_date: startDate,
      end_date: endDate,
      ...(locationId ? { location_id: locationId } : {}),
      ...(category ? { category } : {}),
    });

    Promise.all([
      api<{ metrics: PeriodMetrics }>(`reports/metrics?${params}`),
      api<{ results: ReportRunEntry[] }>('reports/runs'),
    ])
      .then(([m, r]) => {
        setMetrics(m.metrics);
        setRuns(r.results);
      })
      .catch(e => setError((e as Error).message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadData();
  }, [startDate, endDate, locationId, category]);

  const slaRate = metrics ? metrics.service_levels.sla_compliance_rate : 100;
  const slaColor = slaRate >= 90 ? 'mint' : slaRate >= 75 ? 'sand' : 'rose';

  return (
    <>
      <section className="page-heading">
        <div>
          <p className="eyebrow">SERVICE ANALYTICS &amp; RECONCILED REPORTS</p>
          <h1>Campus Performance &amp; Intelligence<span className="greeting-dot">.</span></h1>
          <p>Reconciled operational metrics, SLA compliance, and auditable ledger exports.</p>
        </div>
        <button className="button primary" onClick={() => setShowExport(true)}>
          <Icon name="download" size={17} />
          Export report
        </button>
      </section>

      {/* Filter and Date Controls */}
      <div className="reports-toolbar">
        <div className="tab-group" role="tablist">
          <button className={`tab-btn${preset === '7d' ? ' active' : ''}`} onClick={() => applyPreset('7d')}>
            Last 7 days
          </button>
          <button className={`tab-btn${preset === '30d' ? ' active' : ''}`} onClick={() => applyPreset('30d')}>
            Last 30 days
          </button>
          <button className={`tab-btn${preset === '90d' ? ' active' : ''}`} onClick={() => applyPreset('90d')}>
            Last 90 days
          </button>
          <button className={`tab-btn${preset === 'custom' ? ' active' : ''}`} onClick={() => setPreset('custom')}>
            Custom range
          </button>
        </div>

        <div className="reports-filters">
          {preset === 'custom' && (
            <div className="date-inputs">
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} />
              <span>to</span>
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} />
            </div>
          )}
          <select value={locationId} onChange={e => setLocationId(e.target.value)}>
            <option value="">Campus-wide</option>
            {registry.locations.filter(l => ['building', 'room'].includes(l.kind)).map(l => (
              <option key={l.id} value={l.id}>{l.full_name}</option>
            ))}
          </select>
          <select value={category} onChange={e => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {registry.categories.map(c => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>
      </div>

      <p className="metric-definitions">Dates use Asia/Kolkata. Deduplication is submitted complaints divided by canonical incidents. SLA compliance counts resolved work and overdue open work; unresolved work that is not yet due is excluded. Medians use only work with recorded acknowledgement or resolution. Exports use their selected date, location, category, and report type.</p>
      {error && <div className="error" role="alert">{error}</div>}
      {loading && !metrics && <div className="empty-state"><p>Calculating reconciled metrics…</p></div>}

      {metrics && (
        <>
          {/* Deduplication & Reconciled Volume Banner */}
          <section className="care-card dedup-card" style={{ marginBottom: 22 }}>
            <span className="eyebrow">RECONCILED INCIDENT DEDUPLICATION</span>
            <h2>{metrics.volume.deduplication_ratio.toFixed(1)}x deduplication ratio.</h2>
            <p>
              <strong>{metrics.volume.total_complaints}</strong> user complaints resolved via{' '}
              <strong>{metrics.volume.total_incidents}</strong> canonical incidents.{' '}
              {metrics.volume.reopened_count > 0 ? (
                <span>({metrics.volume.reopened_count} reopened, {metrics.volume.reopened_rate}% reopen rate)</span>
              ) : (
                <span>(0 reopened cases)</span>
              )}
            </p>
            <div className="care-indicators">
              <div>
                <span className="indicator active" />
                {metrics.volume.total_incidents} distinct incidents
              </div>
              <div>
                <span className="indicator pending" />
                {metrics.volume.total_complaints} reporter submissions
              </div>
            </div>
          </section>

          {/* Key SLA & Performance Metrics Grid */}
          <div className="stats-grid">
            <article className="stat-card">
              <div className="stat-top">
                <span>SLA Deadline Compliance</span>
                <span className={`stat-icon ${slaColor}`}><Icon name="clock" /></span>
              </div>
              <strong className="stat-number">{metrics.service_levels.sla_compliance_rate.toFixed(1)}%</strong>
              <p>{metrics.service_levels.sla_compliant_count} of {metrics.service_levels.sla_eligible_count} eligible work orders resolved by the provisional deadline</p>
            </article>

            <article className="stat-card">
              <div className="stat-top">
                <span>Median Ack Time</span>
                <span className="stat-icon sage"><Icon name="check" /></span>
              </div>
              <strong className="stat-number">
                {metrics.service_levels.median_acknowledgement_hours !== null
                  ? `${metrics.service_levels.median_acknowledgement_hours}h`
                  : 'N/A'}
              </strong>
              <p>Turnaround from report to first staff acknowledgement</p>
            </article>

            <article className="stat-card">
              <div className="stat-top">
                <span>Median Resolution Time</span>
                <span className="stat-icon mint"><Icon name="tools" /></span>
              </div>
              <strong className="stat-number">
                {metrics.service_levels.median_resolution_hours !== null
                  ? `${metrics.service_levels.median_resolution_hours}h`
                  : 'N/A'}
              </strong>
              <p>Turnaround from incident creation to staff-marked resolution; open work is excluded</p>
            </article>

            <article className="stat-card">
              <div className="stat-top">
                <span>Preventive Maintenance</span>
                <span className="stat-icon sand"><Icon name="wrench" /></span>
              </div>
              <strong className="stat-number">{metrics.maintenance.compliance_rate.toFixed(1)}%</strong>
              <p>{metrics.maintenance.completed_count} of {metrics.maintenance.due_count} due inspections completed</p>
            </article>
          </div>

          {/* Breakdown Panels */}
          <div className="overview-middle" style={{ marginBottom: 25 }}>
            <section className="panel workload">
              <div className="panel-heading">
                <div>
                  <h2>Workload by Category</h2>
                  <p>Volume distribution across trades in selected period</p>
                </div>
                <span className="small-tag">{metrics.volume.total_complaints} reports</span>
              </div>
              <div className="workload-bars">
                {metrics.breakdowns.by_category.length === 0 && (
                  <p className="muted" style={{ padding: '10px 0' }}>No complaints recorded in this period.</p>
                )}
                {metrics.breakdowns.by_category.map(b => (
                  <div className="workload-row" key={b.category}>
                    <span>{label(b.category)}</span>
                    <div className="bar-track">
                      <i
                        style={{
                          width: `${metrics.volume.total_complaints ? (b.count / metrics.volume.total_complaints) * 100 : 0}%`,
                          background: '#72958e',
                        }}
                      />
                    </div>
                    <strong>{b.count}</strong>
                  </div>
                ))}
              </div>
            </section>

            <section className="panel workload">
              <div className="panel-heading">
                <div>
                  <h2>Work Orders by State</h2>
                  <p>Status distribution of canonical work orders</p>
                </div>
                <span className="small-tag">{metrics.volume.total_incidents} incidents</span>
              </div>
              <div className="workload-bars">
                {metrics.breakdowns.by_state.length === 0 && (
                  <p className="muted" style={{ padding: '10px 0' }}>No active work orders in this period.</p>
                )}
                {metrics.breakdowns.by_state.map(s => (
                  <div className="workload-row" key={s.state}>
                    <span>{label(s.state)}</span>
                    <div className="bar-track">
                      <i
                        style={{
                          width: `${metrics.volume.total_incidents ? (s.count / metrics.volume.total_incidents) * 100 : 0}%`,
                          background: '#295f54',
                        }}
                      />
                    </div>
                    <strong>{s.count}</strong>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* Export Ledger & History */}
          <section className="panel recent-panel" style={{ marginBottom: 25 }}>
            <div className="panel-heading">
              <div>
                <h2>Export Ledger &amp; Downloads</h2>
                <p>Auditable CSV and JSON downloads generated for this workspace.</p>
              </div>
              <button className="text-button" onClick={() => setShowExport(true)}>
                <Icon name="download" size={16} />
                New export
              </button>
            </div>
            <div className="table-scroll">
              <table className="records-table">
                <thead>
                  <tr>
                    <th>Report Type</th>
                    <th>Format</th>
                    <th>Status</th>
                    <th>Rows</th>
                    <th>Size</th>
                    <th>Requested By</th>
                    <th>Generated At</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.length === 0 && (
                    <tr>
                      <td colSpan={8} style={{ textAlign: 'center', padding: '24px 0' }} className="muted">
                        No previous export runs found. Click "New export" to generate one.
                      </td>
                    </tr>
                  )}
                  {runs.map(run => (
                    <tr key={run.id}>
                      <td><strong>{run.report_type_display}</strong></td>
                      <td><span className="small-tag">{run.export_format.toUpperCase()}</span></td>
                      <td>
                        <Badge kind={run.status === 'completed' ? 'closed' : run.status === 'failed' ? 'overdue' : 'in_progress'}>
                          {run.status}
                        </Badge>
                      </td>
                      <td>{run.row_count}</td>
                      <td>{run.file_size_bytes > 0 ? `${(run.file_size_bytes / 1024).toFixed(1)} KB` : '—'}</td>
                      <td>{run.requested_by.name}</td>
                      <td className="date-cell">{run.completed_at ? date(run.completed_at, true) : '—'}</td>
                      <td>
                        {run.has_file ? (
                          <a
                            href={`/api/reports/runs/${run.id}/download`}
                            className="button secondary"
                            style={{ padding: '4px 10px', fontSize: 10, display: 'inline-flex', alignItems: 'center', gap: 4 }}
                            download
                          >
                            <Icon name="download" size={13} />
                            Download
                          </a>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {showExport && (
        <ExportModal
          registry={registry}
          defaultDates={{ start: startDate, end: endDate }}
          onClose={() => setShowExport(false)}
          onCreated={run => {
            setRuns(prev => [run, ...prev]);
            setToast(`Report #${run.id} (${run.report_type_display}) generated successfully.`);
          }}
        />
      )}
      {toast && <div className="toast" role="status"><Icon name="check" size={18} />{toast}</div>}
    </>
  );
}

function App() {
  const [user, setUser] = useState<Person | null>(null);
  const [ready, setReady] = useState(false);
  const [registry, setRegistry] = useState<Registry | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [list, setList] = useState<Entry[]>([]);
  const [page, setPage] = useState(() => window.location.pathname.replace('/', '') || 'overview');
  const [search, setSearch] = useState('');
  const [priority, setPriority] = useState('');
  const [state, setState] = useState('');
  const [category, setCategory] = useState('');
  const [queue, setQueue] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<Entry | null>(null);
  const [assetHistoryId, setAssetHistoryId] = useState<number | null>(null);
  const [maintTab, setMaintTab] = useState<'schedules'|'upcoming'>('upcoming');
  const [create, setCreate] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifications, setNotifications] = useState<InAppNotification[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifError, setNotifError] = useState('');
  const [notifUpdatedAt, setNotifUpdatedAt] = useState<Date | null>(null);
  function navigate(next: string) { setPage(next); setCurrentPage(1); setMenuOpen(false); window.history.pushState({}, '', next === 'overview' ? '/' : `/${next}`); }
  useEffect(() => { const handler = () => setPage(window.location.pathname.replace('/', '') || 'overview'); window.addEventListener('popstate', handler); api<{ user: Person | null; version: string }>('session').then(d => { setUser(d.user); setReady(true); }).catch(e => { setError(e.message); setReady(true); }); return () => window.removeEventListener('popstate', handler); }, []);
  useEffect(() => { if (!toast) return; const timer = window.setTimeout(() => setToast(''), 4500); return () => clearTimeout(timer); }, [toast]);
  useEffect(() => { if (!user) return; let active = true; setError(''); Promise.all([api<Registry>('registry'), api<Dashboard>('dashboard')]).then(([r, d]) => { if (active) { setRegistry(r); setDashboard(d); } }).catch(e => { if (active) setError(e.message); }); return () => { active = false; }; }, [user, refresh]);
  useEffect(() => { if (!user) return; let active = true; setLoading(true); const params = new URLSearchParams({ q: search, state, priority, category, page: String(currentPage) }); if (page === 'work') params.set('assigned', 'me'); if (page === 'complaints' && queue) params.set('queue', queue); api<{ results: Entry[]; count: number; pages: number }>(`complaints?${params}`).then(d => { if (active) { setList(d.results); setTotal(d.count); setPages(d.pages); } }).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; }; }, [user, page, search, state, priority, category, queue, currentPage, refresh]);
  useEffect(() => {
    if (!user) return;
    const reference = new URLSearchParams(window.location.search).get('complaint');
    if (!reference) return;
    let active = true;
    api<{ results: Entry[] }>(`complaints?q=${encodeURIComponent(reference)}`).then(data => {
      if (!active) return;
      const entry = data.results.find(item => item.reference === reference);
      if (entry) setSelected(entry);
      else setError('This complaint is no longer available in your workspace.');
      window.history.replaceState({}, '', window.location.pathname);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [user]);
  // Sprint B: poll notification unread count every 60s.
  useEffect(() => { if (!user) return; const fetchCount = () => api<{ unread_count: number }>('notifications/unread-count').then(d => { setUnreadCount(d.unread_count); setNotifUpdatedAt(new Date()); setNotifError(''); }).catch(() => setNotifError('Notifications could not be refreshed.')); fetchCount(); const interval = window.setInterval(fetchCount, 60000); return () => clearInterval(interval); }, [user]);
  const fetchNotifications = () => api<{ results: InAppNotification[] }>('notifications').then(d => { setNotifications(d.results); setNotifUpdatedAt(new Date()); setNotifError(''); }).catch(() => setNotifError('Notifications could not be loaded.'));
  const markAllRead = async () => { try { await api('notifications/mark-all-read', { method: 'POST' }); setUnreadCount(0); setNotifications(prev => prev.map(n => ({ ...n, read: true }))); } catch { setNotifError('Could not mark notifications as read.'); } };
  if (!ready) return <div className="loading-screen"><Mark/><p>Opening your workspace…</p>{error && <p className="error">{error}</p>}</div>;
  if (!user) return <Login onLogin={u => { setUser(u); setRegistry(null); setDashboard(null); navigate('overview'); }}/>
  const reporter = user.role === 'reporter';
  const navigation = [{ id: 'overview', name: 'Overview', icon: 'grid' }, { id: 'complaints', name: reporter ? 'My complaints' : 'Complaints', icon: 'tickets' }, ...(!reporter ? [{ id: 'work', name: 'My work', icon: 'tools' }] : []), ...(!reporter ? [{ id: 'maintenance', name: 'Maintenance', icon: 'wrench' }] : []), ...(!reporter ? [{ id: 'reports', name: 'Reports & Analytics', icon: 'chart' }] : []), { id: 'registry', name: 'Campus registry', icon: 'building' }, { id: 'project', name: 'About CampusOps', icon: 'check' }];
  const title = navigation.find(n => n.id === page)?.name || 'Overview';
  return <div className="app-layout"><aside className={`sidebar ${menuOpen ? 'mobile-open' : ''}`}><a className="brand" href="/" onClick={e => { e.preventDefault(); navigate('overview'); }}><Mark/>Campus<span>Ops</span><small>FACILITY SERVICES</small></a><span className="nav-caption">YOUR WORKSPACE</span><nav>{navigation.map(n => <button key={n.id} aria-label={n.name} className={page === n.id ? 'active' : ''} onClick={() => navigate(n.id)}><Icon name={n.icon} size={19}/>{n.name}{n.id === 'complaints' && dashboard && <span className="nav-count">{dashboard.open}</span>}</button>)}</nav><div className="sidebar-note"><span className="leaf-mark"><Icon name="leaf" size={22}/></span><strong>A little care.<br/>A better campus.</strong><p>Every reported issue is a chance to make things better.</p></div><div className="sidebar-bottom"><div className="workspace-tag"><span/>Campus Facility Services</div><div className="sidebar-profile"><span className="avatar">{initials(user.name)}</span><div><strong>{user.name}</strong><small>{label(user.role)}</small></div><button className="icon-button" aria-label="Sign out" onClick={async () => { try { await api('logout', { method: 'POST' }); setUser(null); setSelected(null); } catch (e) { setError((e as Error).message); } }}><Icon name="exit" size={17}/></button></div></div></aside><div className="main-area"><header className="topbar"><div className="breadcrumb"><button className="icon-button mobile-toggle" aria-label="Toggle navigation" onClick={() => setMenuOpen(!menuOpen)}><Icon name="menu"/></button><span>Workspace</span><Icon name="chevron" size={13}/><strong>{title}</strong></div><div className="header-right"><span className="today"><Icon name="clock" size={16}/>{new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'long' }).format(new Date())}</span><div className="notif-wrap"><button className="notif-bell icon-button" aria-label="Notifications" onClick={() => { setNotifOpen(o => !o); if (!notifOpen) fetchNotifications(); }}><svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>{unreadCount > 0 && <span className="notif-badge">{unreadCount > 9 ? '9+' : unreadCount}</span>}</button>{notifOpen && <div className="notif-dropdown"><div className="notif-header"><strong>Notifications</strong>{unreadCount > 0 && <button className="text-button" onClick={markAllRead}>Mark all read</button>}</div><div className="notif-status">{notifUpdatedAt && <span>Updated {new Intl.DateTimeFormat('en-IN', {hour:'numeric',minute:'2-digit'}).format(notifUpdatedAt)}</span>}{notifError && <span role="alert">{notifError}</span>}<button className="text-button" onClick={fetchNotifications}>Refresh</button></div><ul className="notif-list">{notifications.length === 0 && <li className="notif-empty"><Icon name="check" size={16}/>You're all caught up.</li>}{notifications.map(n => <li key={n.id} className={`notif-item ${n.read ? '' : 'unread'}`} onClick={async () => { if (!n.read) { await api(`notifications/${n.id}/read`, { method: 'POST' }); setNotifications(prev => prev.map(x => x.id === n.id ? { ...x, read: true } : x)); setUnreadCount(c => Math.max(0, c - 1)); } if (n.complaint_ref) { const found = list.find(e => e.reference === n.complaint_ref); if (found) setSelected(found); } setNotifOpen(false); }}><span className={`notif-dot ${n.read ? '' : 'active'}`}/><div><p>{n.message}</p><time>{date(n.created_at, true)}</time></div></li>)}</ul></div>}</div><span className="avatar">{initials(user.name)}</span></div></header><main>{error && <div className="error global-error" role="alert">{error}<button className="text-button" onClick={() => { setError(''); setRefresh(r => r + 1); }}>Retry</button></div>}
  {page === 'overview' && dashboard && registry && <><section className="page-heading"><div><p className="eyebrow">CAMPUS SERVICE, AT A GLANCE</p><h1>Good to see you, {user.name.split(' ')[0]}<span className="greeting-dot">.</span></h1><p>{reporter ? 'A simple way to report, follow up, and get things sorted.' : 'A clearer picture of what needs care across your campus.'}</p></div><button className="button primary" onClick={() => setCreate(true)}><Icon name="plus" size={18}/>New complaint</button></section><div className="stats-grid">{[{ label: reporter ? 'Your open complaints' : 'Open complaints', value: dashboard.open, icon: 'tickets', note: 'Waiting for action or in progress', color: 'sage' }, { label: 'Awaiting verification', value: dashboard.awaiting_verification, icon: 'clock', note: 'Repair complete, ready to confirm', color: 'sand' }, { label: 'Closed complaints', value: dashboard.closed, icon: 'check', note: 'Verified or closed under the service policy', color: 'mint' }, { label: 'Needs attention', value: dashboard.overdue, icon: 'alert', note: 'Response or resolution overdue', color: 'rose' }].map(s => <article className="stat-card" key={s.label}><div className="stat-top"><span>{s.label}</span><span className={`stat-icon ${s.color}`}><Icon name={s.icon}/></span></div><strong className="stat-number">{s.value.toString().padStart(2, '0')}</strong><p>{s.note}</p></article>)}{!reporter && <article className="stat-card" key="upcoming"><div className="stat-top"><span>Upcoming maintenance</span><span className="stat-icon sage"><Icon name="wrench"/></span></div><strong className="stat-number">{(dashboard.upcoming_maintenance ?? 0).toString().padStart(2, '0')}</strong><p>Tasks due in the next 30 days</p></article>}</div><div className="overview-middle"><section className="panel workload"><div className="panel-heading"><div><h2>Where things stand</h2><p>Current service workload</p></div><span className="small-tag">{dashboard.total} reports</span></div><div className="workload-bars">{[{ state: 'submitted', name: 'Needs assignment', color: '#abb8aa' }, { state: 'assigned', name: 'Assigned', color: '#72958e' }, { state: 'acknowledged', name: 'Acknowledged', color: '#96b0a8' }, { state: 'in_progress', name: 'In progress', color: '#295f54' }, { state: 'waiting', name: 'Waiting for parts', color: '#d1af72' }, { state: 'resolved', name: 'Awaiting verification', color: '#bec8a0' }, { state: 'closed', name: 'Closed', color: '#58816c' }].map(b => <div className="workload-row" key={b.state}><span>{b.name}</span><div className="bar-track"><i style={{ width: `${dashboard.total ? (dashboard.by_state[b.state] || 0) / dashboard.total * 100 : 0}%`, background: b.color }}/></div><strong>{dashboard.by_state[b.state] || 0}</strong></div>)}</div></section><section className="care-card"><span className="eyebrow">THE RIGHT WORK. THE RIGHT PEOPLE.</span><h2>Nothing slips<br/>through the cracks.</h2><p>Keep urgent reports, unassigned tasks, and completed repairs in view.</p><div className="care-indicators"><div><span className="indicator critical"/>{dashboard.critical} critical {dashboard.critical === 1 ? 'report' : 'reports'}</div><div><span className="indicator pending"/>{dashboard.unassigned} awaiting assignment</div></div><button className="text-button" onClick={() => navigate('complaints')}>Explore complaints<Icon name="arrow" size={17}/></button><span className="care-leaf"><Icon name="leaf" size={105}/></span></section></div>{!reporter && (dashboard.recurring_assets ?? []).length > 0 && <section className="panel recent-panel"><div className="panel-heading"><div><h2>⚠ Recurring issues</h2><p>Assets with 3+ resolved incidents in the last 90 days</p></div><button className="text-button" onClick={() => navigate('registry')}>View registry<Icon name="arrow" size={16}/></button></div><div className="table-scroll"><table className="records-table"><thead><tr><th>Code</th><th>Equipment</th><th>Incidents (90d)</th><th>Last resolved</th></tr></thead><tbody>{(dashboard.recurring_assets ?? []).map(r => <tr key={r.asset_id}><td className="reference">{r.asset_code}</td><td><strong>{r.asset_name}</strong></td><td><span className="recurrence-badge">{r.incident_count}</span></td><td className="date-cell">{r.last_resolved ? date(r.last_resolved) : '—'}</td></tr>)}</tbody></table></div></section>}<section className="panel recent-panel"><div className="panel-heading"><div><h2>Recent complaints</h2><p>A shared record, from report to resolution.</p></div><button className="text-button" onClick={() => navigate('complaints')}>View all<Icon name="arrow" size={16}/></button></div><RecordsTable items={dashboard.recent} registry={registry} onSelect={setSelected}/></section></>}
  {['complaints', 'work'].includes(page) && registry && <><section className="page-heading"><div><p className="eyebrow">EVERY REPORT, FOLLOWED THROUGH</p><h1>{page === 'work' ? 'Your next steps.' : reporter ? 'Let’s get it sorted.' : 'Care in motion.'}</h1><p>{page === 'work' ? 'Work assigned to you, with a clear record of what comes next.' : 'Track the issue, the responsibility, and the resolution.'}</p></div><button className="button primary" onClick={() => setCreate(true)}><Icon name="plus" size={18}/>New complaint</button></section><section className="panel list-panel">{!reporter && page === 'complaints' && <div className="queue-tabs" aria-label="Staff queues">{[['','All'],['unassigned','Unassigned'],['overdue','Overdue'],['critical','Critical']].map(([value,name]) => <button key={value} className={`button ${queue === value ? 'primary' : 'secondary'}`} onClick={() => { setQueue(value); setCurrentPage(1); }}>{name}</button>)}</div>}<div className="list-toolbar"><div className="search-field"><Icon name="search" size={18}/><input aria-label="Search complaints" placeholder="Search by issue or tracking number…" value={search} onChange={e => { setSearch(e.target.value); setCurrentPage(1); }}/></div><div className="filters"><select aria-label="Filter priority" value={priority} onChange={e => { setPriority(e.target.value); setCurrentPage(1); }}><option value="">All priorities</option><option value="critical">Critical</option><option value="urgent">Urgent</option><option value="normal">Normal</option></select><select aria-label="Filter status" value={state} onChange={e => { setState(e.target.value); setCurrentPage(1); }}><option value="">All statuses</option>{Object.entries(registry.states).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select><select aria-label="Filter category" value={category} onChange={e => { setCategory(e.target.value); setCurrentPage(1); }}><option value="">All services</option>{registry.categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div></div><div className="results-heading"><span>{total} {total === 1 ? 'complaint' : 'complaints'}{loading ? ' · Updating…' : ''}</span>{(search || state || priority || category) && <button className="text-button" onClick={() => { setSearch(''); setState(''); setPriority(''); setCategory(''); setCurrentPage(1); }}>Clear filters</button>}</div><RecordsTable items={list} registry={registry} onSelect={setSelected}/><div className="pagination"><span>Page {currentPage} of {pages}</span><div><button className="button secondary" disabled={currentPage <= 1} onClick={() => setCurrentPage(p => p - 1)}>Previous</button><button className="button secondary" disabled={currentPage >= pages} onClick={() => setCurrentPage(p => p + 1)}>Next</button></div></div></section></>}
  {page === 'maintenance' && registry && <MaintenancePage user={user} registry={registry}/>}
  {page === 'reports' && registry && <ReportsPage user={user} registry={registry}/>}
  {page === 'registry' && registry && <><section className="page-heading"><div><p className="eyebrow">THE PLACES AND THINGS WE CARE FOR</p><h1>A campus, connected.</h1><p>Locations and equipment that bring context to each report.</p></div>{user.role === 'administrator' && <a className="button primary" href="/admin/" target="_blank" rel="noreferrer">Configure registry<Icon name="arrow" size={16}/></a>}</section><div className="registry-grid">{registry.locations.filter(l => l.kind === 'building').map(building => <section className="panel building-card" key={building.id}><span className="building-icon"><Icon name="building" size={27}/></span><h2>{building.name}</h2><p className="muted">Service locations</p><ul>{registry.locations.filter(l => l.parent_id === building.id).map(l => <li key={l.id}><span>{l.name}</span><span className="small-tag">{l.kind}</span></li>)}</ul></section>)}</div><section className="panel asset-panel"><div className="panel-heading"><div><h2>Equipment register</h2><p>Click any row to view service history. No sensor readings are required.</p></div><span className="small-tag">{registry.assets.length} registered assets</span></div><div className="table-scroll"><table className="records-table"><thead><tr><th>Reference</th><th>Equipment</th><th>Service</th><th>Location</th><th><span className="sr-only">History</span></th></tr></thead><tbody>{registry.assets.map(a => <tr key={a.id} style={{cursor:'pointer'}} onClick={() => setAssetHistoryId(a.id)}><td className="reference">{a.code}</td><td><strong>{a.name}</strong></td><td>{registry.categories.find(c => c.id === a.category)?.name}</td><td>{shortLocation(registry.locations.find(l => l.id === a.location_id)?.full_name || '')}</td><td><button className="icon-button" aria-label={`View history for ${a.name}`} onClick={e => { e.stopPropagation(); setAssetHistoryId(a.id); }}><Icon name="chevron" size={17}/></button></td></tr>)}</tbody></table></div></section>{assetHistoryId && <AssetHistoryModal assetId={assetHistoryId} onClose={() => setAssetHistoryId(null)} registry={registry}/>}</>}
  {page === 'project' && <><section className="page-heading"><div><p className="eyebrow">CAMPUS FACILITY MANAGEMENT</p><h1>Connected campus operations.</h1><p>One workspace for complaints, service teams, and preventive maintenance.</p></div><span className="version-label">CampusOps · Version 1.0</span></section><div className="milestones"><section className="panel milestone-card"><div className="milestone-heading"><span className="milestone-number">01</span><div><Badge kind="closed">Implemented</Badge><h2>Application foundation</h2></div></div><p>Real accounts, scoped roles, migrations, a configurable campus registry, and a responsive workspace.</p><ul>{['Django + React application', 'Five roles with server-side permissions', 'Locations, assets, and ownership configuration', 'Protected photos and persistent operational records'].map(s => <li key={s}><Icon name="check" size={17}/>{s}</li>)}</ul></section><section className="panel milestone-card"><div className="milestone-heading"><span className="milestone-number">02</span><div><Badge kind="closed">Implemented</Badge><h2>A complete complaint journey</h2></div></div><p>Report, assign, acknowledge, act, resolve, verify, and reopen. Each action leaves a trace.</p><ul>{['Submission retries do not create duplicates', 'Manual assignment and technician handover', 'Progress notes, repair summary, and reporter verification', 'Revision checks and an auditable activity timeline'].map(s => <li key={s}><Icon name="check" size={17}/>{s}</li>)}</ul></section><section className="panel milestone-card"><div className="milestone-heading"><span className="milestone-number">03</span><div><Badge kind="closed">Implemented</Badge><h2>Triage &amp; reliable escalation</h2></div></div><p>Rule-based priority, outbox-backed notifications, email delivery, and time-boxed escalation sweeps — all running without an external broker.</p><ul>{['Priority decisions with full audit history', 'Notification outbox: in-app and email delivery with retry', 'Overdue sweep and multi-level escalation engine', 'Notification bell with live unread count'].map(s => <li key={s}><Icon name="check" size={17}/>{s}</li>)}</ul></section><section className="panel milestone-card"><div className="milestone-heading"><span className="milestone-number">04</span><div><Badge kind="closed">Implemented</Badge><h2>Equipment history &amp; maintenance</h2></div></div><p>Facility maintenance management: asset service history, preventive schedules, inspection checklists, shared incident linking, and recurrence detection.</p><ul>{['Asset service history with recurrence flag', 'Maintenance schedules with catch-up/skip-missed policies', 'Checklist-based inspections with snapshot preservation', 'Shared incident linking with atomic merge and circular prevention', 'Asset-level recurrence detection — 90-day window', 'Dashboard: upcoming maintenance count and recurring assets'].map(s => <li key={s}><Icon name="check" size={17}/>{s}</li>)}</ul></section></div><div className="project-note"><Icon name="file" size={22}/><div><h3>Built around reports, not readings.</h3><p>CampusOps connects reported issues to accountable service teams, documented repairs, and planned inspections. Priority rules and response deadlines are configurable to campus service requirements.</p></div></div></>}
  {!registry && !error && <div className="empty-state"><p>Loading campus records…</p></div>}<footer className="page-footer"><span><Mark/>CampusOps</span><p>Campus care, connected.</p><small>Campus Facility Management</small></footer></main></div>{create && registry && <ComplaintForm registry={registry} onClose={() => setCreate(false)} onCreated={c => { setCreate(false); setSelected(c); setRefresh(r => r + 1); setToast(`Complaint ${c.reference} registered.`); }}/>} {selected && registry && <Detail entry={selected} user={user} registry={registry} onClose={() => setSelected(null)} onChange={() => { setRefresh(r => r + 1); setToast('Update saved.'); }}/>} {toast && <div className="toast" role="status"><Icon name="check" size={18}/>{toast}</div>}</div>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
