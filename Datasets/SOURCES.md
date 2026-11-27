# LibriX Official Dataset Sources & Provenance Registry

**Verified Download Timestamp:** 2026-11-27 08:51:33 UTC

All datasets in `datasets/raw/` were downloaded directly from official government portals, university research repositories, and federal/national statistical releases. **No synthetic or fabricated datasets were substituted.**

## Summary Table

| Dataset ID | Local Filename | Publisher | Reporting Period | Verified Rows | Size (MB) | License |
|---|---|---|---|---:|---:|---|
| `seattle_checkouts_monthly` | `seattle_checkouts_monthly.csv` | Seattle Public Library, City of Seattle | 2018-01 to 2026-10 | 261,539 | 65.42 | Public Domain (City of Seattle Open Data) |
| `seattle_physical_checkouts` | `seattle_physical_checkouts.csv` | Seattle Public Library, City of Seattle | 2024-01-01 to 2024-01-15 | 145,645 | 44.71 | Public Domain (City of Seattle Open Data) |
| `sf_library_usage` | `sf_library_usage.csv` | San Francisco Public Library, City and County of San Francisco | Cumulative active patron snapshot (updated 2024) | 450,359 | 28.17 | Open Data Commons Public Domain Dedication and License (PDDL) |
| `princeton_books` | `princeton_books.csv` | Princeton University — Center for Digital Humanities | 1919-1962 (Shakespeare and Company lending library) | 6,010 | 1.53 | CC BY 4.0 |
| `princeton_events` | `princeton_events.csv` | Princeton University — Center for Digital Humanities | 1919-1962 (Shakespeare and Company lending library) | 35,551 | 20.13 | CC BY 4.0 |
| `princeton_members` | `princeton_members.csv` | Princeton University — Center for Digital Humanities | 1919-1962 (Shakespeare and Company lending library) | 5,036 | 1.34 | CC BY 4.0 |
| `princeton_book_creators` | `princeton_book_creators.csv` | Princeton University — Center for Digital Humanities | 1919-1962 (Shakespeare and Company lending library) | 2,530 | 0.38 | CC BY 4.0 |
| `imls_pls_2019` | `imls_pls_2019.csv` | Institute of Museum and Library Services (IMLS), USA | FY 2019 | 9,260 | 7.39 | U.S. Government Public Domain |
| `imls_pls_2020` | `imls_pls_2020.csv` | Institute of Museum and Library Services (IMLS), USA | FY 2020 | 9,245 | 7.77 | U.S. Government Public Domain |
| `imls_pls_2021` | `imls_pls_2021.csv` | Institute of Museum and Library Services (IMLS), USA | FY 2021 | 9,215 | 8.21 | U.S. Government Public Domain |
| `imls_pls_2022` | `imls_pls_2022.csv` | Institute of Museum and Library Services (IMLS), USA | FY 2022 | 9,248 | 8.41 | U.S. Government Public Domain |
| `imls_pls_2023` | `imls_pls_2023.csv` | Institute of Museum and Library Services (IMLS), USA | FY 2023 | 9,252 | 8.43 | U.S. Government Public Domain |
| `india_statewise_public_libraries` | `india_statewise_public_libraries.csv` | Ministry of Culture, Government of India / RRRLF (via Press Information Bureau) | 2018-19 (published 15 Dec 2025) | 36 | 0.01 | Government of India Open Data / Public Press Release |
| `india_nml_funding_assistance` | `india_nml_funding_assistance.csv` | Ministry of Culture, Government of India (National Mission on Libraries) | 2014-15 to 2024-25 (published 15 Dec 2025) | 64 | 0.01 | Government of India Open Data / Public Press Release |

## Detailed Provenance & Limitations

