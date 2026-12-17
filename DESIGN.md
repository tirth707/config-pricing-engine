# Design Note

## Goal
Build a pricing engine for an ethnic-wear D2C store where discounts, coupons, and GST slabs live in a JSON config file (`config/rules.json`). Adding a new sale or changing a tax slab should only require editing the JSON, not touching Python code.

## Data Model
- **CartItem**: Stores `sku`, `name`, `category`, `unit_price`, and `quantity`. Converts prices to `Decimal` on creation and rejects negative prices or zero/negative quantities.
- **Config (`config/rules.json`)**:
  - `discounts`: list of rules with `id`, `type` (`percentage` or `flat`), `value`, `priority`, `exclusive` flag, target `categories`, `min_subtotal`, and `valid_from`/`valid_to` dates (`DD/MM/YYYY`).
  - `coupons`: keyed by uppercase coupon code, with `max_discount`, `min_subtotal`, `stackable_with_discounts`, and validity dates.
  - `gst_slabs`: ordered thresholds (`<= ₹1,000` at 5%, above ₹1,000 at 12%).

## How Calculation Works
1. **Discounts**: Rules are sorted by `priority` (lower number runs first). For each active rule that meets `min_subtotal`, the discount is applied to the running total. If an applied rule has `exclusive: true`, the loop stops so lower-priority rules don't stack on top of it.
2. **Coupons**: Checked after discounts. Validates code existence (case-insensitive), IST date window, stackability with already-applied discounts, minimum remaining subtotal, and `max_discount` cap.
3. **GST Slabs**: Total discounts are distributed proportionally across cart items (`remaining / subtotal`). Each item's effective discounted unit price decides whether it falls into the 5% or 12% GST slab.
4. **Money & Locale**: Uses `decimal.Decimal` with `ROUND_HALF_UP` everywhere to avoid float rounding issues. Dates use `Asia/Kolkata` (IST) in `DD/MM/YYYY` format, and currency output uses `₹` with Indian lakh/crore grouping.

## Edge Cases Covered
- Empty cart, negative price, or zero quantity raising `PricingError`
- Exact ₹1,000.00 vs ₹1,000.01 GST boundary
- Item dropping from 12% to 5% GST after a discount brings the unit price under ₹1,000
- Exclusive discount skipped when `min_subtotal` isn't met, letting lower-priority rules apply
- Non-stackable coupon rejected when a discount is already applied, but accepted when no discount applies
- Expired dates, invalid coupon codes, and coupon cap limits