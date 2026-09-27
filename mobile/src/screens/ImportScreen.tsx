import React, {useEffect, useState} from 'react';
import {Platform} from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import {api, newKey, request} from '../api';
import {useApp} from '../state';
import {useJob, JobStatus, JsonDetails} from '../jobs';
import {download} from '../files';
import {Screen, Card, Txt, PageIntro, Field, Choice, Toggle, Button, ErrorBox, useTask} from '../ui';

type Upload = {id: string; name: string; sheets: string[]};
type Inspection = {sheet: string; columns: string[]; mapping: Record<string, string>; wide: boolean; sample: Record<string, unknown>[]; header_row: number; row_count: number};
type SheetConfig = {sheet: string; header_row: number; mapping: Record<string, string>; unit: string; tz: string; date_order: string; fill_context: boolean; decimal_comma: boolean; wide: boolean; default_rir: number | null; lift_aliases: Record<string, string>; last_row: number};
const FIELDS = ['date', 'time', 'lift', 'weight', 'unit', 'rir', 'rpe', 'reps', 'sets', 'scheme', 'set_number', 'session', 'notes', 'set_type', 'include'];

export default function ImportScreen() {
  const {user, refresh} = useApp(), task = useTask(), work = useJob();
  const [upload, setUpload] = useState<Upload | null>(null), [sheet, setSheet] = useState(''), [inspection, setInspection] = useState<Inspection | null>(null);
  const [configs, setConfigs] = useState<SheetConfig[]>([]), [mapping, setMapping] = useState<Record<string, string>>({});
  const [header, setHeader] = useState(''), [lastRow, setLastRow] = useState('0');
  const [unit, setUnit] = useState<string>(user!.display_unit), [tz, setTz] = useState(user!.timezone), [dateOrder, setDateOrder] = useState('unambiguous');
  const [fill, setFill] = useState(false), [comma, setComma] = useState(false), [wide, setWide] = useState(false), [defaultRir, setDefaultRir] = useState('');
  const [aliases, setAliases] = useState(''), [policy, setPolicy] = useState('skip'), [reviewed, setReviewed] = useState(false);
  const [preview, setPreview] = useState<Record<string, any> | null>(null), [commitKey, setCommitKey] = useState(newKey), [undoKey, setUndoKey] = useState(newKey), [undone, setUndone] = useState(false);
  const invalidate = () => { setPreview(null); work.setJob(null); setReviewed(false); setCommitKey(newKey()); setUndone(false); };
  const selectFile = async () => {
    const result = await DocumentPicker.getDocumentAsync({copyToCacheDirectory: true, multiple: false,
      type: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel', 'application/vnd.ms-excel.sheet.macroEnabled.12', 'text/csv', 'text/comma-separated-values']});
    if (result.canceled) return;
    const asset = result.assets[0];
    if (asset.size && asset.size > 50 * 1024 * 1024) throw new Error('choose a file no larger than 50 mb.');
    const form = new FormData();
    if (Platform.OS === 'web' && asset.file) form.append('file', asset.file, asset.name);
    else form.append('file', {uri: asset.uri, name: asset.name, type: asset.mimeType || 'application/octet-stream'} as any);
    const response = await request('/uploads/', {method: 'POST', body: form});
    const item = await response.json() as Upload;
    setUpload(item); setSheet(item.sheets[0]); setInspection(null); setConfigs([]); setHeader(''); invalidate();
  };
  const inspect = async () => {
    const result = await api<Inspection>(`/uploads/${upload!.id}/inspect/`, 'POST', {sheet, header_row: header.trim() ? Number(header) - 1 : null, last_row: Number(lastRow)});
    setInspection(result); setMapping(result.mapping); setWide(result.wide); setHeader(String(result.header_row + 1));
  };
  const addConfig = () => {
    if (!inspection || inspection.sheet !== sheet) throw new Error('inspect this sheet first.');
    const names: Record<string, string> = {};
    for (const line of aliases.split('\n').filter(s => s.trim())) {
      const parts = line.split('=>').map(s => s.trim());
      if (parts.length !== 2 || !parts[0] || !parts[1]) throw new Error('use one lift alias per line: spreadsheet name => app name');
      names[parts[0]] = parts[1];
    }
    if (defaultRir.trim() && (!Number.isFinite(Number(defaultRir)) || Number(defaultRir) < 0 || Number(defaultRir) > 10)) throw new Error('default rir must be blank or between 0 and 10.');
    const cfg: SheetConfig = {sheet, mapping, header_row: inspection.header_row, last_row: Number(lastRow), unit, tz, date_order: dateOrder, fill_context: fill, decimal_comma: comma, wide, default_rir: defaultRir.trim() ? Number(defaultRir) : null, lift_aliases: names};
    setConfigs(current => [...current.filter(c => c.sheet !== sheet), cfg]); invalidate();
  };
  const readyPreview = work.job?.kind === 'import_preview' && work.job.status === 'succeeded' ? work.job.result : preview;
  const committed = work.job?.kind === 'import_commit' && work.job.status === 'succeeded' ? work.job.result : null;
  useEffect(() => { if (committed) refresh().catch(e => task.setError(e.message)); }, [work.job?.id, work.job?.status]);
  return <Screen><PageIntro index="04" title="Bulk import" description="Bring in spreadsheet sessions, inspect mappings, and review the batch before saving."/><Txt muted>Excel (.xlsx, .xlsm, .xls) or CSV. Macros are never executed.</Txt>
    <Button title={upload ? 'choose another file' : 'choose spreadsheet'} disabled={task.busy || work.active} onPress={() => task.run(selectFile)}/>
    {upload && <Card><Txt>{upload.name}</Txt><Choice label="sheet to configure" value={sheet} options={upload.sheets.map(s => ({label: s, value: s}))} onChange={s => { setSheet(s); setInspection(null); setHeader(''); }}/>
      <Field label="header row (1-based; blank = detect)" value={header} onChangeText={s => { setHeader(s); setInspection(null); }} numeric/><Field label="last sheet row (0 = all)" value={lastRow} onChangeText={s => { setLastRow(s); setInspection(null); }} numeric/>
      <Button title="inspect columns" secondary disabled={task.busy || work.active} onPress={() => task.run(inspect)}/>
    </Card>}
    {inspection && <Card><Txt large>column mapping</Txt><Txt muted>{inspection.row_count} data rows detected. review every mapping; guesses can be wrong.</Txt><JsonDetails title="show sample rows" value={inspection.sample}/>
      {FIELDS.map(field => <Choice key={field} label={field.replaceAll('_', ' ')} value={mapping[field] || ''} options={[{label: 'not mapped', value: ''}, ...inspection.columns.map(c => ({label: c, value: c}))]} onChange={v => setMapping(m => ({...m, [field]: v}))}/>)}
      <Toggle label="wide format: set 1 weight / reps, set 2 weight / reps…" value={wide} onChange={setWide}/>
      <Choice label="fallback load unit" value={unit} options={[{label: 'lb', value: 'lb'}, {label: 'kg', value: 'kg'}]} onChange={setUnit}/>
      <Field label="source timezone" value={tz} onChangeText={setTz}/>
      <Choice label="ambiguous dates" value={dateOrder} options={[{label: 'reject ambiguous dates', value: 'unambiguous'}, {label: 'month/day/year', value: 'month/day'}, {label: 'day/month/year', value: 'day/month'}]} onChange={setDateOrder}/>
      <Toggle label="fill blank date/lift/label from preceding row" value={fill} onChange={setFill}/><Toggle label="decimal comma (82,5)" value={comma} onChange={setComma}/>
      <Field label="default rir for missing values (blank = unknown)" value={defaultRir} onChangeText={setDefaultRir} numeric/>
      <Field label="lift aliases (optional, one per line: bench => bench press)" value={aliases} onChangeText={setAliases} multiline/>
      <Button title="add / replace this sheet in batch" disabled={task.busy || work.active} onPress={() => task.run(async () => addConfig())}/>
    </Card>}
    {!!configs.length && <Card><Txt>configured sheets: {configs.map(c => c.sheet).join(', ')}</Txt><Txt muted>changes above only take effect when you add / replace that sheet in the batch.</Txt><Button title="validate batch and build preview" disabled={task.busy || work.active} onPress={() => task.run(async () => {
      invalidate(); await work.start('/imports/preview/', {upload_id: upload!.id, sheets: configs});
    })}/><Button title="clear configured sheets" secondary disabled={work.active} onPress={() => { setConfigs([]); invalidate(); }}/></Card>}
    <ErrorBox message={task.error}/><JobStatus job={work.job} error={work.pollError}/>
    {readyPreview && !committed && <Card><Txt large>review before import</Txt><Txt>{readyPreview.summary.sessions} sessions · {readyPreview.summary.sets} sets · {readyPreview.summary.conflicts} existing-session conflicts · {readyPreview.summary.errors} errors</Txt>
      {(readyPreview.warnings || []).slice(0, 20).map((s: string, i: number) => <Txt key={i} muted>{s}</Txt>)}
      {(readyPreview.errors || []).slice(0, 20).map((r: any, i: number) => <ErrorBox key={i} message={`${r.sheet}, row ${r.row}: ${r.error}`}/>)}
      <JsonDetails title="show chronological session preview" value={readyPreview.sessions}/>
      {readyPreview.summary.errors > 0 && <Button title="download all errors" secondary onPress={() => task.run(() => download(`/imports/${readyPreview.preview_id}/errors/`, 'import_errors.json', 'application/json'))}/>}
      <Choice label="existing-session conflicts" value={policy} onChange={v => { setPolicy(v); setReviewed(false); setCommitKey(newKey()); }} options={[{label: 'skip existing sessions', value: 'skip'}, {label: 'append imported sets to existing sessions', value: 'merge'}, {label: 'replace existing sessions (undo available)', value: 'replace'}]}/>
      <Txt muted>exact previously imported chunks are skipped. merge can duplicate overlapping sets from differently structured files; check the preview. any row error blocks the entire batch.</Txt>
      <Toggle label="i reviewed the mappings, units, dates, and conflict policy" value={reviewed} onChange={setReviewed}/>
      <Button title="commit reviewed import" disabled={!reviewed || readyPreview.summary.errors > 0 || task.busy || work.active} onPress={() => task.run(async () => {
        setPreview(readyPreview); await work.start(`/imports/${readyPreview.preview_id}/commit/`, {policy}, commitKey);
      })}/>
    </Card>}
    {committed && <Card><Txt large>{undone ? 'import undone' : 'import complete'}</Txt><Txt>created {committed.created} · merged {committed.merged} · replaced {committed.replaced} · skipped {committed.skipped}</Txt><Button title="refresh app data" secondary onPress={() => task.run(refresh)}/>
      <Button title="undo this import" danger disabled={undone || task.busy || !(committed.created + committed.merged + committed.replaced)} onPress={() => task.run(async () => {
        await api(`/operations/${committed.operation_id}/undo/`, 'POST', {}, undoKey); setUndone(true); setUndoKey(newKey()); await refresh();
      })}/></Card>}
  </Screen>;
}
