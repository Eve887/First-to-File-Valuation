# Complaint-text verification -- Sun Pharma pilot

Checked 25 ftf_links.csv rows against complaint text fetched by 06_fetch_complaint_text.py. This is independent corroboration of drug identity (PIV row's drug/brand name found in the actual complaint, or the PIV row's NDA number cited in it) -- it does not change any row's confidence tier. Status here is DRUG_VERIFIED, not CONFIRMED: this proves drug identity, not first-filer status; see docs/decision_log.md for how CONFIRMED is assigned.

## Status counts

- DRUG_VERIFIED: 21
- NOT_CONFIRMED: 4

## NOT_CONFIRMED rows (complaint text available, but neither the drug name, brand name, nor NDA number was found in it -- worth a manual look; this may mean the 09/10 timing-based match picked the wrong case, or just that the complaint phrases the drug differently than FDA's PIV list)

- `Empagliflozin and Metformin Hydrochloride|Extended-release Tablets|5 mg/1000 mg 10 mg/1000 mg 12.5 mg/1000 mg 25 mg/1000 mg|208658|Synjardy XR` -> docket 14580064 (Boehringer Ingelheim Pharmaceuticals Inc. v. Sun Pharmaceutical Industries Limited), confidence=POSSIBLE
- `Semaglutide|Injection|2 mg/3 mL|209637|Ozempic` -> docket 69135217 (Novo Nordisk Inc. v. Sun Pharmaceutical Industries Ltd.), confidence=PROBABLE
- `Semaglutide|Tablets|3 mg, 7 mg and 14 mg|213051|Rybelsus` -> docket 69135217 (Novo Nordisk Inc. v. Sun Pharmaceutical Industries Ltd.), confidence=PROBABLE
- `Tazarotene|Topical Lotion|0.00045|211882|Arazlo` -> docket 63888425 (BAUSCH HEALTH IRELAND LIMITED v. TARO PHARMACEUTICALS INC.), confidence=PROBABLE
