import React, {useEffect, useState} from 'react';
import {api} from '../api';
import {useApp} from '../state';
import {Overview, Prediction} from '../types';
import {practicalLoad} from '../prescription';
import {Chart} from '../charts';
import {useJob, JobStatus, JsonDetails} from '../jobs';
import {Screen, Card, Txt, LiftChoice, Field, Button, ErrorBox, Busy, useTask} from '../ui';
const LB = 2.2046226218487757;

export default function DashboardScreen() {
  const {liftId, revision, user} = useApp(), task = useTask(), work = useJob();
  const [data, setData] = useState<Overview | null>(null), [loading, setLoading] = useState(false), [loadError, setLoadError] = useState('');
  const [target, setTarget] = useState(new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 16) + 'Z');
  const [reps, setReps] = useState('5'), [rir, setRir] = useState('2'), [count, setCount] = useState('3'), [tag, setTag] = useState('daily'), [saved, setSaved] = useState(false);
  const [reload, setReload] = useState(0), [interval, setInterval] = useState('3');
  useEffect(() => {
    let gone = false; setData(null); setLoadError(''); work.setJob(null); setSaved(false);
    if (liftId) { setLoading(true); api<Overview>(`/lifts/${liftId}/overview/`).then(v => { if (!gone) setData(v); }).catch(e => { if (!gone) setLoadError(e.message); }).finally(() => { if (!gone) setLoading(false); }); }
    return () => { gone = true; };
  }, [liftId, revision, reload]);
  const unit = user!.display_unit, factor = unit === 'kg' ? LB : 1;
  const fmt = (v: number) => `${(v / factor).toFixed(1)} ${unit}`;
  const plot = (rows: Record<string, any>[]) => rows.map(r => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, ['observed', 'fresh', 'smoothed_fresh', 'fatigue_post', 'mean', 'low', 'high'].includes(k) && typeof v === 'number' ? v / factor : v])));
  const prediction: Prediction | null = work.job?.status === 'succeeded' && work.job.kind === 'forecast' ? work.job.result.prediction : null;
  const prescription = prediction?.prescription;
  const suggested = prescription ? practicalLoad(prescription, unit) : null;
  return <Screen><LiftChoice/>{loading && <Busy/>}<ErrorBox message={loadError}/><Button title="refresh" secondary onPress={() => setReload(x => x + 1)}/>
    {data && <>
      <Card><Txt large>{data.sessions} sessions</Txt>{data.current ? <><Txt>fresh capacity estimate: {fmt(data.current.fresh)}</Txt><Txt>available now: {fmt(data.current.mean)}</Txt><Txt muted>conditional predictive range: {fmt(data.current.low)} – {fmt(data.current.high)}</Txt>{data.gain && <Txt muted>retrospective fresh change: {fmt(data.gain[0])} ± {fmt(data.gain[1])} (95%)</Txt>}</> : <Txt>log a work set with known rir ≤ 4 and reps + rir ≤ 10 to initialize the model. other sets still count toward workload.</Txt>}<Txt muted>{data.note}</Txt></Card>
      {data.records.length > 0 && <><Card><Txt>capacity over time</Txt><Chart rows={plot(data.records)} unit={unit} lines={[{key: 'observed', label: 'observed', color: '#b77924'}, {key: 'fresh', label: 'filtered fresh', color: '#3791bc'}, {key: 'smoothed_fresh', label: 'retrospective fresh', color: '#549f79'}]}/><Txt muted>showing {data.records.length} of {data.records_total} modeled sessions. the retrospective line uses later observations; the filtered line does not.</Txt></Card>
      <Card><Txt>signed post-session fatigue offset</Txt><Chart rows={plot(data.records)} unit={unit} lines={[{key: 'fatigue_post', label: 'fatigue offset', color: '#b77924'}]}/></Card><Card><Txt>session stress</Txt><Chart rows={data.records} lines={[{key: 'dose', label: 'normalized dose', color: '#3791bc'}]}/></Card></>}
      <Card><Txt large>next-session forecast</Txt><Txt muted>timestamps without an offset use your profile timezone ({user!.timezone}). this assumes no intervening training for this lift.</Txt>
        <Field label="target date/time (iso format)" value={target} onChangeText={setTarget}/><Field label="session label" value={tag} onChangeText={setTag}/>
        <Field label="reference reps" value={reps} onChangeText={setReps} numeric/><Field label="reference rir" value={rir} onChangeText={setRir} numeric/><Field label="eligible set count" value={count} onChangeText={setCount} numeric/>
        <Button title="calculate forecast" disabled={!data.current || task.busy || work.active} onPress={() => task.run(async () => { setSaved(false); await work.start(`/lifts/${liftId}/analyze/`, {kind: 'forecast', options: {target, reps: Number(reps), rir: Number(rir), count: Number(count), session_tag: tag}}); })}/>
      </Card><Card><Txt>planned-training projection</Txt><Field label="days between future sessions" value={interval} onChangeText={setInterval} numeric/><Button title="project 12 sessions" secondary disabled={!data.current || task.busy || work.active} onPress={() => task.run(async () => { await work.start(`/lifts/${liftId}/analyze/`, {kind: 'projection', options: {interval_days: Number(interval), count: 12}}); })}/><Txt muted>uses recent average stress. this model does not assume automatic strength gains.</Txt></Card>
    </>}
    <ErrorBox message={task.error}/><JobStatus job={work.job} error={work.pollError}/>
    {prediction && <Card><Txt large>Next-session prescription</Txt>
      {suggested != null && prescription ? <Txt large>{unit === 'kg' ? suggested.toFixed(1) : suggested.toFixed(0)} {unit} × {prescription.sets} sets × {prescription.reps} reps</Txt> : <Txt>No supported working-load target. Review the uncertainty and collect more eligible sessions.</Txt>}
      {prescription && <><Txt>Target effort: {prescription.rir} RIR</Txt><Txt muted>95% working-load range: {fmt(prescription.low_lb)} – {fmt(prescription.high_lb)}</Txt><Txt muted>{prescription.note}</Txt></>}
      {!prescription && <Txt muted>This older forecast has no working-load prescription. Run a new forecast.</Txt>}
      <Txt>Estimated available capacity (e1RM): {fmt(prediction.mean)}</Txt><Txt muted>Capacity predictive range: {fmt(prediction.low)} – {fmt(prediction.high)}</Txt>
      <Txt muted>{prediction.uncertainty}</Txt><Txt muted>Set count changes predictive uncertainty; the per-set load uses your chosen reps and RIR.</Txt>
      <Button title={saved ? 'Forecast saved' : 'Save immutable forecast'} disabled={saved || task.busy} onPress={() => task.run(async () => { await api('/forecasts/', 'POST', {job_id: work.job!.id}); setSaved(true); })}/></Card>}
    {work.job?.status === 'succeeded' && work.job.kind === 'projection' && <Card><Chart rows={plot(work.job.result.rows)} band={['low', 'high']} unit={unit} lines={[{key: 'mean', label: 'available', color: '#3791bc'}, {key: 'fresh', label: 'fresh', color: '#549f79'}]}/><Txt muted>{work.job.result.note}</Txt></Card>}
    {!!data?.scores.length && <Card><Txt>saved forecast scoring</Txt>{data.scores.slice(-10).map((r, i) => <Txt key={i} muted>{r.target}: {r.status}{r.error_lb != null ? ` · error ${fmt(r.error_lb)}` : ''}</Txt>)}<JsonDetails value={data.scores}/></Card>}
  </Screen>;
}
