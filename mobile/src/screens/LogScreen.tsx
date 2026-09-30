import React, {useEffect, useState} from 'react';
import {View} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import {api, newKey} from '../api';
import {useApp} from '../state';
import {Workout} from '../types';
import {normalizeSets, DraftSet} from '../validation';
import {dateInTimezone, isDateOnly} from '../sessionDate';
import {Screen, Card, Txt, PageIntro, Field, Button, Toggle, Choice, LiftChoice, ErrorBox, Busy, useTask} from '../ui';

type Draft = {date: string; tag: string; notes: string; rows: DraftSet[]; key: string; version?: number};
const blankSet = (): DraftSet => ({weight: '', reps: '5', rir: '2', set_type: 'work', include_in_estimate: true});
function initialDraft(workout: Workout | undefined, unit: 'kg' | 'lb', timezone: string): Draft {
  const factor = unit === 'kg' ? 2.2046226218487757 : 1;
  return {date: workout?.local_date || dateInTimezone(new Date(), timezone), tag: workout?.session_tag || 'daily', notes: workout?.notes || '', key: newKey(), version: workout?.version,
    rows: workout ? workout.sets.map(s => ({...s, weight: String(Number((s.weight / factor).toFixed(5))), reps: String(s.reps), rir: s.rir == null ? '' : String(s.rir)})) : [blankSet()]};
}
function WorkoutForm({workout, liftId, onSaved}: {workout?: Workout; liftId: number; onSaved: () => void}) {
  const {user, refresh} = useApp(), task = useTask();
  const [draft, setDraft] = useState(() => initialDraft(workout, user!.display_unit, user!.timezone));
  const [ready, setReady] = useState(false), [draftError, setDraftError] = useState(''), [repeat, setRepeat] = useState('1');
  const storageKey = `strengthtracker.draft.${user!.id}.${liftId}.${user!.display_unit}.${workout?.id || 'new'}`;
  useEffect(() => {
    let gone = false;
    AsyncStorage.getItem(storageKey).then(raw => {
      if (raw && !gone) {
        const saved = JSON.parse(raw) as Draft & {when?: string};
        const savedDate = saved.date || saved.when?.slice(0, 10) || '';
        if (isDateOnly(savedDate) && Array.isArray(saved.rows) && saved.rows.length && saved.rows.length <= 1000 && saved.version === workout?.version) {
          const {when: _oldWhen, ...restored} = saved;
          setDraft({...restored, date: savedDate});
        }
      }
    }).catch(() => { if (!gone) setDraftError('the local draft could not be restored. the saved workout is unchanged.'); }).finally(() => { if (!gone) setReady(true); });
    return () => { gone = true; };
  }, [storageKey]);
  useEffect(() => {
    if (!ready) return;
    const timer = setTimeout(() => AsyncStorage.setItem(storageKey, JSON.stringify(draft)).catch(() => setDraftError('local draft storage is unavailable; keep this screen open until you save.')), 400);
    return () => clearTimeout(timer);
  }, [draft, ready, storageKey]);
  const change = (value: Partial<Draft>) => setDraft(d => ({...d, ...value, key: newKey()}));
  const rowChange = (i: number, value: Partial<DraftSet>) => change({rows: draft.rows.map((s, j) => j === i ? {...s, ...value} : s)});
  if (!ready) return <Busy label="restoring local draft…"/>;
  return <>
    <Card><Txt large>Session details</Txt><Txt muted>Enter loads in {user!.display_unit}. Blank RIR means unknown, not zero. Dates use your profile timezone ({user!.timezone}).</Txt>
      <Field label="Completed date (YYYY-MM-DD)" value={draft.date} onChangeText={date => change({date})} placeholder="YYYY-MM-DD"/>
      <Field label="Session label" value={draft.tag} onChangeText={tag => change({tag})}/><Field label="Notes" value={draft.notes} onChangeText={notes => change({notes})} multiline/>
    </Card>
    {draft.rows.map((s, i) => <Card key={i}><Txt>Set {i + 1}</Txt><Field label={`Weight (${user!.display_unit})`} value={s.weight} onChangeText={weight => rowChange(i, {weight})} numeric/><View style={{flexDirection: 'row', gap: 8}}><View style={{flex: 1, minWidth: 0}}><Field label="Reps" value={s.reps} onChangeText={reps => rowChange(i, {reps})} numeric/></View><View style={{flex: 1, minWidth: 0}}><Field label="RIR (optional)" value={s.rir} onChangeText={rir => rowChange(i, {rir})} numeric/></View></View>
      <Choice label="Set type" value={s.set_type} options={[{label: 'work', value: 'work'}, {label: 'warm-up', value: 'warmup'}]} onChange={v => rowChange(i, {set_type: v as DraftSet['set_type']})}/>
      <Toggle label="Use for capacity estimate when eligible" value={s.include_in_estimate} onChange={include_in_estimate => rowChange(i, {include_in_estimate})}/>
      <Button title={`Remove set ${i + 1}`} danger disabled={draft.rows.length === 1 || task.busy} onPress={() => change({rows: draft.rows.filter((_, j) => j !== i)})}/>
    </Card>)}
    <Card><Field label="Copies of last set to add" value={repeat} onChangeText={setRepeat} numeric/><Button title="Add sets" secondary disabled={task.busy} onPress={() => {
      const count = Number(repeat);
      if (!Number.isInteger(count) || count < 1 || count > 100 || count + draft.rows.length > 1000) { task.setError('add 1–100 copies, with at most 1,000 sets per session.'); return; }
      change({rows: [...draft.rows, ...Array.from({length: count}, () => ({...draft.rows[draft.rows.length - 1]}))]});
    }}/><ErrorBox message={task.error || draftError}/>
      <Button title={task.busy ? 'Saving…' : workout ? 'Save changes' : 'Save session'} disabled={task.busy} onPress={() => task.run(async () => {
        if (!isDateOnly(draft.date)) throw new Error('Enter a valid date as YYYY-MM-DD.');
        const performedAt = workout && draft.date === workout.local_date ? workout.performed_at : draft.date;
        const payload = {lift_id: liftId, performed_at: performedAt, session_tag: draft.tag, notes: draft.notes, unit: user!.display_unit, version: draft.version,
          sets: normalizeSets(draft.rows)};
        await api(workout ? `/workouts/${workout.id}/` : '/workouts/', workout ? 'PUT' : 'POST', payload, draft.key);
        await AsyncStorage.removeItem(storageKey);
        setDraft(initialDraft(undefined, user!.display_unit, user!.timezone));
        await refresh(); onSaved();
      })}/><Txt muted>Drafts are saved on this device, scoped to your account and lift. Saving to the server requires a connection. Excluded sets still contribute to workload.</Txt>
    </Card>
  </>;
}
export default function LogScreen({navigation, route}: any) {
  const {user, liftId, refresh, setLiftId} = useApp(), task = useTask();
  const [name, setName] = useState(''), [workout, setWorkout] = useState<Workout>(), [loading, setLoading] = useState(false);
  const editId = route.params?.workoutId as number | undefined;
  useEffect(() => {
    if (!editId) return; let gone = false; setLoading(true);
    api<Workout>(`/workouts/${editId}/`).then(w => { if (!gone) setWorkout(w); }).catch(e => { if (!gone) task.setError(e.message); }).finally(() => { if (!gone) setLoading(false); });
    return () => { gone = true; };
  }, [editId]);
  const addLift = <Card><Field label="New lift name" value={name} onChangeText={setName}/><Button title="Add lift" secondary disabled={!name.trim() || task.busy} onPress={() => task.run(async () => {
    const lift = await api<{id: number}>('/lifts/', 'POST', {name}); await refresh(); setLiftId(lift.id); setName('');
  })}/></Card>;
  return <Screen><PageIntro index="02" title={editId ? 'Edit session' : 'Log session'} description="Capture the work. Each set informs workload; eligible sets inform capacity."/>{!editId && <LiftChoice/>}{!editId && !liftId && addLift}<ErrorBox message={task.error}/>{loading && <Busy/>}
    {editId ? workout && <WorkoutForm key={`edit-${workout.id}-${workout.version}`} workout={workout} liftId={workout.lift_id} onSaved={() => navigation.goBack()}/> : liftId && <WorkoutForm key={`${user!.id}-${liftId}-${user!.display_unit}`} liftId={liftId} onSaved={() => navigation.navigate('history')}/>}
    {!editId && !!liftId && addLift}
  </Screen>;
}
