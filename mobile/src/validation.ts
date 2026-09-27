/** Pure manual-entry validation, shared by the form and dependency-free tests. */
export type DraftSet = {weight: string; reps: string; rir: string; set_type: 'work' | 'warmup'; include_in_estimate: boolean};
export function normalizeSets(rows: DraftSet[]) {
  if (!rows.length || rows.length > 1000) throw new Error('a session needs 1–1,000 sets.');
  return rows.map((s, i) => {
    if (!s.weight.trim() || !s.reps.trim()) throw new Error(`set ${i + 1} needs weight and reps.`);
    const weight = Number(s.weight), reps = Number(s.reps), rir = s.rir.trim() ? Number(s.rir) : null;
    if (!Number.isFinite(weight) || weight < 0 || weight > 10000) throw new Error(`check set ${i + 1} weight; use a decimal point.`);
    if (!Number.isInteger(reps) || reps < 1 || reps > 100) throw new Error(`set ${i + 1} reps must be a whole number from 1 to 100.`);
    if (rir !== null && (!Number.isFinite(rir) || rir < 0 || rir > 10)) throw new Error(`set ${i + 1} rir must be blank or from 0 to 10.`);
    return {...s, weight, reps, rir};
  });
}