### seattle_checkouts_monthly (`seattle_checkouts_monthly.csv`)
- **Publisher:** Seattle Public Library, City of Seattle
- **Official Landing URL:** https://data.seattle.gov/Community-and-Culture/Checkouts-by-Title/tmmm-ytt6
- **Download Endpoint:** `https://data.seattle.gov/resource/tmmm-ytt6.csv?$where=checkoutyear>=2018 AND checkouts>=25`
- **License:** Public Domain (City of Seattle Open Data)
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 2018-01 to 2026-10
- **Verified Record Count:** 261,539
- **File Size:** 68,596,045 bytes
- **SHA-256 Checksum:** `276b6a41e42d77f7a396c4874cdf400d8877c4b101aba70f5d4d43b1946b1483`
- **Schema Columns:** `usageclass, checkouttype, materialtype, checkoutyear, checkoutmonth, checkouts, title, isbn, creator, subjects, publisher, publicationyear`
- **Description:** Monthly aggregated checkouts by title (physical & digital) from Seattle Public Library. Filtered via official Socrata API for 2018-2026 titles with >=25 monthly checkouts (full archive on Zenodo is 11.36 GB).
- **Limitations & Policy:** Each row is a monthly aggregate count ('checkouts'), NOT an individual patron transaction. Filtered slice excludes low-count (<25/mo) tail titles.

### seattle_physical_checkouts (`seattle_physical_checkouts.csv`)
- **Publisher:** Seattle Public Library, City of Seattle
- **Official Landing URL:** https://data.seattle.gov/Community-and-Culture/Checkouts-By-Title-Physical-Items-/5src-czff/about_data
- **Download Endpoint:** `https://data.seattle.gov/resource/5src-czff.csv?$where=checkoutdatetime>='2024-01-01T00:00:00' AND checkoutdatetime<'2024-01-16T00:00:00'`
- **License:** Public Domain (City of Seattle Open Data)
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 2024-01-01 to 2024-01-15
- **Verified Record Count:** 145,645
- **File Size:** 46,879,254 bytes
- **SHA-256 Checksum:** `329a5b826b373ffab3725f638a65689f1e07ebd513fc621075aacd42f82b233d`
- **Schema Columns:** `id, checkoutyear, bibnumber, itembarcode, itemtype, collection, callnumber, itemtitle, subjects, checkoutdatetime`
- **Description:** Individual physical-item checkout events with exact checkoutdatetime timestamps from Seattle Public Library.
- **Limitations & Policy:** Official 15-day continuous window (Jan 1-15, 2024) downloaded from Socrata API instead of full multi-year >100M row archive. Must not be added to monthly aggregate dataset totals without non-overlapping isolation.

### sf_library_usage (`sf_library_usage.csv`)
- **Publisher:** San Francisco Public Library, City and County of San Francisco
- **Official Landing URL:** https://data.sf.gov/Culture-and-Recreation/Library-Usage/qzz6-2jup/about_data
- **Download Endpoint:** `https://data.sf.gov/api/views/qzz6-2jup/rows.csv?accessType=DOWNLOAD`
- **License:** Open Data Commons Public Domain Dedication and License (PDDL)
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** Cumulative active patron snapshot (updated 2024)
- **Verified Record Count:** 450,359
- **File Size:** 29,541,560 bytes
- **SHA-256 Checksum:** `bbe702ae17f2eaa42f724659bfe7d2954cb833b1afcb784ffdeac62104dde025`
- **Schema Columns:** `Patron Type Definition, Total Checkouts, Total Renewals, Age Range, Home Library Definition, Circulation Active Month, Circulation Active Year, Notice Preference Definition, Provided Email Address, Year Patron Registered, Within San Francisco County`
- **Description:** Complete San Francisco Public Library patron usage dataset containing patron type, age range, home branch, total checkouts, and total renewals.
- **Limitations & Policy:** Anonymized patron-level cumulative totals; do not expose individual rows as public personal profiles.

### princeton_books (`princeton_books.csv`)
- **Publisher:** Princeton University — Center for Digital Humanities
- **Official Landing URL:** https://doi.org/10.34770/kf6c-b079
- **Download Endpoint:** `https://g-ef94ef.f0ad1.36fe.data.globus.org/10.34770/kf6c-b079/520/SCoData_books_v2.0_2025.csv`
- **License:** CC BY 4.0
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 1919-1962 (Shakespeare and Company lending library)
- **Verified Record Count:** 6,010
- **File Size:** 1,606,229 bytes
- **SHA-256 Checksum:** `1c79c4b9c44f84a5c924916ebcfa843340cc674bbd3ec89220cb22bfe960b74e`
- **Schema Columns:** `﻿id, uri, title, author, editor, translator, introduction, illustrator, photographer, year, format, genre_category, uncertain, ebook_url, volumes_issues, notes, event_count, borrow_count, purchase_count, circulation_years, updated`
- **Description:** Princeton Shakespeare and Company Project v2.0 (SCoData_books_v2.0_2025.csv)
- **Limitations & Policy:** Historical research records (1919-1962); not modern student accounts. Personal street addresses are excluded from operational imports.

