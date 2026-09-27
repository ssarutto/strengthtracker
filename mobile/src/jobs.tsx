import React, {useEffect, useState} from 'react';
import {api, newKey} from './api';
import {Job} from './types';
import {Button, Card, ErrorBox, Txt} from './ui';

export function useJob() {
  const [job, setJob] = useState<Job | null>(null), [pollError, setPollError] = useState('');
  const active = job?.status === 'queued' || job?.status === 'running';
  useEffect(() => {
    if (!job || !active) return;
    let gone = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try { const value = await api<Job>(`/jobs/${job.id}/`); if (!gone) { setJob(value); setPollError(''); } }
      catch(e) { if (!gone) setPollError(e instanceof Error ? e.message : String(e)); }
      if (!gone) timer = setTimeout(poll, 2000);
    };
    timer = setTimeout(poll, 1200);
    return () => { gone = true; clearTimeout(timer); };
  }, [job?.id, active]);
  const start = async (path: string, payload: unknown, key = newKey()) => {
    const value = await api<Job>(path, 'POST', payload, key); setJob(value); return value;
  };
  return {job, setJob, active, pollError, start};
}
export function JobStatus({job, error}: {job: Job | null; error?: string}) {
  if (!job) return null;
  return <Card><Txt>{job.kind.replaceAll('_', ' ')} · {job.status}{job.status === 'running' ? ` · ${Math.round(job.progress * 100)}%` : ''}</Txt>
    {job.status === 'queued' && <Txt muted>waiting for the background worker. this job survives closing the app; find it again in settings → recent jobs.</Txt>}
    <ErrorBox message={job.error || error}/></Card>;
}
export function JsonDetails({value, title = 'full results'}: {value: unknown; title?: string}) {
  const [open, setOpen] = useState(false);
  return <><Button title={open ? 'hide details' : title} secondary onPress={() => setOpen(!open)}/>{open && <Txt muted>{JSON.stringify(value, null, 2)}</Txt>}</>;
}
