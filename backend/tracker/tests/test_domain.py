"""Unchanged mathematical and spreadsheet regression cases from the Streamlit release."""
import copy, io, unittest
from datetime import datetime
from unittest.mock import patch
import numpy as np
import pandas as pd
from scipy.stats import multivariate_normal
from tracker.domain import model as app, importing as imp

def session(day="2025-01-01", weight=250.0, reps=5, rir=2.0, count=3, lift="Bench Press", tag="daily"):
    return app.Workout(day, lift, [app.WorkoutSet(weight,reps,rir,i+1) for i in range(count)],session_tag=tag).validate()


class ModelTests(unittest.TestCase):
    def test_estimator_domain(self):
        for reps,rir in [(30,6),(30,7),(5,None)]:
            self.assertIsNone(app.WorkoutSet(100,reps,rir).estimated_1rm())
        self.assertAlmostEqual(app.WorkoutSet(100,1,0).estimated_1rm(),100)
        self.assertIsNotNone(app.WorkoutSet(100,6,4).estimated_1rm())
        with self.assertRaises(ValueError): session(weight=float("nan"))

    def test_robust_initialization_and_unscored_first_session(self):
        w=session();w.sets.append(app.WorkoutSet(5000,5,2,4))
        m=app.StrengthModel().run([w])
        self.assertAlmostEqual(m.reference,300)
        self.assertEqual(m.log_likelihood,0)
        self.assertIsNone(m.records[0]["log_density"])

    def test_excluded_sets_keep_workload(self):
        h=[session(reps=25,rir=None),session("2025-01-03",reps=25,rir=5)]
        m=app.StrengthModel().run(h)
        self.assertIsNone(m.state)
        self.assertGreater(sum(s.dose(300,app.DEFAULT_PARAMS) for s in h[0].sets),0)
        h.append(session("2025-01-06"));m.run(h)
        self.assertGreater(m.records[0]["fatigue_pre"],0)

    def test_block_likelihood_against_multivariate_normal(self):
        h=[session(),session("2025-01-04",weight=248)]
        h[1].sets += [app.WorkoutSet(220,8,2,4),app.WorkoutSet(270,2,1,5)]
        m=app.StrengthModel().run(h);r=m.records[1]
        obs=app.session_observation(h[1].sets,m.reference,m.params);n=obs["n"]
        covariance=np.diag(obs["r"])+(app.H@r["predicted_p"]@app.H+obs["shared"])*np.ones((n,n))
        expected=multivariate_normal.logpdf(obs["y"],np.repeat(r["predicted"],n),covariance)
        self.assertAlmostEqual(expected,r["log_density"],places=9)

    def test_elapsed_noise_semigroup(self):
        m=app.StrengthModel().run([session()]);x,p=m.state.copy(),m.P.copy()
        x1,p1=m.evolve(x,p,2.3);x2,p2=m.evolve(x1,p1,6.1);xf,pf=m.evolve(x,p,8.4)
        np.testing.assert_allclose(x2,xf);np.testing.assert_allclose(p2,pf)

    def test_covariance_and_scale_equivariance(self):
        h,_=app.simulate_lifter(sessions=30);m=app.StrengthModel().run(h)
        scaled=copy.deepcopy(h)
        for w in scaled:
            for s in w.sets:s.weight*=1.7
        other=app.StrengthModel().run(scaled)
        np.testing.assert_allclose(other.state,1.7*m.state,rtol=1e-10)
        np.testing.assert_allclose(other.P,1.7**2*m.P,rtol=1e-10)
        for r in m.records:
            for name in ["filtered_p","predicted_p","smoothed_p"]:
                self.assertGreaterEqual(np.linalg.eigvalsh(r[name]).min(),-1e-8)
            self.assertLessEqual(r["smoothed_p"][0,0],r["filtered_p"][0,0]+1e-7)

    def test_shared_noise_floor(self):
        p=app.DEFAULT_PARAMS
        r1=app.session_observation(session(count=1).sets,300,p)
        rn=app.session_observation(session(count=100).sets,300,p)
        self.assertGreater(rn["r_mean"],r1["shared"])
        self.assertGreater(rn["r_mean"],r1["r_mean"]/100)
        self.assertEqual(app.WorkoutSet(10,5,2).variance(300,p),app.WorkoutSet(1000,5,2).variance(300,p))

    def test_smoothed_gain_avoids_initialization_artifact(self):
        h=[session(str(pd.Timestamp("2025-01-01")+pd.Timedelta(days=3*i))) for i in range(30)]
        m=app.StrengthModel().run(h)
        naive=m.records[-1]["fresh"]-m.records[0]["fresh"]
        gain,width=m.gain_estimate()
        self.assertLess(abs(gain),abs(naive));self.assertLess(abs(gain),width)

    def test_actual_elapsed_forecast_and_no_automatic_growth(self):
        m=app.StrengthModel().run([session()]);now=app.stamp("2025-02-01")
        p=m.predict_at(now);expected,_=m.evolve(m.state,m.P,31)
        self.assertAlmostEqual(p["mean"],float(app.H@expected))
        f=m.project([now,now+pd.Timedelta(days=14),now+pd.Timedelta(days=28)])
        np.testing.assert_allclose(f.fresh,m.state[0])
        with self.assertRaises(ValueError):m.predict_at("2024-01-01")

    def test_working_prescription_inverts_existing_observation_equation(self):
        history = [session(), session("2025-01-04", weight=255)]
        target = "2025-01-07"
        model = app.StrengthModel().run(history)
        original = model.predict_at(target, reps=5, rir=2, count=3)
        forecast = app.forecast_with_uncertainty(history, {"params": app.DEFAULT_PARAMS}, target, reps=5, rir=2, count=3)
        for key in ("mean", "low", "high", "fresh", "fatigue"):
            self.assertAlmostEqual(forecast[key], original[key])
        plan = forecast["prescription"]
        factor = (37 - 5 - 2) / 36
        self.assertAlmostEqual(plan["weight_lb"], forecast["mean"] * factor)
        self.assertAlmostEqual(plan["low_lb"], max(0, forecast["low"] * factor))
        self.assertAlmostEqual(plan["high_lb"], max(0, forecast["high"] * factor))
        self.assertEqual((plan["sets"], plan["reps"], plan["rir"]), (3, 5, 2))
        heavier = app.forecast_with_uncertainty(history, {"params": app.DEFAULT_PARAMS}, target, reps=3, rir=2, count=3)
        self.assertGreater(heavier["prescription"]["weight_lb"], plan["weight_lb"])
        one_set = app.forecast_with_uncertainty(history, {"params": app.DEFAULT_PARAMS}, target, reps=5, rir=2, count=1)
        self.assertAlmostEqual(one_set["prescription"]["weight_lb"], plan["weight_lb"])
        self.assertGreater(one_set["high"] - one_set["low"], forecast["high"] - forecast["low"])
        unsupported = app.with_working_prescription({"mean": -1, "low": -5, "high": 2, "reps": 5, "rir": 2, "count": 3})
        self.assertIsNone(unsupported["prescription"]["weight_lb"])

    def test_no_future_observation_leakage(self):
        h,_=app.simulate_lifter(sessions=15);first=app.StrengthModel().run(h[:10])
        changed=copy.deepcopy(h);changed[12].sets[0].weight*=2
        full=app.StrengthModel().run(changed)
        for a,b in zip(first.records,full.records[:10]):
            self.assertEqual(a["predicted"],b["predicted"])
            np.testing.assert_allclose(a["filtered_x"],b["filtered_x"])

    def test_parameter_grid_and_stale_history(self):
        h,_=app.simulate_lifter(sessions=12)
        cal=app.calibration_grid(h[:10],app.DEFAULT_PARAMS,points=5)
        self.assertAlmostEqual(sum(r["weight"] for r in cal["grid"]),1)
        config={"params":app.DEFAULT_PARAMS,"calibration":cal}
        target=app.stamp(h[-1].when)+pd.Timedelta(days=3)
        pred=app.forecast_with_uncertainty(h,config,target)
        self.assertEqual(pred["components"],25);self.assertLess(pred["low"],pred["high"])
        changed=copy.deepcopy(h);changed[4].sets[0].weight+=1
        pred2=app.forecast_with_uncertainty(changed,config,target)
        self.assertEqual(pred2["components"],1);self.assertIn("history changed",pred2["uncertainty"])

    def test_backtest_tunes_only_prefix(self):
        h,_=app.simulate_lifter(sessions=14);seen=[]
        def fit(history,base,*args,**kwargs):
            seen.append(app.data_hash(history));return {"params":base}
        with patch.object(app,"fit_parameters",side_effect=fit):
            raw,summary,p=app.backtest(h,holdout=4,tune=True)
        self.assertEqual(seen,[app.data_hash(h[:10])]);self.assertEqual(len(raw),12)
        self.assertEqual(set(summary.model),{"two-state model","last session","ewma (0.3)"})

    def test_appended_same_timestamp_updates_grid_weights(self):
        from scipy.special import logsumexp
        h, _ = app.simulate_lifter(sessions=10)
        cal = app.calibration_grid(h, app.DEFAULT_PARAMS, points=5)
        added = copy.deepcopy(h[-1]); added.session_tag = "second session"
        for s in added.sets: s.weight *= .9
        full = h + [added]
        result = app.forecast_with_uncertainty(full, {"params": app.DEFAULT_PARAMS, "calibration": cal}, app.stamp(added.when) + pd.Timedelta(days=2))
        scores = []
        for row in cal["grid"]:
            m = app.StrengthModel(app.DEFAULT_PARAMS | {k: row[k] for k in ("half_life_days", "b_fraction")}).run(full)
            scores.append(np.log(max(row["weight"], 1e-300)) + m.records[-1]["log_density"])
        expected = np.exp(np.array(scores) - logsumexp(scores))
        np.testing.assert_allclose([r["weight"] for r in result["mixture"]], expected)


