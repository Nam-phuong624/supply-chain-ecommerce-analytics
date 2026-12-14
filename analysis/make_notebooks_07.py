"""Biên soạn notebook Phase 7 - dự báo, tồn kho, LP, Monte Carlo, process mining, cost-to-serve, ML trễ hạn
(python analysis/make_notebooks_07.py). Thứ tự chạy theo tên file: scenarios cần safety_stock (inventory) chạy trước."""
from pathlib import Path

from nbbuild import build

NB = Path(__file__).parent / "notebooks"
HEAD = ("code", "from logipulse.analysis.plotting import reset_findings\n"
                "from logipulse.analysis.db import write_table, save_json\nfrom logipulse.config import ROOT\nimport json\nreset_findings(NB_NAME)")

cts = [HEAD,
    ("md", "## P7. Lãi/lỗ trên mỗi đơn ở đâu? Cost-to-serve & driver tree (dữ liệu giả lập)"),
    ("code", """
o = q('''with prim as (select oi.order_id, p.category,
                 row_number() over (partition by oi.order_id order by oi.line_amount_vnd desc, oi.item_no) rn
                 from marts.fct_order_item oi join marts.dim_product p using (sku))
         select o.*, pr.region, pa.zone, pa.carrier_code, pa.weight_kg, prim.category
         from marts.fct_order o join marts.dim_province pr on pr.province_code = o.ship_to_province_code
         left join marts.fct_parcel pa using (order_id) left join prim on prim.order_id = o.order_id and prim.rn = 1
         where not o.is_cancelled''')
comp = ['cogs_vnd', 'landed_freight_vnd', 'pick_pack_vnd', 'last_mile_cost_vnd', 'payment_fee_vnd', 'cod_fee_vnd', 'return_cost_vnd']
o['loss'] = o.contribution_margin_vnd < 0
def grp(col):
    g = o.groupby(col, dropna=False)
    t = pd.DataFrame({'orders': g.size(), 'cost_to_serve_per_order_vnd': g.cost_to_serve_vnd.mean(),
                      'contribution_margin_per_order_vnd': g.contribution_margin_vnd.mean(),
                      'net_revenue_per_order_vnd': g.net_revenue_vnd.mean(), 'loss_making_share': g.loss.mean()})
    t['cts_pct_net_revenue'] = t.cost_to_serve_per_order_vnd / t.net_revenue_per_order_vnd
    return t.reset_index().rename(columns={col: 'key'}).assign(key=lambda d: d.key.fillna('unknown').astype(str))
byp, bypm, byz, byc, bycat = grp('ship_to_province_code'), grp('payment_method'), grp('zone'), grp('carrier_code'), grp('category')
display(bypm.round(3)); display(byz.round(3))
"""),
    ("code", """
import statsmodels.formula.api as smf
net = o.net_revenue_vnd.sum()
tree = [{'component': c.replace('_vnd', ''), 'per_order_vnd': float(o[c].mean()), 'share_of_net_revenue': float(o[c].sum() / net)} for c in comp]
d = o.dropna(subset=['zone']).assign(cod=lambda x: (x.payment_method == 'cod').astype(int), returned=lambda x: x.is_returned.astype(int),
                                     campaign=lambda x: x.campaign_code.notna().astype(int))
reg = smf.ols('contribution_margin_vnd ~ C(zone) + cod + returned + campaign + items_count + weight_kg + C(warehouse_id)', data=d).fit(cov_type='HC1')
coefs = [{'driver': k, 'effect_vnd_per_order': float(v), 'pvalue': float(reg.pvalues[k])} for k, v in reg.params.items() if k != 'Intercept']
coefs = sorted(coefs, key=lambda r: -abs(r['effect_vnd_per_order']))
fig, ax = plt.subplots(figsize=(9, 4))
t = pd.DataFrame(tree).set_index('component').per_order_vnd.sort_values()
t.plot(kind='barh', ax=ax, color='#0891b2'); ax.set_title(f'Chi phí TB mỗi đơn theo thành phần (CTS {o.cost_to_serve_vnd.mean():,.0f} VND)')
savefig('07_cost_components')
fig, ax = plt.subplots(figsize=(11, 4))
bp = byp.sort_values('contribution_margin_per_order_vnd')
ax.bar(bp.key, bp.contribution_margin_per_order_vnd, color=np.where(bp.contribution_margin_per_order_vnd < 0, '#dc2626', '#16a34a'))
ax.tick_params(axis='x', rotation=90); ax.set_title('Lợi nhuận góp TB/đơn theo tỉnh nhận'); savefig('07_cm_by_province')
res = {'cost_to_serve_per_order_vnd': float(o.cost_to_serve_vnd.mean()),
       'contribution_margin_per_order_vnd': float(o.contribution_margin_vnd.mean()),
       'net_revenue_per_order_vnd': float(o.net_revenue_vnd.mean()), 'n_orders': int(len(o)),
       'loss_making_share': float(o.loss.mean()),
       'by_province': byp.to_dict('records'), 'by_payment_method': bypm.to_dict('records'), 'by_zone': byz.to_dict('records'),
       'by_carrier': byc.to_dict('records'), 'by_category': bycat.to_dict('records'),
       'drivers': {'cost_tree': tree, 'margin_regression': {'model': 'OLS CM/đơn ~ zone + COD + trả hàng + chiến dịch + số dòng + cân nặng + kho (HC1)',
                                                            'r2': float(reg.rsquared), 'coefficients': coefs}},
       'definition': 'cost_to_serve = landed_freight + pick_pack + last_mile + payment_fee + cod_fee + return_cost (fct_order, đơn không hủy)'}
save_json(res, 'phase7/cost_to_serve.json')
worst = byp.sort_values('contribution_margin_per_order_vnd').iloc[0]; z = byz.set_index('key')
finding(NB_NAME, f"Chi phí phục vụ TB {res['cost_to_serve_per_order_vnd']:,.0f} VND/đơn, lợi nhuận góp TB {res['contribution_margin_per_order_vnd']:,.0f} VND; {res['loss_making_share']*100:.1f}% đơn bị lỗ.", 'reports/phase7/cost_to_serve.json')
finding(NB_NAME, f"Tỉnh có lợi nhuận góp/đơn thấp nhất là {worst.key} ({worst.contribution_margin_per_order_vnd:,.0f} VND, {worst.loss_making_share*100:.1f}% đơn lỗ); last-mile chiếm {tree[3]['share_of_net_revenue']*100:.1f}% doanh thu thuần.", 'reports/phase7/cost_to_serve.json')
"""),
]

