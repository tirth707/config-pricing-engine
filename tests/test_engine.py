from datetime import date
from decimal import Decimal
import pytest

from src.engine import CartItem, PricingEngine, PricingError
from src.formatter import format_inr, parse_indian_date, format_indian_date, round_money


@pytest.fixture
def engine():
    return PricingEngine.from_json_file("config/rules.json")


def test_format_inr_small():
    assert format_inr(Decimal("999.5")) == "₹999.50"


def test_format_inr_thousands():
    assert format_inr(Decimal("12500")) == "₹12,500.00"


def test_format_inr_lakhs():
    assert format_inr(Decimal("125000.5")) == "₹1,25,000.50"


def test_format_inr_crores():
    assert format_inr(Decimal("12345678.9")) == "₹1,23,45,678.90"


def test_format_inr_negative():
    assert format_inr(Decimal("-150000")) == "-₹1,50,000.00"


def test_parse_and_format_indian_date():
    d = parse_indian_date("17/12/2026")
    assert d == date(2026, 12, 17)
    assert format_indian_date(d) == "17/12/2026"


def test_round_money_half_up():
    assert round_money(Decimal("10.005")) == Decimal("10.01")


def test_empty_cart_raises(engine):
    with pytest.raises(PricingError):
        engine.calculate([])


def test_negative_price_raises():
    with pytest.raises(PricingError):
        CartItem("S1", "Dupatta", "dupatta", Decimal("-10"), 1)


def test_zero_quantity_raises():
    with pytest.raises(PricingError):
        CartItem("S1", "Dupatta", "dupatta", Decimal("500"), 0)


