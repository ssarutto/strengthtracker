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
  const kind = job.kind.replaceAll('_', ' ');
  return <Card><Txt>{kind.charAt(0).toUpperCase() + kind.slice(1)} · {job.status.charAt(0).toUpperCase() + job.status.slice(1)}{job.status === 'running' ? ` · ${Math.round(job.progress * 100)}%` : ''}</Txt>
    {job.status === 'queued' && <Txt muted>Waiting for the background worker. This job survives closing the app; find it again in Settings → Recent background jobs.</Txt>}
    <ErrorBox message={job.error || error}/></Card>;
}
export function JsonDetails({value, title = 'Full results'}: {value: unknown; title?: string}) {
  const [open, setOpen] = useState(false);
  return <><Button title={open ? 'Hide details' : title} secondary onPress={() => setOpen(!open)}/>{open && <Txt muted>{JSON.stringify(value, null, 2)}</Txt>}</>;
}
