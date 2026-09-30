import React, {useState} from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import {api, logout, newKey, API_URL} from '../api';
import {useApp} from '../state';
import {User, Job, Page} from '../types';
import {useJob, JobStatus, JsonDetails} from '../jobs';
import {download} from '../files';
import {Screen, Card, Txt, PageIntro, Field, Choice, Toggle, Button, ErrorBox, useTask} from '../ui';

export default function SettingsScreen() {
  const {user, setUser, refresh} = useApp(), task = useTask(), work = useJob();
  const [unit, setUnit] = useState(user!.display_unit), [tz, setTz] = useState(user!.timezone), [consent, setConsent] = useState(user!.pool_opt_in);
  const [password, setPassword] = useState(''), [recovery, setRecovery] = useState(''), [message, setMessage] = useState('');
  const [jobs, setJobs] = useState<Job[]>([]), [uploads, setUploads] = useState<{id: string; name: string}[]>([]);
  const [policy, setPolicy] = useState('skip'), [reviewed, setReviewed] = useState(false), [key, setKey] = useState(newKey);
  const result = work.job?.status === 'succeeded' ? work.job.result : null;
  return <Screen><PageIntro index="06" title="Settings" description={`Account: ${user!.username} · Units, data, and access.`}/><Card><Txt large>Profile</Txt>
    <Choice label="Display and manual-entry unit" value={unit} onChange={v => setUnit(v as 'kg' | 'lb')} options={[{label: 'lb', value: 'lb'}, {label: 'kg', value: 'kg'}]}/><Field label="Timezone (IANA name)" value={tz} onChangeText={setTz}/>
    <Toggle label="Allow my history to inform other lifters’ population priors" value={consent} onChange={setConsent}/><Txt muted>Off by default. Only aggregate prior parameters are returned to other users. Revoking consent excludes future fits; it cannot retract aggregates already calculated. Matching is by normalized lift name.</Txt>
    <Button title="Save profile" disabled={task.busy} onPress={() => task.run(async () => { const saved = await api<User>('/me/', 'PATCH', {display_unit: unit, timezone: tz, pool_opt_in: consent}); setUser(saved); setMessage('Profile saved'); await refresh(); })}/>
  </Card><Card><Txt large>Data exports</Txt>{(['xlsx', 'csv', 'json'] as const).map(kind => <Button key={kind} title={`Export ${kind.toUpperCase()}`} secondary disabled={task.busy} onPress={() => task.run(() => download(`/exports/${kind}/`, `strengthtracker.${kind}`, kind === 'xlsx' ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : kind === 'csv' ? 'text/csv' : 'application/json'))}/>)}<Txt muted>Exports contain sensitive workout history. JSON includes model settings and stored forecasts; it is not a complete database backup.</Txt></Card>
  <Card><Txt>Recent background jobs</Txt><Button title="Load latest 30 jobs" secondary disabled={task.busy} onPress={() => task.run(async () => { const page = await api<Page<Job>>('/jobs/?limit=30'); setJobs(page.results); })}/>
    {jobs.map(j => <Button key={j.id} title={`${j.kind} · ${j.status} · ${j.created_at.slice(0, 16)}`} secondary onPress={() => { work.setJob(j); setReviewed(false); setKey(newKey()); }}/>)}</Card>
  <JobStatus job={work.job} error={work.pollError}/>
  {result && <Card><JsonDetails title="Review complete job result" value={result}/>
    {work.job!.kind === 'calibrate' && <Button title="Apply this completed calibration" disabled={task.busy} onPress={() => task.run(async () => { await api(`/lifts/${work.job!.lift_id}/apply-calibration/`, 'POST', {job_id: work.job!.id}); await refresh(); setMessage('Calibration applied'); })}/>}
    {work.job!.kind === 'forecast' && <Button title="Save this immutable forecast" disabled={task.busy} onPress={() => task.run(async () => { await api('/forecasts/', 'POST', {job_id: work.job!.id}); setMessage('Forecast saved'); })}/>}
    {work.job!.kind === 'import_preview' && <><Txt>{result.summary.sessions} sessions · {result.summary.errors} errors · {result.summary.conflicts} conflicts</Txt><Choice label="Conflict policy" value={policy} options={['skip', 'merge', 'replace'].map(v => ({value: v, label: v}))} onChange={v => { setPolicy(v); setReviewed(false); setKey(newKey()); }}/><Toggle label="I reviewed all results and the selected conflict policy" value={reviewed} onChange={setReviewed}/><Button title="Commit this reviewed preview" disabled={task.busy || !reviewed || result.summary.errors > 0} onPress={() => task.run(async () => { await work.start(`/imports/${result.preview_id}/commit/`, {policy}, key); })}/></>}
    {work.job!.kind === 'import_commit' && <Button title="Undo this import" danger disabled={task.busy} onPress={() => task.run(async () => { await api(`/operations/${result.operation_id}/undo/`, 'POST', {}, key); await refresh(); setMessage('Import undone'); })}/>}
  </Card>}
  <Card><Txt>Uploaded files</Txt><Button title="Load uploaded files" secondary onPress={() => task.run(async () => setUploads(await api('/uploads/')))}/>{uploads.map(u => <Button key={u.id} title={`Delete upload: ${u.name}`} danger onPress={() => task.run(async () => { await api(`/uploads/${u.id}/inspect/`, 'DELETE'); setUploads(s => s.filter(x => x.id !== u.id)); setMessage('Source upload and its previews deleted; imported sessions are unchanged'); })}/>)}</Card>
  <Card><Txt>Account recovery</Txt><Field label="Current password" value={password} onChangeText={setPassword} secure/><Button title="Rotate recovery key" secondary disabled={task.busy || !password} onPress={() => task.run(async () => { const result = await api<{recovery_key: string}>('/auth/recovery-key/', 'POST', {password}); setPassword(''); setRecovery(result.recovery_key); })}/>{!!recovery && <><Txt>Save this once-only key in your password manager. The old key no longer works.</Txt><Txt>{recovery}</Txt></>}</Card>
  <ErrorBox message={task.error}/>{!!message && <Txt>{message}</Txt>}<Txt muted>API: {API_URL}</Txt>
  <Button title="Clear this account’s local drafts" danger onPress={() => task.run(async () => { const keys = (await AsyncStorage.getAllKeys()).filter(k => k.startsWith(`strengthtracker.draft.${user!.id}.`)); await AsyncStorage.multiRemove(keys); setMessage('Local drafts cleared; server history is unchanged'); })}/>
  <Button title="Sign out" secondary disabled={task.busy} onPress={() => task.run(async () => { try { await logout(); } finally { setUser(null); } })}/>
  <Txt muted>Refresh tokens use secure storage on iOS/Android. Web tokens stay in memory. Local workout drafts are not encrypted; clear them on shared devices. Existing access tokens expire within 10 minutes after logout.</Txt>
  </Screen>;
}
