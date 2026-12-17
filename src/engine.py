import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Optional, Dict, Any

from src.formatter import round_money, format_inr, parse_indian_date, format_indian_date, today_ist


class PricingError(ValueError):
    pass


@dataclass
class CartItem:
    sku: str
    name: str
    category: str
    unit_price: Decimal
    quantity: int

    def __post_init__(self):
        self.unit_price = Decimal(str(self.unit_price))
        if self.unit_price < 0:
            raise PricingError("Unit price cannot be negative")
        if self.quantity <= 0:
            raise PricingError("Quantity must be greater than zero")

    @property
    def line_total(self) -> Decimal:
        return round_money(self.unit_price * self.quantity)


class PricingEngine:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.discounts = sorted(config.get("discounts", []), key=lambda x: x["priority"])
        self.coupons = {c["code"].upper(): c for c in config.get("coupons", [])}
        self.gst_slabs = config.get("gst_slabs", [])

    @classmethod
    def from_json_file(cls, path: str | Path) -> "PricingEngine":
        with open(path, "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def _is_active(self, rule: Dict[str, Any], current_date: date) -> bool:
        start = parse_indian_date(rule["valid_from"])
        end = parse_indian_date(rule["valid_to"])
        return start <= current_date <= end

    def _gst_rate_for_price(self, unit_price: Decimal) -> Decimal:
        for slab in self.gst_slabs:
            max_p = slab.get("max_unit_price")
            if max_p is None or unit_price <= Decimal(str(max_p)):
                return Decimal(str(slab["rate"]))
        return Decimal("0")

    def calculate(
        self,
        items: List[CartItem],
        coupon_code: Optional[str] = None,
        as_of_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        if not items:
            raise PricingError("Cart cannot be empty")

        current_date = as_of_date or today_ist()
        subtotal = sum((item.line_total for item in items), Decimal("0.00"))
        remaining = subtotal
        applied_discounts = []
        total_discount = Decimal("0.00")

        for rule in self.discounts:
            if not self._is_active(rule, current_date):
                continue
            cats = [c.lower() for c in rule.get("categories", [])]
            eligible_total = (
                sum((i.line_total for i in items if i.category.lower() in cats), Decimal("0.00"))
                if cats
                else remaining
            )
            if eligible_total < Decimal(str(rule.get("min_subtotal", "0"))):
                continue

            val = Decimal(str(rule["value"]))
            disc = (
                round_money(eligible_total * val / Decimal("100"))
                if rule["type"] == "percentage"
                else round_money(val)
            )
            disc = min(disc, remaining)
            if disc > 0:
                total_discount += disc
                remaining -= disc
                applied_discounts.append({"id": rule["id"], "amount": disc, "formatted": format_inr(disc)})
                if rule.get("exclusive", False):
                    break

        coupon_discount = Decimal("0.00")
        applied_coupon = None

        if coupon_code:
            code = coupon_code.strip().upper()
            if code not in self.coupons:
                raise PricingError(f"Invalid coupon code: {coupon_code}")
            coupon = self.coupons[code]
            if not self._is_active(coupon, current_date):
                raise PricingError(f"Coupon expired or not active: {coupon_code}")
            if applied_discounts and not coupon.get("stackable_with_discounts", True):
                raise PricingError(f"Coupon {code} cannot be stacked with existing discounts")
            if remaining < Decimal(str(coupon.get("min_subtotal", "0"))):
                raise PricingError(f"Minimum subtotal not met for coupon {code}")

            val = Decimal(str(coupon["value"]))
            c_disc = (
                round_money(remaining * val / Decimal("100"))
                if coupon["type"] == "percentage"
                else round_money(val)
            )
            max_d = coupon.get("max_discount")
            if max_d is not None:
                c_disc = min(c_disc, Decimal(str(max_d)))
            coupon_discount = min(c_disc, remaining)
            remaining -= coupon_discount
            applied_coupon = {"code": code, "amount": coupon_discount, "formatted": format_inr(coupon_discount)}

        discount_ratio = (remaining / subtotal) if subtotal > 0 else Decimal("0")
        total_gst = Decimal("0.00")
        gst_breakdown = []

        for item in items:
            discounted_line = round_money(item.line_total * discount_ratio)
            eff_unit_price = round_money(discounted_line / item.quantity)
            rate = self._gst_rate_for_price(eff_unit_price)
            tax = round_money(discounted_line * rate / Decimal("100"))
            total_gst += tax
            gst_breakdown.append({"sku": item.sku, "rate": f"{rate}%", "tax": tax, "formatted": format_inr(tax)})

        grand_total = round_money(remaining + total_gst)

        return {
            "date_ist": format_indian_date(current_date),
            "subtotal": subtotal,
            "total_discount": total_discount,
            "coupon_discount": coupon_discount,
            "taxable_amount": remaining,
            "total_gst": total_gst,
            "grand_total": grand_total,
            "applied_discounts": applied_discounts,
            "applied_coupon": applied_coupon,
            "gst_breakdown": gst_breakdown,
            "formatted": {
                "subtotal": format_inr(subtotal),
                "total_discount": format_inr(total_discount),
                "coupon_discount": format_inr(coupon_discount),
                "taxable_amount": format_inr(remaining),
                "total_gst": format_inr(total_gst),
                "grand_total": format_inr(grand_total),
            },
        }