delay = [HEAD,
    ("md", "## P8. Kiện nào có nguy cơ trễ tại thời điểm bàn giao? (LightGBM vs logistic, temporal split, SHAP)\n"
           "Chỉ dùng thông tin biết tại lúc bàn giao. Mưa ngày bàn giao/ngày kế tiếp tại tỉnh nhận coi như dự báo thời tiết có sẵn."),
    ("code", """
p = q('''with load as (select warehouse_id, carrier_code, handover_ts_local::date d, count(*) n
                    from marts.fct_parcel where handover_ts_local is not null group by all)
         select pa.parcel_id, pa.zone, pa.service_level, pa.carrier_code, pa.warehouse_id, pa.is_cross_warehouse,
                pa.distance_km, pa.weight_kg, (pa.cod_amount_vnd > 0) is_cod, pa.dest_province_code,
                hour(pa.handover_ts_local) handover_hour, dayofweek(pa.handover_ts_local) handover_dow,
                date_diff('minute', pa.handover_ts_local, pa.promised_delivery_date + interval 1 day) / 60.0 slack_hours,
                date_diff('minute', pa.order_ts_local, pa.handover_ts_local) / 60.0 order_to_handover_hours,
                (dd.campaign_code is not null) is_campaign_day, l.n load_parcels,
                w0.rain_mm rain_handover_day, w1.rain_mm rain_next_day, pa.handover_ts_local::date handover_date,
                case when pa.is_on_time then 0 else 1 end is_late
         from marts.fct_parcel pa
         join load l on l.warehouse_id = pa.warehouse_id and l.carrier_code = pa.carrier_code and l.d = pa.handover_ts_local::date
         left join marts.dim_date dd on dd.date = pa.handover_ts_local::date
         left join marts.fct_weather_daily w0 on w0.province_code = pa.dest_province_code and w0.date = pa.handover_ts_local::date
         left join marts.fct_weather_daily w1 on w1.province_code = pa.dest_province_code and w1.date = pa.handover_ts_local::date + 1
         where pa.handover_ts_local is not null and pa.is_on_time is not null''')
cap = pd.read_csv(ROOT / 'config' / 'reference' / 'carrier_capacity.csv')
p['handover_date'] = pd.to_datetime(p.handover_date)
p = p.merge(cap[['warehouse_id', 'carrier_code', 'base_parcels_per_day', 'annual_growth_rate']], on=['warehouse_id', 'carrier_code'], how='left')
yrs = (p.handover_date.dt.year - 2022).clip(lower=0)
p['carrier_load_ratio'] = p.load_parcels / (p.base_parcels_per_day * (1 + p.annual_growth_rate) ** yrs)
FEATS = ['zone', 'service_level', 'carrier_code', 'warehouse_id', 'is_cross_warehouse', 'distance_km', 'weight_kg', 'is_cod',
         'handover_hour', 'handover_dow', 'slack_hours', 'order_to_handover_hours', 'is_campaign_day', 'carrier_load_ratio',
         'rain_handover_day', 'rain_next_day']
CATS = ['zone', 'service_level', 'carrier_code', 'warehouse_id']
for c_ in CATS:
    p[c_] = p[c_].astype('category')
for c_ in ['is_cross_warehouse', 'is_cod', 'is_campaign_day']:
    p[c_] = p[c_].astype(float)
cut = p.handover_date.max()
test_start = pd.Timestamp(cut.year, 1, 1); train_end = test_start - pd.Timedelta(days=14)  # 14 ngày đệm để nhãn train đã biết
tr = p[(p.handover_date <= train_end) & (p.handover_date >= train_end - pd.Timedelta(days=730))]; te = p[p.handover_date >= test_start]
print(len(tr), len(te), tr.is_late.mean(), te.is_late.mean())
"""),
    ("code", """
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.calibration import calibration_curve
Xb_tr = pd.get_dummies(tr[['zone', 'service_level']], dtype=float); Xb_te = pd.get_dummies(te[['zone', 'service_level']], dtype=float).reindex(columns=Xb_tr.columns, fill_value=0)
base = LogisticRegression(max_iter=1000).fit(Xb_tr, tr.is_late)
auc_b = roc_auc_score(te.is_late, base.predict_proba(Xb_te)[:, 1])
clf = lgb.LGBMClassifier(n_estimators=500, learning_rate=0.05, num_leaves=63, min_child_samples=200, subsample=0.8, subsample_freq=1,
                         colsample_bytree=0.8, verbose=-1, random_state=0)
clf.fit(tr[FEATS], tr.is_late, categorical_feature=CATS)
pt = clf.predict_proba(te[FEATS])[:, 1]
auc_m = roc_auc_score(te.is_late, pt); brier = brier_score_loss(te.is_late, pt); brier_b = brier_score_loss(te.is_late, base.predict_proba(Xb_te)[:, 1])
print('AUC model', round(auc_m, 4), 'baseline', round(auc_b, 4), 'Brier', round(brier, 4), 'baseline', round(brier_b, 4))
fy, fx = calibration_curve(te.is_late, pt, n_bins=10, strategy='quantile')
fig, ax = plt.subplots(figsize=(5, 5)); ax.plot(fx, fy, 'o-'); ax.plot([0, 1], [0, 1], 'k--', lw=0.8)
ax.set_xlabel('xác suất dự báo'); ax.set_ylabel('tỷ lệ trễ thực tế'); ax.set_title(f'Hiệu chỉnh mô hình trễ (Brier {brier:.3f})'); savefig('07_delay_calibration')
"""),
    ("code", """
import shap
MODEL_NAME = 'lgbm_delay_risk'
smp = te[FEATS].sample(5000, random_state=0)
sv = shap.TreeExplainer(clf.booster_).shap_values(smp)
sv = sv[1] if isinstance(sv, list) else sv
imp = pd.DataFrame({'model': MODEL_NAME, 'feature': FEATS, 'mean_abs_shap': np.abs(sv).mean(axis=0)}).sort_values('mean_abs_shap', ascending=False)
imp['rank'] = np.arange(1, len(imp) + 1)
write_table(imp, 'shap_importance')
ax = imp.set_index('feature').mean_abs_shap.sort_values().plot(kind='barh', figsize=(8, 5), color='#7c3aed')
ax.set_title('SHAP: yếu tố đẩy rủi ro trễ (mean |SHAP|, log-odds)'); savefig('07_delay_shap')
dm = {'target': 'is_late', 'model_name': MODEL_NAME, 'model': 'LightGBM', 'baseline': 'Logistic(zone + service_level)',
      'split': 'temporal', 'train_start': str(tr.handover_date.min().date()), 'train_end': str(train_end.date()), 'test_start': str(test_start.date()),
      'n_train': int(len(tr)), 'n_test': int(len(te)), 'late_rate_test': float(te.is_late.mean()),
      'auc_model': float(auc_m), 'auc_baseline': float(auc_b), 'calibration_brier': float(brier), 'calibration_brier_baseline': float(brier_b),
      'features': FEATS, 'top_features': imp.feature.head(5).tolist(),
      'notes': 'Đặc trưng chỉ gồm thông tin có tại thời điểm bàn giao; mưa ngày bàn giao/ngày sau tại tỉnh nhận coi như dự báo thời tiết.'}
save_json(dm, 'phase7/delay_model.json')
top = imp.iloc[0]
hi = te.assign(p=pt).nlargest(int(len(te) * 0.1), 'p')
finding(NB_NAME, f"Mô hình rủi ro trễ tại lúc bàn giao đạt AUC {auc_m:.3f} so với {auc_b:.3f} của logistic(zone, dịch vụ) trên dữ liệu {test_start:%Y} (Brier {brier:.3f}); yếu tố mạnh nhất: {top.feature}.", 'reports/phase7/delay_model.json')
finding(NB_NAME, f"10% kiện rủi ro cao nhất có tỷ lệ trễ thực tế {hi.is_late.mean()*100:.1f}% so với {te.is_late.mean()*100:.1f}% bình quân - nhóm nên ưu tiên chuyển express/cảnh báo khách.", 'analytics.shap_importance + fct_parcel')
"""),
]