class ImportTests(unittest.TestCase):
    def parse(self,records,**kwargs):
        f=pd.DataFrame(records)
        return imp.parse_sheet(f,imp.infer_columns(f.columns),**kwargs)

    def test_chronological_expansion_and_units(self):
        plan=self.parse([{"date":"2025-03-05","exercise":"Squat","load (kg)":100,"sets":3,"reps":5,"RPE":8},
                         {"date":"2025-02-01","exercise":"Bench","load (kg)":80,"sets":2,"reps":6,"RPE":7}])
        self.assertFalse(plan.errors,plan.errors)
        self.assertEqual([w.lift for w in plan.workouts],["Bench","Squat"])
        self.assertEqual([len(w.sets) for w in plan.workouts],[2,3])
        self.assertAlmostEqual(plan.workouts[0].sets[0].weight,80*imp.LB_PER_KG)
        self.assertEqual(plan.workouts[1].sets[0].rir,2)

    def test_wide_mixed_units(self):
        plan=self.parse([{"Date":"2025-01-01","Lift":"Bench","Set 1 Weight kg":100,"Set 1 Reps":5,"Set 1 RIR":2,
                          "Set 2 Weight lb":200,"Set 2 Reps":6,"Set 2 RIR":3}],wide=True)
        self.assertFalse(plan.errors,plan.errors);ss=plan.workouts[0].sets
        self.assertEqual(len(ss),2);self.assertAlmostEqual(ss[0].weight,100*imp.LB_PER_KG);self.assertEqual(ss[1].weight,200)

    def test_date_ambiguity_comma_and_scheme(self):
        rows=[{"date":"03/04/2025","lift":"Bench","weight":"82,5 kg","sets x reps":"3x5","rir":"2,5"}]
        self.assertTrue(self.parse(rows).errors)
        plan=self.parse(rows,date_order="day/month",decimal_comma=True,tz="America/New_York")
        self.assertFalse(plan.errors,plan.errors);w=plan.workouts[0]
        self.assertEqual(w.when,"2025-04-03T04:00:00+00:00");self.assertEqual(len(w.sets),3);self.assertEqual(w.sets[0].rir,2.5)

    def test_separate_time_column_and_dst_error(self):
        rows=[{"date":"2025-01-01","time":0.75,"lift":"Bench","weight":200,"reps":5,"rir":2}]
        plan=self.parse(rows,tz="America/New_York")
        self.assertFalse(plan.errors,plan.errors)
        self.assertEqual(plan.workouts[0].when,"2025-01-01T23:00:00+00:00")
        rows[0]["date"]="2025-03-09";rows[0]["time"]="02:30:00"
        plan=self.parse(rows,tz="America/New_York")
        self.assertTrue(plan.errors)

    def test_blank_context_unknown_rir(self):
        rows=[{"date":"2025-01-01","lift":"Bench","weight":200,"reps":5},{"date":None,"lift":None,"weight":210,"reps":5}]
        self.assertTrue(self.parse(rows).errors)
        good=self.parse(rows,fill_context=True)
        self.assertFalse(good.errors,good.errors);self.assertEqual(len(good.workouts[0].sets),2);self.assertIsNone(good.workouts[0].sets[0].rir)

    def test_ordering_contradictions(self):
        rows=[{"date":"2025-01-01","lift":"Bench","weight":210,"reps":5,"set":2,"rir":2},
              {"date":"2025-01-01","lift":"Bench","weight":200,"reps":5,"set":1,"rir":2}]
        self.assertEqual([s.weight for s in self.parse(rows).workouts[0].sets],[200,210])
        rows[0]["set"]=1;self.assertTrue(self.parse(rows).errors)
        rows[0]["set"]=2;rows[0]["rpe"]=6;self.assertTrue(self.parse(rows).errors)

    def test_excel_header_and_1904_epoch(self):
        import openpyxl
        from openpyxl.utils.datetime import CALENDAR_MAC_1904,to_excel
        book=openpyxl.Workbook();book.epoch=CALENDAR_MAC_1904;ws=book.active;ws.title="training"
        ws.append(["training export"]);ws.append(["date","lift","weight","reps","rir"])
        ws.append([to_excel(datetime(2025,1,7),epoch=book.epoch),"Bench",200,5,2])
        content=io.BytesIO();book.save(content)
        frame=imp.read_sheet(content.getvalue(),"fixture.xlsx","training")
        self.assertEqual(frame.attrs["header_row"],1)
        plan=imp.parse_sheet(frame,imp.infer_columns(frame.columns))
        self.assertFalse(plan.errors,plan.errors);self.assertEqual(plan.workouts[0].when,"2025-01-07T00:00:00+00:00")

    def test_ten_thousand_unsorted_rows_expand_chronologically(self):
        rows = [{"date": str((pd.Timestamp("2020-01-01") + pd.Timedelta(days=(9999-i) % 1000)).date()),
                 "lift": "Bench", "weight": 200, "reps": 5, "rir": 2, "sets": 3} for i in range(10000)]
        plan = self.parse(rows)
        self.assertFalse(plan.errors, plan.errors[:5])
        self.assertEqual(len(plan.workouts), 1000)
        self.assertEqual(sum(len(w.sets) for w in plan.workouts), 30000)
        self.assertEqual([w.when for w in plan.workouts], sorted(w.when for w in plan.workouts))
