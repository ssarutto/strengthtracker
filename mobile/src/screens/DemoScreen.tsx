import React from 'react';
import {View} from 'react-native';
import fixture from '../demo.json';
import {Screen, Card, Txt, Eyebrow, Button, PageIntro, useColors} from '../ui';
import {Chart} from '../charts';

type Props = {
  page: 'overview' | 'log' | 'history';
  logged: boolean;
  scheme: number;
  setScheme: (scheme: number) => void;
  onLog: () => void;
  onReset: () => void;
  onExit: () => void;
};
export default function DemoScreen({page, logged, scheme, setScheme, onLog, onReset, onExit}: Props) {
  const history = fixture.sessions.slice(0, logged ? undefined : -1);
  const snapshot = fixture.snapshots[logged ? 1 : 0];
  const forecast = snapshot.predictions[scheme];
  const next = fixture.sessions[fixture.sessions.length - 1];
  const work = forecast.prescription;
  const colors = useColors();
  return <Screen>
    <Eyebrow>Bench press · Demo Mode</Eyebrow>
    {page === 'overview' && <>
      <PageIntro index="01" title="Strength Overview"/>
      <Card accent><Eyebrow>Next session · {snapshot.date}</Eyebrow>
        <Txt large>{Math.round(work.weight_lb / 5) * 5} lb · {work.sets} × {work.reps}</Txt>
        <Txt>Target {work.rir} reps in reserve</Txt>
        <Button secondary title={scheme === 0 ? 'Try 3 × 8' : 'Try 3 × 5'} onPress={() => setScheme(1-scheme)}/>
      </Card>
      <Card><Eyebrow>Forecast capacity</Eyebrow><Txt large>{Math.round(forecast.mean)} lb</Txt>
        <Txt>95% predictive interval: {Math.round(forecast.low)}–{Math.round(forecast.high)} lb</Txt>
        <Txt muted>Expected session-average capacity for this scheme. The interval includes measurement noise.</Txt>
        <Chart rows={snapshot.chart} unit="lb" lines={[
          {key: 'observed', label: 'Observed capacity', color: colors.signal},
          {key: 'fresh', label: 'Filtered fresh strength', color: colors.accent},
        ]}/>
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
        <View key={w.date}><Txt>{w.date}</Txt><Txt muted>{w.sets.map(s => s.weight+' × '+s.reps).join('  /  ')} lb</Txt></View>)}
    </Card>}
    {logged && <Button secondary title="Reset demo" onPress={onReset}/>}
    <Button secondary title="Exit demo" onPress={onExit}/>
  </Screen>;
}