forecast = [HEAD,
    ("md", "## P1. Dự báo lượt tàu tuần 4 cảng Việt Nam (dữ liệu thật PortWatch) - SES vs seasonal naive"),
    ("code", """
from logipulse.analysis import forecast as F
pw = q('''select port_code, date_trunc('week', date) wk, sum(portcalls) y from marts.fct_port_daily
          where port_code like 'VN_%' group by all order by all''')
pw['wk'] = pd.to_datetime(pw.wk)
pw = pw.groupby('port_code').apply(lambda g: g.iloc[1:-1], include_groups=False).reset_index(level=0)  # bỏ tuần đầu/cuối thiếu ngày
H, N_OR = 8, 8
rows, errs = [], []
for port, g in pw.groupby('port_code'):
    y = g.set_index('wk').y.astype(float)
    origins = [y.index[-1 - H - 8 * i] for i in range(N_OR)][::-1]
    for org in origins + [y.index[-1]]:
        hist = y.loc[:org].to_numpy(); fut_idx = pd.date_range(org + pd.Timedelta(weeks=1), periods=H, freq='7D')
        act = y.reindex(fut_idx).to_numpy()
        r = F.ses_forecast(hist, H); sn = F.seasonal_naive(hist, H, 52)
        for k in range(H):
            lo, hi = r['q'][k + 1]
            base_row = {'series_id': f'port:{port}', 'level': 'port', 'forecast_origin': org.date(), 'target_date': fut_idx[k].date(),
                        'horizon': k + 1, 'actual': None if np.isnan(act[k]) else float(act[k])}
            rows.append({**base_row, 'model': 'ses', 'yhat': r['yhat'][k], 'yhat_p10': max(0.0, r['yhat'][k] + lo), 'yhat_p50': r['yhat'][k], 'yhat_p90': r['yhat'][k] + hi})
            rows.append({**base_row, 'model': 'seasonal_naive_52', 'yhat': sn[k], 'yhat_p10': None, 'yhat_p50': sn[k], 'yhat_p90': None})
        if org != y.index[-1]:
            errs.append({'port': port, 'origin': org, 'mase_model': F.mase(act, r['yhat'], hist, 1), 'mase_naive': F.mase(act, sn, hist, 1)})
pf = pd.DataFrame(rows); pe = pd.DataFrame(errs)
bt = pf[pf.actual.notna() & (pf.model == 'ses')]
cov_port = F.coverage(bt.actual, bt.yhat_p10, bt.yhat_p90)
port_res = {'model': 'Simple exponential smoothing (alpha tối ưu SSE)', 'metric': 'MASE (thang đo naive 1 bước trong mẫu)',
            'model_score': float(pe.mase_model.mean()), 'baseline_name': 'seasonal naive 52 tuần', 'baseline_score': float(pe.mase_naive.mean()),
            'n_origins': N_OR, 'horizon': H, 'horizon_unit': 'tuần', 'interval_coverage_p10_p90': cov_port, 'series': sorted(pw.port_code.unique().tolist()),
            'by_port': pe.groupby('port').mean(numeric_only=True).to_dict('index')}
display(port_res)
"""),
    ("code", """
fig, axs = plt.subplots(2, 2, figsize=(12, 6), sharex=True)
last_org = pf.forecast_origin.max()
for ax, (port, g) in zip(axs.flat, pw.groupby('port_code')):
    gg = g[g.wk >= g.wk.max() - pd.Timedelta(weeks=104)]; ax.plot(gg.wk, gg.y, lw=0.8, label='thực tế')
    f_ = pf[(pf.series_id == f'port:{port}') & (pf.model == 'ses') & (pf.forecast_origin == last_org)]
    ax.plot(pd.to_datetime(f_.target_date), f_.yhat, color='r'); ax.fill_between(pd.to_datetime(f_.target_date), f_.yhat_p10, f_.yhat_p90, color='r', alpha=0.2)
    ax.set_title(port)
fig.suptitle('Lượt tàu/tuần: dự báo 8 tuần (P10-P90)'); savefig('07_port_forecast')
finding(NB_NAME, f"Dự báo lượt tàu 8 tuần (4 cảng VN, {N_OR} gốc rolling): MASE {port_res['model_score']:.2f} so với {port_res['baseline_score']:.2f} của seasonal naive; khoảng P10-P90 phủ {cov_port*100:.0f}% giá trị thực.", 'reports/phase7/forecast_backtest.json', 'thật')
"""),
    ("md", "## P2. Dự báo đơn/ngày 28 ngày phân cấp: toàn quốc → kho → kho×ngành, hòa hợp OLS"),
    ("code", """
d = q('''with prim as (select oi.order_id, p.category,
                 row_number() over (partition by oi.order_id order by oi.line_amount_vnd desc, oi.item_no) rn
                 from marts.fct_order_item oi join marts.dim_product p using (sku))
         select o.order_date, o.warehouse_id, prim.category, count(*) n
         from marts.fct_order o join prim on prim.order_id = o.order_id and prim.rn = 1 group by all''')
cal = q("select date, campaign_code from marts.dim_date").assign(date=lambda x: pd.to_datetime(x.date)).set_index('date').campaign_code
d['order_date'] = pd.to_datetime(d.order_date); d['bottom'] = d.warehouse_id + '|' + d.category
idx = pd.date_range(d.order_date.min(), d.order_date.max())
B = d.pivot_table(index='order_date', columns='bottom', values='n', aggfunc='sum').reindex(idx).fillna(0)
bottom = sorted(B.columns); whs = sorted(d.warehouse_id.unique())
parents = {'national': bottom, **{w: [b for b in bottom if b.startswith(w + '|')] for w in whs}}
S, names = F.summing_matrix(bottom, parents)
Y = pd.DataFrame(B[bottom].to_numpy() @ S.T, index=idx, columns=names)
level = {n: ('national' if n == 'national' else 'warehouse' if n in whs else 'warehouse_category') for n in names}
H, N_OR = 28, 8
last = idx[-1]
origins = [last - pd.Timedelta(days=H * (i + 1)) for i in range(N_OR)][::-1]
"""),
    ("code", """
import time
t0 = time.time(); rows = []
for org in origins + [last]:
    base = {n: F.glm_forecast(Y[n], cal, org, H) for n in names}
    yh = np.vstack([base[n].yhat.to_numpy() for n in names])
    rec = np.maximum(F.ols_reconcile(S, yh), 0)
    fut = base[names[0]].index
    for i, n in enumerate(names):
        act = Y[n].reindex(fut).to_numpy() if org != last else np.full(H, np.nan)
        sn = F.seasonal_naive(Y[n].loc[:org].to_numpy(), H, 7)
        lq10, lq90 = base[n].lq10.iloc[0], base[n].lq90.iloc[0]
        for k in range(H):
            common = {'series_id': n, 'level': level[n], 'forecast_origin': org.date(), 'target_date': fut[k].date(), 'horizon': k + 1,
                      'actual': None if np.isnan(act[k]) else float(act[k])}
            rows.append({**common, 'model': 'glm_poisson', 'yhat': yh[i, k], 'yhat_p10': max(0.0, (yh[i, k] + 1) * np.exp(lq10) - 1),
                         'yhat_p50': yh[i, k], 'yhat_p90': (yh[i, k] + 1) * np.exp(lq90) - 1})
            rows.append({**common, 'model': 'reconciled', 'yhat': rec[i, k], 'yhat_p10': max(0.0, (rec[i, k] + 1) * np.exp(lq10) - 1),
                         'yhat_p50': rec[i, k], 'yhat_p90': (rec[i, k] + 1) * np.exp(lq90) - 1})
            rows.append({**common, 'model': 'seasonal_naive_7', 'yhat': sn[k], 'yhat_p10': None, 'yhat_p50': sn[k], 'yhat_p90': None})
df = pd.DataFrame(rows); print(len(df), 'dòng', round(time.time() - t0, 1), 's')
bt = df[df.actual.notna()]
sc = bt.groupby(['model', 'level']).apply(lambda g: F.wape(g.actual, g.yhat), include_groups=False).unstack()
display(sc.round(4))
rb = bt[bt.model == 'reconciled']
cov_dem = F.coverage(rb.actual, rb.yhat_p10, rb.yhat_p90)
w_model = F.wape(rb.actual, rb.yhat); w_naive = F.wape(bt[bt.model == 'seasonal_naive_7'].actual, bt[bt.model == 'seasonal_naive_7'].yhat)
nat = bt[bt.level == 'national']
dem_res = {'model': 'Poisson GLM (xu hướng + thứ + Fourier + lịch chiến dịch) từng chuỗi, hòa hợp OLS (model=reconciled)', 'metric': 'WAPE (gộp mọi chuỗi các cấp)',
           'model_score': w_model, 'baseline_name': 'seasonal naive 7 ngày', 'baseline_score': w_naive,
           'n_origins': N_OR, 'horizon': H, 'horizon_unit': 'ngày', 'interval_coverage_p10_p90': cov_dem,
           'wape_by_level': {lv: {m: float(sc.loc[m, lv]) for m in sc.index} for lv in sc.columns},
           'national_wape_reconciled': F.wape(nat[nat.model == 'reconciled'].actual, nat[nat.model == 'reconciled'].yhat),
           'national_wape_naive': F.wape(nat[nat.model == 'seasonal_naive_7'].actual, nat[nat.model == 'seasonal_naive_7'].yhat),
           'n_series': len(names), 'hierarchy': {'national': 1, 'warehouse': len(whs), 'warehouse_category': len(bottom)}}
display({k: v for k, v in dem_res.items() if k != 'wape_by_level'})
"""),
    ("code", """
allf = pd.concat([pf, df], ignore_index=True)
for c_ in ['yhat', 'yhat_p10', 'yhat_p50', 'yhat_p90', 'actual']:
    allf[c_] = allf[c_].astype(float)
allf['horizon'] = allf.horizon.astype(int)
write_table(allf, 'forecast')
save_json({'port_calls': port_res, 'demand': dem_res}, 'phase7/forecast_backtest.json')
g = df[(df.series_id == 'national') & (df.model.isin(['reconciled', 'seasonal_naive_7']))]
fig, ax = plt.subplots(figsize=(12, 4)); hist = Y.national.loc[last - pd.Timedelta(days=150):]
ax.plot(hist.index, hist, lw=0.8, color='k', label='thực tế')
for org in origins[-3:] + [last]:
    f_ = g[(g.forecast_origin == org.date()) & (g.model == 'reconciled')]
    ax.plot(pd.to_datetime(f_.target_date), f_.yhat, color='#2563eb'); ax.fill_between(pd.to_datetime(f_.target_date), f_.yhat_p10, f_.yhat_p90, color='#2563eb', alpha=0.15)
ax.set_title('Đơn/ngày toàn quốc: dự báo 28 ngày đã hòa hợp (P10-P90) - bắt được đỉnh ngày đôi nhờ lịch chiến dịch'); savefig('07_demand_forecast')
finding(NB_NAME, f"Dự báo đơn 28 ngày phân cấp ({len(names)} chuỗi, {N_OR} gốc): WAPE {w_model*100:.1f}% so với {w_naive*100:.1f}% của seasonal naive 7 ngày; toàn quốc {dem_res['national_wape_reconciled']*100:.1f}% vs {dem_res['national_wape_naive']*100:.1f}%; khoảng P10-P90 phủ {cov_dem*100:.0f}%.", 'reports/phase7/forecast_backtest.json')
"""),
]

