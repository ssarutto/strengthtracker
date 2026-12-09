# mathematical continuity in the full-stack port

## Public demo walkthrough

Each point on the demo chart uses observations available by that session. Smoothing can incorporate later workouts to refine historical estimates. Chronological evaluation uses predictions issued before the next observation. The working weight is conditional on the selected rep scheme. Measuring long-term programming benefit would require evidence about outcomes under alternative training choices.

## scope

the mathematical source is the revised `strengthtracker_persistent.py`, app version 3.0.0, model identifier `session-gaussian-3`. the original script's sha256 is `ea258307f315e0b7d04ea23eedab3da4c205cc42814e77c4eca5a1da19682630`. the platform is now version 4.0.0; the model identifier remains unchanged because its state, parameterization and observation law are retained.

the extraction removed streamlit caching/decorators and sqlalchemy persistence, not the mathematics. the server executes the same pure-python filter, smoother, likelihood, optimization, mixture quantiles, backtest and simulation functions. input/output loads are pounds internally; kilograms use the exact factor `2.2046226218487757`. changing display units does not change the state.

## retained state and transition

the state is fresh capacity and a signed fatigue/readiness offset:

\[
x_t=(s_t,f_t)^\top,\qquad c_t=s_t-f_t,\qquad h=(1,-1).
\]

for elapsed days \(\Delta\), let \(d=2^{-\Delta/h_f}\). before observing the next session:

\[
a_\Delta=\operatorname{diag}(1,d),\qquad
q_\Delta=\operatorname{diag}\left((c_0\sigma_s)^2\Delta,\;(c_0\sigma_f)^2(1-d^2)\right).
\]

\(c_0\) is the fixed reference from the first eligible session. \(\sigma_s\) is a fractional strength random-walk standard deviation per square-root day; \(\sigma_f\) is a fractional stationary fatigue standard deviation, not a daily variance. the second term is the exact discrete covariance for the specified exponential stationary process. real elapsed time, including partial days, is used.

all sets contribute a modeled stress dose, including warm-ups and sets excluded from the capacity estimate. after the session observation update, fatigue receives the deterministic increment \(c_0 b u_t\). dose uses repetitions, load relative to \(c_0\), an intensity exponent, a near-failure multiplier and a warm-up multiplier. unknown rir uses 3 for dose only; it remains unknown for observation eligibility.

fatigue is signed; clipping it to zero would break the gaussian law. fresh capacity has no imposed ceiling or deterministic adaptation/growth law. future projections keep its conditional mean fixed while uncertainty grows.

## retained observation model

eligible sets have positive load, known rir no greater than 4, work-set type, inclusion enabled, and reps + rir no greater than 10. their rir-adjusted e1rm is

\[
y_j=\frac{36w_j}{37-n_j-\operatorname{rir}_j},\qquad n_j=\text{repetitions}.
\]

eligibility limits avoid treating long/high-rir sets as equally reliable maximal-strength observations. rejected observations still retain their workload. per-set variance propagates assumed rir noise through the derivative of the e1rm formula and adds a rep-dependent set-error term. it depends on the fixed reference and set design, not on the observed weight/residual in a way that rewards convenient fits.

## next-session working load

the forecast's available capacity is a predicted rir-adjusted e1rm-like quantity, distinct from fresh capacity and the signed fatigue offset. for a selected set scheme with repetitions \(n\) and target rir \(r\), the working-load recommendation in pounds inverts the existing observation equation:

\[
w_{\mathrm{work}} = c_{\mathrm{available}}\frac{37-n-r}{36}.
\]

the same positive factor transforms the forecast's lower and upper predictive bounds. the requested set count is returned as part of the prescription and changes observation uncertainty; it does not by itself change the mean per-set load. this model does not simulate fatigue between sets within the proposed session. the backend stores the unrounded load in pounds with the immutable forecast; clients round the displayed target to a practical increment in the user's chosen unit. if available capacity is nonpositive, no working-load target is shown. a range extending below zero is clipped to zero only for the displayed working-load bound, with an explicit note.

sets in one session share an observation-error component. if independent variances are \(r_j\), the shared variance is \(r_{\mathrm{session}}\), and \(w=\sum_j 1/r_j\), the precision-weighted session mean has variance

\[
\bar r=r_{\mathrm{session}}+1/w.
\]

repeated sets therefore cannot eliminate the shared noise floor. the likelihood retains the entire correlated observation block, including within-session contrasts; it is not just the scalar session-mean likelihood with those contrasts discarded. the implementation uses stable determinant-lemma expressions and a joseph covariance update.

## retained initialization, smoothing and calibration

the first eligible session establishes the reference and initial uncertainty and is excluded from the fitted predictive likelihood. earlier ineligible sessions can still contribute decayed stress to initial fatigue. correlated initial fresh/fatigue uncertainty avoids an unjustified claim that initial fatigue is known.

the rts smoother retains cross-covariance with the final state. reported retrospective gain uses that cross-covariance when estimating uncertainty in the difference between first and final fresh capacity; it does not merely subtract the initial filtered value from the final filtered value.

calibration defaults to log half-life and log dose coefficient, with other assumptions fixed. likelihood optimization uses bounded multi-start l-bfgs-b and a weak prior, and requires six eligible sessions. optional extra fitted noise fields are explicitly exposed as advanced choices. a finite log grid integrates half-life/dose uncertainty, with other assumptions fixed; forecast intervals are gaussian-mixture quantiles, not a normal approximation based only on mixture variance.

the weak prior is not represented as a learned population distribution. opt-in population fitting requires five other consenting lifters, each with at least 12 eligible sessions for the same normalized lift name. it excludes the target and data after the target's history cutoff. hyperparameter uncertainty is not integrated. this remains approximate empirical bayes, not a fully fitted hierarchical posterior.

profile likelihood is unpenalized while selected nuisance parameters are refitted. the backtest begins from default assumptions and tunes on the chronological training prefix only. it compares the two-state predictor against last-session and ewma baselines. these scores condition on realized set design; immutable pre-issued forecasts are tracked separately.

## one corrected edge case

the streamlit grid-update code selected new log-likelihood contributions with a strict timestamp test: session time greater than the calibration cutoff. a new, distinctly labelled session can share that cutoff timestamp. its state update happened, but its likelihood contribution could be omitted from the parameter-grid weight update.

the port selects contributions by chronological session position after the validated training prefix instead:

\[
\log w_k^{\mathrm{new}}=\log w_k^{\mathrm{train}}+
\sum_{j\ge n_{\mathrm{train}}}\log p(y_j\mid y_{<j},\theta_k).
\]

the implementation accounts for leading ineligible sessions that precede filter initialization. a regression test compares the resulting mixture weights with independently constructed likelihood updates for an appended same-timestamp session. ordinary distinct-time histories retain the earlier behavior.

## what this does not establish

passing numerical tests establishes implementation consistency, not physiological validity. fresh capacity and fatigue can remain weakly identifiable; reporting mistakes, correlated rir bias, exercise interactions, injury, program changes and unobserved stress can violate the assumptions. interval coverage is conditional on the selected model/noise assumptions except for the explicitly integrated half-life/dose grid. synthetic recovery is a diagnostic, not evidence that an individual lifter's inferred half-life is accurate.

no strength ceiling, logarithmic growth law, individualized e1rm coefficient, injury-risk estimator or cross-exercise fatigue coupling was added during this port.