### princeton_events (`princeton_events.csv`)
- **Publisher:** Princeton University — Center for Digital Humanities
- **Official Landing URL:** https://doi.org/10.34770/kf6c-b079
- **Download Endpoint:** `https://g-ef94ef.f0ad1.36fe.data.globus.org/10.34770/kf6c-b079/520/SCoData_events_v2.0_2025.csv`
- **License:** CC BY 4.0
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 1919-1962 (Shakespeare and Company lending library)
- **Verified Record Count:** 35,551
- **File Size:** 21,103,090 bytes
- **SHA-256 Checksum:** `e466ed5dc7a51a0613c2c995613d780ca6b5ce2020a998f146524129f4bc7630`
- **Schema Columns:** `﻿event_type, start_date, end_date, member_ids, member_uris, member_names, member_sort_names, subscription_price_paid, subscription_deposit, subscription_duration, subscription_duration_days, subscription_volumes, subscription_category, subscription_purchase_date, reimbursement_refund, borrow_status, borrow_duration_days, purchase_price, currency, item_uri, item_title, item_volume, item_authors, item_year, item_notes, source_type, source_citation, source_manifest, source_image`
- **Description:** Princeton Shakespeare and Company Project v2.0 (SCoData_events_v2.0_2025.csv)
- **Limitations & Policy:** Historical research records (1919-1962); not modern student accounts. Personal street addresses are excluded from operational imports.

### princeton_members (`princeton_members.csv`)
- **Publisher:** Princeton University — Center for Digital Humanities
- **Official Landing URL:** https://doi.org/10.34770/kf6c-b079
- **Download Endpoint:** `https://g-ef94ef.f0ad1.36fe.data.globus.org/10.34770/kf6c-b079/520/SCoData_members_v2.0_2025.csv`
- **License:** CC BY 4.0
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 1919-1962 (Shakespeare and Company lending library)
- **Verified Record Count:** 5,036
- **File Size:** 1,407,428 bytes
- **SHA-256 Checksum:** `69902169adf8bbd4793e8b76eba2960ba63785385f8782972aee829e60e08ff8`
- **Schema Columns:** `﻿id, uri, name, sort_name, title, gender, is_organization, has_card, birth_year, death_year, membership_years, viaf_url, wikipedia_url, nationalities, addresses, postal_codes, arrondissements, coordinates, notes, updated`
- **Description:** Princeton Shakespeare and Company Project v2.0 (SCoData_members_v2.0_2025.csv)
- **Limitations & Policy:** Historical research records (1919-1962); not modern student accounts. Personal street addresses are excluded from operational imports.

### princeton_book_creators (`princeton_book_creators.csv`)
- **Publisher:** Princeton University — Center for Digital Humanities
- **Official Landing URL:** https://doi.org/10.34770/kf6c-b079
- **Download Endpoint:** `https://g-ef94ef.f0ad1.36fe.data.globus.org/10.34770/kf6c-b079/520/SCoData_book_creators_v2.0_2025.csv`
- **License:** CC BY 4.0
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 1919-1962 (Shakespeare and Company lending library)
- **Verified Record Count:** 2,530
- **File Size:** 395,085 bytes
- **SHA-256 Checksum:** `72f522eff033ef0481f8cc22fb90b522fd494980fbdadba74f8ecc07fa5b99fa`
- **Schema Columns:** `﻿id, name, sort_name, gender, is_organization, birth_year, death_year, viaf_url, wikipedia_url, nationalities, member_uri, notes, updated`
- **Description:** Princeton Shakespeare and Company Project v2.0 (SCoData_book_creators_v2.0_2025.csv)
- **Limitations & Policy:** Historical research records (1919-1962); not modern student accounts. Personal street addresses are excluded from operational imports.

