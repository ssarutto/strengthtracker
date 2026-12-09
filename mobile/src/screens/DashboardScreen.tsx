import React, {useEffect, useState} from 'react';
import {View, Text, useWindowDimensions} from 'react-native';
import {api} from '../api';
import {useApp} from '../state';
import {Overview, Prediction} from '../types';
import {practicalLoad} from '../prescription';
import {Chart} from '../charts';
import {useJob, JobStatus, JsonDetails} from '../jobs';
import {Screen, Card, Txt, Eyebrow, SectionHeader, LiftChoice, Field, Button, ErrorBox, Busy, useColors, useTask} from '../ui';
import {OverviewHeading, OverviewSignals, WorkingLoad} from '../overview';
const LB = 2.2046226218487757;

export default function DashboardScreen() {
  const {liftId, revision, user} = useApp(), task = useTask(), work = useJob(), c = useColors(), {width} = useWindowDimensions();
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
  return <Screen>
    <OverviewHeading/>
    <View style={{flexDirection: 'row', gap: 8, alignItems: 'flex-end', flexWrap: 'wrap'}}><View style={{flex: 1, minWidth: 190}}><LiftChoice/></View><View style={{minWidth: 110}}><Button title="Refresh" secondary onPress={() => setReload(x => x + 1)}/></View></View>
    {loading && <Busy label="Loading lift analysis…"/>}<ErrorBox message={loadError}/>
    {data && <>
      <OverviewSignals data={data} rows={plot(data.records)} unit={unit} fmt={fmt}/>
      <SectionHeader index="03" title="Next-session forecast" detail="Choose a set scheme to calculate a working load."/>
      <Card><Txt muted>Times without an offset use your profile timezone ({user!.timezone}). This assumes no intervening training for this lift.</Txt>
        <Field label="Target date/time (ISO format)" value={target} onChangeText={setTarget}/><Field label="Session label" value={tag} onChangeText={setTag}/>
        <View style={{flexDirection: width < 360 ? 'column' : 'row', gap: 8}}><View style={{flex: 1, minWidth: 0}}><Field label="Reps" value={reps} onChangeText={setReps} numeric/></View><View style={{flex: 1, minWidth: 0}}><Field label="Target RIR" value={rir} onChangeText={setRir} numeric/></View><View style={{flex: 1, minWidth: 0}}><Field label="Sets" value={count} onChangeText={setCount} numeric/></View></View>
        <Button title={task.busy || work.active ? 'Calculating…' : 'Calculate forecast'} disabled={!data.current || task.busy || work.active} onPress={() => task.run(async () => { setSaved(false); await work.start(`/lifts/${liftId}/analyze/`, {kind: 'forecast', options: {target, reps: Number(reps), rir: Number(rir), count: Number(count), session_tag: tag}}); })}/>
      </Card><Card><Eyebrow>Planned training projection</Eyebrow><Field label="Days between future sessions" value={interval} onChangeText={setInterval} numeric/><Button title="Project 12 sessions" secondary disabled={!data.current || task.busy || work.active} onPress={() => task.run(async () => { await work.start(`/lifts/${liftId}/analyze/`, {kind: 'projection', options: {interval_days: Number(interval), count: 12}}); })}/><Txt muted>Uses recent average stress. This model does not assume automatic strength gains.</Txt></Card>
    </>}
    <ErrorBox message={task.error}/><JobStatus job={work.job} error={work.pollError}/>
    {prediction && <Card accent><Eyebrow>Prescription / ready for review</Eyebrow>
      {suggested != null && prescription ? <WorkingLoad suggested={suggested} unit={unit} {...prescription}/> : <Txt>No supported working-load target. Review the uncertainty and collect more eligible sessions.</Txt>}
      {prescription && <><Txt muted>Working load per set at the selected scheme.</Txt><Txt muted>95% working-load range: {fmt(prescription.low_lb)} – {fmt(prescription.high_lb)}</Txt><Txt muted>{prescription.note}</Txt></>}
      {!prescription && <Txt muted>This older forecast has no working-load prescription. Run a new forecast.</Txt>}
      <View style={{height: 1, backgroundColor: c.border}}/><Txt>Estimated available capacity (e1RM): {fmt(prediction.mean)}</Txt><Txt muted>Capacity predictive range: {fmt(prediction.low)} – {fmt(prediction.high)}</Txt>
      <Txt muted>{prediction.uncertainty}</Txt><Txt muted>Set count changes predictive uncertainty; the per-set load uses your chosen reps and RIR.</Txt>
      <Button title={saved ? 'Forecast saved' : 'Save immutable forecast'} disabled={saved || task.busy} onPress={() => task.run(async () => { await api('/forecasts/', 'POST', {job_id: work.job!.id}); setSaved(true); })}/></Card>}
    {work.job?.status === 'succeeded' && work.job.kind === 'projection' && <Card><Eyebrow>Projected capacity / {unit}</Eyebrow><Chart rows={plot(work.job.result.rows)} band={['low', 'high']} unit={unit} lines={[{key: 'mean', label: 'Available', color: c.accent}, {key: 'fresh', label: 'Fresh', color: c.comparison}]}/><Txt muted>{work.job.result.note}</Txt></Card>}
    {!!data?.scores.length && <Card><Eyebrow>Saved forecast scoring</Eyebrow>{data.scores.slice(-10).map((r, i) => <Txt key={i} muted>{r.target}: {r.status}{r.error_lb != null ? ` · error ${fmt(r.error_lb)}` : ''}</Txt>)}<JsonDetails value={data.scores}/></Card>}
  </Screen>;
}
