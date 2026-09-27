import React, {useState} from 'react';
import {ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, Switch, useColorScheme} from 'react-native';
import {Picker} from '@react-native-picker/picker';
import {SafeAreaView} from 'react-native-safe-area-context';
import {useApp} from './state';

export function useColors() {
  const dark = useColorScheme() === 'dark';
  return dark ? {bg: '#101b23', card: '#1a2a35', text: '#edf4f7', muted: '#a8bac5', border: '#38505f', accent: '#83d8b6', danger: '#ffb3aa'} :
    {bg: '#f2f5f4', card: '#ffffff', text: '#16313c', muted: '#536c78', border: '#cbd8dc', accent: '#18674f', danger: '#a42626'};
}
export function Txt({children, muted = false, large = false}: {children: React.ReactNode; muted?: boolean; large?: boolean}) {
  const c = useColors(); return <Text selectable style={{color: muted ? c.muted : c.text, fontSize: large ? 26 : 15, lineHeight: large ? 34 : 22, fontWeight: large ? '700' : '400'}}>{children}</Text>;
}
export function Screen({children}: {children: React.ReactNode}) {
  const c = useColors();
  return <SafeAreaView edges={['left', 'right']} style={{flex: 1, backgroundColor: c.bg}}><KeyboardAvoidingView style={{flex: 1}} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={90}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding: 18, gap: 16, maxWidth: 1000, width: '100%', alignSelf: 'center', paddingBottom: 60}}>{children}</ScrollView></KeyboardAvoidingView></SafeAreaView>;
}
export function Card({children}: {children: React.ReactNode}) {
  const c = useColors(); return <View style={{backgroundColor: c.card, borderColor: c.border, borderWidth: 1, borderRadius: 18, padding: 16, gap: 12}}>{children}</View>;
}
export function Button({title, onPress, disabled = false, secondary = false, danger = false}: {title: string; onPress: () => void; disabled?: boolean; secondary?: boolean; danger?: boolean}) {
  const c = useColors();
  return <Pressable accessibilityRole="button" accessibilityLabel={title} disabled={disabled} onPress={onPress} style={({pressed}) => ({minHeight: 46, borderRadius: 12, paddingHorizontal: 16, paddingVertical: 12, borderWidth: 1, borderColor: danger ? c.danger : c.accent, backgroundColor: secondary || danger ? c.card : c.accent, opacity: disabled ? .45 : pressed ? .7 : 1, justifyContent: 'center'})}><Text style={{fontSize: 15, fontWeight: '600', textAlign: 'center', color: danger ? c.danger : secondary ? c.accent : c.bg}}>{title}</Text></Pressable>;
}
export function Field({label, value, onChangeText, numeric = false, secure = false, multiline = false, placeholder}: {label: string; value: string; onChangeText: (s: string) => void; numeric?: boolean; secure?: boolean; multiline?: boolean; placeholder?: string}) {
  const c = useColors();
  return <View style={{gap: 5, flexGrow: 1}}><Txt muted>{label}</Txt><TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText} secureTextEntry={secure} multiline={multiline} autoCapitalize="none" autoCorrect={false} keyboardType={numeric ? 'decimal-pad' : 'default'} placeholder={placeholder} placeholderTextColor={c.muted} style={{borderColor: c.border, borderWidth: 1, borderRadius: 10, padding: 12, minHeight: 46, color: c.text, backgroundColor: c.card, fontSize: 16}} /></View>;
}
export function Choice({label, value, options, onChange}: {label: string; value: string; options: {label: string; value: string}[]; onChange: (s: string) => void}) {
  const c = useColors();
  return <View style={{gap: 4}}><Txt muted>{label}</Txt><View style={{borderColor: c.border, borderWidth: 1, borderRadius: 10, overflow: 'hidden'}}><Picker accessibilityLabel={label} selectedValue={value} onValueChange={v => onChange(String(v))} style={{color: c.text, backgroundColor: c.card}} dropdownIconColor={c.text}>{options.map(o => <Picker.Item key={o.value} label={o.label} value={o.value} color={Platform.OS === 'android' ? undefined : c.text}/>)}</Picker></View></View>;
}
export function Toggle({label, value, onChange}: {label: string; value: boolean; onChange: (v: boolean) => void}) {
  return <View style={{flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12}}><View style={{flex: 1}}><Txt>{label}</Txt></View><Switch accessibilityLabel={label} value={value} onValueChange={onChange}/></View>;
}
export function ErrorBox({message}: {message?: string}) {
  const c = useColors(); return message ? <Text accessibilityRole="alert" selectable style={{color: c.danger, lineHeight: 22}}>{message}</Text> : null;
}
export function Busy({label = 'loading…'}: {label?: string}) { return <View style={{gap: 8}}><ActivityIndicator/><Txt muted>{label}</Txt></View>; }
export function LiftChoice() {
  const {lifts, liftId, setLiftId} = useApp();
  return lifts.length ? <Choice label="lift" value={String(liftId)} onChange={v => setLiftId(Number(v))} options={lifts.map(l => ({value: String(l.id), label: l.name}))}/> : <Txt muted>no lifts yet. add one in the log tab.</Txt>;
}
export function useTask() {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const run = async (fn: () => Promise<void>) => { if (busy) return; setBusy(true); setError(''); try { await fn(); } catch(e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); } };
  return {busy, error, setError, run};
}
