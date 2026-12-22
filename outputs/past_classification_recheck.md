# PAST classification recheck (Drugs@FDA + NDC Directory, authoritative)

Source of truth: `data/raw/fda/drugsatfda/` (Applications.txt, Products.txt, Submissions.txt, MarketingStatus.txt) and `data/raw/fda/ndc_directory/product.txt`, both fetched by `src/16_fetch_fda_data_files.py`. No web-search summaries used for any fact below.

Rule: a row is PAST only if at least one competing ANDA (any company) for the same active ingredient has BOTH a final approval (Submissions.txt SubmissionStatus=AP, not only TA/tentative) AND a marketing start date (NDC Directory STARTMARKETINGDATE).

## Afatinib Dimaleate|Tablets|20 mg, 30 mg and 40 mg|201292|Gilotrif

- NDA 201292 (Gilotrif), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 210725, 210750, 210804

  - ANDA 210725 (APOTEX): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-14 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 210750 (HETERO LABS LTD V): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-14 00:00:00
    - NDC Directory: 3 listing(s) with STARTMARKETINGDATE, earliest 20260714, labeler(s): Camber Pharmaceuticals, Inc.
  - ANDA 210804 (MSN): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-10-21 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: PAST (confirmed)**

## Empagliflozin|Tablets|10 mg and 25 mg|204629|Jardiance

