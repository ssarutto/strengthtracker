import React, {useEffect, useState} from 'react';
import {api} from '../api';
import {useApp} from '../state';
import {Config} from '../types';
import {JobStatus, useJob, JsonDetails} from '../jobs';
import {Screen, Card, Txt, PageIntro, Field, Button, Toggle, Choice, LiftChoice, ErrorBox, useTask} from '../ui';

const FIT_FIELDS = ['half_life_days', 'b_fraction', 'session_sd_fraction', 'set_sd_fraction', 'rir_sd_reps', 'fatigue_stationary_sd_fraction', 'strength_rw_sd_fraction'];
export default function CalibrationScreen() {
  const {liftId, revision, user, refresh} = useApp(), task = useTask(), work = useJob();
  const [config, setConfig] = useState<Config | null>(null), [params, setParams] = useState<Record<string, string>>({});
  const [advanced, setAdvanced] = useState(false), [fields, setFields] = useState(['half_life_days', 'b_fraction']);
  const [points, setPoints] = useState('11'), [population, setPopulation] = useState(false), [holdout, setHoldout] = useState('6'), [runs, setRuns] = useState('5'), [misspecified, setMisspecified] = useState(false), [applied, setApplied] = useState(false);
  useEffect(() => {
    let gone = false; setConfig(null); work.setJob(null); setApplied(false);
    if (liftId) api<Config>(`/lifts/${liftId}/config/`).then(c => { if (!gone) { setConfig(c); setParams(Object.fromEntries(Object.entries(c.params).map(([k, v]) => [k, String(v)]))); } }).catch(e => { if (!gone) task.setError(e.message); });
    return () => { gone = true; };
  }, [liftId, revision]);
  const start = (kind: string, extra = {}) => task.run(async () => {
    setApplied(false); await work.start(`/lifts/${liftId}/analyze/`, {kind, options: {fields, points: Number(points), population, ...extra}});
  });
  const result = work.job?.status === 'succeeded' ? work.job.result : null;
  return <Screen><PageIntro index="05" title="Model diagnostics" description="Inspect assumptions, calibration, and uncertainty behind your forecasts."/><LiftChoice/><Card><Txt large>calibration & diagnostics</Txt><Txt muted>start with half-life and dose response. freely fitting all noise terms from a short history can make different explanations indistinguishable. likelihood is not physiological proof.</Txt>
    <Choice label="grid points per axis" value={points} onChange={setPoints} options={['7', '11', '21'].map(n => ({label: `${n} × ${n}`, value: n}))}/>
    <Toggle label="borrow a population prior (requires sharing consent)" value={population} onChange={setPopulation}/>
    <Txt muted>{user!.pool_opt_in ? 'sharing enabled' : 'sharing disabled'} · population fitting needs five other consenting lifters with at least 12 eligible sessions for the same normalized lift name. otherwise use the weak, untrained prior.</Txt>
    <Button title="fit half-life / dose and selected fields" disabled={!config || task.busy || work.active} onPress={() => start('calibrate')}/>
    <Button title="profile half-life identifiability" secondary disabled={!config || task.busy || work.active} onPress={() => start('profile')}/>
    <Button title={advanced ? 'hide advanced settings' : 'advanced parameters and fit fields'} secondary onPress={() => setAdvanced(!advanced)}/>
    {advanced && <><Txt muted>all fractional parameters use a fixed reference load; process-noise units are documented in docs/model.md. editing any assumption clears the old calibration grid.</Txt>
      {FIT_FIELDS.map(k => <Toggle key={k} label={`fit ${k}`} value={fields.includes(k)} onChange={yes => setFields(f => yes ? [...f, k] : f.filter(x => x !== k))}/>)}
      {Object.entries(params).map(([k, v]) => <Field key={k} label={k} value={v} onChangeText={value => setParams(p => ({...p, [k]: value}))} numeric/>)}
      <Button title="save manual parameters and clear old grid" disabled={task.busy || work.active} onPress={() => task.run(async () => {
        if (Object.values(params).some(v => !v.trim() || !Number.isFinite(Number(v)))) throw new Error('every parameter must be a finite number.');
        await api(`/lifts/${liftId}/config/`, 'PATCH', {version: config!.version, params: Object.fromEntries(Object.entries(params).map(([k, v]) => [k, Number(v)]))}); await refresh();
      })}/></>}
  </Card><Card><Txt>chronological holdout</Txt><Field label="last sessions held out" value={holdout} onChangeText={setHoldout} numeric/><Button title="compare model / last session / ewma" secondary disabled={!config || task.busy || work.active} onPress={() => start('backtest', {holdout: Number(holdout), tune: true})}/><Txt muted>requires eight training sessions plus at least two test sessions. only the training prefix selects the model parameters.</Txt></Card>
  <Card><Txt>simulation recovery</Txt><Field label="synthetic lifters (1–100)" value={runs} onChangeText={setRuns} numeric/><Toggle label="add within-session/reporting misspecification" value={misspecified} onChange={setMisspecified}/><Button title="run synthetic recovery experiment" secondary disabled={!config || task.busy || work.active} onPress={() => start('simulation', {runs: Number(runs), sessions: 36, misspecified})}/><Txt muted>synthetic results cannot establish real-world calibration. large runs may take several minutes.</Txt></Card>
  <ErrorBox message={task.error}/><JobStatus job={work.job} error={work.pollError}/>
  {result && <Card><Txt large>results</Txt>
    {result.fit && <><Txt>converged: {String(result.fit.success)} · half-life: {result.fit.params.half_life_days.toFixed(3)} days · dose fraction: {result.fit.params.b_fraction.toPrecision(4)}</Txt><Txt muted>boundary estimates: {result.fit.boundary.join(', ') || 'none'}</Txt><Txt muted>uncertainty grid covers half-life and dose only; other fitted parameters are held fixed.</Txt><Button title={applied ? 'calibration applied' : 'apply calibration'} disabled={applied || !result.fit.success || task.busy} onPress={() => task.run(async () => { await api(`/lifts/${liftId}/apply-calibration/`, 'POST', {job_id: work.job!.id}); setApplied(true); })}/></>}
    {result.summary?.map((r: any, i: number) => <Txt key={i}>{r.model}: rmse {r.rmse.toFixed(2)} lb · coverage {(r.coverage_95 * 100).toFixed(0)}% · mean log score {r.mean_log_score.toFixed(3)}</Txt>)}
    {work.job?.kind === 'profile' && result.rows.map((r: any, i: number) => <Txt key={i}>h={r.half_life_days.toFixed(2)} d · Δnll={r.delta_nll.toFixed(3)}{r.converged ? '' : ' · not converged'}</Txt>)}
    {work.job?.kind === 'simulation' && <Txt>{result.rows.length} runs · conditional fresh interval coverage {(100 * result.rows.filter((r: any) => r.conditional_fresh_95_covers).length / result.rows.length).toFixed(1)}%</Txt>}
    {result.note && <Txt muted>{result.note}</Txt>}<JsonDetails value={result}/>
  </Card>}
  </Screen>;
}
