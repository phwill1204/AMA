-- wh_treasury_gold: governed T-SQL serving layer over the Gold lakehouse (same workspace, cross-database query).
-- Run once in wh_treasury_gold AFTER the first successful pl_treasury_medallion_orchestrator run,
-- because the views bind to tables that only exist once Gold has been published.
-- Agents and Power BI query the treasury.* views; row-level security can be added on region/entity here.

IF SCHEMA_ID('treasury') IS NULL EXEC('CREATE SCHEMA treasury');
GO
CREATE OR ALTER VIEW treasury.dim_entity AS SELECT * FROM lh_treasury_gold.dbo.dim_entity;
GO
CREATE OR ALTER VIEW treasury.treasury_policy AS SELECT * FROM lh_treasury_gold.dbo.treasury_policy;
GO
CREATE OR ALTER VIEW treasury.jurisdiction_register AS SELECT * FROM lh_treasury_gold.dbo.jurisdiction_register;
GO
CREATE OR ALTER VIEW treasury.dim_bank AS SELECT * FROM lh_treasury_gold.dbo.dim_bank;
GO
CREATE OR ALTER VIEW treasury.fact_liquidity_daily AS SELECT * FROM lh_treasury_gold.dbo.fact_liquidity_daily;
GO
CREATE OR ALTER VIEW treasury.liquidity_position_entity AS SELECT * FROM lh_treasury_gold.dbo.liquidity_position_entity;
GO
CREATE OR ALTER VIEW treasury.fact_cash_forecast_accuracy AS SELECT * FROM lh_treasury_gold.dbo.fact_cash_forecast_accuracy;
GO
CREATE OR ALTER VIEW treasury.agg_forecast_model_accuracy AS SELECT * FROM lh_treasury_gold.dbo.agg_forecast_model_accuracy;
GO
CREATE OR ALTER VIEW treasury.fact_cash_forecast_13_week AS SELECT * FROM lh_treasury_gold.dbo.fact_cash_forecast_13_week;
GO
CREATE OR ALTER VIEW treasury.cash_forecast_model_registry AS SELECT * FROM lh_treasury_gold.dbo.cash_forecast_model_registry;
GO
CREATE OR ALTER VIEW treasury.cash_forecast_model_driver AS SELECT * FROM lh_treasury_gold.dbo.cash_forecast_model_driver;
GO
CREATE OR ALTER VIEW treasury.fx_hedge_coverage AS SELECT * FROM lh_treasury_gold.dbo.fx_hedge_coverage;
GO
CREATE OR ALTER VIEW treasury.fx_exposure_detail AS SELECT * FROM lh_treasury_gold.dbo.fx_exposure_detail;
GO
CREATE OR ALTER VIEW treasury.lei_status AS SELECT * FROM lh_treasury_gold.dbo.lei_status;
GO
CREATE OR ALTER VIEW treasury.funding_eligibility AS SELECT * FROM lh_treasury_gold.dbo.funding_eligibility;
GO
CREATE OR ALTER VIEW treasury.tp_benchmark AS SELECT * FROM lh_treasury_gold.dbo.tp_benchmark;
GO
CREATE OR ALTER VIEW treasury.funding_candidates AS SELECT * FROM lh_treasury_gold.dbo.funding_candidates;
GO
CREATE OR ALTER VIEW treasury.fx_hedge_candidates AS SELECT * FROM lh_treasury_gold.dbo.fx_hedge_candidates;
GO
CREATE OR ALTER VIEW treasury.counterparty_exposure AS SELECT * FROM lh_treasury_gold.dbo.counterparty_exposure;
GO
CREATE OR ALTER VIEW treasury.covenant_headroom AS SELECT * FROM lh_treasury_gold.dbo.covenant_headroom;
GO
CREATE OR ALTER VIEW treasury.bank_fee_exceptions AS SELECT * FROM lh_treasury_gold.dbo.bank_fee_exceptions;
GO
CREATE OR ALTER VIEW treasury.guarantee_expiry AS SELECT * FROM lh_treasury_gold.dbo.guarantee_expiry;
GO
CREATE OR ALTER VIEW treasury.emir_submission_status AS SELECT * FROM lh_treasury_gold.dbo.emir_submission_status;
GO
CREATE OR ALTER VIEW treasury.fx_rate_latest AS SELECT * FROM lh_treasury_gold.dbo.fx_rate_latest;
GO
CREATE OR ALTER VIEW treasury.intercompany_facility AS SELECT * FROM lh_treasury_gold.dbo.intercompany_facility;
GO
CREATE OR ALTER VIEW treasury.entity_financials AS SELECT * FROM lh_treasury_gold.dbo.entity_financials;
GO
CREATE OR ALTER VIEW treasury.ap_payment_verification AS SELECT * FROM lh_treasury_gold.dbo.ap_payment_verification;
GO
