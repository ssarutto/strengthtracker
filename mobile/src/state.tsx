import React, {createContext, useContext, useState, useEffect, useCallback} from 'react';
import {api, bootstrap, expiredHandler} from './api';
import {User, Lift, Page} from './types';

type State = {user: User | null; setUser: (u: User | null) => void; lifts: Lift[]; liftId: number | null; setLiftId: (id: number) => void; revision: number; refresh: () => Promise<void>; starting: boolean; startError: string; retry: () => void};
const Context = createContext<State>(null!);
export const useApp = () => useContext(Context);
export function AppProvider({children}: {children: React.ReactNode}) {
  const [user, setUser] = useState<User | null>(null), [lifts, setLifts] = useState<Lift[]>([]);
  const [liftId, setLiftId] = useState<number | null>(null), [revision, setRevision] = useState(0);
  const [starting, setStarting] = useState(true), [startError, setStartError] = useState('');
  const retry = useCallback(() => {
    setStarting(true); setStartError('');
    bootstrap().then(setUser).catch(e => setStartError(String(e.message))).finally(() => setStarting(false));
  }, []);
  useEffect(() => { expiredHandler(() => setUser(null)); retry(); }, [retry]);
  const refresh = useCallback(async () => {
    if (!user) return;
    let offset = 0, all: Lift[] = [], page: Page<Lift>;
    do {
      page = await api<Page<Lift>>(`/lifts/?limit=100&offset=${offset}`);
      all = all.concat(page.results); offset += page.results.length;
    } while (page.next && page.results.length);
    setLifts(all); setLiftId(current => all.some(l => l.id === current) ? current : all[0]?.id ?? null);
    setRevision(x => x + 1);
  }, [user?.id]);
  useEffect(() => {
    setLifts([]); setLiftId(null);
    if (user) refresh().catch(e => setStartError(e.message));
  }, [user?.id, refresh]);
  return <Context.Provider value={{user, setUser, lifts, liftId, setLiftId, revision, refresh, starting, startError, retry}}>{children}</Context.Provider>;
}
