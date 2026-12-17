# Config-Driven Pricing Engine

A Python pricing engine for an ethnic-wear e-commerce store. Handles stacked discounts, rule priority/exclusivity, coupon validation, and Indian GST slabs using a JSON config file (`config/rules.json`).

## Project Structure
```text
pricing-engine/
├── config/rules.json      # Discount, coupon, and GST rules
├── src/
│   ├── engine.py          # Core pricing calculation logic
│   └── formatter.py       # INR (lakh/crore), IST, and DD/MM/YYYY helpers
├── tests/test_engine.py   # 29 pytest test cases
├── DESIGN.md              # Short design note
├── main.py                # Sample run script
└── requirements.txt