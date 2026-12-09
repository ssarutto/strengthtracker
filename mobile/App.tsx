import React from 'react';
import {Platform, View, useWindowDimensions} from 'react-native';
import {NavigationContainer, DarkTheme} from '@react-navigation/native';
import {createBottomTabNavigator, type BottomTabBarButtonProps} from '@react-navigation/bottom-tabs';
import {PlatformPressable} from '@react-navigation/elements';
import {createNativeStackNavigator} from '@react-navigation/native-stack';
import {SafeAreaProvider} from 'react-native-safe-area-context';
import {StatusBar} from 'expo-status-bar';
import Svg, {Circle, Path, Rect} from 'react-native-svg';
import {AppProvider, useApp} from './src/state';
import {Screen, Busy, ErrorBox, Button, useColors} from './src/ui';
import AuthScreen from './src/screens/AuthScreen';
import DemoScreen from './src/screens/DemoScreen';
import demoFixture from './src/demo.json';
import DashboardScreen from './src/screens/DashboardScreen';
import LogScreen from './src/screens/LogScreen';
import HistoryScreen from './src/screens/HistoryScreen';
import ImportScreen from './src/screens/ImportScreen';
import CalibrationScreen from './src/screens/CalibrationScreen';
import SettingsScreen from './src/screens/SettingsScreen';
const Tabs = createBottomTabNavigator(), Stack = createNativeStackNavigator();
const labels: Record<string, string> = {overview: 'Overview', log: 'Log', history: 'History', import: 'Import', model: 'Model', settings: 'Settings'};
const shortLabels: Record<string, string> = {overview: 'Home', log: 'Log', history: 'Past', import: 'Import', model: 'Model', settings: 'More'};
function TabGlyph({name, color, focused}: {name: string; color: string; focused: boolean}) {
  return <View style={{width: 24, height: 24, alignItems: 'center', justifyContent: 'flex-end'}}><View style={{position: 'absolute', top: 0, width: focused ? 16 : 6, height: 2, backgroundColor: color, opacity: focused ? 1 : .55}}/><Svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
    {name === 'overview' && <><Path d="M2 17h4l3-8 4 11 3-7h6"/><Path d="M2 4h20" opacity={.45}/></>}
    {name === 'log' && <><Rect x="3" y="3" width="18" height="18" rx="1"/><Path d="M12 7v10M7 12h10"/></>}
    {name === 'history' && <><Path d="M5 5h14M5 10h14M5 15h14M5 20h9"/><Path d="M2 5h0M2 10h0M2 15h0"/></>}
    {name === 'import' && <><Path d="M12 2v13m-4-4 4 4 4-4M4 17v4h16v-4"/><Path d="M4 4h4M16 4h4" opacity={.5}/></>}
    {name === 'model' && <><Path d="M2 15c3 0 3-9 6-9s3 12 6 12 3-9 8-9"/><Path d="M2 21h20" opacity={.5}/></>}
    {name === 'settings' && <><Circle cx="12" cy="12" r="5"/><Circle cx="12" cy="12" r="1.5"/><Path d="M12 1v3m0 16v3M1 12h3m16 0h3M4.2 4.2l2.1 2.1m11.4 11.4 2.1 2.1M19.8 4.2l-2.1 2.1M6.3 17.7l-2.1 2.1"/></>}
  </Svg></View>;
}
function FocusTabButton(props: BottomTabBarButtonProps) {
  const c = useColors();
  const [focused, setFocused] = React.useState(false);
  return <PlatformPressable {...props} onFocus={event => {setFocused(true); props.onFocus?.(event);}} onBlur={event => {setFocused(false); props.onBlur?.(event);}} style={[props.style, {borderWidth: focused ? 2 : 0, borderColor: c.signal, outlineStyle: focused && Platform.OS === 'web' ? 'solid' : undefined, outlineColor: c.signal, outlineWidth: focused && Platform.OS === 'web' ? 2 : undefined, outlineOffset: focused && Platform.OS === 'web' ? -2 : undefined}]}/>;
}
function TabLayout({children}: {children: React.ReactNode}) {
  const c = useColors(), {width} = useWindowDimensions();
  const desktop = Platform.OS === 'web' && width >= 900;
  return <Tabs.Navigator screenOptions={({route}) => ({tabBarActiveTintColor: c.accent, tabBarInactiveTintColor: c.muted,
    tabBarPosition: desktop ? 'left' : 'bottom', tabBarVariant: desktop ? 'material' : 'uikit',
    tabBarStyle: {backgroundColor: c.card, borderTopColor: c.accent, borderRightColor: c.border, borderTopWidth: 2, ...(desktop ? {width: 208, paddingTop: 12} : {height: 76, paddingTop: 4, paddingBottom: 4})},
    headerStyle: {backgroundColor: c.bg}, headerTintColor: c.text, headerTitleStyle: {fontWeight: '700', letterSpacing: 1.5, textTransform: 'uppercase', fontSize: 13},
    title: labels[route.name], tabBarLabel: shortLabels[route.name], tabBarAccessibilityLabel: `${labels[route.name]} tab`,
    tabBarButton: props => <FocusTabButton {...props}/>,
    tabBarIcon: ({color, focused}) => <TabGlyph name={route.name} color={color} focused={focused}/>,
    tabBarIconStyle: {marginBottom: 2},
    tabBarLabelStyle: {fontSize: desktop ? 12 : width < 360 ? 9 : 10, lineHeight: desktop ? 16 : width < 360 ? 12 : 13, marginTop: desktop ? 4 : 5, fontWeight: '700', letterSpacing: desktop ? .5 : 0, textTransform: 'uppercase'}})}>
    {children}
  </Tabs.Navigator>;
}
function MainTabs() {
  return <TabLayout>
    <Tabs.Screen name="overview" component={DashboardScreen}/><Tabs.Screen name="log" component={LogScreen}/>
    <Tabs.Screen name="history" component={HistoryScreen}/><Tabs.Screen name="import" component={ImportScreen}/>
    <Tabs.Screen name="model" component={CalibrationScreen}/><Tabs.Screen name="settings" component={SettingsScreen}/>
  </TabLayout>;
}
function DemoTabs({onExit}: {onExit: () => void}) {
  const [replay, setReplay] = React.useState(demoFixture);
  const [logged, setLogged] = React.useState(false);
  const [scheme, setScheme] = React.useState(0);
  return <TabLayout>
    {(['overview', 'log', 'history'] as const).map(name =>
      <Tabs.Screen key={name} name={name}>{({navigation}) =>
        <DemoScreen page={name} replay={replay} logged={logged} scheme={scheme} setScheme={setScheme}
          onSave={(updated) => {setReplay(updated); navigation.navigate('overview');}}
          onLog={() => {setLogged(true); navigation.navigate('overview');}}
          onReset={() => {setReplay(demoFixture); setLogged(false); setScheme(0); navigation.navigate('overview');}}
          onExit={onExit}/>
      }</Tabs.Screen>)}
  </TabLayout>;
}
function Root() {
  const {user, starting, startError, retry} = useApp(), colors = useColors();
  const [demo, setDemo] = React.useState(() => Platform.OS === 'web' &&
    typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('demo') === '1');
  if (!demo && starting) return <Screen><Busy label="restoring session…"/></Screen>;
  if (!demo && !user && startError) return <Screen><ErrorBox message={startError}/><Button title="Retry connection" onPress={retry}/><Button title="Demo Mode" onPress={() => setDemo(true)}/></Screen>;
  const base = DarkTheme;
  return <NavigationContainer theme={{...base, colors: {...base.colors, background: colors.bg, card: colors.card, text: colors.text, primary: colors.accent, border: colors.border}}}>
    {demo ? <DemoTabs onExit={() => setDemo(false)}/> : <Stack.Navigator key={user?.id || 'anonymous'}>{user ? <><Stack.Screen name="main" component={MainTabs} options={{headerShown: false}}/><Stack.Screen name="edit" component={LogScreen} options={{title: 'Edit session'}}/></> : <Stack.Screen name="auth" options={{headerShown: false}}>{() => <AuthScreen onDemo={() => setDemo(true)}/>}</Stack.Screen>}</Stack.Navigator>}
  </NavigationContainer>;
}
export default function App() {
  return <SafeAreaProvider><AppProvider><StatusBar style="light"/><Root/></AppProvider></SafeAreaProvider>;
}
