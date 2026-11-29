"""Event-definition and eligibility rules (SPEC.md "Award size", "Supplier eligibility").
Expected values come from the SPEC text and from reading real war.gov wording, never from implementation output."""
import pytest

from subchain.rules import (
    award_size_usd,
    is_idv,
    obligated_at_award_usd,
    prime_base_ok,
    same_group,
    supplier_eligible,
)

CONTRACT_KEY = "CONT_AWD_N0002416C4103_9700_-NONE-_-NONE-"
IDV_KEY = "CONT_IDV_N0002416D4103_9700"

# --- SPEC worked example: obligated-at-award beats the headline ---
SPEC_MOD = (
    "General Dynamics Electric Boat, Groton, Connecticut, is being awarded a $128,943,658 modification to "
    "previously awarded contract N00024-16-C-4103 for lead yard services. Work will be performed in Groton, "
    "Connecticut, and is expected to be completed by June 2017. Fiscal 2016 shipbuilding and conversion (Navy) "
    "funds in the amount of $45,000,000 will be obligated at the time of award and will not expire at the end "
    "of the current fiscal year."
)


def test_spec_example_modification_uses_obligated_amount():
    assert obligated_at_award_usd(SPEC_MOD) == 45_000_000
    assert award_size_usd(SPEC_MOD, 128_943_658, CONTRACT_KEY, is_multiple_award=False) == 45_000_000


def test_spec_example_multiple_award_idiq_is_not_an_event():
    text = "Ten companies have been awarded a $12.7 billion multiple-award, indefinite-delivery/indefinite-quantity contract."
    assert award_size_usd(text, 12_700_000_000, CONTRACT_KEY, is_multiple_award=True) is None


def test_single_award_idv_excluded_even_with_obligation():
    # Mike, 2026-11-29: all IDVs excluded, even single-award ones that state an obligation.
    assert is_idv(IDV_KEY) and not is_idv(CONTRACT_KEY)
    assert award_size_usd(SPEC_MOD, 128_943_658, IDV_KEY, is_multiple_award=False) is None


def test_unresolved_award_key_is_not_an_event():
    # No USAspending record -> type unknown -> cannot be shown to be a definitive contract.
    assert award_size_usd(SPEC_MOD, 128_943_658, None, is_multiple_award=False) is None


def test_definitive_contract_without_obligation_uses_headline():
    text = "Acme Corp., Dayton, Ohio, has been awarded a $20,000,000 firm-fixed-price contract for spare parts."
    assert obligated_at_award_usd(text) is None
    assert award_size_usd(text, 20_000_000, CONTRACT_KEY, is_multiple_award=False) == 20_000_000


def test_no_funds_obligated_means_zero():
    text = "Work is expected to be completed in June 2026. No funds will be obligated at the time of award."
    assert obligated_at_award_usd(text) == 0
    assert award_size_usd(text, 30_000_000, CONTRACT_KEY, is_multiple_award=False) == 0