def test_no_discount_low_gst_slab(engine):
    items = [CartItem("D1", "Silk Dupatta", "dupatta", Decimal("800"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("0.00")
    assert res["total_gst"] == Decimal("40.00")
    assert res["grand_total"] == Decimal("840.00")


def test_no_discount_high_gst_slab(engine):
    items = [CartItem("SH1", "Jacket", "jacket", Decimal("1200"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_gst"] == Decimal("144.00")
    assert res["grand_total"] == Decimal("1344.00")


def test_gst_boundary_exact_1000(engine):
    items = [CartItem("D1", "Dupatta", "dupatta", Decimal("1000"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["gst_breakdown"][0]["rate"] == "5%"
    assert res["total_gst"] == Decimal("50.00")


def test_gst_boundary_above_1000(engine):
    items = [CartItem("D1", "Dupatta", "dupatta", Decimal("1000.01"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["gst_breakdown"][0]["rate"] == "12%"
    assert res["total_gst"] == Decimal("120.00")


def test_kurta_discount_only(engine):
    items = [CartItem("K1", "Cotton Kurta", "kurta", Decimal("1000"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("100.00")
    assert res["taxable_amount"] == Decimal("900.00")
    assert res["total_gst"] == Decimal("45.00")
    assert res["grand_total"] == Decimal("945.00")


def test_stacked_discounts_kurta_and_cart_flat(engine):
    items = [CartItem("K1", "Cotton Kurta", "kurta", Decimal("1000"), 2)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("400.00")
    assert len(res["applied_discounts"]) == 2
    assert res["taxable_amount"] == Decimal("1600.00")
    assert res["total_gst"] == Decimal("80.00")
    assert res["grand_total"] == Decimal("1680.00")


def test_exclusive_festive_blocks_lower_priority(engine):
    items = [
        CartItem("SA1", "Banarasi Saree", "saree", Decimal("3000"), 1),
        CartItem("K1", "Cotton Kurta", "kurta", Decimal("1000"), 1),
    ]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("600.00")
    assert [d["id"] for d in res["applied_discounts"]] == ["FESTIVE_20"]


def test_exclusive_skipped_below_min_subtotal(engine):
    items = [
        CartItem("SA1", "Saree", "saree", Decimal("2000"), 1),
        CartItem("K1", "Kurta", "kurta", Decimal("1000"), 1),
    ]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("300.00")
    assert [d["id"] for d in res["applied_discounts"]] == ["KURTA_10", "CART_FLAT_200"]


def test_stackable_coupon_with_discount(engine):
    items = [CartItem("SA1", "Saree", "saree", Decimal("4000"), 1)]
    res = engine.calculate(items, coupon_code="ETHNIC15", as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("800.00")
    assert res["coupon_discount"] == Decimal("480.00")
    assert res["taxable_amount"] == Decimal("2720.00")


def test_coupon_case_insensitive(engine):
    items = [CartItem("SA1", "Saree", "saree", Decimal("4000"), 1)]
    res = engine.calculate(items, coupon_code="  ethnic15 ", as_of_date=date(2026, 12, 17))
    assert res["applied_coupon"]["code"] == "ETHNIC15"
    assert res["coupon_discount"] == Decimal("480.00")


def test_coupon_max_discount_cap(engine):
    items = [CartItem("L1", "Bridal Lehenga", "lehenga", Decimal("10000"), 1)]
    res = engine.calculate(items, coupon_code="ETHNIC15", as_of_date=date(2026, 12, 17))
    assert res["total_discount"] == Decimal("2000.00")
    assert res["coupon_discount"] == Decimal("1000.00")


def test_non_stackable_coupon_rejected_with_discount(engine):
    items = [CartItem("SA1", "Saree", "saree", Decimal("4000"), 1)]
    with pytest.raises(PricingError):
        engine.calculate(items, coupon_code="FLAT500", as_of_date=date(2026, 12, 17))


def test_non_stackable_coupon_allowed_without_discount():
    cfg = {
        "discounts": [],
        "coupons": [
            {
                "code": "FLAT500",
                "type": "flat",
                "value": "500",
                "max_discount": "500",
                "min_subtotal": "2500",
                "stackable_with_discounts": False,
                "valid_from": "01/01/2026",
                "valid_to": "31/12/2026",
            }
        ],
        "gst_slabs": [{"max_unit_price": None, "rate": "12"}],
    }
    eng = PricingEngine(cfg)
    items = [CartItem("SH1", "Sherwani", "sherwani", Decimal("3000"), 1)]
    res = eng.calculate(items, coupon_code="FLAT500", as_of_date=date(2026, 12, 17))
    assert res["coupon_discount"] == Decimal("500.00")
    assert res["taxable_amount"] == Decimal("2500.00")


def test_invalid_coupon_raises(engine):
    items = [CartItem("D1", "Dupatta", "dupatta", Decimal("1200"), 1)]
    with pytest.raises(PricingError):
        engine.calculate(items, coupon_code="INVALID99", as_of_date=date(2026, 12, 17))


def test_coupon_below_min_subtotal_raises(engine):
    items = [CartItem("D1", "Dupatta", "dupatta", Decimal("500"), 1)]
    with pytest.raises(PricingError):
        engine.calculate(items, coupon_code="ETHNIC15", as_of_date=date(2026, 12, 17))


def test_expired_date_skips_discounts(engine):
    items = [CartItem("SA1", "Saree", "saree", Decimal("4000"), 1)]
    res = engine.calculate(items, as_of_date=date(2027, 1, 1))
    assert res["total_discount"] == Decimal("0.00")


def test_expired_coupon_raises(engine):
    items = [CartItem("SA1", "Saree", "saree", Decimal("4000"), 1)]
    with pytest.raises(PricingError):
        engine.calculate(items, coupon_code="ETHNIC15", as_of_date=date(2027, 1, 1))


def test_discount_drops_item_into_lower_gst_slab(engine):
    items = [CartItem("K1", "Festive Kurta", "kurta", Decimal("1050"), 1)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["taxable_amount"] == Decimal("945.00")
    assert res["gst_breakdown"][0]["rate"] == "5%"
    assert res["total_gst"] == Decimal("47.25")
    assert res["grand_total"] == Decimal("992.25")


def test_decimal_precision_no_float_drift(engine):
    items = [CartItem("D1", "Dupatta", "dupatta", Decimal("333.33"), 3)]
    res = engine.calculate(items, as_of_date=date(2026, 12, 17))
    assert res["subtotal"] == Decimal("999.99")
    assert res["total_gst"] == Decimal("50.00")
    assert res["grand_total"] == Decimal("1049.99")
    assert res["formatted"]["grand_total"] == "₹1,049.99"