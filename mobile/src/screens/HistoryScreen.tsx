import React, {useEffect, useState} from 'react';
import {api, newKey} from '../api';
import {useApp} from '../state';
import {Workout, Page} from '../types';
import {Screen, Card, Txt, PageIntro, Button, LiftChoice, ErrorBox, Busy, useTask} from '../ui';

export default function HistoryScreen({navigation}: any) {
  const {liftId, revision, user, refresh} = useApp(), task = useTask();
  const [rows, setRows] = useState<Workout[]>([]), [offset, setOffset] = useState(0), [total, setTotal] = useState(0), [loading, setLoading] = useState(false);
  const [confirm, setConfirm] = useState<number | null>(null), [operation, setOperation] = useState<string | null>(null);
  const [deleteKey, setDeleteKey] = useState(newKey), [undoKey, setUndoKey] = useState(newKey);
  useEffect(() => { setOffset(0); setRows([]); setConfirm(null); }, [liftId, revision]);
  useEffect(() => {
    if (!liftId) return; let gone = false; setLoading(true);
    api<Page<Workout>>(`/workouts/?lift=${liftId}&limit=30&offset=${offset}`).then(p => { if (!gone) { setRows(p.results); setTotal(p.count); } }).catch(e => { if (!gone) task.setError(e.message); }).finally(() => { if (!gone) setLoading(false); });
    return () => { gone = true; };
  }, [liftId, offset, revision]);
  const factor = user!.display_unit === 'kg' ? 2.2046226218487757 : 1;
  return <Screen><PageIntro index="03" title="Session history" description="Review your logged work, correct entries, and track the evidence behind the model."/><LiftChoice/><Button title="Refresh history" secondary disabled={task.busy} onPress={() => task.run(refresh)}/><ErrorBox message={task.error}/>{loading && <Busy/>}
    {operation && <Card><Txt>session deleted. it can be restored unless a later edit conflicts.</Txt><Button title="Undo deletion" disabled={task.busy} onPress={() => task.run(async () => { await api(`/operations/${operation}/undo/`, 'POST', {}, undoKey); setOperation(null); setUndoKey(newKey()); await refresh(); })}/></Card>}
    {!loading && !rows.length && <Txt muted>no sessions for this lift yet.</Txt>}
    {rows.map(w => <Card key={w.id}><Txt large>{w.local_date}</Txt><Txt>{w.lift_name} · {w.session_tag}</Txt><Txt muted>Version {w.version}</Txt>
      {w.sets.map((s, i) => <Txt key={i}>{i + 1}. {(s.weight / factor).toFixed(1)} {user!.display_unit} × {s.reps} @ {s.rir ?? '?'} rir{s.set_type === 'warmup' ? ' · warm-up' : ''}{!s.include_in_estimate ? ' · estimate excluded' : ''}</Txt>)}
      {!!w.notes && <Txt muted>{w.notes}</Txt>}
      <Button title="Edit session" secondary onPress={() => navigation.navigate('edit', {workoutId: w.id})}/>
      {confirm === w.id ? <><Txt>delete this session? it will be soft-deleted, with undo available.</Txt><Button title="Confirm deletion" danger disabled={task.busy} onPress={() => task.run(async () => {
        const result = await api<{operation_id: string}>(`/workouts/${w.id}/`, 'DELETE', {version: w.version}, deleteKey);
        setOperation(result.operation_id); setConfirm(null); setDeleteKey(newKey()); await refresh();
      })}/><Button title="Cancel" secondary onPress={() => setConfirm(null)}/></> : <Button title="Delete" danger onPress={() => { setConfirm(w.id); setDeleteKey(newKey()); }}/>}
    </Card>)}
    <Txt muted>{total ? `${offset + 1}–${Math.min(offset + rows.length, total)} of ${total}` : '0 sessions'}</Txt>
    <Button title="Newer sessions" secondary disabled={offset === 0 || loading} onPress={() => setOffset(Math.max(0, offset - 30))}/><Button title="Older sessions" secondary disabled={offset + 30 >= total || loading} onPress={() => setOffset(offset + 30)}/>
  </Screen>;
}
