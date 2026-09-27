import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import { User } from './types';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || (Platform.OS === 'web' ? '/api/v1' : 'http://localhost:8000/api/v1')).replace(/\/$/, '');
const TOKEN_KEY = 'strengthtracker.refresh.v4';
let access: string | null = null;
let refresh: string | null = null;
let generation = 0;
let refreshing: Promise<void> | null = null;
let onExpired = () => {};
export const newKey = () => Crypto.randomUUID();
export const expiredHandler = (fn: () => void) => { onExpired = fn; };

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}
function describe(value: any): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(describe).join('\n');
  if (value && typeof value === 'object') return Object.entries(value).map(([k, v]) => `${k === 'detail' ? '' : k + ': '}${describe(v)}`).join('\n');
  return 'Request failed.';
}
async function storeRefresh(value: string | null) {
  if (Platform.OS === 'web') return; // Browser sessions deliberately do not persist tokens.
  if (value) await SecureStore.setItemAsync(TOKEN_KEY, value);
  else await SecureStore.deleteItemAsync(TOKEN_KEY);
}
async function raw(path: string, init: RequestInit = {}, timeout = 120000): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try { return await fetch(`${API_URL}${path}`, {...init, signal: controller.signal}); }
  catch (error) { throw new ApiError('Connection failed or timed out. Check the API address and network; a submitted save may still have completed. Retry without changing the form.', 0); }
  finally { clearTimeout(timer); }
}
async function checked(response: Response) {
  if (!response.ok) {
    let body: any;
    try { body = await response.json(); } catch { body = `Server returned ${response.status}.`; }
    throw new ApiError(describe(body), response.status);
  }
  return response;
}
export async function clearSession() {
  generation += 1;
  access = refresh = null;
  refreshing = null;
  await storeRefresh(null);
}
async function renew() {
  const epoch = generation;
  const token = refresh;
  if (!token) throw new ApiError('Sign in again.', 401);
  const response = await raw('/auth/refresh/', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({refresh: token})});
  await checked(response);
  const data = await response.json();
  if (epoch !== generation) throw new ApiError('Account changed; request discarded.', 401);
  access = data.access;
  refresh = data.refresh || token;
  await storeRefresh(refresh);
}
export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const epoch = generation;
  const send = () => raw(path, {...init, headers: {...init.headers, ...(access ? {Authorization: `Bearer ${access}`} : {})}});
  let response = await send();
  if (response.status === 401 && refresh) {
    try {
      if (!refreshing) refreshing = renew().finally(() => { refreshing = null; });
      await refreshing;
      response = await send();
    } catch (error) {
      if (epoch === generation && error instanceof ApiError && error.status === 401) {
        await clearSession(); onExpired();
      }
      throw error;
    }
  }
  if (epoch !== generation) throw new ApiError('Account changed; request discarded.', 401);
  if (response.status === 401) { await clearSession(); onExpired(); }
  return checked(response);
}
export async function api<T = any>(path: string, method = 'GET', data?: unknown, key?: string): Promise<T> {
  const epoch = generation;
  const response = await request(path, {method, headers: {'Content-Type': 'application/json', ...(key ? {'Idempotency-Key': key} : {})}, body: data === undefined ? undefined : JSON.stringify(data)});
  const result = response.status === 204 ? undefined as T : await response.json() as T;
  if (epoch !== generation) throw new ApiError('Account changed; request discarded.', 401);
  return result;
}
export async function authenticate(mode: 'login' | 'register' | 'recover', username: string, password: string, recovery_key?: string) {
  const response = await checked(await raw(`/auth/${mode}/`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username, password, recovery_key})}));
  const result = await response.json() as {user: User; access: string; refresh: string; recovery_key?: string};
  generation += 1;
  access = result.access; refresh = result.refresh;
  await storeRefresh(refresh);
  return result;
}
export async function bootstrap(): Promise<User | null> {
  if (Platform.OS === 'web') return null;
  refresh = await SecureStore.getItemAsync(TOKEN_KEY);
  if (!refresh) return null;
  try { await renew(); return await api<User>('/me/'); }
  catch (error) {
    if (error instanceof ApiError && error.status === 401) { await clearSession(); return null; }
    throw error; // An offline start must not discard a still-valid stored session.
  }
}
export async function logout() {
  try { if (refresh) await api('/auth/logout/', 'POST', {refresh}); }
  finally { await clearSession(); }
}