### imls_pls_2019 (`imls_pls_2019.csv`)
- **Publisher:** Institute of Museum and Library Services (IMLS), USA
- **Official Landing URL:** https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls
- **Download Endpoint:** `https://www.imls.gov/sites/default/files/2021-05/pls_fy2019_csv.zip`
- **License:** U.S. Government Public Domain
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** FY 2019
- **Verified Record Count:** 9,260
- **File Size:** 7,744,610 bytes
- **SHA-256 Checksum:** `24a4dbeb2dab7a0dcdabe7edfa9b0b660adac981a1c0ae9e6fbe8dcaa3bf6fe1`
- **Schema Columns:** `STABR, FSCSKEY, LIBID, LIBNAME, ADDRESS, CITY, ZIP, ZIP4, ADDRES_M, CITY_M, ZIP_M, ZIP4_M, CNTY, PHONE, C_RELATN, C_LEGBAS, C_ADMIN, C_FSCS, GEOCODE, LSABOUND, ...`
- **Description:** IMLS Public Libraries Survey FY2019 Administrative Entity (library-system level) CSV.
- **Limitations & Policy:** Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.

### imls_pls_2020 (`imls_pls_2020.csv`)
- **Publisher:** Institute of Museum and Library Services (IMLS), USA
- **Official Landing URL:** https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls
- **Download Endpoint:** `https://www.imls.gov/sites/default/files/2022-07/pls_fy2020_csv.zip`
- **License:** U.S. Government Public Domain
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** FY 2020
- **Verified Record Count:** 9,245
- **File Size:** 8,149,418 bytes
- **SHA-256 Checksum:** `6882dbdda63e67ca013949a7134785b8a37cab01d2764effc47612892f8442d0`
- **Schema Columns:** `STABR, FSCSKEY, LIBID, LIBNAME, ADDRESS, CITY, ZIP, ZIP4, ADDRES_M, CITY_M, ZIP_M, ZIP4_M, CNTY, PHONE, C_RELATN, C_LEGBAS, C_ADMIN, C_FSCS, GEOCODE, LSABOUND, ...`
- **Description:** IMLS Public Libraries Survey FY2020 Administrative Entity (library-system level) CSV.
- **Limitations & Policy:** Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.

### imls_pls_2021 (`imls_pls_2021.csv`)
- **Publisher:** Institute of Museum and Library Services (IMLS), USA
- **Official Landing URL:** https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls
- **Download Endpoint:** `https://www.imls.gov/sites/default/files/2023-06/pls_fy2021_csv.zip`
- **License:** U.S. Government Public Domain
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** FY 2021
- **Verified Record Count:** 9,215
- **File Size:** 8,612,504 bytes
- **SHA-256 Checksum:** `65f8b51d192d32f8d999c75a41ccf49f72d519596275173e83635af33e032911`
- **Schema Columns:** `STABR, FSCSKEY, LIBID, LIBNAME, ADDRESS, CITY, ZIP, ZIP4, ADDRES_M, CITY_M, ZIP_M, ZIP4_M, CNTY, PHONE, C_RELATN, C_LEGBAS, C_ADMIN, C_FSCS, GEOCODE, LSABOUND, ...`
- **Description:** IMLS Public Libraries Survey FY2021 Administrative Entity (library-system level) CSV.
- **Limitations & Policy:** Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.

### imls_pls_2022 (`imls_pls_2022.csv`)
- **Publisher:** Institute of Museum and Library Services (IMLS), USA
- **Official Landing URL:** https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls
- **Download Endpoint:** `https://www.imls.gov/sites/default/files/2024-06/pls_fy2022_csv.zip`
- **License:** U.S. Government Public Domain
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** FY 2022
- **Verified Record Count:** 9,248
- **File Size:** 8,823,450 bytes
- **SHA-256 Checksum:** `73999c7a850b4cbbd3d151b8aff2f9378106a593f69804bedf968a7ea58bec77`
- **Schema Columns:** `STABR, FSCSKEY, LIBID, LIBNAME, ADDRESS, CITY, ZIP, ZIP4, ADDRES_M, CITY_M, ZIP_M, ZIP4_M, CNTY, PHONE, C_RELATN, C_LEGBAS, C_ADMIN, C_FSCS, GEOCODE, LSABOUND, ...`
- **Description:** IMLS Public Libraries Survey FY2022 Administrative Entity (library-system level) CSV.
- **Limitations & Policy:** Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.