inventory = [HEAD,
    ("md", "## P3. Tồn kho: ABC-XYZ, safety stock, điểm đặt hàng & mô phỏng Monte Carlo chính sách"),
    ("code", """
from logipulse.analysis import ops as O
cut = pd.Timestamp(q("select max(order_date) d from marts.fct_order").d[0])
start = cut - pd.Timedelta(days=364)
dm = q(f'''with x as (select o.warehouse_id, oi.sku, o.order_date, sum(oi.qty) u, sum(oi.line_amount_vnd) gmv
                     from marts.fct_order_item oi join marts.fct_order o using (order_id)
                     where not o.is_cancelled and oi.qty > 0 and o.order_date between date '{start.date()}' and date '{cut.date()}' group by all),
           w as (select warehouse_id, sku, date_trunc('week', order_date) wk, sum(u) u from x group by all)
           select x.warehouse_id, x.sku, sum(u) units, sum(u*u) units_sq, sum(gmv) gmv,
                  (select sum(w.u * w.u) from w where w.warehouse_id = x.warehouse_id and w.sku = x.sku) wk_sq
           from x group by all''')
N = 365; NW = 52
dm['demand_mean_daily'] = dm.units / N
dm['demand_sd_daily'] = np.sqrt(np.maximum(dm.units_sq / N - dm.demand_mean_daily ** 2, 0) * N / (N - 1))
wm = dm.units / NW; dm['cv_weekly'] = np.sqrt(np.maximum(dm.wk_sq / NW - wm ** 2, 0) * NW / (NW - 1)) / wm
dm['abc_class'] = dm.groupby('warehouse_id', group_keys=False).gmv.apply(O.abc_class)
dm['xyz_class'] = O.xyz_class(dm.cv_weekly)
lt = q('''select pl.warehouse_id, pl.sku, pl.supplier_id, date_diff('day', pl.po_date, s.wh_arrival_date) lt, pl.po_date
          from marts.fct_po_line pl join marts.fct_inbound_shipment s using (po_id) where s.wh_arrival_date is not null''')
lt['po_date'] = pd.to_datetime(lt.po_date)
ltr = lt[lt.po_date >= cut - pd.Timedelta(days=730)]
ls = ltr.groupby(['warehouse_id', 'supplier_id']).lt.agg(lead_time_mean_days='mean', lead_time_sd_days='std', n_po='size').reset_index()
prod = q("select sku, supplier_id, unit_cost_usd from marts.dim_product")
dm = dm.merge(prod, on='sku').merge(ls, on=['warehouse_id', 'supplier_id'], how='inner')
dm['lead_time_sd_days'] = dm.lead_time_sd_days.fillna(0)
print(len(dm), dm.groupby(['abc_class', 'xyz_class']).size().to_dict())
"""),
    ("code", """
fx = float(pd.read_csv(ROOT / 'config' / 'reference' / 'cost_rates.csv').query("cost_type == 'fx_rate'").rate.iloc[0])
dm['service_level_target'] = dm.abc_class.map(O.SERVICE_BY_ABC)
ss, rop = O.safety_stock(dm.demand_mean_daily, dm.demand_sd_daily, dm.lead_time_mean_days, dm.lead_time_sd_days, dm.service_level_target)
dm['safety_stock_units'] = ss; dm['reorder_point_units'] = rop
# điểm đặt hàng hiện tại: vị thế tồn (on-hand + đang về - backorder) cuối ngày trước mỗi lần đặt PO, trung vị
ip = q(f'''select pl.warehouse_id, pl.sku, median(i.on_hand_qty + i.inbound_open_qty - i.backorder_qty) ip, median(pl.qty_ordered) q
           from marts.fct_po_line pl join marts.fct_inventory_daily i
             on i.warehouse_id = pl.warehouse_id and i.sku = pl.sku and i.snapshot_date = pl.po_date - 1
           where pl.po_date >= date '{(cut - pd.Timedelta(days=730)).date()}' group by all''')
dm = dm.merge(ip, on=['warehouse_id', 'sku'], how='left')
dm['current_reorder_point_units'] = dm.ip.fillna(dm.reorder_point_units).clip(lower=0)
dm['order_qty'] = dm.q.fillna(dm.demand_mean_daily * 28).clip(lower=1)
out = dm[['warehouse_id', 'sku', 'abc_class', 'xyz_class', 'service_level_target', 'demand_mean_daily', 'demand_sd_daily',
          'lead_time_mean_days', 'lead_time_sd_days', 'safety_stock_units', 'reorder_point_units', 'current_reorder_point_units']]
write_table(out, 'safety_stock')
display(out.groupby(['abc_class', 'xyz_class']).agg(n=('sku', 'size'), ss=('safety_stock_units', 'mean'), rop=('reorder_point_units', 'mean'), cur=('current_reorder_point_units', 'mean')).round(1))
"""),
    ("code", """
import time
t0 = time.time(); N_SIMS = 200
samp = dm.groupby(['abc_class', 'xyz_class'], group_keys=False).apply(lambda g: g.sample(min(len(g), 15), random_state=0), include_groups=True)
res = []
for i, r in enumerate(samp.itertuples()):
    uc = r.unit_cost_usd * fx
    kw = dict(d_mean=r.demand_mean_daily, d_sd=r.demand_sd_daily, lt_mean=r.lead_time_mean_days, lt_sd=r.lead_time_sd_days,
              order_qty=r.order_qty, unit_cost=uc, n_sims=N_SIMS, seed=i)
    cur = O.simulate_policy(rop=r.current_reorder_point_units, **kw); rec = O.simulate_policy(rop=r.reorder_point_units, **kw)
    res.append({'warehouse_id': r.warehouse_id, 'sku': r.sku, 'abc': r.abc_class, 'xyz': r.xyz_class, 'w': r.demand_mean_daily * uc,
                'fill_cur': cur['fill_rate'], 'fill_rec': rec['fill_rate'], 'inv_cur': cur['avg_inventory_value'], 'inv_rec': rec['avg_inventory_value']})
sim = pd.DataFrame(res); print(len(sim), 'SKU-kho mô phỏng', round(time.time() - t0, 1), 's')
wf = lambda c_: float(np.average(sim[c_], weights=sim.w))
pol = {'service_level_target': {k: float(v) for k, v in O.SERVICE_BY_ABC.items()}, 'service_level_target_weighted': float(np.average(dm.service_level_target, weights=dm.gmv)),
       'policy': 'Xem xét hằng tuần (R=7), đặt bội số Q khi vị thế tồn <= ROP; SS = z·sqrt((L+R)σd² + d²σL²)',
       'n_sims': N_SIMS, 'horizon_days': 365, 'n_sku_warehouse_simulated': int(len(sim)), 'sampling': 'tối đa 15 SKU-kho mỗi nhóm ABC×XYZ',
       'simulated_fill_rate_current': wf('fill_cur'), 'simulated_fill_rate_recommended': wf('fill_rec'),
       'avg_inventory_value_current_vnd': float(sim.inv_cur.sum()), 'avg_inventory_value_recommended_vnd': float(sim.inv_rec.sum()),
       'by_abc': sim.groupby('abc')[['fill_cur', 'fill_rec', 'inv_cur', 'inv_rec']].mean().to_dict('index'),
       'demand_window': [str(start.date()), str(cut.date())]}
save_json(pol, 'phase7/inventory_policy.json'); display(pol)
fig, ax = plt.subplots(figsize=(7, 5))
ax.scatter(sim.inv_cur / 1e6, sim.fill_cur, s=10, label='hiện tại'); ax.scatter(sim.inv_rec / 1e6, sim.fill_rec, s=10, label='đề xuất')
ax.set_xscale('log'); ax.set_xlabel('giá trị tồn TB (triệu VND)'); ax.set_ylabel('fill rate'); ax.legend()
ax.set_title('Mô phỏng 200 lần/SKU: chính sách đề xuất vs hiện tại'); savefig('07_inventory_policy_sim')
finding(NB_NAME, f"Mô phỏng {N_SIMS} lần × {len(sim)} SKU-kho: chính sách safety stock theo ABC đạt fill rate {pol['simulated_fill_rate_recommended']*100:.1f}% so với {pol['simulated_fill_rate_current']*100:.1f}% hiện tại; giá trị tồn TB {pol['avg_inventory_value_recommended_vnd']/1e9:.2f} so với {pol['avg_inventory_value_current_vnd']/1e9:.2f} tỷ VND.", 'reports/phase7/inventory_policy.json')
finding(NB_NAME, f"Phân loại {len(dm):,} SKU-kho: {(dm.abc_class=='A').mean()*100:.0f}% là nhóm A (80% GMV), {(dm.xyz_class=='Z').mean()*100:.0f}% nhu cầu rất biến động (Z, CV tuần > 1); lead time nhập TB {dm.lead_time_mean_days.mean():.0f} ngày.", 'analytics.safety_stock')
"""),
]

