# 🚀 TradeNest – Multi-Broker Algorithmic Trading Platform
---

## 📖 Overview

TradeNest is a full-stack, event-driven algorithmic trading platform built for Indian index and commodity derivatives trading.

The platform transforms multi-timeframe market data into **explainable trading decisions**, applies portfolio and session-level risk controls, executes orders through interchangeable broker adapters, manages open positions, and exposes the complete operating state through a browser-based control and observability dashboard.

Currently supported trading profiles:

- NIFTY
- SENSEX
- GOLD
- GOLD MINI

Historical market data is sourced through **Zerodha Kite**, while trade execution can be routed through:

- Zerodha Kite
- Dhan
- Upstox

The trading runtime is intentionally based on **closed candles** and a deterministic **5-minute execution cycle**, reducing incomplete-candle bias while ensuring decisions remain reproducible and auditable.

---

## 🎯 Key Engineering Highlights

TradeNest is not built around a single indicator.

Instead, it combines:

- Market data normalization
- Multi-timeframe regime detection
- Strategy selection
- Layered signal validation
- Adaptive position sizing
- Broker abstraction
- Position reconciliation
- Automated exits
- Persistent trade storage
- Real-time operational visibility

into a single cohesive trading system.

### Explainable Quantitative Decision Engine

TradeNest is best described as an **explainable quantitative decision engine**, not a machine-learning model.

Signals are generated through transparent rule-based logic using:

- ATR (Average True Range)
- Ichimoku Cloud
- VWAP
- RSI
- Bollinger Bands
- Break of Structure (BOS)
- Change of Character (CHOCH)
- Option Greeks
- Market Session Rules
- Portfolio Risk State

Every accepted or rejected trade signal can be traced back to explicit decision criteria.

---

## 🛠 Technology Stack

### Frontend

- React 19
- TypeScript
- Custom CSS

### Backend

- Python
- Flask 3

### Database

- PostgreSQL

### Broker Integrations

- Zerodha Kite Connect API
- Dhan API
- Upstox API

---

## ⚙️ System Workflow

### 1. Market Data Collection

The platform retrieves historical and recent market data through Zerodha Kite for:

- NIFTY
- SENSEX
- GOLD
- GOLD MINI

---

### 2. Closed-Candle Processing

Only completed candles are processed to eliminate incomplete-market-data bias.

The system generates exchange-aligned candles for:

- NSE
- BSE
- MCX

and performs multi-timeframe analysis.

---

### 3. Market Regime Classification

The regime engine determines whether markets are:

- Bullish
- Bearish
- Range-Bound

ATR-based volatility and multi-timeframe confirmation classify opportunities into:

- Tier 1
- Tier 2
- Tier 3

---

### 4. Strategy Selection

TradeNest dynamically selects strategies based on market conditions.

**Trending Markets**
- Momentum Trading

**Range-Bound Markets**
- RSI-Based Mean Reversion
- Bollinger Band Reversion

---

### 5. Signal Validation

Every trading opportunity must pass an explainable validation pipeline covering:

- Market Structure
- ATR Expansion
- VWAP Alignment
- Multi-Timeframe Confirmation
- Option Greeks
- Trading Session Rules
- Portfolio Exposure Limits
- Daily Risk Constraints

---

### 6. Trade Planning

Once all validations pass, the system determines:

- Trade Direction
- Instrument Contract
- Strike Selection
- Expiry Selection
- Stop Loss
- Profit Target
- Risk Per Unit

---

### 7. Risk-Based Position Sizing

Position sizing is dynamically calculated using:

- Account Equity
- Maximum Risk Percentage
- Current Drawdown
- Consecutive Losing Days
- Market Risk Conditions

Lot sizes can be automatically reduced during adverse conditions.

---

### 8. Broker Order Execution

Approved trades are routed through:

- Zerodha Kite
- Dhan
- Upstox

A common broker abstraction layer handles:

- Symbol Translation
- Quantity Mapping
- Product Types
- Broker-Specific Order Formats

---

### 9. Position Monitoring & Exit Management

Open positions are evaluated during every trading cycle.

Exit conditions include:

- Stop Loss Hit
- Profit Target Hit
- Trailing Stop Trigger
- Market Structure Reversal
- Momentum Failure
- Trade Stagnation
- End-of-Session Exit

---

### 10. Trade Recording & Reconciliation

The platform stores and reconciles:

- Orders
- Positions
- Fill Prices
- Realized P&L
- R-Multiples
- Daily Trading Statistics

All data is persisted in PostgreSQL and verified against broker-reported positions.

---

### 11. Dashboard & Observability

The React dashboard provides real-time visibility into:

- Market Regimes
- Active Positions
- Trading Signals
- Performance Metrics
- Broker Activity
- System Events
- Strategy Configuration

---

## 🏗 Core Architecture

```text
Market Data
      │
      ▼
Multi-Timeframe Analysis
      │
      ▼
Market Regime Engine
      │
      ▼
Strategy Selection
      │
      ▼
Signal Validation
      │
      ▼
Risk Management
      │
      ▼
Position Sizing
      │
      ▼
Broker Execution Layer
      │
      ▼
Position Monitoring
      │
      ▼
Exit Management
      │
      ▼
Trade Storage & Reconciliation
      │
      ▼
Dashboard & Observability
```

---

## 🔍 Design Principles

- Deterministic execution
- Explainable decision-making
- Broker-agnostic architecture
- Multi-timeframe confirmation
- Risk-first portfolio management
- Auditability and traceability
- Operational transparency
- Production-ready observability

---
