import React from 'react';
import {Platform, Text, View, useWindowDimensions} from 'react-native';
import {NavigationContainer, DarkTheme} from '@react-navigation/native';
import {createBottomTabNavigator} from '@react-navigation/bottom-tabs';
import {createNativeStackNavigator} from '@react-navigation/native-stack';
import {SafeAreaProvider} from 'react-native-safe-area-context';
import {StatusBar} from 'expo-status-bar';
import {AppProvider, useApp} from './src/state';
import {Screen, Busy, ErrorBox, Button, useColors} from './src/ui';
import AuthScreen from './src/screens/AuthScreen';
import DashboardScreen from './src/screens/DashboardScreen';
import LogScreen from './src/screens/LogScreen';
import HistoryScreen from './src/screens/HistoryScreen';
import ImportScreen from './src/screens/ImportScreen';
import CalibrationScreen from './src/screens/CalibrationScreen';
import SettingsScreen from './src/screens/SettingsScreen';
const Tabs = createBottomTabNavigator(), Stack = createNativeStackNavigator();
const icons: Record<string, string> = {overview: '⌁', log: '+', history: '≡', import: '⇣', model: '∿', settings: '⚙'};
const labels: Record<string, string> = {overview: 'Overview', log: 'Log', history: 'History', import: 'Import', model: 'Model', settings: 'Settings'};
function MainTabs() {
  const c = useColors(), {width} = useWindowDimensions();
  const desktop = Platform.OS === 'web' && width >= 900;
  return <Tabs.Navigator screenOptions={({route}) => ({tabBarActiveTintColor: c.accent, tabBarInactiveTintColor: c.muted,
    tabBarPosition: desktop ? 'left' : 'bottom', tabBarVariant: desktop ? 'material' : 'uikit',
    tabBarStyle: {backgroundColor: c.card, borderTopColor: c.border, borderRightColor: c.border, borderTopWidth: 1, ...(desktop ? {width: 208, paddingTop: 12} : {height: 72, paddingTop: 6})},
    headerStyle: {backgroundColor: c.bg}, headerTintColor: c.text, headerTitleStyle: {fontWeight: '700', letterSpacing: 1.5, textTransform: 'uppercase', fontSize: 13},
    title: labels[route.name], tabBarLabel: labels[route.name],
    tabBarIcon: ({color, focused}) => <View style={{minWidth: 30, alignItems: 'center', borderBottomWidth: focused ? 2 : 0, borderBottomColor: c.accent, paddingBottom: 2}}><Text style={{color, fontSize: 23, fontWeight: '600'}}>{icons[route.name]}</Text></View>,
    tabBarLabelStyle: {fontSize: desktop ? 12 : 10, fontWeight: '700', letterSpacing: .5, textTransform: 'uppercase'}})}>
    <Tabs.Screen name="overview" component={DashboardScreen}/><Tabs.Screen name="log" component={LogScreen}/>
    <Tabs.Screen name="history" component={HistoryScreen}/><Tabs.Screen name="import" component={ImportScreen}/>
    <Tabs.Screen name="model" component={CalibrationScreen}/><Tabs.Screen name="settings" component={SettingsScreen}/>
  </Tabs.Navigator>;
}
function Root() {
  const {user, starting, startError, retry} = useApp(), colors = useColors();
  if (starting) return <Screen><Busy label="restoring session…"/></Screen>;
  if (!user && startError) return <Screen><ErrorBox message={startError}/><Button title="retry connection" onPress={retry}/></Screen>;
  const base = DarkTheme;
  return <NavigationContainer theme={{...base, colors: {...base.colors, background: colors.bg, card: colors.card, text: colors.text, primary: colors.accent, border: colors.border}}}>
    <Stack.Navigator key={user?.id || 'anonymous'}>{user ? <><Stack.Screen name="main" component={MainTabs} options={{headerShown: false}}/><Stack.Screen name="edit" component={LogScreen} options={{title: 'Edit session'}}/></> : <Stack.Screen name="auth" component={AuthScreen} options={{headerShown: false}}/>}</Stack.Navigator>
  </NavigationContainer>;
}
export default function App() {
  return <SafeAreaProvider><AppProvider><StatusBar style="light"/><Root/></AppProvider></SafeAreaProvider>;
}
