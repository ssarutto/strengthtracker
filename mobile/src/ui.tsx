import React, {useState} from 'react';
import {ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View, Switch} from 'react-native';
import {Picker} from '@react-native-picker/picker';
import {SafeAreaView} from 'react-native-safe-area-context';
import Svg, {Line, Path} from 'react-native-svg';
import {useApp} from './state';

// One palette for the whole instrument interface. All text pairs meet WCAG AA.
const palette = {
  bg: '#080F12', card: '#122126', panel: '#1B3035', text: '#EAF6F5', muted: '#A9C4C7',
  border: '#5F8D93', accent: '#82E9E6', accentHover: '#ACFFFA', signal: '#FFC27A', comparison: '#B7C6FF', danger: '#FF9A8D', ink: '#071719',
};
const mono = Platform.select({ios: 'Menlo', android: 'monospace', default: 'monospace'});
export function useColors() { return palette; }

function HudBackdrop() {
  const c = useColors();
  return <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{pointerEvents: 'none', position: 'absolute', left: 0, right: 0, top: 0, height: 400, overflow: 'hidden'}}>
    <Svg width="100%" height="100%" viewBox="0 0 390 400" preserveAspectRatio="xMidYMin slice">
      {[24, 72, 120, 168, 216, 264, 312, 360].map(x => <Line key={`v${x}`} x1={x} y1="0" x2={x} y2="400" stroke={c.border} strokeWidth=".5" opacity=".16"/>)}
      {[24, 72, 120, 168, 216, 264, 312, 360].map(y => <Line key={`h${y}`} x1="0" y1={y} x2="390" y2={y} stroke={c.border} strokeWidth=".5" opacity=".16"/>)}
      <Path d="M242 0 H390 V118 L338 170 H246 L216 140 V26 Z" stroke={c.comparison} strokeWidth="1" opacity=".22" fill="none"/>
      <Path d="M274 0 H390 V90 L324 156 H266 L232 122 V42 Z" stroke={c.comparison} strokeWidth="1" opacity=".13" fill="none"/>
      <Path d="M304 0 H390 V60 L310 140 H280 L250 110 V68 Z" stroke={c.comparison} strokeWidth="1" opacity=".11" fill="none"/>
      {[0, 1, 2, 3, 4].map(i => <Line key={`vent${i}`} x1={310 + i * 16} y1="218" x2={294 + i * 16} y2="234" stroke={c.signal} strokeWidth="2" opacity=".27"/>)}
      <Path d="M0 312 H44 L60 296 M330 264 H390" stroke={c.accent} strokeWidth="1" opacity=".25" fill="none"/>
    </Svg>
  </View>;
}