lp = [HEAD,
    ("md", "## P4. Phân bổ tỉnh → kho → hãng tối ưu (quy hoạch tuyến tính, HiGHS)\n"
           "Chi phí/kiện và OTD ước lượng từ lịch sử 365 ngày (gồm xuất kho chéo), co về trung bình hãng×zone khi ít mẫu. "
           "Phạt trễ = CLV 12 tháng TB × (1 − hệ số mua lại khi trễ) từ Phase 6."),
    ("code", """
from logipulse.analysis import ops as O
cut = pd.Timestamp(q("select max(handover_ts_local)::date d from marts.fct_parcel").d[0])
h = q(f'''select dest_province_code province_code, warehouse_id, carrier_code, zone, count(*) n,
                 avg(shipping_cost_vnd) cost, avg(case when is_on_time then 1.0 else 0 end) otd,
                 count(*) filter (where handover_ts_local::date > date '{(cut - pd.Timedelta(days=90)).date()}') n90
          from marts.fct_parcel where handover_ts_local::date > date '{(cut - pd.Timedelta(days=365)).date()}'
            and is_on_time is not null and carrier_code <> 'UNKNOWN' group by all''')
cz = h.groupby(['carrier_code', 'zone']).apply(lambda g: pd.Series({'otd_cz': np.average(g.otd, weights=g.n), 'cost_cz': np.average(g.cost, weights=g.n)}), include_groups=False).reset_index()
h = h.merge(cz, on=['carrier_code', 'zone'])
K_SHR = 50.0
h['expected_otd'] = (h.n * h.otd + K_SHR * h.otd_cz) / (h.n + K_SHR)
rates = pd.read_csv(ROOT / 'config' / 'reference' / 'cost_rates.csv').query("cost_type == 'pick_pack'").set_index('applies_to').rate
h['cost_per_parcel_vnd'] = (h.n * h.cost + K_SHR * h.cost_cz) / (h.n + K_SHR) + h.warehouse_id.map(rates)
# gộp các zone trong cùng (tỉnh, kho, hãng) theo trọng số số kiện -> mỗi phương án một dòng
h = h.groupby(['province_code', 'warehouse_id', 'carrier_code']).apply(lambda g: pd.Series({
        'n': g.n.sum(), 'n90': g.n90.sum(), 'expected_otd': np.average(g.expected_otd, weights=g.n),
        'cost_per_parcel_vnd': np.average(g.cost_per_parcel_vnd, weights=g.n)}), include_groups=False).reset_index()
demand = h.groupby('province_code').n90.sum() / 90.0
pr = json.loads((ROOT / 'reports' / 'phase6' / 'param_recovery.json').read_text(encoding='utf-8'))['params']
clv = json.loads((ROOT / 'reports' / 'phase6' / 'clv.json').read_text(encoding='utf-8'))
rr = pr['late_first_order_repurchase_ratio_180d']['estimate']
penalty = clv['clv_12m_mean_vnd'] * (1 - rr)
cap = pd.read_csv(ROOT / 'config' / 'reference' / 'carrier_capacity.csv')
yrs = cut.year - 2022
cap['cap'] = cap.base_parcels_per_day * (1 + cap.annual_growth_rate) ** yrs
carrier_cap = cap.set_index(['warehouse_id', 'carrier_code']).cap
wh_cap = q("select warehouse_id, daily_capacity_orders from marts.dim_warehouse").set_index('warehouse_id').daily_capacity_orders.astype(float)
print('tỉnh:', demand.size, 'kiện/ngày:', round(demand.sum(), 1), 'phạt trễ/kiện:', round(penalty), 'phương án:', len(h))
"""),
    ("code", """
cur = h[h.n90 > 0].copy(); cur['parcels_per_day'] = cur.n90 / 90.0
cur_s = O.allocation_summary(cur, penalty)
min_otd = cur_s['otd']
opt, info = O.solve_allocation(h[['province_code', 'warehouse_id', 'carrier_code', 'cost_per_parcel_vnd', 'expected_otd']], demand,
                               carrier_cap, wh_cap, min_otd, penalty)
opt_s = O.allocation_summary(opt[opt.parcels_per_day > 1e-9], penalty)
print(info['status'], cur_s, opt_s)
use = pd.concat([cur.assign(scenario='current'), opt[opt.parcels_per_day > 1e-9].assign(scenario='optimized')])
tab = use[['scenario', 'province_code', 'warehouse_id', 'carrier_code', 'parcels_per_day', 'cost_per_parcel_vnd', 'expected_otd']]
write_table(tab, 'lp_allocation')
cur_cost = cur_s['shipping_cost_per_day_vnd'] + cur_s['expected_late_penalty_per_day_vnd']
opt_cost = opt_s['shipping_cost_per_day_vnd'] + opt_s['expected_late_penalty_per_day_vnd']
lpj = {**info, 'objective_definition': 'Σ kiện/ngày × (chi phí giao + pick-pack + phạt trễ × (1 − OTD kỳ vọng))',
       'late_penalty_vnd_per_late_parcel': float(penalty), 'demand_window_days': 90, 'estimation_window_days': 365, 'shrinkage_k': K_SHR,
       'capacity_year_factor': f'(1+g)^{yrs}', 'min_otd_constraint': float(min_otd),
       'current_cost_per_day_vnd': float(cur_cost), 'optimized_cost_per_day_vnd': float(opt_cost),
       'current_shipping_cost_per_day_vnd': cur_s['shipping_cost_per_day_vnd'], 'optimized_shipping_cost_per_day_vnd': opt_s['shipping_cost_per_day_vnd'],
       'current_otd': cur_s['otd'], 'optimized_otd': opt_s['otd'], 'parcels_per_day': float(demand.sum()),
       'saving_per_year_vnd': float((cur_cost - opt_cost) * 365),
       'limitations': 'LP giả định kho được chọn luôn có hàng; xuất kho chéo hiện tại chủ yếu do hết hàng cục bộ nên phần tiết kiệm từ bỏ xuất chéo là cận trên.'}
save_json(lpj, 'phase7/lp_allocation.json'); display(lpj)
"""),
    ("code", """
sw = use.groupby(['scenario', 'carrier_code']).parcels_per_day.sum().unstack(0)
ax = sw.plot(kind='bar', figsize=(8, 4)); ax.set_ylabel('kiện/ngày'); ax.set_title('Phân bổ theo hãng: hiện tại vs tối ưu'); savefig('07_lp_carrier_mix')
cross = use.merge(q("select province_code, serving_warehouse_id from marts.dim_province"), on='province_code')
xs = cross.assign(x=cross.warehouse_id != cross.serving_warehouse_id).groupby('scenario').apply(lambda g: np.average(g.x, weights=g.parcels_per_day), include_groups=False)
finding(NB_NAME, f"LP phân bổ 34 tỉnh × 3 kho × hãng giảm chi phí kỳ vọng từ {cur_cost/1e6:.1f} xuống {opt_cost/1e6:.1f} triệu VND/ngày ({(1-opt_cost/cur_cost)*100:.1f}%, ≈ {lpj['saving_per_year_vnd']/1e9:.2f} tỷ VND/năm) trong khi OTD {opt_s['otd']*100:.1f}% ≥ hiện tại {min_otd*100:.1f}%.", 'reports/phase7/lp_allocation.json')
finding(NB_NAME, f"Tỷ lệ kiện xuất từ kho không phải kho phục vụ mặc định: {xs.get('current', 0)*100:.1f}% hiện tại → {xs.get('optimized', 0)*100:.1f}% sau tối ưu.", 'analytics.lp_allocation')
"""),
]

