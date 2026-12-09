# Task: Portfolio Volatility and 95% Parametric VaR
Given weights w = [0.6, 0.4], daily covariance matrix Sigma = [[0.0004, 0.00012], [0.00012, 0.000225]],
portfolio value V = 1,000,000, and 252 trading days/year, compute daily volatility, annualized volatility,
and 1-day 95% parametric VaR (positive dollar loss).
Write JSON to `output.json` with keys: `daily_vol`, `annual_vol`, `var_95_1d`.
