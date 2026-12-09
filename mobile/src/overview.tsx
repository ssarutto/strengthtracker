import React from 'react';
import {Text, View} from 'react-native';
import type {Overview} from './types';
import {Card, Txt, Eyebrow, SectionHeader, useColors} from './ui';
import {Chart} from './charts';

function PredictiveRange({low, mean, high, format}: {low: number; mean: number; high: number; format: (value: number) => string}) {
  const c = useColors();
  const position = high > low ? Math.max(0, Math.min(100, (mean - low) / (high - low) * 100)) : 50;
  return <View accessible accessibilityRole="image" accessibilityLabel={`Predictive range ${format(low)} to ${format(high)}; point estimate ${format(mean)}`} style={{gap: 8, paddingVertical: 8}}>
    <View style={{flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8}}><Eyebrow>Predictive range</Eyebrow><View style={{flexDirection: 'row', alignItems: 'center', gap: 4}}><View style={{width: 3, height: 12, backgroundColor: c.accent}}/><Text style={{color: c.muted, fontSize: 11}}>Point estimate</Text></View></View>
    <View style={{height: 24, justifyContent: 'center'}}><View style={{height: 6, backgroundColor: c.panel, borderColor: c.border, borderWidth: 1}}/><View style={{position: 'absolute', left: 0, right: 0, top: 9, height: 6, backgroundColor: c.comparison, opacity: .55}}/><View style={{position: 'absolute', left: `${position}%`, top: 2, width: 3, height: 20, backgroundColor: c.accent}}/></View>
    <View style={{flexDirection: 'row', justifyContent: 'space-between', gap: 8}}><Text style={{color: c.text, fontSize: 12, fontVariant: ['tabular-nums']}}>{format(low)}</Text><Text style={{color: c.text, fontSize: 12, fontVariant: ['tabular-nums']}}>{format(high)}</Text></View>
  </View>;
}

export function OverviewHeading() {
  const c = useColors();
  return (
    <View style={{gap: 8, paddingVertical: 8, paddingLeft: 16, borderLeftWidth: 2, borderLeftColor: c.accent}}><View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}><Eyebrow>StrengthTracker / 01</Eyebrow><View style={{height: 1, flex: 1, backgroundColor: c.border}}/></View><Text style={{color: c.text, fontSize: 34, lineHeight: 40, fontWeight: '800', letterSpacing: -.5}}>Strength Overview</Text></View>
  );
}

type SignalData = Pick<Overview, 'current' | 'sessions' | 'note' | 'records' | 'records_total'> & {gain: number[] | null};
export function OverviewSignals({data, rows, unit, fmt}: {data: SignalData; rows: Record<string, any>[]; unit: 'kg' | 'lb'; fmt: (value: number) => string}) {
  const c = useColors();
  return <>
      <Card accent><Eyebrow>Current estimate / {data.sessions} sessions</Eyebrow>
        {data.current ? <><View style={{flexDirection: 'row', flexWrap: 'wrap', gap: 16}}>
          <View style={{flex: 1, minWidth: 190, gap: 8}}><Txt muted>Available capacity</Txt><View style={{width: 48, height: 3, backgroundColor: c.accent}}/><Text style={{color: c.accent, fontSize: 38, lineHeight: 46, fontWeight: '800', fontVariant: ['tabular-nums']}}>{fmt(data.current.mean)}</Text><Txt muted>Estimate for performance now</Txt></View>
          <View style={{flex: 1, minWidth: 170, gap: 8}}><Txt muted>Fresh capacity</Txt><View style={{width: 48, height: 3, backgroundColor: c.comparison}}/><Text style={{color: c.text, fontSize: 28, lineHeight: 36, fontWeight: '700', fontVariant: ['tabular-nums']}}>{fmt(data.current.fresh)}</Text><Txt muted>Latent strength estimate</Txt></View></View>
          <View style={{height: 1, backgroundColor: c.border, marginVertical: 4}}/><PredictiveRange low={data.current.low} mean={data.current.mean} high={data.current.high} format={fmt}/>
          {data.gain && <Txt muted>Retrospective fresh change: {fmt(data.gain[0])} ± {fmt(data.gain[1])} (95%)</Txt>}</> : <Txt>Log a work set with known RIR ≤ 4 and reps + RIR ≤ 10 to initialize the model. Other sets still count toward workload.</Txt>}
        <Txt muted>{data.note}</Txt></Card>
      {data.records.length > 0 && <><SectionHeader index="02" title="Performance signals" detail="Observed work and model estimates over time."/>
        <Card><Eyebrow>Capacity / {unit}</Eyebrow><Chart rows={rows} unit={unit} lines={[{key: 'observed', label: 'Observed', color: c.signal}, {key: 'fresh', label: 'Filtered fresh', color: c.accent}, {key: 'smoothed_fresh', label: 'Retrospective fresh', color: c.comparison}]}/><Txt muted>Showing {data.records.length} of {data.records_total} modeled sessions. Retrospective estimates use later observations; filtered estimates do not.</Txt></Card>
        <View style={{flexDirection: 'row', flexWrap: 'wrap', gap: 16}}><View style={{flex: 1, minWidth: 240}}><Card><Eyebrow>Signed fatigue offset / {unit}</Eyebrow><Chart rows={rows} unit={unit} lines={[{key: 'fatigue_post', label: 'Fatigue offset', color: c.signal}]}/></Card></View><View style={{flex: 1, minWidth: 240}}><Card><Eyebrow>Session stress</Eyebrow><Chart rows={data.records} lines={[{key: 'dose', label: 'Normalized dose', color: c.accent}]}/></Card></View></View></>}
  </>;
}

export function WorkingLoad({suggested, unit, sets, reps, rir}: {suggested: number; unit: 'lb' | 'kg'; sets: number; reps: number; rir: number}) {
  const c = useColors();
  return <><Text style={{color: c.accent, fontSize: 40, lineHeight: 48, fontWeight: '800', fontVariant: ['tabular-nums']}}>{unit === 'kg' ? suggested.toFixed(1) : suggested.toFixed(0)} {unit}</Text><View style={{flexDirection: 'row', gap: 8}}>{[{label: 'Sets', value: sets}, {label: 'Reps', value: reps}, {label: 'Target RIR', value: rir}].map(item => <View key={item.label} style={{flex: 1, minWidth: 0, padding: 8, borderTopWidth: 2, borderTopColor: c.accent, backgroundColor: c.bg, gap: 4}}><Eyebrow>{item.label}</Eyebrow><Text style={{color: c.text, fontSize: 22, lineHeight: 28, fontWeight: '700', fontVariant: ['tabular-nums']}}>{item.value}</Text></View>)}</View></>;
}