- NDA 204629 (Jardiance), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 212138, 212322, 212330, 212343, 212365, 212371, 212382, 212421, 217055

  - ANDA 212138 (ZYDUS PHARMS): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2022-08-03 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212322 (AIZANT): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2020-12-29 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212330 (INVAGEN PHARMS): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-09-22 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212343 (SUN PHARM INDS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2023-03-10 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212365 (ANNORA PHARMA): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2021-01-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212371 (AUROBINDO PHARMA LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-05-21 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212382 (ALKEM LABS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-09-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 212421 (LAURUS GENERICS INC): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-06-30 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 217055 (AJANTA PHARMA LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2025-04-11 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: NOT PAST -- move back**

## Epoprostenol Sodium|Injection|0. 5m/vial and 1.5 mg/vial|22260|Veletri

- NDA 22260 (Veletri), confidence=PROBABLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 078396, 210473, 213913, 219237

  - ANDA 078396 (MEITHEAL): does not qualify
    - Submissions.txt: 5 AP (final-approved) submission(s), earliest 2008-04-23 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 210473 (SUN PHARM): QUALIFIES
    - Submissions.txt: 2 AP (final-approved) submission(s), earliest 2021-01-15 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20210116, labeler(s): Sun Pharmaceutical Industries, Inc.
  - ANDA 213913 (MYLAN): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2024-06-12 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20240925, labeler(s): Mylan Institutional LLC
  - ANDA 219237 (GLAND): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-12-29 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20251229, labeler(s): Gland Pharma Limited

**Verdict: PAST (confirmed)**

## Midazolam|Intravenous|50 mg/50 mL and 100 mg/100 mL|211844|Midazolam in 0.9% Sodium Chloride

- NDA 211844 (Midazolam in 0.9% Sodium Chloride), confidence=PROBABLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 216048, 216159, 218454, 218993

  - ANDA 216048 (CIPLA LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-11-01 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 216159 (HIKMA): QUALIFIES
    - Submissions.txt: 2 AP (final-approved) submission(s), earliest 2023-04-17 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20230519, labeler(s): Hikma Pharmaceuticals USA Inc.
  - ANDA 218454 (B BRAUN MEDICAL): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-05-01 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20251015, labeler(s): B. Braun Medical Inc.
  - ANDA 218993 (GLAND): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2024-08-12 00:00:00
    - NDC Directory: 4 listing(s) with STARTMARKETINGDATE, earliest 20240812, labeler(s): FRESENIUS KABI USA, LLC, Gland Pharma Limited, Sagent Pharmaceuticals

**Verdict: PAST (confirmed)**

## Palbociclib|Capsules|75 mg, 100 mg and 125 mg|207103|Ibrance

- NDA 207103 (Ibrance), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 212980, 213086, 213089, 213091, 213107, 213152, 214758, 215570, 217365, 220120, 220444

  - ANDA 212980 (CIPLA LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-02-25 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213086 (EUGIA PHARMA SPECLTS): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-07-07 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213089 (NATCO PHARMA LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-03-19 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213091 (DR REDDYS LABS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2021-08-18 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213107 (SUN PHARM INDS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2021-04-30 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213152 (AIZANT DRUG RESEARCH SOLUTIONS PVT LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-03-04 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 214758 (MSN PHARMACEUTICALS INC): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2023-04-12 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 215570 (ZYDUS LIFESCIENCES): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2024-06-05 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 217365 (CHIA TAI TIANQING PHARMACEUTICAL GROUP CO., LTD.): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2025-11-13 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220120 (BIOCON PHARMA LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-07-13 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220444 (DR. REDDY'S LABORATORIES LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-05-15 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: NOT PAST -- move back**

## Palbociclib|Capsules|75 mg, 100 mg and 125 mg|207103|Ibrance

- NDA 207103 (Ibrance), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 212980, 213086, 213089, 213091, 213107, 213152, 214758, 215570, 217365, 220120, 220444

  - ANDA 212980 (CIPLA LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-02-25 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213086 (EUGIA PHARMA SPECLTS): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-07-07 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213089 (NATCO PHARMA LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-03-19 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213091 (DR REDDYS LABS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2021-08-18 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213107 (SUN PHARM INDS LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2021-04-30 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 213152 (AIZANT DRUG RESEARCH SOLUTIONS PVT LTD): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2022-03-04 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 214758 (MSN PHARMACEUTICALS INC): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2023-04-12 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 215570 (ZYDUS LIFESCIENCES): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2024-06-05 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 217365 (CHIA TAI TIANQING PHARMACEUTICAL GROUP CO., LTD.): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2025-11-13 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220120 (BIOCON PHARMA LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-07-13 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220444 (DR. REDDY'S LABORATORIES LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-05-15 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: NOT PAST -- move back**

## Selenious Acid|Intravenous Solution|12 mcg/2 mL|209379|Selenious Acid

- NDA 209379 (Selenious Acid), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 218536, 218661, 218779, 219322, 219472, 219492, 219547, 219629, 219633, 220051

  - ANDA 218536 (STIRA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-12-31 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 218661 (CIPLA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-07-21 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 218779 (FRESENIUS KABI USA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-02-10 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219322 (ZYDUS PHARMS): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-06-30 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219472 (EMERGE BIOSCIENCE): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-02-03 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219492 (STERISCIENCE PTE. LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2025-04-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219547 (SUN PHARM): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-02-20 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219629 (GLAND): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-07-08 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20250708, labeler(s): Gland Pharma Limited
  - ANDA 219633 (ASPIRO): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-06-11 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220051 (BPI LABS LLC): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-01-07 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: PAST (confirmed)**

## Selenious Acid|Intravenous Solution|600 mcg/10 mL|209379|Selenious Acid

- NDA 209379 (Selenious Acid), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 218536, 218661, 218779, 219322, 219472, 219492, 219547, 219629, 219633, 220051

  - ANDA 218536 (STIRA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-12-31 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 218661 (CIPLA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-07-21 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 218779 (FRESENIUS KABI USA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-02-10 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219322 (ZYDUS PHARMS): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-06-30 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219472 (EMERGE BIOSCIENCE): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-02-03 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219492 (STERISCIENCE PTE. LIMITED): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2025-04-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219547 (SUN PHARM): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-02-20 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219629 (GLAND): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-07-08 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20250708, labeler(s): Gland Pharma Limited
  - ANDA 219633 (ASPIRO): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-06-11 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 220051 (BPI LABS LLC): does not qualify
    - Submissions.txt: only TA (Tentative Approval) status found, no AP -- 1 row(s), earliest 2026-01-07 00:00:00
    - NDC Directory: no product listing found for this ApplNo

**Verdict: PAST (confirmed)**

## Sugammadex Sodium|Injection|200 mg/2 mL and 500 mg/5 mL|22225|Bridion

- NDA 22225 (Bridion), confidence=POSSIBLE
- Competing ANDAs found (same ActiveIngredient string in Products.txt): 213915, 214126, 214230, 214236, 214279, 214290, 214306, 214311, 214319, 214337, 214338, 214364, 214368, 215260, 215575, 215701, 218727, 218728, 218814, 219041, 219448

  - ANDA 213915 (MYLAN): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Mylan Institutional LLC
  - ANDA 214126 (TEVA PHARMS USA INC): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 214230 (MANKIND PHARMA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 214236 (DR REDDYS): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Dr. Reddy's Laboratories Inc.
  - ANDA 214279 (B BRAUN MEDICAL): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2025-08-05 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): B. Braun Medical Inc.
  - ANDA 214290 (ZYDUS PHARMS): QUALIFIES
    - Submissions.txt: 2 AP (final-approved) submission(s), earliest 2023-10-04 00:00:00
    - NDC Directory: 4 listing(s) with STARTMARKETINGDATE, earliest 20260702, labeler(s): Zydus Lifesciences Limited, Zydus Pharmaceuticals USA Inc.
  - ANDA 214306 (ZENARA): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260804, labeler(s): Accord Healthcare Inc.
  - ANDA 214311 (SANDOZ): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Sandoz Inc
  - ANDA 214319 (SUN PHARM INDS INC): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Sun Pharmaceutical Industries, Inc.
  - ANDA 214337 (ASPIRO): QUALIFIES
    - Submissions.txt: 2 AP (final-approved) submission(s), earliest 2023-06-09 00:00:00
    - NDC Directory: 3 listing(s) with STARTMARKETINGDATE, earliest 20260727, labeler(s): Camber Pharmaceuticals, Inc., Medical Purchasing Solutions, LLC.
  - ANDA 214338 (LUPIN): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Lupin Pharmaceuticals, Inc.
  - ANDA 214364 (GLAND): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 6 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Fosun Pharma USA Inc., GLENMARK PHARMACEUTICALS INC., USA, Gland Pharma Limited
  - ANDA 214368 (MSN): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 2 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Novadoz Pharmaceuticals LLC
  - ANDA 215260 (TAMARANG): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00 (also 1 earlier TA/tentative row(s) -- later converted to final)
    - NDC Directory: 5 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Medical Purchasing Solutions, LLC, Solupharm Pharmazeutische Erzeugnisse GmbH, Somerset Therapeutics, LLC
  - ANDA 215575 (QILU PHARM HAINAN): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20260701, labeler(s): Sagent Pharmaceuticals
  - ANDA 215701 (SHANDONG): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-10-06 00:00:00
    - NDC Directory: 4 listing(s) with STARTMARKETINGDATE, earliest 20250501, labeler(s): Mullan Pharmaceutical Inc., Shandong New Time Pharmaceutical Co., Ltd.
  - ANDA 218727 (HIKMA): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Hikma Pharmaceuticals USA Inc.
  - ANDA 218728 (HIKMA): does not qualify
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 218814 (STERISCIENCE): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 4 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Par Health USA, LLC, STERISCIENCE SPECIALTIES PRIVATE LIMITED
  - ANDA 219041 (KNACK): does not qualify
    - Submissions.txt: no AP or TA submission found for this ApplNo
    - NDC Directory: no product listing found for this ApplNo
  - ANDA 219448 (FRESENIUS KABI USA): QUALIFIES
    - Submissions.txt: 1 AP (final-approved) submission(s), earliest 2026-07-28 00:00:00
    - NDC Directory: 1 listing(s) with STARTMARKETINGDATE, earliest 20260728, labeler(s): Fresenius Kabi USA, LLC

**Verdict: PAST (confirmed)**

