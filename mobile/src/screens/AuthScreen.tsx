import React, {useState} from 'react';
import {authenticate, API_URL} from '../api';
import {useApp} from '../state';
import {User} from '../types';
import {Screen, Card, Txt, Field, Button, ErrorBox, useTask} from '../ui';

export default function AuthScreen() {
  const registrationOpen = process.env.EXPO_PUBLIC_REGISTRATION_OPEN !== '0';
  const {setUser} = useApp(), task = useTask();
  const [mode, setMode] = useState<'login' | 'register' | 'recover'>('login');
  const [username, setUsername] = useState(''), [password, setPassword] = useState(''), [key, setKey] = useState('');
  const [welcome, setWelcome] = useState<{user: User; recovery_key: string} | null>(null);
  if (welcome) return <Screen><Card><Txt large>save your recovery key</Txt><Txt>this is shown once. keep it in your password manager; it is the only self-service password reset method.</Txt><Txt>{welcome.recovery_key}</Txt><Button title="i saved the key · continue" onPress={() => setUser(welcome.user)}/></Card></Screen>;
  return <Screen><Txt large>StrengthTracker</Txt><Txt muted>Log the work. Track the uncertainty.</Txt><Card>
    <Txt large>{mode === 'register' ? 'create account' : mode === 'recover' ? 'recover account' : 'welcome back'}</Txt>
    <Field label="username" value={username} onChangeText={setUsername}/>
    <Field label={mode === 'recover' ? 'new password' : 'password'} value={password} onChangeText={setPassword} secure/>
    {mode === 'recover' && <Field label="recovery key" value={key} onChangeText={setKey} secure/>}
    {mode !== 'login' && <Txt muted>use at least 10 characters. common passwords are rejected.</Txt>}
    <ErrorBox message={task.error}/>
    <Button title={task.busy ? 'connecting…' : mode === 'register' ? 'create account' : mode === 'recover' ? 'reset password' : 'sign in'} disabled={task.busy || !username || !password} onPress={() => task.run(async () => {
      const result = await authenticate(mode, username, password, key);
      setPassword(''); setKey('');
      if (result.recovery_key) setWelcome({user: result.user, recovery_key: result.recovery_key}); else setUser(result.user);
    })}/>
    {registrationOpen ? <Button title={mode === 'login' ? 'Create an account' : 'Back to sign in'} secondary disabled={task.busy} onPress={() => setMode(mode === 'login' ? 'register' : 'login')}/> : <Txt muted>Registration is closed while this site is under review. Existing accounts can sign in.</Txt>}
    {mode === 'login' && <Button title="forgot password?" secondary disabled={task.busy} onPress={() => setMode('recover')}/>}
  </Card><Txt muted>api: {API_URL}</Txt></Screen>;
}
