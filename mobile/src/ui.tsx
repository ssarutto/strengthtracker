import React, {useState} from 'react';
import {ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View, Switch} from 'react-native';
import {Picker} from '@react-native-picker/picker';
import {SafeAreaView} from 'react-native-safe-area-context';
import {useApp} from './state';

// One palette for the whole instrument interface. All text pairs meet WCAG AA.
const palette = {
  bg: '#091315', card: '#142326', panel: '#1B3031', text: '#EAF3EC', muted: '#A9C3B9',
  border: '#5B7E75', accent: '#BAF27C', accentHover: '#D7FFAC', signal: '#F5C876', comparison: '#80C9DC', danger: '#FF9A8D', ink: '#102017',
};
export function useColors() { return palette; }

export function Txt({children, muted = false, large = false}: {children: React.ReactNode; muted?: boolean; large?: boolean}) {
  const c = useColors();
  return <Text selectable style={{color: muted ? c.muted : c.text, fontSize: large ? 25 : 15, lineHeight: large ? 32 : 23, fontWeight: large ? '700' : '400', letterSpacing: large ? .2 : 0}}>{children}</Text>;
}
export function Eyebrow({children}: {children: React.ReactNode}) {
  const c = useColors();
  return <Text style={{color: c.accent, fontSize: 11, lineHeight: 16, fontWeight: '700', letterSpacing: 2, textTransform: 'uppercase'}}>{children}</Text>;
}
export function PageIntro({index, title, description}: {index: string; title: string; description: string}) {
  const c = useColors();
  return <View style={{gap: 8, paddingVertical: 8}}><Eyebrow>StrengthTracker / {index}</Eyebrow><Text style={{color: c.text, fontSize: 32, lineHeight: 39, fontWeight: '800', letterSpacing: -.5}}>{title}</Text><Txt muted>{description}</Txt></View>;
}
export function SectionHeader({index, title, detail}: {index: string; title: string; detail?: string}) {
  const c = useColors();
  return <View style={{gap: 8, marginTop: 16, marginBottom: 8}}><View style={{flexDirection: 'row', alignItems: 'center', gap: 8}}><Text style={{color: c.accent, fontSize: 12, fontWeight: '800', letterSpacing: 1}}>{index}</Text><View style={{height: 1, flex: 1, backgroundColor: c.border}}/></View><Text style={{color: c.text, fontSize: 22, lineHeight: 29, fontWeight: '700', letterSpacing: .3}}>{title}</Text>{detail && <Txt muted>{detail}</Txt>}</View>;
}
export function Screen({children}: {children: React.ReactNode}) {
  const c = useColors();
  return <SafeAreaView edges={['left', 'right']} style={{flex: 1, backgroundColor: c.bg}}><KeyboardAvoidingView style={{flex: 1}} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={90}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding: 16, gap: 16, maxWidth: 1000, width: '100%', alignSelf: 'center', paddingBottom: 72}}><View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{height: 4, width: 48, backgroundColor: c.accent, marginBottom: 8}}/>{children}</ScrollView></KeyboardAvoidingView></SafeAreaView>;
}
export function Card({children, accent = false}: {children: React.ReactNode; accent?: boolean}) {
  const c = useColors();
  return <View style={{backgroundColor: c.card, borderColor: accent ? c.accent : c.border, borderWidth: 1, borderRadius: 6, padding: 16, gap: 12, overflow: 'hidden'}}>{accent && <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{position: 'absolute', right: 0, top: 0, width: 34, height: 4, backgroundColor: c.accent}}/>}{children}</View>;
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
  return <View style={{gap: 8, flexGrow: 1, minWidth: 0}}><Text style={{color: c.muted, fontSize: 12, fontWeight: '700', letterSpacing: .6}}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} secureTextEntry={secure} multiline={multiline} autoCapitalize="none" autoCorrect={false} keyboardType={numeric ? 'decimal-pad' : 'default'} placeholder={placeholder} placeholderTextColor={c.muted} selectionColor={c.accent} style={{borderColor: focused ? c.accent : c.border, borderWidth: focused ? 2 : 1, borderRadius: 4, padding: 12, minHeight: 48, color: c.text, backgroundColor: c.bg, fontSize: 16, outlineStyle: focused && Platform.OS === 'web' ? 'solid' : undefined, outlineColor: c.signal, outlineWidth: focused && Platform.OS === 'web' ? 2 : undefined, outlineOffset: focused && Platform.OS === 'web' ? 2 : undefined}} /></View>;
}
export function Choice({label, value, options, onChange}: {label: string; value: string; options: {label: string; value: string}[]; onChange: (s: string) => void}) {
  const c = useColors();
  const [focused, setFocused] = useState(false);
  return <View style={{gap: 8}}><Text style={{color: c.muted, fontSize: 12, fontWeight: '700', letterSpacing: .6}}>{label}</Text><View style={{borderColor: focused ? c.accent : c.border, borderWidth: focused ? 2 : 1, borderRadius: 4, overflow: 'hidden'}}><Picker accessibilityLabel={label} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} selectedValue={value} onValueChange={v => onChange(String(v))} style={{color: c.text, backgroundColor: c.bg, minHeight: 48}} dropdownIconColor={c.accent}>{options.map(o => <Picker.Item key={o.value} label={o.label} value={o.value} color={Platform.OS === 'android' ? undefined : c.text}/>)}</Picker></View></View>;
}
export function Toggle({label, value, onChange}: {label: string; value: boolean; onChange: (v: boolean) => void}) {
  const c = useColors();
  return <View style={{flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 48}}><View style={{flex: 1}}><Txt>{label}</Txt></View><Switch accessibilityLabel={label} value={value} onValueChange={onChange} trackColor={{false: c.border, true: c.accent}} thumbColor={value ? c.ink : c.text}/></View>;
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
