import React, {useState} from 'react';
import {View} from 'react-native';
import Svg, {Circle, Line, Path, Text as SvgText} from 'react-native-svg';
import {Txt, useColors} from './ui';

export function Chart({rows, lines, unit = '', band}: {rows: Record<string, any>[]; lines: {key: string; label: string; color: string}[]; unit?: string; band?: [string, string]}) {
  const colors = useColors();
  const [containerWidth, setContainerWidth] = useState(300);
  const width = Math.max(200, Math.min(containerWidth, 910)), height = 224, pad = 48;
  const usable = rows.filter(r => Number.isFinite(new Date(r.when).getTime()));
  if (!usable.length) return <Txt muted>no observations yet.</Txt>;
  const keys = [...lines.map(l => l.key), ...(band || [])];
  const values = usable.flatMap(r => keys.map(k => r[k]).filter(v => typeof v === 'number' && Number.isFinite(v)));
  if (!values.length) return <Txt muted>no eligible observations.</Txt>;
  const min = Math.min(...values), max = Math.max(...values), spread = Math.max(1, max - min);
  const lo = min - .1 * spread, hi = max + .1 * spread;
  const times = usable.map(r => new Date(r.when).getTime()), t0 = Math.min(...times), t1 = Math.max(...times);
  const x = (i: number) => pad + (times[i] - t0) / Math.max(1, t1 - t0) * (width - pad - 14);
  const y = (v: number) => height - 30 - (v - lo) / (hi - lo) * (height - 48);
  const path = (key: string) => { let started = false; return usable.map((r, i) => {
    if (typeof r[key] !== 'number' || !Number.isFinite(r[key])) { started = false; return ''; }
    const command = started ? 'L' : 'M'; started = true; return `${command}${x(i)},${y(r[key])}`;
  }).join(' '); };
  const lastPoint = (key: string) => {
    for (let i = usable.length - 1; i >= 0; i--) if (typeof usable[i][key] === 'number' && Number.isFinite(usable[i][key])) return {x: x(i), y: y(usable[i][key])};
    return null;
  };
  let bandPath = '';
  if (band && usable.every(r => Number.isFinite(r[band[0]]) && Number.isFinite(r[band[1]]))) {
    bandPath = usable.map((r, i) => `${i ? 'L' : 'M'}${x(i)},${y(r[band[0]])}`).join(' ') +
      usable.map((r, i) => `L${x(i)},${y(r[band[1]])}`).reverse().join(' ') + 'Z';
  }
  return <View accessible accessibilityRole="image" onLayout={event => setContainerWidth(event.nativeEvent.layout.width)} accessibilityLabel={`${lines.map(l => l.label).join(', ')} chart, ${usable.length} sessions. Values are available in history and exports.`}>
    <Svg width={width} height={height}>
      {[0, .5, 1].map(f => <Line key={`x${f}`} x1={pad + f * (width - pad - 14)} x2={pad + f * (width - pad - 14)} y1={8} y2={height - 30} stroke={colors.border} strokeWidth={1} strokeDasharray="2 6" opacity={.55}/>)}
      {[0, .5, 1].map(f => { const v = lo + f * (hi - lo); return <React.Fragment key={f}><Line x1={pad} x2={width - 8} y1={y(v)} y2={y(v)} stroke={colors.border}/><SvgText x={pad - 5} y={y(v) + 4} textAnchor="end" fontSize={10} fill={colors.muted}>{v.toFixed(hi - lo < .3 ? 2 : hi - lo < 3 ? 1 : 0)}</SvgText></React.Fragment>; })}
      {bandPath ? <Path d={bandPath} fill={colors.accent} opacity={.12}/> : null}
      {lines.map((l, i) => <Path key={l.key} d={path(l.key)} stroke={l.color} strokeWidth={i === 0 ? 3 : 2.5} strokeDasharray={i === 2 ? '7 5' : undefined} fill="none"/>)}
      {lines.map(l => { const point = lastPoint(l.key); return point ? <Circle key={`${l.key}-last`} cx={point.x} cy={point.y} r={4} fill={colors.bg} stroke={l.color} strokeWidth={2}/> : null; })}
      <SvgText x={pad} y={height - 6} fontSize={10} fill={colors.muted}>{new Date(t0).toISOString().slice(0, 10)}</SvgText>
      <SvgText x={width - 10} y={height - 6} textAnchor="end" fontSize={10} fill={colors.muted}>{new Date(t1).toISOString().slice(0, 10)}</SvgText>
    </Svg><View style={{flexDirection: 'row', flexWrap: 'wrap', gap: 16, paddingTop: 8, borderTopWidth: 1, borderTopColor: colors.border}}>{lines.map(line => <View key={line.key} style={{flexDirection: 'row', alignItems: 'center', gap: 8}}><View style={lines.indexOf(line) === 2 ? {width: 20, height: 2, borderTopWidth: 3, borderTopColor: line.color, borderStyle: 'dashed'} : {width: 20, height: 4, backgroundColor: line.color}}/><Txt>{line.label}{unit ? ` (${unit})` : ''}</Txt></View>)}</View>
  </View>;
}