pm = [HEAD,
    ("md", "## P6. Process mining quy trình giao hàng (case = parcel_id, activity = event_type)"),
    ("code", """
from logipulse.analysis import ops as O
cut = pd.Timestamp(q("select max(order_ts_local)::date d from marts.fct_parcel").d[0])
paths = q(f'''select e.parcel_id, string_agg(e.event_type, ' > ' order by e.event_seq) variant_path,
                     date_diff('minute', min(p.order_ts_local), max(e.event_ts_local)) / 60.0 duration_hours,
                     count(*) filter (where e.event_type = 'PICK_STARTED') n_pick,
                     count(*) filter (where e.event_type = 'MISROUTED') n_mis,
                     count(*) filter (where e.event_type = 'DELIVERY_ATTEMPT_FAILED') n_fail
              from marts.fct_parcel_event e join marts.fct_parcel p using (parcel_id)
              where p.order_ts_local::date <= date '{(cut - pd.Timedelta(days=30)).date()}' group by 1''')
v = O.variant_table(paths)
write_table(v, 'process_variants')
display(v.head(12))
hp = v.iloc[0]
print('biến thể:', len(v), 'happy path:', hp.variant_path, round(hp.case_share, 3))
"""),
    ("code", """
import pm4py
smp = q('''select e.parcel_id case_id, e.event_type activity, e.event_ts_local ts, e.resource
           from marts.fct_parcel_event e where e.parcel_id in (select parcel_id from marts.fct_parcel using sample 20000 rows (reservoir, 42))''')
smp['ts'] = pd.to_datetime(smp.ts)
log = pm4py.format_dataframe(smp, case_id='case_id', activity_key='activity', timestamp_key='ts')
dfg, starts, ends = pm4py.discover_dfg(log)
print('pm4py DFG trên mẫu 20.000 kiện:', len(dfg), 'cạnh; bắt đầu', dict(starts), '; kết thúc', dict(ends))
edges = q(f'''with e as (select parcel_id, event_type a, event_ts_local ts,
                         lead(event_type) over w b, lead(event_ts_local) over w ts2
                  from marts.fct_parcel_event window w as (partition by parcel_id order by event_seq))
              select a, b, count(*) n, median(date_diff('minute', ts, ts2)) / 60.0 median_hours,
                     quantile_cont(date_diff('minute', ts, ts2), 0.9) / 60.0 p90_hours
              from e where b is not null group by 1, 2 order by n desc''')
n_cases = len(paths)
edges['case_share'] = edges.n / n_cases
freq = edges[edges.case_share >= 0.01].copy()
freq['wait_load_hours'] = freq.median_hours * freq.n
bott = freq.sort_values('median_hours', ascending=False).head(5)
display(bott)
"""),
    ("code", """
rework = ((paths.n_pick > 1) | (paths.n_mis > 0)).mean()
conf = float((paths.variant_path == hp.variant_path).mean())
pmj = {'n_cases': int(n_cases), 'n_variants': int(len(v)), 'happy_path': hp.variant_path, 'happy_path_share': float(hp.case_share),
       'conformance_rate': conf, 'conformance_definition': 'tỷ lệ case đi đúng chuỗi happy path (biến thể phổ biến nhất)',
       'rework_rate': float(rework), 'rework_definition': 'PICK_STARTED lặp lại hoặc có MISROUTED',
       'failed_attempt_rate': float((paths.n_fail > 0).mean()),
       'bottlenecks': [{'from': r.a, 'to': r.b, 'cases': int(r.n), 'median_hours': float(r.median_hours), 'p90_hours': float(r.p90_hours)} for r in bott.itertuples()],
       'dfg_edges': [{'from': r.a, 'to': r.b, 'count': int(r.n), 'median_hours': float(r.median_hours)} for r in edges.itertuples()],
       'pm4py_sample_dfg_edges': len(dfg), 'top_variants': v.head(10).to_dict('records')}
save_json(pmj, 'phase7/process_mining.json')
fig, ax = plt.subplots(figsize=(10, 4))
t = v.head(8).iloc[::-1]
ax.barh([p_[:70] + ('…' if len(p_) > 70 else '') for p_ in t.variant_path], t.case_share * 100); ax.set_xlabel('% case')
ax.set_title(f'8 biến thể phổ biến nhất (happy path {hp.case_share*100:.0f}%)'); savefig('07_process_variants')
fig, ax = plt.subplots(figsize=(9, 4))
bb = bott.assign(lbl=bott.a + ' → ' + bott.b).set_index('lbl').median_hours.sort_values()
bb.plot(kind='barh', ax=ax, color='#ea580c'); ax.set_xlabel('giờ chờ trung vị'); ax.set_title('Nút thắt: bước chuyển có thời gian chờ lớn nhất'); savefig('07_process_bottlenecks')
b0 = bott.iloc[0]
finding(NB_NAME, f"{n_cases:,} kiện, {len(v):,} biến thể quy trình; luồng chuẩn chiếm {hp.case_share*100:.1f}% (trung vị {hp.median_hours:.0f} giờ từ đặt đến kết thúc); tỷ lệ làm lại (pick lặp/giao nhầm tuyến) {rework*100:.2f}%.", 'analytics.process_variants')
finding(NB_NAME, f"Nút thắt lớn nhất là {b0.a} → {b0.b}: chờ trung vị {b0.median_hours:.1f} giờ (P90 {b0.p90_hours:.1f} giờ) trên {int(b0.n):,} lượt chuyển.", 'reports/phase7/process_mining.json')
"""),
]

