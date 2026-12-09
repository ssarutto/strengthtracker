import React, {useState} from 'react';
import {View} from 'react-native';
import fixture from '../demo.json';
import {Screen, Card, Txt, Eyebrow, Button, PageIntro, useColors} from '../ui';
import {Chart} from '../charts';

export default function DemoScreen({onExit}: {onExit: () => void}) {
  const [page, setPage] = useState<'Home' | 'Log' | 'Past'>('Home');
  const [logged, setLogged] = useState(false);
  const [scheme, setScheme] = useState(0);
  const history = fixture.sessions.slice(0, logged ? undefined : -1);
  const snapshot = fixture.snapshots[logged ? 1 : 0];
  const forecast = snapshot.predictions[scheme];
  const next = fixture.sessions[fixture.sessions.length - 1];
  const work = forecast.prescription;
  const colors = useColors();
  return <Screen>
    <Eyebrow>Synthetic bench press · Demo Mode</Eyebrow>
    <View style={{flexDirection: 'row', gap: 8, flexWrap: 'wrap'}}>
      {(['Home', 'Log', 'Past'] as const).map(tab =>
        <Button key={tab} title={tab} secondary={tab !== page} onPress={() => setPage(tab)}/>)}
    </View>
    {page === 'Home' && <>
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
    {page === 'Log' && <>
      <PageIntro index="02" title="Log Session"/>
      <Card><Eyebrow>Sample session · {next.date}</Eyebrow>
        {next.sets.map((s,i) => <Txt key={i}>Set {i+1} · {s.weight} lb × {s.reps} · {s.rir} RIR</Txt>)}
        <Button disabled={logged} title={logged ? 'Sample session logged' : 'Log sample session'} onPress={() => {setLogged(true); setPage('Home');}}/>
      </Card>
    </>}
    {page === 'Past' && <PageIntro index="03" title="Session History" description="Review your logged work and adjust past entries."/>}
    {page !== 'Log' && <Card><Eyebrow>{page === 'Past' ? 'Synthetic session history' : 'Recent history'}</Eyebrow>
      {(page === 'Past' ? history : history.slice(-3)).slice().reverse().map(w =>
        <View key={w.date}><Txt>{w.date}</Txt><Txt muted>{w.sets.map(s => s.weight+' × '+s.reps).join('  /  ')} lb</Txt></View>)}
    </Card>}
    {logged && <Button secondary title="Reset demo" onPress={() => {setLogged(false); setScheme(0); setPage('Home');}}/>}
    <Button secondary title="Exit demo" onPress={onExit}/>
  </Screen>;
}
