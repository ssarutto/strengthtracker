import React, {useState} from 'react';
import {Text, View} from 'react-native';
import {authenticate, API_URL} from '../api';
import {useApp} from '../state';
import {User} from '../types';
import {Screen, Card, Txt, Eyebrow, Field, Button, ErrorBox, useColors, useTask} from '../ui';

export default function AuthScreen({onDemo}: {onDemo: () => void}) {
  const registrationOpen = process.env.EXPO_PUBLIC_REGISTRATION_OPEN !== '0';
  const {setUser} = useApp(), task = useTask(), c = useColors();
  const [mode, setMode] = useState<'login' | 'register' | 'recover'>('login');
  const [username, setUsername] = useState(''), [password, setPassword] = useState(''), [key, setKey] = useState('');
  const [welcome, setWelcome] = useState<{user: User; recovery_key: string} | null>(null);
  if (welcome) return <Screen><View style={{width: '100%', maxWidth: 480, alignSelf: 'center'}}><Card accent><Eyebrow>Secure credential / one time</Eyebrow><Txt large>Save your recovery key</Txt><Txt>This is shown once. Keep it in your password manager; it is the only self-service password reset method.</Txt><Txt>{welcome.recovery_key}</Txt><Button title="I saved the key · Continue" onPress={() => setUser(welcome.user)}/></Card></View></Screen>;
  return <Screen><View style={{width: '100%', maxWidth: 480, alignSelf: 'center', gap: 16}}><View style={{paddingTop: 24, paddingBottom: 16, gap: 8}}><Eyebrow>Training intelligence / secure access</Eyebrow><Text style={{color: c.text, fontSize: 40, lineHeight: 46, fontWeight: '800', letterSpacing: -1}}>STRENGTH</Text><Text style={{color: c.accent, fontSize: 40, lineHeight: 46, fontWeight: '800', letterSpacing: -1}}> / TRACKER</Text><Txt muted>Log the work. Track the uncertainty. Know what to lift next.</Txt></View><Card accent>
    <Eyebrow>{mode === 'register' ? 'New athlete' : mode === 'recover' ? 'Account recovery' : 'Athlete access'}</Eyebrow><Txt large>{mode === 'register' ? 'Create account' : mode === 'recover' ? 'Recover account' : 'Welcome back'}</Txt>
    {mode === 'login' && <Button title="Demo Mode" secondary disabled={task.busy} onPress={onDemo}/>}
    <Field label="Username" value={username} onChangeText={setUsername}/>
    <Field label={mode === 'recover' ? 'New password' : 'Password'} value={password} onChangeText={setPassword} secure/>
    {mode === 'recover' && <Field label="Recovery key" value={key} onChangeText={setKey} secure/>}
    {mode !== 'login' && <Txt muted>use at least 10 characters. common passwords are rejected.</Txt>}
    <ErrorBox message={task.error}/>
    <Button title={task.busy ? 'Connecting…' : mode === 'register' ? 'Create account' : mode === 'recover' ? 'Reset password' : 'Sign in'} disabled={task.busy || !username || !password} onPress={() => task.run(async () => {
      const result = await authenticate(mode, username, password, key);
      setPassword(''); setKey('');
      if (result.recovery_key) setWelcome({user: result.user, recovery_key: result.recovery_key}); else setUser(result.user);
    })}/>
    {registrationOpen ? <Button title={mode === 'login' ? 'Create an account' : 'Back to sign in'} secondary disabled={task.busy} onPress={() => setMode(mode === 'login' ? 'register' : 'login')}/> : <Txt muted>Registration is closed while this site is under review. Existing accounts can sign in.</Txt>}
    {mode === 'login' && <Button title="Forgot password?" secondary disabled={task.busy} onPress={() => setMode('recover')}/>}
  </Card><Txt muted>Connection: {API_URL}</Txt></View></Screen>;
}