scen = [HEAD,
    ("md", "## P5. Rủi ro doanh thu khi gián đoạn - Monte Carlo 2.000 lần/kịch bản\n"
           "Đầu vào ngẫu nhiên lấy từ ước lượng Phase 6 (DiD, GSCPI, hết hàng, mưa, mua lại) và phân phối thực nghiệm Phase 7."),
    ("code", """
from logipulse.analysis import ops as O
P6 = ROOT / 'reports' / 'phase6'
pr = json.loads((P6 / 'param_recovery.json').read_text(encoding='utf-8'))['params']
did = json.loads((P6 / 'redsea_did.json').read_text(encoding='utf-8'))
clv = json.loads((P6 / 'clv.json').read_text(encoding='utf-8'))
fx = float(pd.read_csv(ROOT / 'config' / 'reference' / 'cost_rates.csv').query("cost_type == 'fx_rate'").rate.iloc[0])
cut = pd.Timestamp(q("select max(order_date) d from marts.fct_order").d[0]); y0 = cut - pd.Timedelta(days=364)
sku = q(f'''select oi.sku, o.warehouse_id, sum(oi.line_amount_vnd) / 365.0 gmv_day
            from marts.fct_order_item oi join marts.fct_order o using (order_id)
            where not o.is_cancelled and o.order_date >= date '{y0.date()}' group by all''')
src = q('''select p.sku, s.supplier_id, s.default_lane_id lane_id, l.dest_port_code, l.is_redsea_exposed
           from marts.dim_product p join marts.dim_supplier s using (supplier_id) left join marts.dim_lane l on l.lane_id = s.default_lane_id''')
ss = q("select warehouse_id, sku, safety_stock_units, demand_mean_daily from analytics.safety_stock")
cyc = q('''select supplier_id, warehouse_id, median(gap) cycle_days from (
             select supplier_id, warehouse_id, date_diff('day', lag(po_date) over (partition by supplier_id, warehouse_id order by po_date), po_date) gap
             from (select distinct supplier_id, warehouse_id, po_date from marts.fct_po_line)) where gap > 0 group by all''')
m = sku.merge(src, on='sku').merge(ss, on=['warehouse_id', 'sku'], how='left').merge(cyc, on=['supplier_id', 'warehouse_id'], how='left')
m['buffer_days'] = (m.safety_stock_units / m.demand_mean_daily).replace([np.inf, -np.inf], np.nan).fillna(0).clip(upper=120)
m['cycle_days'] = m.cycle_days.fillna(m.cycle_days.median())
eu = m[m.is_redsea_exposed == True]
cm = m[(m.dest_port_code == 'VN_CAIMEP') & (m.warehouse_id == 'FC_HCM')]
print('SKU-kho nguồn EU:', len(eu), 'GMV/ngày', round(eu.gmv_day.sum() / 1e6, 1), 'tr; qua Cái Mép:', len(cm), round(cm.gmv_day.sum() / 1e6, 1), 'tr')
ship = q(f'''select s.lane_id, l.is_redsea_exposed, l.dest_port_code, count(*) / 365.0 per_day, avg(s.freight_cost_usd) freight, sum(s.freight_cost_usd) freight_year,
                    stddev(s.ocean_transit_days) sd_transit
             from marts.fct_inbound_shipment s join marts.dim_lane l using (lane_id)
             where s.mode <> 'truck' and s.booking_date >= date '{y0.date()}' group by all''')
gs = q("select * from marts.fct_gscpi_monthly")
gcol = [c_ for c_ in gs.columns if c_ not in ('month', 'month_start', 'date', 'month_key', 'year_month')][0]
sd_g = float(gs[gcol].std()); g_now = float(gs[gcol].iloc[-1])
"""),
    ("code", """
NS = 2000; rng = np.random.default_rng(7)
did_est, did_se = did['estimate_days'], did['se_cluster_lane_week']
eu_sd = float(ship[ship.is_redsea_exposed == True].sd_transit.mean())
st = pr['stockout_view_cart_drop']; st_se = (st['ci_high'] - st['ci_low']) / 3.92
gp = pr['gscpi_freight_cost_sensitivity']; g_se = (gp['ci_high'] - gp['ci_low']) / 3.92
div_mult = gp.get('diversion_cost_multiplier', 1.35)
rr = pr['late_first_order_repurchase_ratio_180d']['estimate']; rain = pr['rain_lastmile_delay_hours_per_10mm']
eu_ship_day = float(ship[ship.is_redsea_exposed == True].per_day.sum()); eu_freight = float(ship[ship.is_redsea_exposed == True].freight.mean())
rows, scen = [], []

def redsea(days, sid, name):
    extra = rng.normal(did_est, did_se, NS)[:, None] + rng.normal(0, eu_sd, (NS, 1))      # trễ thêm mỗi chu kỳ (ngày)
    lost = np.clip(rng.normal(st['estimate'], st_se, NS), 0, 1)[:, None]                    # tỷ lệ doanh số mất khi hết hàng
    dmult = rng.lognormal(0, 0.15, (NS, 1))                                                  # bất định nhu cầu
    cycles = (days / eu.cycle_days.to_numpy())[None, :]
    sod = O.stockout_days(extra, eu.buffer_days.to_numpy()[None, :] * rng.uniform(0.6, 1.0, (NS, 1)), np.minimum(cycles, days / 30))
    sod = np.minimum(sod, days)
    rev = (sod * eu.gmv_day.to_numpy()[None, :] * dmult * lost).sum(axis=1)
    fr = eu_ship_day * days * eu_freight * (rng.normal(div_mult, 0.03, NS) - 1)
    rows.extend(O.summarize_draws(sid, name, {'revenue_at_risk_vnd': rev, 'stockout_days': sod.mean(axis=1), 'extra_freight_usd': fr}))
    scen.append({'scenario_id': sid, 'name': name, 'description': f'Tuyến Biển Đỏ tiếp tục đóng thêm {days // 30} tháng; hàng nguồn EU (L08-L10) đi vòng Mũi Hảo Vọng',
                 'assumptions': [f'{days} ngày gián đoạn', 'mỗi chu kỳ đặt hàng của SKU nguồn EU bị trễ thêm như ước lượng DiD',
                                 'safety stock hiện tại (analytics.safety_stock) hấp thụ một phần trễ (60-100% tùy tình trạng)', 'doanh số mất = ngày hết hàng × GMV/ngày × tỷ lệ mất khi hết hàng'],
                 'random_inputs': {'extra_transit_days': f'N({did_est:.2f}, {did_se:.2f}) + nhiễu lô N(0, {eu_sd:.2f})',
                                   'lost_sales_share_when_stockout': f"N({st['estimate']:.3f}, {st_se:.3f})", 'demand_multiplier': 'LogNormal(0, 0.15)',
                                   'buffer_effectiveness': 'U(0.6, 1.0)', 'diversion_freight_multiplier': f'N({div_mult:.3f}, 0.03)'}})

redsea(90, 'S1_REDSEA_3M', 'Biển Đỏ đóng thêm 3 tháng'); redsea(180, 'S2_REDSEA_6M', 'Biển Đỏ đóng thêm 6 tháng')
"""),
    ("code", """
# S3: Cái Mép tắc 2 tuần + mùa mưa miền Nam (tháng 9-11)
south = q('''select w.rain_mm from marts.fct_weather_daily w join marts.dim_province p using (province_code)
             where p.region = 'south' and month(w.date) in (9, 10, 11) and w.rain_mm is not null''').rain_mm.to_numpy()
slack = q('''select date_diff('minute', delivered_ts_local, promised_delivery_date + interval 1 day) / 60.0 s
             from marts.fct_parcel p join marts.dim_province pr on pr.province_code = p.dest_province_code
             where pr.region = 'south' and is_on_time and delivered_ts_local is not null''').s.to_numpy()
south_parcels_day = float(q(f'''select count(*) / 365.0 n from marts.fct_parcel p join marts.dim_province pr on pr.province_code = p.dest_province_code
                                where pr.region = 'south' and p.order_ts_local::date >= date '{y0.date()}' ''').n[0])
dwell = rng.uniform(5, 14, (NS, 1))
lost = np.clip(rng.normal(st['estimate'], st_se, NS), 0, 1)[:, None]
sod = np.minimum(O.stockout_days(dwell, cm.buffer_days.to_numpy()[None, :] * rng.uniform(0.6, 1.0, (NS, 1)), 1.0), 30)
rev_stock = (sod * cm.gmv_day.to_numpy()[None, :] * lost).sum(axis=1)
coef = rng.normal(rain['estimate'], (rain['ci_high'] - rain['ci_low']) / 3.92, NS)
r_days = rng.choice(south, (NS, 60))                                       # 60 ngày mùa mưa
extra_h = coef[:, None] * np.minimum(r_days, 80) / 10
sl_s = np.sort(slack)
late_share_new = np.searchsorted(sl_s, extra_h).astype(float) / len(sl_s)  # kiện đúng hạn bị đẩy thành trễ
otd_drop = late_share_new.mean(axis=1) * 100 * (len(slack) / max(len(slack), 1))
late_parcels = late_share_new.sum(axis=1) * south_parcels_day
rev_late = late_parcels * clv['clv_12m_mean_vnd'] * (1 - rr)
rows.extend(O.summarize_draws('S3_CAIMEP_RAIN', 'Cái Mép tắc 2 tuần + mùa mưa', {'revenue_at_risk_vnd': rev_stock + rev_late, 'stockout_days': sod.mean(axis=1),
                                                                                 'otd_drop_pp': otd_drop, 'extra_late_parcels': late_parcels}))
scen.append({'scenario_id': 'S3_CAIMEP_RAIN', 'name': 'Cái Mép tắc 2 tuần + mùa mưa',
             'description': 'Cảng Cái Mép ùn tắc 2 tuần (hàng về FC_HCM qua VN_CAIMEP nằm cảng lâu hơn) trùng 60 ngày mùa mưa miền Nam',
             'assumptions': ['1 chu kỳ nhập bị trễ thêm thời gian lưu cảng', 'mưa ngày giao lấy mẫu từ lịch sử Open-Meteo tháng 9-11 miền Nam (dữ liệu thật)',
                             'kiện bị trễ khi giờ chậm do mưa > độ dư thời gian (slack) thực nghiệm của kiện đúng hạn',
                             'doanh thu rủi ro gồm mất bán do hết hàng + CLV mất do khách bị giao trễ'],
             'random_inputs': {'port_dwell_extra_days': 'U(5, 14)', 'rain_mm_per_day': 'bootstrap lịch sử 9-11 miền Nam',
                               'rain_delay_hours_per_10mm': f"N({rain['estimate']:.2f}, {(rain['ci_high'] - rain['ci_low']) / 3.92:.3f})",
                               'lost_sales_share_when_stockout': f"N({st['estimate']:.3f}, {st_se:.3f})", 'buffer_effectiveness': 'U(0.6, 1.0)'}})
# S4: GSCPI +2σ trong 6 tháng
gam = rng.normal(gp['estimate'], g_se, NS)
freight_half = float(ship.freight_year.sum()) / 2
extra_fr = freight_half * gam * 2 * sd_g / (1 + gam * g_now)
rows.extend(O.summarize_draws('S4_GSCPI_2SD', 'GSCPI tăng 2 độ lệch chuẩn (6 tháng)', {'extra_freight_usd': extra_fr, 'margin_loss_vnd': extra_fr * fx}))
scen.append({'scenario_id': 'S4_GSCPI_2SD', 'name': 'GSCPI tăng 2 độ lệch chuẩn (6 tháng)',
             'description': f'Áp lực chuỗi cung ứng toàn cầu tăng +2σ (σ lịch sử = {sd_g:.2f}) so với mức hiện tại {g_now:.2f} trong 6 tháng',
             'assumptions': ['cước biển = cước nền × (1 + γ·GSCPI) như mô hình Phase 6', 'khối lượng nhập 6 tháng bằng nửa năm gần nhất', 'chi phí tăng thêm đi thẳng vào lợi nhuận góp'],
             'random_inputs': {'gscpi_sensitivity_gamma': f"N({gp['estimate']:.4f}, {g_se:.4f})"}})
res = pd.DataFrame(rows)
write_table(res, 'scenario_results')
save_json({'n_sims': NS, 'seed': 7, 'scenarios': scen, 'results': res.to_dict('records')}, 'phase7/scenarios.json')
display(res.round(1))
"""),
    ("code", """
rv = res[res.metric == 'revenue_at_risk_vnd'].set_index('scenario_name')
fig, ax = plt.subplots(figsize=(9, 3.5))
ax.errorbar(rv.p50 / 1e9, rv.index, xerr=[(rv.p50 - rv.p05) / 1e9, (rv.p95 - rv.p50) / 1e9], fmt='o', capsize=4)
ax.set_xlabel('doanh thu rủi ro (tỷ VND), P5-P50-P95'); ax.set_title('Monte Carlo 2.000 lần: rủi ro doanh thu theo kịch bản'); savefig('07_scenarios_revenue_risk')
s2 = rv.loc['Biển Đỏ đóng thêm 6 tháng']; s1 = rv.loc['Biển Đỏ đóng thêm 3 tháng']
fr4 = res[(res.scenario_id == 'S4_GSCPI_2SD') & (res.metric == 'extra_freight_usd')].iloc[0]
finding(NB_NAME, f"Biển Đỏ đóng thêm 6 tháng: doanh thu rủi ro trung vị {s2.p50/1e9:.2f} tỷ VND (P5-P95 {s2.p05/1e9:.2f}-{s2.p95/1e9:.2f}); 3 tháng: {s1.p50/1e9:.2f} tỷ VND.", 'analytics.scenario_results', 'giả lập + thật')
finding(NB_NAME, f"GSCPI +2σ trong 6 tháng làm cước biển tăng thêm {fr4.p50/1e3:,.0f} nghìn USD (P5-P95 {fr4.p05/1e3:,.0f}-{fr4.p95/1e3:,.0f}).", 'analytics.scenario_results', 'giả lập + thật')
"""),
]

build(NB / "07_cost_to_serve.ipynb", "# 07 · Cost-to-serve: lãi/lỗ mỗi đơn & driver tree", cts)
build(NB / "07_delay_risk_model.ipynb", "# 07 · Mô hình rủi ro giao trễ (LightGBM + SHAP)", delay)
build(NB / "07_forecasting.ipynb", "# 07 · Dự báo: lượt tàu (thật) & nhu cầu phân cấp (giả lập)", forecast)
build(NB / "07_inventory_policy.ipynb", "# 07 · Chính sách tồn kho: ABC-XYZ, safety stock, Monte Carlo", inventory)
build(NB / "07_lp_allocation.ipynb", "# 07 · Tối ưu phân bổ tỉnh → kho → hãng (LP)", lp)
build(NB / "07_process_mining.ipynb", "# 07 · Process mining quy trình giao hàng", pm)
build(NB / "07_scenarios_montecarlo.ipynb", "# 07 · Kịch bản gián đoạn: Monte Carlo", scen)
print("ok")