export function Txt({children, muted = false, large = false}: {children: React.ReactNode; muted?: boolean; large?: boolean}) {
  const c = useColors();
  return <Text selectable style={{color: muted ? c.muted : c.text, fontSize: large ? 25 : 15, lineHeight: large ? 32 : 23, fontWeight: large ? '700' : '400', letterSpacing: large ? .2 : 0}}>{children}</Text>;
}
export function Eyebrow({children}: {children: React.ReactNode}) {
  const c = useColors();
  return <Text style={{color: c.accent, fontSize: 11, lineHeight: 16, fontWeight: '700', letterSpacing: 1.5, textTransform: 'uppercase', fontFamily: mono}}>{children}</Text>;
}
export function PageIntro({index, title, description}: {index: string; title: string; description?: string}) {
  const c = useColors();
  return <View style={{gap: 8, paddingVertical: 8, paddingLeft: 16, borderLeftWidth: 2, borderLeftColor: c.signal}}><View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}><Eyebrow>StrengthTracker / {index}</Eyebrow><View style={{height: 1, flex: 1, backgroundColor: c.border}}/></View><Text style={{color: c.text, fontSize: 32, lineHeight: 39, fontWeight: '800', letterSpacing: -.5}}>{title}</Text>{description && <Txt muted>{description}</Txt>}</View>;
}
export function SectionHeader({index, title, detail}: {index: string; title: string; detail?: string}) {
  const c = useColors();
  return <View style={{gap: 8, marginTop: 16, marginBottom: 8}}><View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}><View style={{minWidth: 32, minHeight: 32, borderColor: c.signal, borderWidth: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: c.card}}><Text style={{color: c.signal, fontSize: 12, fontWeight: '800', fontFamily: mono}}>{index}</Text></View><View style={{height: 1, flex: 1, backgroundColor: c.border}}/><View style={{width: 4, height: 4, backgroundColor: c.signal}}/></View><Text style={{color: c.text, fontSize: 22, lineHeight: 29, fontWeight: '700', letterSpacing: .3}}>{title}</Text>{detail && <Txt muted>{detail}</Txt>}</View>;
}
export function Screen({children}: {children: React.ReactNode}) {
  const c = useColors();
  return <SafeAreaView edges={['left', 'right']} style={{flex: 1, backgroundColor: c.bg}}><HudBackdrop/><KeyboardAvoidingView style={{flex: 1}} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={90}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding: 16, gap: 16, maxWidth: 1000, width: '100%', alignSelf: 'center', paddingBottom: 72}}><View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{height: 8, width: 64, flexDirection: 'row', gap: 4, marginBottom: 8}}><View style={{width: 32, backgroundColor: c.accent}}/><View style={{width: 16, backgroundColor: c.signal}}/><View style={{width: 8, backgroundColor: c.border}}/></View>{children}</ScrollView></KeyboardAvoidingView></SafeAreaView>;
}
export function Card({children, accent = false}: {children: React.ReactNode; accent?: boolean}) {
  const c = useColors();
  return <View style={{backgroundColor: c.card, borderColor: accent ? c.accent : c.border, borderWidth: 1, borderRadius: 2, padding: 16, gap: 12, overflow: 'hidden'}}><View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{pointerEvents: 'none', position: 'absolute', left: 0, top: 0, width: 24, height: 3, backgroundColor: accent ? c.accent : c.signal}}/><View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{pointerEvents: 'none', position: 'absolute', right: 0, top: 0, width: 24, height: 3, backgroundColor: accent ? c.accent : c.border}}/><View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{pointerEvents: 'none', position: 'absolute', right: 0, bottom: 0, width: 12, height: 12, borderRightWidth: 2, borderBottomWidth: 2, borderColor: accent ? c.accent : c.signal}}/>{children}</View>;
}
export function Button({title, onPress, disabled = false, secondary = false, danger = false}: {title: string; onPress: () => void; disabled?: boolean; secondary?: boolean; danger?: boolean}) {
  const c = useColors();
  const [focused, setFocused] = useState(false), [hovered, setHovered] = useState(false);
  const foreground = danger ? c.danger : secondary ? c.accent : c.ink;
  return <Pressable accessibilityRole="button" accessibilityLabel={title} accessibilityState={{disabled}} disabled={disabled} onPress={onPress} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} onHoverIn={() => setHovered(true)} onHoverOut={() => setHovered(false)} style={({pressed}) => ({minHeight: 48, borderRadius: 4, paddingHorizontal: 16, paddingVertical: 12, borderWidth: focused ? 2 : 1, borderColor: danger ? c.danger : c.accent, backgroundColor: secondary || danger ? (pressed || hovered ? c.panel : c.card) : pressed ? c.text : hovered ? c.accentHover : c.accent, opacity: disabled ? .48 : 1, justifyContent: 'center', outlineStyle: focused && Platform.OS === 'web' ? 'solid' : undefined, outlineColor: c.signal, outlineWidth: focused && Platform.OS === 'web' ? 2 : undefined, outlineOffset: focused && Platform.OS === 'web' ? 2 : undefined})}><Text style={{fontSize: 13, fontWeight: '800', letterSpacing: .8, textAlign: 'center', color: foreground}}>{title}</Text></Pressable>;
}
export function Field({label, value, onChangeText, numeric = false, secure = false, multiline = false, placeholder}: {label: string; value: string; onChangeText: (s: string) => void; numeric?: boolean; secure?: boolean; multiline?: boolean; placeholder?: string}) {
  const c = useColors();
  const [focused, setFocused] = useState(false);
  return <View style={{gap: 8, flexGrow: 1, flexShrink: 1, minWidth: 0}}><Text style={{color: c.muted, fontSize: 12, fontWeight: '700', letterSpacing: .6}}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} secureTextEntry={secure} multiline={multiline} autoCapitalize="none" autoCorrect={false} keyboardType={numeric ? 'decimal-pad' : 'default'} placeholder={placeholder} placeholderTextColor={c.muted} selectionColor={c.accent} style={{borderColor: focused ? c.accent : c.border, borderWidth: focused ? 2 : 1, borderRadius: 4, padding: 12, minHeight: 48, minWidth: 0, width: '100%', color: c.text, backgroundColor: c.bg, fontSize: 16, outlineStyle: focused && Platform.OS === 'web' ? 'solid' : undefined, outlineColor: c.signal, outlineWidth: focused && Platform.OS === 'web' ? 2 : undefined, outlineOffset: focused && Platform.OS === 'web' ? 2 : undefined}} /></View>;
}
export function Choice({label, value, options, onChange}: {label: string; value: string; options: {label: string; value: string}[]; onChange: (s: string) => void}) {
  const c = useColors();
  const [focused, setFocused] = useState(false);
  return <View style={{gap: 8}}><Text style={{color: c.muted, fontSize: 12, fontWeight: '700', letterSpacing: .6}}>{label}</Text><View style={{borderColor: focused ? c.accent : c.border, borderWidth: focused ? 2 : 1, borderRadius: 4, overflow: 'hidden'}}><Picker accessibilityLabel={label} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} selectedValue={value} onValueChange={v => onChange(String(v))} style={{color: c.text, backgroundColor: c.bg, minHeight: 48}} dropdownIconColor={c.accent}>{options.map(o => <Picker.Item key={o.value} label={o.label} value={o.value} color={Platform.OS === 'android' ? undefined : c.text}/>)}</Picker></View></View>;
}
export function Toggle({label, value, onChange}: {label: string; value: boolean; onChange: (v: boolean) => void}) {
  const c = useColors();
  const [focused, setFocused] = useState(false);
  return <View style={{flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 48}}><View style={{flex: 1}}><Txt>{label}</Txt></View><View style={{borderWidth: focused ? 2 : 0, borderColor: c.signal, borderRadius: 8, padding: focused ? 2 : 4}}><Switch accessibilityLabel={label} value={value} onValueChange={onChange} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} hitSlop={12} trackColor={{false: c.border, true: c.accent}} thumbColor={value ? c.ink : c.text}/></View></View>;
}
export function ErrorBox({message}: {message?: string}) {
  const c = useColors(); return message ? <Text accessibilityRole="alert" selectable style={{color: c.danger, backgroundColor: c.card, borderLeftColor: c.danger, borderLeftWidth: 3, padding: 12, lineHeight: 22}}>{message}</Text> : null;
}
export function Busy({label = 'Loading…'}: {label?: string}) { const c = useColors(); return <View style={{flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 48}}><ActivityIndicator color={c.accent}/><Txt muted>{label}</Txt></View>; }
export function LiftChoice() {
  const {lifts, liftId, setLiftId} = useApp();
  return lifts.length ? <Choice label="ACTIVE LIFT" value={String(liftId)} onChange={v => setLiftId(Number(v))} options={lifts.map(l => ({value: String(l.id), label: l.name}))}/> : <Txt muted>No lifts yet. Add one in the Log tab.</Txt>;
}
export function useTask() {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const run = async (fn: () => Promise<void>) => { if (busy) return; setBusy(true); setError(''); try { await fn(); } catch(e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); } };
  return {busy, error, setError, run};
}
