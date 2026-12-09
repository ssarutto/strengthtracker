import React from 'react';
import {View} from 'react-native';
import fixture from '../demo.json';
import {API_URL} from '../api';
import {Field, Screen, Card, Txt, Eyebrow, Button, PageIntro, SectionHeader} from '../ui';
import {OverviewHeading, OverviewSignals, WorkingLoad} from '../overview';

type Props = {
  replay: typeof fixture;
  onSave: (updated: typeof fixture) => void;
  page: 'overview' | 'log' | 'history';
  logged: boolean;
  scheme: number;
  setScheme: (scheme: number) => void;
  onLog: () => void;
  onReset: () => void;
  onExit: () => void;
};
export default function DemoScreen({page, replay, onSave, logged, scheme, setScheme, onLog, onReset, onExit}: Props) {
  const [editing, setEditing] = React.useState('');
  const [loads, setLoads] = React.useState<string[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState('');
  const history = replay.sessions.slice(0, logged ? undefined : -1);
  const snapshot = replay.snapshots[logged ? 1 : 0];
  const before = replay.snapshots[0].current;
  const now = snapshot.current;
  const original = fixture.snapshots[logged ? 1 : 0].current;
  async function save() {
    const values = loads.map(Number);
    if (values.some(n => !Number.isFinite(n) || n < 5 || n > 1000)) {
      setError('Enter a weight between 5 and 1,000 lb for each set.');
      return;
    }
    const sessions = replay.sessions.map(w => w.date === editing ? {...w,
      sets: w.sets.map((s,i) => ({...s, weight: values[i]}))} : w);
    setBusy(true);
    setError('');
    try {
      const response = await fetch(API_URL + '/demo/replay/', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({weights: sessions.map(w => w.sets.map(s => s.weight))})});
      if (!response.ok) throw new Error();
      const snapshots = await response.json();
      setEditing('');
      onSave({sessions, snapshots});
    } catch {
      setError('Could not recalculate. Your edits are still here. Please try again.');
    } finally {
      setBusy(false);
    }
  }
  const forecast = snapshot.predictions[scheme];
  const next = replay.sessions[replay.sessions.length - 1];
  const work = forecast.prescription;

  return <Screen>
    {page !== 'overview' && <Eyebrow>Bench press · Demo Mode</Eyebrow>}
    {page === 'overview' && <>
      <OverviewHeading/>
      <Eyebrow>Bench press / Demo Mode</Eyebrow>
      <Txt>Capacity estimates how much you could lift for one repetition. For the weight to use across your sets, see Next-session forecast below.</Txt>
      {replay !== fixture && <Card><Eyebrow>Effect of your history edits</Eyebrow>
        <Txt>Fresh capacity: {original.fresh.toFixed(1)} → {now.fresh.toFixed(1)} lb</Txt>
        <Txt>Available capacity: {original.mean.toFixed(1)} → {now.mean.toFixed(1)} lb</Txt>
        <Txt muted>Both estimates use the same dates. The first uses the original set weights and the second uses yours.</Txt>
      </Card>}
      {logged && <Card><Eyebrow>What the workout changed</Eyebrow>
        <Txt>The completed sets updated estimated fresh strength from {before.fresh.toFixed(1)} to {now.fresh.toFixed(1)} lb. The model also assigns fatigue to the work you just did.</Txt>
        <Txt>After that workout, fresh strength ({now.fresh.toFixed(1)} lb) minus the modeled fatigue offset ({now.fatigue.toFixed(1)} lb) gives {now.mean.toFixed(1)} lb available, compared with {before.mean.toFixed(1)} lb after the previous session.</Txt>
      </Card>}
      <OverviewSignals data={{current: snapshot.current, sessions: history.length, records: snapshot.chart,
        records_total: snapshot.chart.length, gain: snapshot.gain, note: 'Estimate as of the latest logged workout.'}}
        rows={snapshot.chart} unit="lb" fmt={value => value.toFixed(1) + ' lb'}/>
      <SectionHeader index="03" title="Next-session forecast" detail="Choose a set scheme to calculate a working load."/>
      <Card accent><Eyebrow>Next session · {snapshot.date}</Eyebrow>
        <WorkingLoad suggested={Math.round(work.weight_lb / 5) * 5} unit="lb" {...work}/>
        <Button secondary title={scheme === 0 ? 'Try 3 × 8' : 'Try 3 × 5'} onPress={() => setScheme(1-scheme)}/>
      </Card>
      <Card><Eyebrow>Forecast capacity</Eyebrow><Txt large>{Math.round(forecast.mean)} lb</Txt>
        <Txt>95% predictive interval: {Math.round(forecast.low)}–{Math.round(forecast.high)} lb</Txt>
        <Txt muted>Expected session-average capacity for this scheme. The interval includes measurement noise.</Txt>
      </Card>
    </>}
    {page === 'log' && <>
      <PageIntro index="02" title="Log Session"/>
      <Card><Eyebrow>Sample session · {next.date}</Eyebrow>
        {next.sets.map((s,i) => <Txt key={i}>Set {i+1} · {s.weight} lb × {s.reps} · {s.rir} RIR</Txt>)}
        <Button disabled={logged} title={logged ? 'Sample session logged' : 'Log sample session'} onPress={onLog}/>
      </Card>
    </>}
    {page === 'history' && <PageIntro index="03" title="Session History" description="Review your logged work and adjust past entries."/>}
    {page !== 'log' && <Card><Eyebrow>{page === 'history' ? 'Recorded sessions' : 'Recent history'}</Eyebrow>
      {(page === 'history' ? history : history.slice(-3)).slice().reverse().map(w =>
        <View key={w.date}><Txt>{w.date}</Txt><Txt muted>{w.sets.map(s => s.weight+' × '+s.reps).join('  /  ')} lb</Txt>
          {page === 'history' && (editing === w.date ? <>
            {loads.map((v,i) => <Field key={i} numeric label={'Set '+(i+1)+' weight (lb)'} value={v}
              onChangeText={text => setLoads(old => old.map((a,j) => j === i ? text : a))}/>)}
            {!!error && <Txt>{error}</Txt>}
            <Button disabled={busy} title={busy ? 'Recalculating…' : 'Save and view estimates'} onPress={save}/>
            <Button secondary disabled={busy} title="Cancel" onPress={() => setEditing('')}/>
          </> : <Button secondary disabled={busy} title="Edit weights" onPress={() => {
            setEditing(w.date); setLoads(w.sets.map(s => String(s.weight))); setError('');
          }}/>)}</View>)}
    </Card>}
    {(logged || replay !== fixture) && <Button secondary disabled={busy} title="Reset demo" onPress={() => {setEditing(''); onReset();}}/>}
    <Button secondary title="Exit demo" onPress={onExit}/>
  </Screen>;
}