# --- real wording variants ---
@pytest.mark.parametrize(
    "text, expected",
    [
        # several funding lines before one obligation phrase are summed; amounts after it are not
        ("Fiscal 2019 research, development, test and evaluation (Navy) funding in the amount of $499,914 and "
         "Royal Australian Navy funding in the amount of $728,283 will be obligated at time of award, and $499,914 "
         "will expire at the end of the current fiscal year.", 1_228_197),
        # 'of which' amount after the phrase is ignored
        ("Fiscal 2015 and 2017 aircraft procurement (Navy) funds in the amount of $68,535,986 are being obligated "
         "at time of award, $63,966,920 of which will expire at the end of the current fiscal year.", 68_535_986),
        # 'on this award' means the same thing
        ("Fiscal 2016 operation and maintenance (Navy) contract funds in the amount of $7,057,741 are obligated on "
         "this award and will expire at the end of the current fiscal year.", 7_057_741),
        # 'at the time of contract award' / 'the award'
        ("Fiscal 2020 operations and maintenance (Army) funds in the amount of $9,209,263 were obligated at the "
         "time of the award.", 9_209_263),
        # a stated total wins over its parts
        ("Working capital funds (Navy) in the amount of $18,128,400; and working capital funds (Transportation) in "
         "the amount of $21,451,780, totaling $39,580,180, are being obligated at the time of award.", 39_580_180),
        # the headline in an earlier sentence is not part of the obligation
        ("Acme Corp. has been awarded a $90,000,000 contract. Work is expected to be completed Sept. 30, 2026. "
         "Fiscal 2019 funds in the amount of $1,500,000 will be obligated at time of award.", 1_500_000),
        # 'U.S.' inside the funding sentence does not cut it short
        ("Acme has been awarded a $50,000,000 contract. Fiscal 2020 U.S. Army procurement funds in the amount of "
         "$5,000,000 are being obligated at the time of award.", 5_000_000),
        # a contract-value figure in the same sentence is not an obligation
        ("The cumulative contract is $41,064,920, and fiscal 2021-2024 research, development, test, and evaluation "
         "funds in the amount of $1,048,631 are being obligated at time of award.", 1_048_631),
        # missing period before 'Fiscal': the headline must not leak into the obligation
        ("Alliant Techsystems was awarded a $29,184,589 modification to contract W52P1J-12-C-0027 for cartridges "
         "Fiscal 2014 and fiscal 2015 other procurement funds in the amount of $29,094,589 were obligated at the "
         "time of the award.", 29_094_589),
        # million/billion words
        ("Fiscal 2021 funds in the amount of $2.5 million are being obligated at the time of award.", 2_500_000),
    ],
)
def test_obligation_wording_variants(text, expected):
    assert obligated_at_award_usd(text) == pytest.approx(expected)


def test_obligation_not_at_award_is_ignored():
    # 'when funds become available' is not an obligation at award -> fall back to headline
    text = ("Acme has been awarded a $118,587,653 contract. Fiscal 2019 military personnel (Marine Corps) funding in "
            "the amount of $118,587,653 will be obligated when funds become available.")
    assert obligated_at_award_usd(text) is None


# --- supplier eligibility (at event date) ---
@pytest.mark.parametrize(
    "mcap, close, exchange, ok",
    [
        (50_000_000, 2.00, "NYSE", True),        # boundaries are inclusive (>=)
        (49_999_999, 5.00, "NYSE", False),       # mcap below $50M
        (60_000_000, 1.99, "NASDAQ", False),     # price below $2
        (60_000_000, 5.00, "PINK", False),       # OTC
        (60_000_000, 5.00, "OTCQX", False),
        (60_000_000, 5.00, "AMEX", True),        # NYSE American (Mike, 2026-11-29)
        (60_000_000, 5.00, "NYSE MKT", True),
        (60_000_000, 5.00, "BATS", False),       # Cboe BZX excluded
        (60_000_000, 5.00, "NYSE ARCA", False),
        (None, 5.00, "NYSE", False),             # unknown mcap -> not eligible
        (60_000_000, None, "NYSE", False),
        (60_000_000, 5.00, None, False),
    ],
)
def test_supplier_eligible(mcap, close, exchange, ok):
    assert supplier_eligible(mcap, close, exchange) is ok


@pytest.mark.parametrize(
    "base, n, ok",
    [(10_000_000, 5, True), (9_999_999, 50, False), (50_000_000, 4, False), (None, 10, False)],
)
def test_prime_sub_award_base(base, n, ok):
    assert prime_base_ok(base, n) is ok


def test_same_group():
    assert same_group(prime_cik=936468, supplier_cik=936468, prime_parent_uei="A", supplier_uei="B")  # same listed co
    assert same_group(prime_cik=None, supplier_cik=None, prime_parent_uei="ZZ1", supplier_uei="ZZ1")  # same parent UEI
    assert not same_group(prime_cik=936468, supplier_cik=40533, prime_parent_uei="A", supplier_uei="B")
    assert not same_group(prime_cik=None, supplier_cik=None, prime_parent_uei=None, supplier_uei=None)
