# Phase 4 | Forecasting with delayed gauge observations

Start with the [plan](PLAN.md), [report](Report.md) and [workbook](Phase4.xlsx). The [site results](summary_sites.csv) show the three errors in metres. The [aggregate table](summary.csv) gives equal weight to each reservoir. Skill is a fraction, calculated as 1 minus updated MAE divided by gauge MAE. Flow 0 withholds discharge and flow 1 allows recorded local discharge. Lead and delay are in days.

See [block intervals](update_intervals.csv), [high and low levels](tails.csv) and [repeated outage simulations](outages.csv). Use [run.py](run.py) after completing Phase 3 in the original research environment. It needs the historical hydro and as-of tables, flow0 and flow1 predictions, forward_proxy.csv and update_forecasts.parquet. The [release check](../check_release.py) works from the published tables alone.