### imls_pls_2023 (`imls_pls_2023.csv`)
- **Publisher:** Institute of Museum and Library Services (IMLS), USA
- **Official Landing URL:** https://www.imls.gov/research-evaluation/surveys/public-libraries-survey-pls
- **Download Endpoint:** `https://www.imls.gov/sites/default/files/2025-08/pls_fy2023_csv.zip`
- **License:** U.S. Government Public Domain
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** FY 2023
- **Verified Record Count:** 9,252
- **File Size:** 8,843,042 bytes
- **SHA-256 Checksum:** `3e2a498c116e4a6a067c89fcbc3d73d99bca3adb3e832e861fbedb48c2306b6a`
- **Schema Columns:** `STABR, FSCSKEY, LIBID, LIBNAME, ADDRESS, CITY, ZIP, ZIP4, ADDRES_M, CITY_M, ZIP_M, ZIP4_M, CNTY, PHONE, C_RELATN, C_LEGBAS, C_ADMIN, C_FSCS, GEOCODE, LSABOUND, ...`
- **Description:** IMLS Public Libraries Survey FY2023 Administrative Entity (library-system level) CSV.
- **Limitations & Policy:** Annual institutional survey; variable definitions and reporting flags (e.g. -1, -3, -9) follow official IMLS PLS documentation.

### india_statewise_public_libraries (`india_statewise_public_libraries.csv`)
- **Publisher:** Ministry of Culture, Government of India / RRRLF (via Press Information Bureau)
- **Official Landing URL:** https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204106&lang=2&reg=3
- **Download Endpoint:** `https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204106&lang=2&reg=3`
- **License:** Government of India Open Data / Public Press Release
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 2018-19 (published 15 Dec 2025)
- **Verified Record Count:** 36
- **File Size:** 6,849 bytes
- **SHA-256 Checksum:** `a1338739e79441123d7a26f5fb7d3cb382d7c795facab41ebc5cf15aa9fb974b`
- **Schema Columns:** `sl_no, state_ut, num_public_libraries, raw_value, reporting_period, source_agency, source_url, notes`
- **Description:** State/UT-wise number of public libraries in India furnished by RRRLF (Annexure A of PIB PRID 2204106, total 46,746 across States/UTs).
- **Limitations & Policy:** Published as HTML table in PIB release; Delhi is marked '*' in Annexure A (not furnished). Converted faithfully without fabricating missing state figures.

### india_nml_funding_assistance (`india_nml_funding_assistance.csv`)
- **Publisher:** Ministry of Culture, Government of India (National Mission on Libraries)
- **Official Landing URL:** https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204106&lang=2&reg=3
- **Download Endpoint:** `https://www.pib.gov.in/PressReleasePage.aspx?PRID=2204106&lang=2&reg=3`
- **License:** Government of India Open Data / Public Press Release
- **Download Date:** 2026-11-27 08:51:33 UTC
- **Reporting Period:** 2014-15 to 2024-25 (published 15 Dec 2025)
- **Verified Record Count:** 64
- **File Size:** 5,528 bytes
- **SHA-256 Checksum:** `addb23a78f1d3c070635e8ab7bc5e3e2fb21df8f3611cc5c55251c6e9833aa89`
- **Schema Columns:** `sl_no, state_ut, library_name, sanction_year, amount_sanctioned_lakh, total_released_lakh, central_share_lakh, state_share_lakh, central_share_pct, state_share_pct`
- **Description:** National Mission on Libraries (NML) Central & State Fund assistance details across States/UTs (Annexure B of PIB PRID 2204106).
- **Limitations & Policy:** Monetary values are in INR Lakhs as published in PIB Annexure B.
