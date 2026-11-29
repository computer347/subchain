"""Announcement parsing. Regression: some harvested 'paragraphs' hold several awards (no paragraph breaks)."""
from subchain.announcements import parse_post

# Real FY2017 Army post, trimmed: four awards in one harvested paragraph.
MERGED = (
    "L-3 Fuzing and Ordnance Systems Inc., Cincinnati, Ohio, was awarded a $37,347,368 firm-fixed-price, foreign "
    "military sales contract (Saudi Arabia) for fuses. Bids were solicited via the internet with one received. "
    "Fiscal 2016 and 2017 other funds in the amount of $37,347,368 were obligated at the time of the award. "
    "U.S. Army Contracting Command, Picatinny Arsenal, New Jersey, is the contracting activity (W15QKN-17-C-0024). "
    "Hartchrom Inc., Watervliet, New York, was awarded a $16,979,892 firm-fixed-price contract for chrome plating. "
    "Work locations and funding will be determined with each order, with an estimated completion date of March 21, "
    "2020. U.S. Army Contracting Command, Warren, Michigan, is the contracting activity (W911PT-17-D-0001). "
    "The Logistics Co. Inc.,* Fayetteville, North Carolina, was awarded a $11,885,490 modification (0002) to "
    "contract W52P1J-12-G-0053 for supply services. Fiscal 2017 operations and maintenance (Army) funds in the "
    "amount of $11,885,490 were obligated at the time of the award. U.S. Army Contracting Command, Rock Island "
    "Arsenal, Illinois, is the contracting activity. "
    "Mission 1st Group, Inc.,* was awarded a $10,007,717 modification (P00009) to contract W52P1J-15-F-0039 for "
    "network support services. Fiscal 2017 operations and maintenance (Army) funds in the amount of $10,007,717 "
    "were obligated at the time of the award. U.S. Army Contracting Command, Rock Island Arsenal, Illinois, is the "
    "contracting activity."
)


def _post(paragraphs):
    return {"article_id": 1, "date_from_title": "2017-03-21", "paragraphs": paragraphs}


def test_merged_paragraph_splits_into_one_row_per_award():
    rows = parse_post(_post(["ARMY", MERGED]))
    assert [r["amount_usd"] for r in rows] == [37_347_368, 16_979_892, 11_885_490, 10_007_717]
    assert [r["piids"][0] for r in rows] == ["W15QKN17C0024", "W911PT17D0001", "W52P1J12G0053", "W52P1J15F0039"]
    assert rows[0]["awardee_text"].startswith("L-3 Fuzing")
    assert rows[3]["awardee_text"].startswith("Mission 1st Group")
    assert all(r["branch"] == "ARMY" for r in rows)
    assert len({(r["paragraph_index"], r["segment_index"]) for r in rows}) == 4  # unique ids


def test_single_award_paragraph_unchanged():
    one = ("Acme Corp., Dayton, Ohio, has been awarded a $20,000,000 contract for parts. Work is expected to be "
           "completed by 2020. Air Force Materiel Command, Ohio, is the contracting activity (FA8601-17-C-0001).")
    rows = parse_post(_post(["AIR FORCE", one]))
    assert len(rows) == 1 and rows[0]["segment_index"] == 0 and rows[0]["text"] == one


def test_trailing_note_without_award_stays_with_its_award():
    text = ("Acme Corp., Dayton, Ohio, has been awarded a $20,000,000 contract for parts. Air Force Materiel Command, "
            "Ohio, is the contracting activity (FA8601-17-C-0001). *Small business")
    rows = parse_post(_post(["AIR FORCE", text]))
    assert len(rows) == 1 and rows[0]["text"].endswith("*Small business")


def test_correction_notes_are_not_awards():
    # Real pattern: corrections repeat an earlier award on a later date -> must not become events.
    award = ("Weeks Marine Inc., Covington, Louisiana, was awarded a $12,236,250 firm-fixed-price contract for "
             "dredging. U.S. Army Corps of Engineers, New Orleans, Louisiana, is the contracting activity "
             "(W912P8-17-C-0013). CORRECTION: The contract announcement on March 3 for Acme Inc. was awarded "
             "$39,344,818 and should have read $39,344,818 in fiscal 2017 funds obligated at the time of the award.")
    rows = parse_post(_post(["ARMY", award]))
    assert len(rows) == 1 and "CORRECTION" not in rows[0]["text"]
    rows = parse_post(_post(["ARMY", "CORRECTION: The $10,992,375 contract (W912BV-24-F-0019) announcement that "
                                     "was awarded to Burns and McDonnell Inc. on Jan. 26, 2023, gave the wrong city."]))
    assert rows == []


def test_issued_modification_is_an_award():
    text = ("The Boeing Co., Huntsville, Alabama, is being issued a $15,800,000 modification (P00024) to a previously "
            "awarded contract, HQ0277-18-C-0003. Missile Defense Agency, Huntsville, Alabama, is the contracting "
            "activity.")
    rows = parse_post(_post(["MISSILE DEFENSE AGENCY", text]))
    assert len(rows) == 1 and rows[0]["amount_usd"] == 15_800_000
    assert rows[0]["awardee_text"] == "The Boeing Co., Huntsville, Alabama"
